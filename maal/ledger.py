"""Provider-neutral ledger primitives; amounts are integer cents in USD."""
import csv
import io
import re
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from .categories import INDEX


def cents(value):
    try:
        number = Decimal(str(value))
        if not number.is_finite() or abs(number) > 10**10 or number * 100 != (number * 100).to_integral_value():
            raise ValueError('Use a finite amount with at most two decimal places.')
        return int(number * 100)
    except (InvalidOperation, TypeError):
        raise ValueError('Invalid amount.') from None


def description_key(text):
    return ' '.join(text.casefold().split())


def fingerprint(row):
    return row['account_id'], row['date'], row['amount'], description_key(row['description'])


def classify(row, category):
    if not isinstance(category, str) or category not in INDEX:
        raise ValueError('Choose a category from the catalog.')
    group = INDEX[category]['group']
    if group in ('income', 'refund') and row['amount'] < 0:
        raise ValueError('Income and reimbursements must be positive.')
    kind = ('income' if group == 'income' else 'refund' if group == 'refund' else
            'investment' if category == 'Investments' else 'transfer' if group == 'movement' else
            'expense' if row['amount'] < 0 else 'refund')
    return dict(row, category=category, kind=kind)


def preview_csv(state, files, account_id):
    if account_id not in {a['id'] for a in state['accounts']}:
        raise ValueError('Choose a destination account.')
    if not isinstance(files, list) or not 1 <= len(files) <= 6:
        raise ValueError('Select one to six CSV files.')
    seen = {fingerprint(t) for t in state['transactions']}
    rows, issues, duplicates = [], [], []
    for index, file in enumerate(files):
        if not isinstance(file, dict) or not isinstance(file.get('content'), str):
            raise ValueError('Each file needs CSV text.')
        if len(file['content']) > 200_000:
            raise ValueError('Each CSV must be under 200 KB.')
        reader = csv.DictReader(io.StringIO(file['content'].lstrip('\ufeff')), strict=True)
        if reader.fieldnames != ['date', 'description', 'amount']:
            raise ValueError('CSV headers must be exactly: date,description,amount')
        try:
            for line, raw in enumerate(reader, 2):
                if line > 1001:
                    raise ValueError('Each CSV supports up to 1,000 rows.')
                try:
                    when = raw.get('date', '')
                    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', when):
                        raise ValueError('Use YYYY-MM-DD dates.')
                    date.fromisoformat(when)
                    description = raw.get('description', '').strip()
                    if not description or len(description) > 200 or None in raw:
                        raise ValueError('Check the description and column count.')
                    row = dict(account_id=account_id, date=when, description=description,
                               amount=cents(raw.get('amount')), category='Uncategorized', kind='unresolved', status='posted')
                    key = fingerprint(row)
                    if key in seen:
                        duplicates.append(dict(file=index + 1, line=line))
                    else:
                        seen.add(key)
                        rows.append(row)
                except (ValueError, TypeError, AttributeError) as error:
                    issues.append(dict(file=index + 1, line=line, message=str(error)))
        except csv.Error:
            raise ValueError('Malformed CSV quoting.') from None
    return dict(rows=rows, issues=issues, duplicates=duplicates, revision=state['revision'])


def summary(state):
    accounts = [a for a in state['accounts'] if not a.get('hidden')]
    ids = {a['id'] for a in accounts}
    posted = [t for t in state['transactions'] if t['status'] == 'posted' and t['account_id'] in ids]
    income = sum(t['amount'] for t in posted if t['kind'] == 'income')
    spending = -sum(t['amount'] for t in posted if t['kind'] in ('expense', 'refund'))
    by_category = Counter()
    for t in posted:
        if t['kind'] in ('expense', 'refund'):
            by_category[t['category']] -= t['amount']
    return dict(income=income, spending=spending, cash_flow=income-spending,
                net_worth=sum(a['balance'] for a in accounts),
                allocation=asset_allocation(state),
                review=sum(t['kind'] == 'unresolved' for t in posted),
                categories=dict(by_category))


ACCOUNT_TYPES = ('checking', 'savings', 'investment', 'other', 'credit')


def edit_account(state, values):
    old = next((a for a in state['accounts'] if a['id'] == values.get('id')), None)
    if not old:
        raise ValueError('Choose an account.')
    name = values.get('name')
    kind = values.get('type')
    hidden = values.get('hidden')
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ValueError('Use an account name of 1 to 100 characters.')
    if kind not in ACCOUNT_TYPES or type(hidden) is not bool:
        raise ValueError('Choose an account type and visibility.')
    if (old['type'] == 'credit') != (kind == 'credit'):
        raise ValueError('An edit cannot change an asset into a debt account or vice versa.')
    old.update(name=name.strip(), type=kind, hidden=hidden)


def asset_allocation(state):
    groups = {key: dict(name=name, amount=0, entries=[]) for key,name in
              [('liquid','Bank accounts / Liquid'), ('investment','Investment accounts / Illiquid'), ('other','Other assets')]}
    for a in state['accounts']:
        if a.get('hidden') or a['type']=='credit':
            continue
        key = 'liquid' if a['type'] in ('checking','savings') else 'investment' if a['type']=='investment' else 'other'
        groups[key]['entries'].append(dict(name=a['name'],amount=a['balance']))
        groups[key]['amount'] += a['balance']
    for item in state.get('inventory', []):
        # Linked items are already counted as accounts, including when hidden.
        if item.get('account_id') or item.get('archived'):
            continue
        groups['other']['entries'].append(dict(name=item['name'],amount=item['value']))
        groups['other']['amount'] += item['value']
    return list(groups.values())
