"""One spending limit per month. Annual funds are planning balances, never postings."""
from calendar import monthrange
from decimal import Decimal as D

from . import categories, coverage, model as m, ownership, zakat, plan_lines

FUNDS = ('education', 'travel', 'annual')
FIELDS = ('income', 'everyday', 'support', 'allowance', 'home', *FUNDS, 'retirement', 'extra')
ZERO = D('0')


def amount(value):
    value = m.money(value)
    if D(value) < 0:
        raise ValueError('Use zero or a positive amount.')
    return value


def save(data, values):
    from .planning import is_pay_plan
    key = coverage.month(values.get('month'))
    year = key[:4]
    span = m.choice(values.get('span'), ('year', 'forward', 'month'))
    if not '1900' <= year <= '2100':
        raise ValueError('Choose a valid budget year.')
    detailed = 'lines' in values
    changes = {} if detailed else values.get('amounts')
    if not isinstance(changes, dict) or not changes.keys() <= set(FIELDS):
        raise ValueError('Check the monthly plan fields.')
    changes = {k: amount(v) for k, v in changes.items()}
    plans = data.setdefault('flex_plans', {})
    keys = [f'{year}-{n:02}' for n in range(1, 13)]
    if year not in plans:
        complete = (isinstance(values['lines'],dict) and set(values['lines'])==set(keys)) if detailed else set(changes)==set(FIELDS)
        if span != 'year' or not complete:
            raise ValueError('Start with a complete yearly plan.')
        pay = [r for r in data.get('planning_records', []) if is_pay_plan(r)
               and r['date'][:7] <= keys[0] and (not r.get('until') or r['until'] >= keys[-1]+'-31')]
        plans[year] = dict(months={k: {} for k in keys}, opening={}, bills={}, reserve=False,
                           payday=1, account=None, pay_id=pay[0]['id'] if len(pay)==1 else None)
    plan = plans[year]
    if detailed:
        plan_lines.apply(plan, values, key, span,data.get('household_limits',{}))
    elif changes and any('lines' in row for row in plan['months'].values()):
        raise ValueError('Refresh Maal to edit this itemized plan.')
    plan_lines.set_labels(plan,values)
    for month in keys:
        if span == 'month' and month != key or span == 'forward' and month < key:
            continue
        plan['months'][month].update(changes)
        if 'income' in changes:
            plan['months'][month].pop('cycle', None)
    if 'account' in values:
        account = values['account']
        if account is not None:
            a = m.account(data, account)
            if a.get('bank_type') not in ('checking','savings','debit') or a.get('hidden'):
                raise ValueError('Choose a visible bank account for the allowance.')
        plan['account'] = account
    if 'payday' in values:
        day = values['payday']
        if type(day) is not int or not 1 <= day <= 31:
            raise ValueError('Choose a funding day from 1 to 31.')
        plan['payday'] = day
    if 'reserve' in values:
        if type(values['reserve']) is not bool:
            raise ValueError('Choose whether funds are held in cash.')
        plan['reserve'] = values['reserve']
    for name in ('opening', 'bills'):
        items = values.get(name, {})
        if not isinstance(items, dict) or not items.keys() <= set(FUNDS):
            raise ValueError('Choose a valid fund.')
        for fund, item in items.items():
            if name == 'opening':
                plan[name][fund] = amount(item)
            elif item is None:
                plan[name].pop(fund, None)
            elif isinstance(item, dict) and m.day(item.get('date'))[:4] == year:
                plan[name][fund] = dict(date=item['date'], amount=amount(item.get('amount')))
            else:
                raise ValueError('Use a bill date in this plan year.')
    m.audit(data, 'household_flex_saved', key+':'+span)


def monthly(data, key):
    return data.get('flex_plans', {}).get(key[:4], {}).get('months', {}).get(key)


def totals(row):
    income = D(row.get('cycle', row['income']))
    spending = sum(D(row[k]) for k in FIELDS if k not in ('income','retirement'))
    retirement = D(row['retirement'])
    return dict(income=m.fmt(income), spending=m.fmt(spending), retirement=m.fmt(retirement),
                left=m.fmt(income-spending-retirement))


