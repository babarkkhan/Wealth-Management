"""Read-only, fixed-account comparisons when full net worth history is shorter."""
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from . import model as m, valuations


def _prior(end, months):
    year, month = divmod(end.year * 12 + end.month - 1 - months, 12)
    return date(year, month + 1, min(end.day, monthrange(year, month + 1)[1]))


def _reconciled(statement, posted):
    """A net tie alone can hide missing offsetting entries. Match both sides."""
    moves = [(t['date'], Decimal(t['amount'])) for t in posted
             if statement['start'] <= t['date'] <= statement['end']]
    credits = sum(v for _, v in moves if v > 0)
    debits = -sum(v for _, v in moves if v < 0)
    opening = Decimal(statement['opening'])
    if (credits == Decimal(statement['credits']) and debits == Decimal(statement['debits'])
            and opening + credits - debits == Decimal(statement['closing'])):
        return opening, moves


def _samples(account, days, balances, statements, posted):
    # An exact snapshot wins. Use only posted cash activity between reconciled
    # checking statement endpoints. Never roll share purchases into market values.
    balances = sorted(valuations.report_rows([account], balances), key=valuations.order)
    previous = None
    cursor = 0
    verified = {}
    result = {}
    for day in days:
        on = day.isoformat()
        while cursor < len(balances) and balances[cursor]['date'] <= on:
            previous = balances[cursor]
            cursor += 1
        periods = [s for s in statements if s['start'] <= on <= s['end']]
        if previous and previous['date'] == on:
            amount, observed, source = Decimal(previous['amount']), on, 'balance'
        elif periods:
            if len(periods) != 1:
                continue
            statement = periods[0]
            key = statement['end']
            if key not in verified:
                verified[key] = _reconciled(statement, posted)
            if verified[key] is None:
                continue
            opening, moves = verified[key]
            amount = opening + sum(v for dt, v in moves if dt <= on)
            observed, source = on, 'reconstructed'
        elif previous and (day - date.fromisoformat(previous['date'])).days <= 31:
            amount, observed, source = Decimal(previous['amount']), previous['date'], 'carried'
        else:
            continue
        if account['type'] == 'liability':
            amount = -amount
        result[on] = dict(value=m.fmt(amount), observed=observed, source=source)
        if source != 'reconstructed':
            kind = valuations.source(previous)
            if kind in valuations.LABELS:
                result[on]['provider'] = valuations.LABELS[kind]
            elif kind == 'feed' and account.get('bank_type') in ('ira', 'brokerage'):
                result[on]['provider'] = 'SimpleFIN (provisional)'
    return result


def comparisons(data, summary, end):
    """Keep a constant set across the opening date, month ends and final date."""
    anchor = date.fromisoformat(end)
    if anchor.year < 3:
        return {}
    full = summary.get('total_worth_history', summary['worth_history'])
    starts = {_prior(anchor, n) for n in (1, 3, 6, 12, 24)} | {date(anchor.year-1, 12, 31)}
    starts = {day for day in starts if not full or day.isoformat() < full[0]['date']}
    if not starts:
        return {}
    month_ends = {_prior(anchor.replace(day=1), n) - timedelta(days=1) for n in range(24)}
    days = sorted(d for d in month_ends | starts | {anchor} if d >= min(starts))
    balances, statements, posted = defaultdict(list), defaultdict(list), defaultdict(list)
    for b in data['balances']:
        balances[b['account_id']].append(b)
    for batch in data.get('imports', []):
        if batch.get('undone') or batch.get('source_type') not in ('hsbc_pdf', 'schwab_checking_pdf'):
            continue
        s = batch.get('statement') or {}
        if {'start', 'end', 'opening', 'closing', 'credits', 'debits'} <= s.keys() and s['end'] >= days[0].isoformat():
            statements[batch['account_id']].append(s)
    for t in data['transactions']:
        if t['account_id'] in statements and t.get('status') == 'posted':
            posted[t['account_id']].append(t)
    series = {}
    for a in summary['accounts']:
        if a.get('archived') or a.get('hidden') or a['currency'] != 'USD':
            continue
        aid = a['id']
        cash = statements[aid] if a.get('bank_type') == 'checking' and a['type'] == 'asset' else []
        series[aid] = _samples(a, days, balances[aid], cash, posted[aid])
    output = {}
    for start in starts:
        dates = sorted(d.isoformat() for d in month_ends | {start, anchor} if d >= start)
        ids = [aid for aid, values in series.items() if all(on in values for on in dates)]
        if not ids:
            continue
        points = []
        for on in dates:
            parts = [series[aid][on] for aid in ids]
            points.append(dict(date=on, observed=max(p['observed'] for p in parts),
                               value=m.fmt(sum(Decimal(p['value']) for p in parts)), parts=parts))
        if points[0]['observed'] != points[-1]['observed']:
            output[start.isoformat()] = dict(ids=ids, points=points)
    return output
