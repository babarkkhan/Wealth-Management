"""Combine dated observations in integer cents without discarding alternatives."""
from datetime import date

PRIORITY = {'feed': 0, 'positions': 1, 'close': 2, 'statement': 3}


def reconcile(observations, today=None):
    """Group by account and valuation date. Supply the market date for live use.

    A feed adapter may set compare_on to a known comparable date, or None
    during trading hours. Observations must arrive in revision order.
    """
    today = today or date.today().isoformat()
    latest = {}
    for row in observations:
        if row['source'] not in PRIORITY or type(row['amount']) is not int:
            raise ValueError('Use a supported source and integer cents.')
        on = date.fromisoformat(row['date']).isoformat()
        latest[row['account_id'], on, row['source']] = row

    def rank(row):
        if row['date'] == today and row['source'] == 'positions':
            return 2.5
        return PRIORITY[row['source']]

    chosen = {}
    for (account, day, _), row in latest.items():
        key = account, day
        if key not in chosen or rank(row) > rank(chosen[key]):
            chosen[key] = row
    alerts = []
    for (account, day, source), row in latest.items():
        if source != 'feed':
            continue
        ref = chosen.get((account, row.get('compare_on', day)))
        if not ref or ref['source'] == 'feed':
            continue
        gap = row['amount'] - ref['amount']
        if abs(gap) >= 10000 and 100 * abs(gap) >= abs(ref['amount']):
            alerts.append(dict(feed=row, reference=ref, difference=gap))
    return chosen, alerts


def project(state):
    selected, alerts = reconcile(state['observations'])
    history, current = {}, {}
    for (account, day), row in sorted(selected.items()):
        history.setdefault(day, {})[account] = row['amount']
        current[account] = row
    for account in state['accounts']:
        row = current.get(account['id'])
        if row:
            account.update(balance=row['amount'], source=row['source'], date=row['date'])
    state['history'] = [dict(date=day, balances=history[day]) for day in sorted(history)]
    state['alerts'] = alerts
