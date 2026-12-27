"""Calendar year tracker. A category limit replaces, never adds to, inherited plan lines."""
from decimal import Decimal

from . import categories, coverage, model as m, monthly, ownership


def personal(category):
    return categories.info(category)['group'] not in ('business', 'refund')


def set_limits(data, values):
    month = coverage.month(values.get('month'))
    span = m.choice(values.get('span'), ('month', 'forward', 'year'))
    changes = values.get('limits')
    allowed = {c['id'] for g in categories.GROUPS if g['type'] == 'spending'
               for c in g['children'] if personal(c['id'])}
    if not isinstance(changes, dict) or not changes or not changes.keys() <= allowed:
        raise ValueError('Choose household spending categories.')
    first = 1 if span == 'year' else int(month[5:])
    last = first if span == 'month' else 12
    cleaned = {}
    for category, amount in changes.items():
        if amount is not None:
            amount = m.money(amount)
            if Decimal(amount) < 0:
                raise ValueError('Use zero or a positive amount.')
        cleaned[category] = amount
    limits = data.setdefault('household_limits', {})
    for n in range(first, last + 1):
        key = f'{month[:4]}-{n:02}'
        lines = limits.setdefault(key, {})
        for category, amount in cleaned.items():
            if amount is None:
                lines.pop(category, None)
            else:
                lines[category] = amount
        if not lines:
            del limits[key]
    m.audit(data, 'household_budget_updated', f'{month}:{span}:{len(cleaned)}')


def _total(rows, field):
    amounts = [Decimal(r[field]) for r in rows if r[field] is not None]
    return m.fmt(sum(amounts)) if amounts else None


def _compare(rows):
    limit = _total(rows, 'budget')
    actual = _total(rows, 'actual')
    left = m.fmt(Decimal(limit) - Decimal(actual)) if limit is not None and actual is not None else None
    return dict(budget=limit, actual=actual, remaining=left)


def _period(months):
    by_category = {}
    for entry in months:
        for row in entry['rows']:
            by_category.setdefault(row['category'], []).append(row)
    rows = [dict(category=c, **_compare(items)) for c, items in by_category.items()]
    return dict(**_compare(months), rows=rows, business=_total(months, 'business'),
                reimbursements=_total(months, 'reimbursements'), net=_total(months, 'net'),
                partial=any(x['partial'] for x in months),
                pending=sum(x['pending'] for x in months), review=sum(x['review'] for x in months),
                unplanned=sum(x['budget'] is None for x in months))


def annual(data, month, scope, today=None):
    year = coverage.month(month)[:4]
    today = today or m.today()
    visible = ownership.visible(data)
    # No balances are needed for spending. Partition posted activity only once.
    by_month = {}
    for t in visible['transactions']:
        if t['date'][:4] == year and t['date'] <= today:
            by_month.setdefault(t['date'][:7], []).append(t)
    months = []
    for n in range(1, 13):
        key = f'{year}-{n:02}'
        source = {**visible, 'transactions': by_month.get(key, []), 'balances': []}
        report = monthly.report(source, key, scope, today)
        active = bool(report['as_of'])
        rows = []
        separate = {'business': Decimal(0), 'reimbursements': Decimal(0)}
        overrides = data.get('household_limits', {}).get(key, {}) if scope == 'household' else {}
        for group in report['groups']:
            for r in group['rows']:
                c = r['category']
                if scope == 'household' and not personal(c):
                    kind = 'business' if group['id'] == 'business' else 'reimbursements'
                    separate[kind] += Decimal(r['actual'])
                    continue
                rows.append(dict(category=c, budget=r['budget'], actual=r['actual'] if active else None,
                                 remaining=r['remaining'] if active else None, custom=c in overrides))
        totals = _compare(rows)
        if scope == 'household' and year in data.get('flex_plans', {}):
            totals['budget'] = report['plan']['spending']
        if active:
            totals['actual'] = totals['actual'] or '0.00'
            if totals['budget'] is not None:
                totals['remaining'] = m.fmt(Decimal(totals['budget']) - Decimal(totals['actual']))
        months.append(dict(month=key, rows=rows, **totals, as_of=report['as_of'],
                           net=report['spending'] if active else None,
                           business=m.fmt(separate['business']) if active else None,
                           reimbursements=m.fmt(separate['reimbursements']) if active else None,
                           pending=report['pending'], review=report['review'],
                           partial=bool(report['partial'] or report['missing_conversions'] or report['plan']['issues']),
                           records=report['records'], plan=report['plan'], income=report['income'] if active else None))
    elapsed = [x for x in months if x['as_of']]
    return dict(year=year, scope=scope, revision=data['revision'], months=months,
                ytd=_period(elapsed), full=_period(months), through=elapsed[-1]['as_of'] if elapsed else None)
