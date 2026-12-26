"""Read-only description batches; normalization never implies a classification."""
import hashlib
import html
import json
import re
from collections import defaultdict
from decimal import Decimal
from . import categories


def needs_review(tx):
    return tx['status'] != 'pending' and (tx['kind'] == 'unresolved' or categories.needs_review(tx['category']) or tx.get('source_changed'))


def description(tx):
    text = ' '.join(html.unescape(tx['description']).split())
    low = text.casefold()
    if low.startswith('atm withdrawal'):
        return 'ATM cash withdrawals'
    match = re.search(r'zelle (to|from) (.+?)(?:~|$)', text, re.I)
    if match:
        return 'Zelle ' + match[1].lower() + ' ' + match[2].strip()
    match = re.search(r'zelle\*(.*?) visa direct', text, re.I)
    if match:
        return 'Zelle Visa Direct - ' + match[1].strip()
    match = re.search(r'internet transfer (to|from) (.+?) checking account (\d+) of (.+)', text, re.I)
    if match:
        # Keep the complete destination in the key; last-four collisions must not merge.
        return 'Bank transfer ' + match[1].lower() + ' ' + match[4] + ' / ' + match[2] + ' account ' + match[3]
    if 'money transfer transfer' in low:
        return text.replace('Money Transfer ', '')
    for needle, title in [('paypal inst xfer','PayPal instant transfer'), ('paypal transfer','PayPal deposits'), ('venmo cashout','Venmo cashout')]:
        if needle in low:
            return title
    # Only labeled transaction dates/references are removed from ordinary descriptions.
    text = re.sub(r'\bEffective \d{2}/\d{2}/\d{2,4}\s*', '', text, flags=re.I)
    text = re.sub(r'\s+\d{6}(?:~ Tran: ACHD[DW])?$', '', text)
    return text


def identity(tx):
    return hashlib.sha256(json.dumps([tx['account_id'], 'outflow' if Decimal(tx['amount']) < 0 else 'inflow',
                                      description(tx).casefold()], ensure_ascii=True).encode()).hexdigest()


def groups(data):
    collected = defaultdict(list)
    for tx in data['transactions']:
        if needs_review(tx):
            collected[identity(tx)].append(tx)
    result = []
    for key, rows in collected.items():
        title = re.sub(r'\d{6,}', lambda m: '…' + m[0][-4:], description(rows[0]))
        result.append(dict(key=key, label=title, account_id=rows[0]['account_id'],
                           direction='Outflow' if Decimal(rows[0]['amount']) < 0 else 'Inflow',
                           ids=[t['id'] for t in rows]))
    return sorted(result, key=lambda g: (-len(g['ids']), g['label'].casefold(), g['key']))


def validate_selection(rows, key, values):
    if not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{64}', key):
        raise ValueError('Refresh the grouped review before selecting a batch.')
    if values.get('harmonize') is True:
        raise ValueError('Grouped review changes only the selected batch, not classified history.')
    if any(not needs_review(t) or identity(t) != key or t.get('source_changed') for t in rows):
        raise ValueError('This batch changed or contains bank corrections. Refresh and review it again.')