def bucket(t, account):
    category = categories.canonical(t['category'])
    if categories.info(category)['group'] in ('business','refund'):
        return None
    if account and account == t['account_id']:
        return 'allowance'
    if category in ('Flights', 'Accommodation'):
        return 'travel'
    if category == 'Education':
        return 'education'
    if category in ('Insurance','Gifts/Charity','Taxes','Bank fees'):
        return 'annual'
    if category == 'Family support':
        return 'support'
    if category in ('Housing','Utilities & communications'):
        return 'home'
    return 'everyday'


def activity(data, year, today):
    cfg = data.get('flex_plans', {}).get(year, {})
    giving = plan_lines.giving_links(data)
    keys = [f'{year}-{i:02}' for i in range(1,13)]
    accounts = {a['id']: a for a in ownership.visible(data)['accounts'] if not a.get('archived')}
    months = {key: dict(spent={}, pending={}, entries={}, groups={}, activity={}, detail={},
                        unknown=0, partial=False, funds={}) for key in keys}
    from .receipts import postings
    for t in postings(data):
        key = t['date'][:7]
        if key not in months or t['date'] > today or t['account_id'] not in accounts:
            continue
        r = months[key]
        pending = t['status'] == 'pending'
        if t['kind'] == 'unresolved' or (t['kind'] in ('expense','income','refund') and categories.needs_review(t['category'])):
            r['unknown'] += 1
            if not pending or D(t['amount']) >= 0:
                continue
        elif t['kind'] not in ('expense','refund','income'):
            continue
        target = plan_lines.group_for(t, cfg.get('account'))
        if not target or pending and D(t['amount']) >= 0:
            continue
        try:
            value = zakat.convert(data, -D(t['amount']), accounts[t['account_id']]['currency'], 'USD', t['date'])[0]
        except ValueError:
            r['partial'] = True
            continue
        r['activity'].setdefault(target,[]).append(t['id'])
        if not pending:
            amount=m.fmt(-value if target=='income' else value)
            r['groups'][target]=m.fmt(D(r['groups'].get(target,0))+D(amount))
            line,choices,_=plan_lines.detail(t,target,cfg,t['id'] in giving)
            r['detail'][t['id']]=dict(line=line,amount=amount,choices=() if t.get('receipt_parent') else choices)
        if target=='income':
            continue
        group = bucket(t, cfg.get('account'))
        sums = r['pending' if pending else 'spent']
        sums[group] = m.fmt(D(sums.get(group,0)) + D(m.fmt(value)))
        r['entries'].setdefault(group, []).append(t['id'])
    return months


def report(data, year, today):
    cfg = data.get('flex_plans', {}).get(year)
    if not cfg:
        return None
    months=activity(data,year,today)
    balances = {f:D(cfg['opening'].get(f,0)) for f in FUNDS}
    annual = {k:ZERO for k in FIELDS}
    funded = {f:ZERO for f in FUNDS}
    used = {f:ZERO for f in FUNDS}
    gaps = {}
    for key, r in months.items():
        limits = cfg['months'][key]
        r['plan']=totals(limits)
        for k in FIELDS:
            annual[k] += D(r['plan']['income'] if k=='income' else limits[k])
        r['left'] = m.fmt(D(limits['everyday'])-D(r['spent'].get('everyday',0))-D(r['pending'].get('everyday',0)))
        day = min(cfg['payday'], monthrange(int(year),int(key[-2:]))[1])
        payday = f'{key}-{day:02}'
        for f in FUNDS:
            bill = cfg['bills'].get(f)
            contribution = D(limits[f])
            if bill and payday <= bill['date']:
                funded[f] += contribution
            if payday <= today:
                balances[f] += contribution
            used[f] += D(r['spent'].get(f,0))
            balances[f] -= D(r['spent'].get(f,0))
            r['funds'][f] = dict(balance=m.fmt(balances[f]), spent=m.fmt(used[f]))
    for f, bill in cfg['bills'].items():
        if bill['date'] >= today:
            gaps[f] = m.fmt(max(ZERO, D(bill['amount'])+used[f]-funded[f]-D(cfg['opening'].get(f,0))))
    return dict(config=cfg, months=months, annual={k:m.fmt(v) for k,v in annual.items()},
                totals=totals(annual), gaps=gaps, as_of=today,
                reserved=m.fmt(sum((max(ZERO,v) for v in balances.values()), ZERO) if cfg['reserve'] else ZERO),
                account_missing=bool(cfg['account'] and not any(
                    a['id']==cfg['account'] and not a.get('hidden') and not a.get('archived')
                    for a in data['accounts'])))
