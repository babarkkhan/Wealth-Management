"""Reporting membership is separate from authentication and account visibility."""
from . import model as m

SCOPES = ('household', 'primary', 'partner')
OWNERS = ('primary', 'partner', 'joint', 'household', 'unassigned')
LABELS = dict(primary='Primary', partner='Partner', joint='Joint', household='Household', unassigned='Unassigned')


def owner(record):
    saved = record.get('ownership')
    if saved in OWNERS:
        return saved
    # Only exact legacy labels are understood; account names never establish ownership.
    return {'primary': 'primary', 'partner': 'partner', 'joint': 'joint', 'household': 'household'}.get(
        str(record.get('owner', '')).strip().lower(), 'unassigned')


def includes(record, scope):
    m.choice(scope, SCOPES)
    return scope == 'household' or owner(record) == scope or (scope == 'primary' and owner(record) == 'joint')


def scoped(data, scope):
    accounts = [a for a in data['accounts'] if includes(a, scope)]
    ids = {a['id'] for a in accounts}
    return {**data, 'accounts': accounts,
            'transactions': [t for t in data['transactions'] if t['account_id'] in ids],
            'balances': [b for b in data['balances'] if b['account_id'] in ids]}


def visible(data):
    """Read-only reporting projection. Never use this for ledger/sync mutations."""
    accounts = [a for a in data['accounts'] if not a.get('hidden')]
    ids = {a['id'] for a in accounts}
    return {**data, 'accounts': accounts,
            'transactions': [t for t in data['transactions'] if t['account_id'] in ids],
            'balances': [b for b in data['balances'] if b['account_id'] in ids],
            'imports': [b for b in data.get('imports', []) if b['account_id'] in ids]}


def assign(data, account_id, values):
    a = m.account(data, account_id)
    name = m.text(values['name']) if 'name' in values else a['name']
    who = m.choice(values.get('ownership'), OWNERS)
    eligible = values.get('transfer_eligible', False)
    if type(eligible) is not bool or (eligible and who == 'unassigned'):
        raise ValueError('Assign an owner before including an account in transfer matching.')
    if values.get('bank_type'):
        bank_type = m.choice(values['bank_type'], m.BANK_TYPES)
        if a['type'] != ('liability' if bank_type == 'credit' else 'asset'):
            raise ValueError('Credit cards need a liability account; other bank types need an asset.')
        a['bank_type'] = bank_type
    a.update(name=name, ownership=who, owner=LABELS[who], transfer_eligible=eligible)
    m.audit(data, 'account_ownership_saved', a['id'])
    return a['id']
