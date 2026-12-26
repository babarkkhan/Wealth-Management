"""Standalone inventory valuations for allocation, without changing the ledger."""
from datetime import date
from decimal import Decimal
from . import model as m, ownership, zakat, metals


def inventory(data, on, currency, scope):
    m.day(on)
    rows = []
    for item in data.get('zakat_items', []):
        # Linked accounts are represented by their account balance, even when
        # hidden or outside this ownership view. Never add them a second time.
        if item.get('archived') or item.get('account_id') or item['as_of'] > on:
            continue
        who = next((k for k, label in ownership.LABELS.items()
                    if label.casefold() == item.get('owner', '').casefold()), ownership.owner(item))
        if not ownership.includes(dict(ownership=who), scope):
            continue
        value = None
        issue = ''
        observed, spot = item['as_of'], None
        try:
            if item['valuation'] == 'weight':
                raw, observed, spot = metals.weight_value(data, item, on)
            else:
                raw = zakat.number(item['value'])
            converted, _ = zakat.convert(data, raw, item['currency'], currency, on)
            value = m.fmt(converted)
        except (ValueError, KeyError):
            issue = 'Valuation unavailable'
        rows.append(dict(id=item['id'], name=item['name'], value=value,
                         as_of=observed, ownership=who, kind=item['kind'], issue=issue,
                         stale=(date.fromisoformat(on)-date.fromisoformat(observed)).days > 31))
        if spot:
            rows[-1]['spot'] = spot
    return rows


def metal_total(rows):
    return sum((Decimal(row['value']) for row in rows if row['value'] is not None), Decimal(0))


def add_metal_totals(result, data, start, end, scope, *, limit=120):
    # Account-only totals remain available for reconciliation.
    rows = [r for r in result['allocation_inventory'] if r['kind'] in metals.SYMBOLS]
    if not rows:
        return
    total = metal_total(rows)
    result.update(metal_value=m.fmt(total), total_net_worth=m.fmt(Decimal(result['net_worth']) + total),
                  metal_partial=any(r['issue'] for r in rows),
                  metal_manual=sum('spot' not in r and not r['issue'] for r in rows))
    ids = {r['id'] for r in rows}
    items = [i for i in data['zakat_items'] if i['id'] in ids]
    subset = {**data, 'zakat_items': items}
    dates = {i['as_of'] for i in items}
    for kind in {r['kind'] for r in rows if 'spot' in r}:
        dates.update(q['date'] for q in data['_metals'][kind])
    points = result['worth_history']
    if not any(not a.get('archived') for a in result['accounts']):
        days = sorted({start, end} | {d for d in dates if start <= d <= end})
        if len(days) > limit:
            days = [days[round(i * (len(days)-1) / (limit-1))] for i in range(limit)]
        points = [dict(date=d, value='0', observed='', stale=False) for d in days]
    elif any(start < d < end for d in dates):
        points = m.worth_history(data, start, end, result['accounts'], dates, limit=limit)
    history = []
    for p in points:
        holdings = inventory(subset, p['date'], 'USD', scope)
        if any(r['issue'] for r in holdings) or not (holdings or p['observed']):
            continue
        history.append(dict(date=p['date'], value=m.fmt(Decimal(p['value']) + metal_total(holdings)),
                            observed=max([p['observed']] + [r['as_of'] for r in holdings]),
                            stale=p['stale'] or any(r['stale'] for r in holdings)))
    result['total_worth_history'] = history if not result['metal_partial'] else []
