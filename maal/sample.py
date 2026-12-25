"""Entirely fictional examples, deliberately unrelated to a real household."""
from datetime import date, timedelta
from math import sin
from .ledger import cents, classify


def snapshots(accounts):
    """Deterministic fictional series. The final sample ties to the account list."""
    end = date(2026, 6, 25)
    data = []
    for offset in range(730, -1, -1):
        changes = {
            'everyday': round(-110 * offset + 38000 * sin(offset / 18)),
            'investing': round(-810 * offset + 65000 * sin(offset / 40) + 35000 * sin(offset / 9)),
            'card': round(24000 * sin(offset / 12)),
        }
        data.append(dict(date=(end - timedelta(days=offset)).isoformat(),
                         balances={a['id']: a['balance'] + changes[a['id']] for a in accounts}))
    return data


def sample():
    accounts = [dict(id='everyday', name='Everyday account', type='checking', balance=825000),
                dict(id='card', name='Example card', type='credit', balance=-48000),
                dict(id='investing', name='Example portfolio', type='investment', balance=1840000)]
    examples = [
        ('2026-06-25', 'Example employer', '4200', 'Work income', 'everyday'),
        ('2026-06-24', 'Maple market', '-64.25', 'Groceries', 'card'),
        ('2026-06-23', 'Daybreak cafe', '-8.50', None, 'card'),
        ('2026-06-22', 'Daybreak cafe', '-6.25', None, 'card'),
        ('2026-06-22', 'Example apartment', '-1450', 'Housing', 'everyday'),
        ('2026-06-21', 'Neighborhood cinema', '-24', 'Entertainment', 'card'),
        ('2026-06-20', 'Example card payment', '-300', 'Transfers', 'everyday'),
        ('2026-06-20', 'Example card payment', '300', 'Transfers', 'card'),
        ('2026-06-19', 'Sample shop', '-45', None, 'card'),
        ('2026-06-18', 'Maple market refund', '12', 'Groceries', 'card'),
        ('2026-06-17', 'Example index fund', '-250', 'Investments', 'investing'),
        ('2026-06-16', 'Shared meal repayment', '25', 'Expense reimbursements', 'everyday'),
    ]
    rows = []
    for i, (when, desc, amount, category, account) in enumerate(examples):
        row = dict(id=str(i+1), date=when, description=desc, amount=cents(amount),
                   account_id=account, status='posted', kind='unresolved', category='Uncategorized')
        rows.append(classify(row, category) if category else row)
    return dict(revision=0, accounts=accounts, transactions=rows, history=snapshots(accounts),
                lots=[dict(account_id='investing', name='Example index fund', acquired=day,
                           shares=shares, unit_cost=cost, price=10000)
                      for day, shares, cost in [('2024-07-01', 80, 7000), ('2025-12-15', 104, 10600)]],
                inventory=[dict(id='collectible', name='Example collectible', value=125000),
                           dict(id='metal', name='Example precious metal inventory', value=250000),
                           dict(id='linked', name='Linked portfolio inventory', value=1840000, account_id='investing')])
