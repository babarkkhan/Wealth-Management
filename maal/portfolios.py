"""SimpleFIN positions are aggregate reference data. Never create balances or lots here."""
import re
from decimal import Decimal, InvalidOperation

from . import model as m, ownership


def decimal(value):
    n = Decimal(str(value))
    if not n.is_finite() or abs(n) > 10**12 or n.as_tuple().exponent < -12:
        raise ValueError('Invalid position number')
    return n


def normalize(rows):
    # Holdings are an optional Bridge extension. Bad or partial data must not
    # break bank sync, masquerade as a liquidation or erase a verified lot.
    if not isinstance(rows, list) or not rows or len(rows) > 500:
        return None
    try:
        positions = []
        seen = set()
        for row in rows:
            symbol = m.text(row['symbol'], 32).upper()
            qty = decimal(row['shares'])
            if (symbol in seen or symbol in {'N/A', '--'} or qty <= 0 or
                    row.get('currency') != 'USD' or row.get('market_value') is None):
                return None
            seen.add(symbol)
            value = decimal(row['market_value'])
            cost = row.get('cost_basis')
            basis = decimal(cost) if cost not in ('', None) else None
            if value < 0 or (basis is not None and basis < 0):
                return None
            positions.append(dict(symbol=symbol, quantity=format(qty,'f'),
                                  description=m.text(row.get('description') or symbol, 400),
                                  basis=m.fmt(basis) if basis is not None else None,
                                  value=m.fmt(value), price=format(value / qty, '.6f'),
                                  gain=m.fmt(value - basis) if basis is not None else None))
        return positions
    except (AttributeError, KeyError, TypeError, ValueError, InvalidOperation):
        return None


def save(sf, local, remote, now):
    if local.get('bank_type') not in ('brokerage','ira') or local['currency'] != 'USD':
        return
    store = sf.setdefault('portfolios', {})
    prev = store.get(remote['key'], {})
    if prev.get('account_id') != local['id']:
        prev = {}
    rows = remote.get('holdings')
    if not rows or prev.get('timestamp', 0) > remote['balance_timestamp']:
        store[remote['key']] = dict(prev, account_id=local['id'], incomplete=True)
        return
    store[remote['key']] = dict(account_id=local['id'], timestamp=remote['balance_timestamp'],
                               date=remote['balance_date'], fetched=now, securities=rows,
                               total=remote['balance'])


def views(data, scope='household'):
    sf = data.get('_simplefin', {})
    result = {}
    for a in data['accounts']:
        if (a.get('hidden') or a.get('archived') or a.get('bank_type') not in ('brokerage','ira')
                or a['currency'] != 'USD' or not ownership.includes(a, scope)):
            continue
        aid = a['id']
        manual = max((i['positions'] for i in data.get('imports', []) if i['account_id']==aid
                      and not i.get('undone') and i.get('positions')), key=lambda x:x['date'], default=None)
        keys = [k for k,v in sf.get('mapping',{}).items() if v.get('account_id')==aid]
        feed = sf.get('portfolios',{}).get(keys[0]) if len(keys)==1 else None
        if feed and feed.get('account_id') != aid:
            feed = None
        if not feed and not manual:
            continue
        stale = bool(feed and (feed.get('incomplete') or feed.get('fetched') != sf.get('last_success')
                               or sf.get('last_error')))
        fresh = bool(feed and feed.get('securities') and (not manual or feed['date'] >= manual['date']))
        source = feed if fresh else manual
        if not source:
            continue
        base = {s['symbol']:s for s in (manual or {}).get('securities', [])}
        current = {s['symbol']:s for s in source['securities']}
        changed = []
        if fresh and manual and manual.get('taxReport'):
            for symbol in sorted(set(base)|set(current)):
                x, y = base.get(symbol), current.get(symbol)
                if (not x or not y or y['basis'] is None or x.get('basis') is None
                        or decimal(x['quantity']) != decimal(y['quantity'])
                        or decimal(x['basis']) != decimal(y['basis'])):
                    changed.append(symbol)
        result[aid] = dict(source='SimpleFIN' if fresh else source.get('source','Schwab'), date=source['date'],
                           stale=stale, changed=changed, total=source['total'],
                           securities=source['securities'] if fresh else None)
    return result


def quote_symbols(data, scope):
    symbols = set()
    for aid, view in views(data, scope).items():
        snapshots = [i['positions'] for i in data.get('imports', []) if i['account_id']==aid
                     and not i.get('undone') and i.get('positions')]
        latest = max(snapshots, key=lambda p:p['date'], default={})
        saved = latest.get('securities', [])
        funds = {x['symbol'] for x in saved if x.get('asset_type')=='Mutual Fund'}
        for sec in view['securities'] or saved:
            sym = sec['symbol']
            if sym not in funds and re.fullmatch(r'[A-Z][A-Z0-9.]{0,9}', sym):
                symbols.add(sym)
    return sorted(symbols)
