"""Emergency coverage uses today's liquid balances and a separate monthly spending scenario."""
from calendar import monthrange
from decimal import Decimal

from . import categories, coverage, model as m, planning


def _amount(value):
    amount = m.money(value)
    if Decimal(amount) < 0:
        raise ValueError('Enter a non-negative amount.')
    return amount


def settings(values):
    selected = values.get('essentials')
    allowed = {c['id'] for g in categories.GROUPS if g['type'] == 'spending'
               and g['id'] != 'business' for c in g['children']}
    if not isinstance(selected, dict) or not selected.keys() <= allowed:
        raise ValueError('Select household budget categories.')
    target = values.get('target')
    if type(target) is not int or not 1 <= target <= 36:
        raise ValueError('Choose a target from 1 to 36 whole months.')
    month = values.get('month')
    return dict(essentials={name: None if v is None else _amount(v) for name, v in selected.items()},
                target=target, reserved=_amount(values.get('reserved', '0')),
                month=None if month is None else coverage.month(month))


def save(data, values):
    data['emergency_fund'] = settings(values)
    m.audit(data, 'emergency_fund_updated', 'household')


def _balances(data, today):
    accounts = [a for a in data['accounts'] if not a.get('archived') and not a.get('hidden')
                and ((a['type'] == 'asset' and a.get('bank_type') in ('checking', 'savings', 'debit'))
                     or (a['type'] == 'liability' and a.get('bank_type') == 'credit'))]
    snapshot = m.summary({**data, 'accounts': accounts, 'transactions': []}, today, today, 'USD')
    return [dict(name=a['name'], card=a['type'] == 'liability', amount=a['converted'],
                 date=(a['balance'] or {}).get('date'), stale=a['stale']) for a in snapshot['accounts']]


def _limits(data, month, today):
    # Reuse the planner's recurrence, FX and override rules without reading activity.
    # Keep granular essentials even when the household has one spending pool.
    source = {**data, 'transactions': [], 'flex_plans': {}, 'rates': [r for r in data['rates'] if r['date'] <= today]}
    start = month + '-01'
    end = month + '-' + str(monthrange(int(month[:4]), int(month[5:]))[1])
    plan = planning.report(source, start, end, 'USD', 'household')
    missing = set(plan['missing_conversions'])
    unknown = {r['category'] for r in plan['plan_rows'] if r['id'] in missing and r['kind'] == 'budget'}
    limits={r['category']: r['budget'] for r in plan['comparisons'] if r['category'] not in unknown}
    simple=data.get('flex_plans',{}).get(month[:4],{}).get('months',{}).get(month)
    if simple:
        if 'lines' in simple:
            from .plan_lines import CATEGORIES
            lines=simple['lines']
            for category,k in CATEGORIES.items():
                limits[category]=m.fmt(Decimal(lines[k]))
            limits['Transportation']=m.fmt(Decimal(lines['car']+lines['fuel']))
            limits['Utilities & communications']=m.fmt(Decimal(lines['utilities']+lines['communications']))
        limits['Education']=simple['education']
        limits['Family support']=m.fmt(Decimal(simple['support'])+Decimal(simple['allowance']))
    return limits


def report(data, today=None, preview=None):
    today = today or m.today()
    config = settings(preview) if preview is not None else data.get('emergency_fund', dict(
        essentials={}, target=6, reserved='0.00', month=None))
    current = today[:7]
    # A newly prepared household plan may start next month.
    candidates=set(data.get('household_limits', {}))
    for plan in data.get('flex_plans',{}).values():
        candidates.update(plan['months'])
    next_plan = min((k for k in candidates if k >= current), default=current)
    month = config['month'] or next_plan
    limits = _limits(data, month, today)
    chosen = {k: limits.get(k) if v is None else v for k, v in config['essentials'].items()}
    missing = [k for k, v in chosen.items() if v is None]
    monthly = None if missing else sum((Decimal(v) for v in chosen.values()), Decimal(0))
    balances = _balances(data, today)
    amounts = [Decimal(r['amount']) for r in balances if not r['card'] and r['amount'] is not None]
    total = sum(amounts) if amounts else None
    cards = sum((max(Decimal(0), Decimal(r['amount'])) for r in balances
                 if r['card'] and r['amount'] is not None), Decimal(0))
    from . import flex
    active = data.get('flex_plans',{}).get(today[:4],{})
    funds = flex.report(data,today[:4],today) if active.get('reserve') else None
    earmarked = Decimal(funds['reserved']) if funds else Decimal(0)
    available = None if total is None else max(Decimal(0), total - Decimal(config['reserved']) - earmarked)
    goal = monthly * config['target'] if monthly else None
    after_cards = None if available is None or any(r['card'] and r['amount'] is None for r in balances) else max(Decimal(0), available - cards)

    def months(amount):
        return m.fmt(amount / monthly) if monthly and amount is not None else None

    return dict(config=config, revision=data['revision'], today=today, month=month, limits=limits,
                missing=missing, balances=balances, liquid=m.fmt(total), available=m.fmt(available),
                cards=m.fmt(cards), monthly=m.fmt(monthly), months=months(available),
                after_cards=months(after_cards), goal=m.fmt(goal),
                difference=m.fmt(available - goal) if goal and available is not None else None,
                earmarked=m.fmt(earmarked), partial=any(r['amount'] is None or r['stale'] for r in balances)
                or bool(funds and any(r['partial'] for r in funds['months'].values())))
