"""SAB SMS parsing and provisional entries. Messages never update balances.

Sender authentication proves delivery from the paired phone, not bank settlement.
Only owner-confirmed mappings resolve masked account references.
"""
import copy
import hashlib
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from . import classification, duplicates, model as m

MAX_EVENTS = 5000
MONEY = r'(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}'
STAMP = r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}'
OTP = re.compile(r'\b(?:OTP|one[ -]time|verification|authentication|security code|activation code|password|passcode|PIN)\b|رمز|كلمة\s*المرور', re.I)
REMINDER = re.compile(r'^Payment on your .*credit card is due\b', re.I)
# Positive allow-list plus code exclusions, applied on the phone before transmission.
PHONE_FILTER = r'(?is)^(?!.*(?:\b(?:OTP|one[ -]time|verification|authentication|security code|activation code|password|passcode|PIN)\b|رمز|كلمة\s*المرور))(?:PoS Purchase|Online Purchase|Funds? Transfer (?:Accepted|Credited)|Debit transfer: International|Salary Transfer|Refund|Reversal|ATM|Cash Withdrawal)\b.*$'


def parse(text):
    text = m.text(text, 8000).replace('\r\n', '\n').replace('\r', '\n')
    if OTP.search(text) or REMINDER.match(text):
        return dict(ignored=True)
    kind, category = 'unresolved', 'Uncategorized'
    first = text.split('\n', 1)[0].strip()
    if first in ('PoS Purchase', 'Online Purchase'):
        match = re.fullmatch(
            rf'(PoS Purchase|Online Purchase)\nSAB (mada\(Atheer\) Card|Mastercard Premier Credit Card) '
            rf'\((\d{{4}})\)(?: from \((\*+\d{{3,4}})\))? was used at (.+?) for SAR ({MONEY})'
            rf'(?: on |\nDate: )({STAMP})\.?'+rf'(?:\nBalance: SAR ({MONEY}))?', text)
        if not match:
            raise ValueError('Unrecognized SAB purchase format. Review the original message.')
        _, product, card, account, merchant, amount, stamp, _ = match.groups()
        credit = product.startswith('Mastercard')
        if credit == bool(account):
            raise ValueError('The card/account reference needs review.')
        ref = 'card:'+card if credit else 'account:'+account.lstrip('*')
        amount = '-'+m.money(amount.replace(',', ''))
        description = merchant.strip()
        kind = 'expense'
        memo = f'SAB {product} ending {card}'
    else:
        allowed = ('Funds Transfer Accepted (sarie)', 'Fund Transfer Accepted (sarie)',
                   'Fund Transfer Credited (sarie)', 'Funds Transfer Credited (sarie)',
                   'Fund Transfer Credited', 'Funds Transfer Credited',
                   'Debit transfer: International', 'Salary Transfer')
        if first not in allowed:
            raise ValueError('Unsupported SAB alert. Nothing was added to the ledger.')
        fields = {}
        for line in text.split('\n')[1:]:
            if ':' not in line:
                continue  # Bank names on their own lines are preserved in the memo.
            key, value = (s.strip() for s in line.split(':', 1))
            if key in fields or key not in ('From', 'To', 'IBAN', 'Amount', 'Fees', 'On', 'Date', 'Via'):
                raise ValueError('Ambiguous SAB fields. Review this alert.')
            fields[key] = value
        if 'On' in fields and 'Date' in fields:
            raise ValueError('Ambiguous SAB transaction date.')
        stamp = fields.get('On', fields.get('Date', ''))
        if not re.fullmatch(STAMP, stamp) or not re.fullmatch('SAR '+MONEY, fields.get('Amount', '')):
            raise ValueError('Missing or invalid SAR amount/date. Review this alert.')
        outgoing = 'Accepted' in first or first == 'Debit transfer: International'
        own = fields.get('From' if outgoing else 'To', '')
        if not re.fullmatch(r'\*{0,4}\d{3,4}', own):
            raise ValueError('The account reference needs review.')
        ref = 'account:'+own.lstrip('*')
        amount = m.money(fields['Amount'][4:].replace(',', ''))
        if outgoing:
            amount = '-'+amount
        if 'Fees' in fields:
            if not re.fullmatch('SAR '+MONEY, fields['Fees']) or Decimal(fields['Fees'][4:].replace(',', '')) != 0:
                raise ValueError('Non-zero or unclear transfer fees: review principal and fee before recording.')
        if first == 'Salary Transfer':
            description, kind, category = 'SAB salary transfer', 'income', 'Work income'
        else:
            other = fields.get('To' if outgoing else 'From', '')
            if not other:
                raise ValueError('Missing transfer counterparty.')
            description = ('SAB international transfer to ' if first == 'Debit transfer: International' else
                           'SAB transfer to ' if outgoing else 'SAB payment from ') + other
        memo = text
    when = datetime.strptime(stamp, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone(timedelta(hours=3)))
    if Decimal(amount) == 0:
        raise ValueError('Zero-value alert needs review.')
    return dict(reference=ref, account_type='credit' if ref.startswith('card:') else 'checking',
                date=when.date().isoformat(), occurred_at=when.isoformat(), amount=amount,
                description=m.text(description, 500), bank_memo=memo, kind=kind, category=category)


def box(data):
    return data.setdefault('_sms', dict(mapping={}, events=[], enabled=False))


def pair(data):
    sms = box(data)
    sms.update(secret=secrets.token_hex(32), enabled=True)
    m.audit(data, 'sms_device_paired', 'sab')
    return dict(secret=sms['secret'], sender='SAB', text_filter=PHONE_FILTER)


def disable(data):
    sms = box(data)
    sms.update(enabled=False)
    sms.pop('secret', None)
    m.audit(data, 'sms_device_revoked', 'sab')


def receive(data, payload):
    sms = box(data)
    if not sms.get('enabled'):
        raise ValueError('SMS connection is disabled.')
    if payload.get('from') != 'SAB':
        return dict(status='ignored')
    text = m.text(payload.get('text'), 8000).replace('\r\n', '\n').replace('\r', '\n')
    sms['last_contact'] = int(time.time())
    if OTP.search(text) or REMINDER.match(text):
        return dict(status='ignored')  # Never store codes or the reminder's payment identifier.
    digest = hashlib.sha256(('SAB\n'+text).encode()).hexdigest()
    if any(e['id'] == digest for e in sms['events']):
        return dict(status='duplicate')
    if len(sms['events']) >= MAX_EVENTS:
        raise ValueError('SMS archive is full. Review storage before receiving more alerts.')
    event = dict(id=digest, received_at=int(time.time()), text=text)
    try:
        event['parsed'] = parse(text)
    except ValueError as error:
        event['issue'] = str(error)
    sms['events'].append(event)
    sms['last_message'] = event['received_at']
    materialize(data, event)
    return dict(status='needs_review' if event.get('issue') or not event.get('transaction_id') else 'received')


def materialize(data, event):
    if event.get('dismissed') or event.get('transaction_id') or not event.get('parsed'):
        return
    p = event['parsed']
    aid = box(data)['mapping'].get(p['reference'])
    if not aid:
        return
    a = m.account(data, aid)
    if a['currency'] != 'SAR' or a['type'] != ('liability' if p['account_type'] == 'credit' else 'asset'):
        raise ValueError('SMS mapping currency/account type no longer matches.')
    if len(data['transactions']) >= 50000:
        raise ValueError('Transaction limit reached.')
    tx = m.transaction(dict(p, account_id=aid, status='pending'), data)
    tx.update(bank_memo=p['bank_memo'], sms_alert_id=event['id'])
    # Saved rules can also categorize purchases whose expense kind is already known.
    tx['kind'] = 'unresolved'
    classification.apply(data, tx)
    if tx['kind'] == 'unresolved' and not tx.get('classification_issue'):
        tx.update(kind=p['kind'], category=p['category'])
    tx['sources'] = [dict(kind='sms', id=event['id'], snapshot=duplicates.snapshot(dict(tx, occurred_at=p['occurred_at'])))]
    data['transactions'].append(tx)
    event['transaction_id'] = tx['id']


def map_reference(data, values):
    reference = values.get('reference')
    # Only explicit references: no substring, suffix or filename inference.
    if not isinstance(reference, str) or not re.fullmatch(r'(account:\d{3,4}|card:\d{4})', reference):
        raise ValueError('Choose a valid SAB account/card reference.')
    a = m.account(data, values.get('account_id'))
    if a['currency'] != 'SAR' or a['type'] != ('liability' if reference.startswith('card:') else 'asset') or a.get('bank_type') in ('ira', 'brokerage'):
        raise ValueError('Use a SAR bank account, or a SAR liability for a credit card.')
    sms = box(data)
    old = sms['mapping'].get(reference)
    if old and old != a['id'] and any(e.get('parsed', {}).get('reference') == reference and e.get('transaction_id') for e in sms['events']):
        raise ValueError('This reference already has transactions. Resolve its existing mapping before moving history.')
    sms['mapping'][reference] = a['id']
    for event in sms['events']:
        materialize(data, event)
    m.audit(data, 'sms_account_mapped', reference)


def sms_only(tx):
    return bool(tx.get('sources')) and all(s['kind'] == 'sms' for s in tx['sources'])


def reconcile(data):
    """Auto-match only unique identical descriptions, amounts and nearby dates.

    Called inside the single vault mutation, also after statement undo. Uncertain
    amount-only matches stay pending; owner-confirmed distinct rows stay distinct.
    """
    if not data.get('_sms'):
        return
    events = {e['id']: e for e in data['_sms']['events']}
    for tx in data['transactions']:
        for source in tx.get('sources', []):
            if source['kind'] == 'sms' and source['id'] in events:
                events[source['id']]['transaction_id'] = tx['id']
        if sms_only(tx) and not tx.get('sms_confirmed'):
            # A statement undo removes confirmation; restore the original alert facts.
            original = tx['sources'][0].get('snapshot', {})
            for field in ('date', 'amount', 'description', 'bank_memo'):
                if field in original:
                    tx[field] = original[field]
            tx['status'] = 'pending'
    pending = [t for t in data['transactions'] if sms_only(t) and t['status'] == 'pending']
    posted = [t for t in data['transactions'] if t['status'] == 'posted' and not t.get('source_changed') and not sms_only(t)]
    index = duplicates.Index(posted, manual=True, nearby_days=3)
    edges = {}
    for tx in pending:
        # Even a weak competing match prevents automatic linking.
        matches = index.matches(tx, limit=50001)
        if len(matches) == 1 and matches[0]['confidence'] in ('likely', 'possible'):
            target = next(t for t in posted if t['id'] == matches[0]['id'])
            notes_conflict = tx.get('note') and target.get('note') and tx['note'] != target['note']
            if not notes_conflict and not any(s['kind'] == 'sms' for s in target.get('sources', [])):
                edges[tx['id']] = target['id']
    for tx in pending:
        target_id = edges.get(tx['id'])
        if target_id and list(edges.values()).count(target_id) == 1:
            if sorted([tx['id'], target_id]) not in data.get('distinct_transactions', []):
                link_existing(data, next(s['id'] for s in tx['sources'] if s['kind'] == 'sms'), target_id)


def link_existing(data, event_id, target_id):
    event = next((e for e in box(data)['events'] if e['id'] == event_id), None)
    old = next((t for t in data['transactions'] if event and t['id'] == event.get('transaction_id')), None)
    target = next((t for t in data['transactions'] if t['id'] == target_id), None)
    if not old or not sms_only(old) or old['status'] != 'pending' or not target or target['status'] != 'posted' or sms_only(target) or target.get('source_changed') or not duplicates.Index([target], manual=True, nearby_days=3).contains(old):
        raise ValueError('Choose a posted same-account, same-amount entry within three days.')
    if any(s['kind'] == 'sms' for s in target.get('sources', [])):
        raise ValueError('That posted entry already has an SMS alert linked.')
    if old.get('note') and target.get('note') and old['note'] != target['note']:
        raise ValueError('Notes differ. Consolidate them before linking.')
    duplicates.set_sources(target, duplicates.sources(target) + duplicates.sources(old))
    if old.get('note') and not target.get('note'):
        target['note'] = old['note']
    if target['kind'] == 'unresolved' and old['kind'] != 'unresolved':
        for key in ('kind', 'category', 'reviewed'):
            target[key] = old.get(key, False)
    event['transaction_id'] = target_id
    data['transactions'].remove(old)
    m.audit(data, 'sms_matched', target_id)


def resolve(data, values):
    event = next((e for e in box(data)['events'] if e['id'] == values.get('id')), None)
    if not event:
        raise ValueError('SMS alert not found.')
    action = values.get('action')
    if action == 'link':
        return link_existing(data, event['id'], values.get('target_id'))
    tx = next((t for t in data['transactions'] if t['id'] == event.get('transaction_id')), None)
    if tx and (not sms_only(tx) or tx['status'] != 'pending'):
        raise ValueError('This alert already has a posted ledger entry.')
    if action == 'confirm' and tx:
        if values.get('confirmed') is not True:
            raise ValueError('Confirm that the bank has posted this transaction.')
        if duplicates.Index(data['transactions'], manual=True, nearby_days=3).contains(tx):
            raise ValueError('A possible duplicate exists. Link it or resolve the overlap first.')
        tx.update(status='posted', sms_confirmed=True)
        m.audit(data, 'sms_posting_confirmed', tx['id'])
    elif action == 'dismiss':
        if tx:
            data['transactions'].remove(tx)
        event.update(dismissed=True)
        event.pop('transaction_id', None)
        m.audit(data, 'sms_alert_dismissed', event['id'])
    else:
        raise ValueError('Choose a supported alert action.')


def status(data):
    sms = data.get('_sms', {})
    refs = sorted(set(sms.get('mapping', {})) | {e['parsed']['reference'] for e in sms.get('events', []) if e.get('parsed')})
    transactions = {t['id']: t for t in data['transactions']}
    index = None
    rows = []
    for event in reversed(sms.get('events', [])):
        tx = transactions.get(event.get('transaction_id'))
        state = 'dismissed' if event.get('dismissed') else 'needs_review' if event.get('issue') else 'unmapped' if not tx else 'pending' if tx['status'] == 'pending' else 'posted'
        if tx and state == 'pending' and index is None:
            index = duplicates.Index((t for t in data['transactions'] if t['status'] == 'posted' and not sms_only(t)), manual=True, nearby_days=3)
        rows.append(dict(id=event['id'], received_at=event['received_at'], parsed=copy.deepcopy(event.get('parsed')),
                         text=event['text'], issue=event.get('issue'), state=state, transaction_id=tx['id'] if tx else None,
                         candidates=index.matches(tx) if tx and state == 'pending' else []))
    return dict(enabled=sms.get('enabled', False), last_contact=sms.get('last_contact'), last_message=sms.get('last_message'),
                references=[dict(reference=r, account_id=sms.get('mapping', {}).get(r)) for r in refs],
                total=len(rows), pending=sum(e['state'] == 'pending' for e in rows),
                attention=sum(e['state'] in ('unmapped', 'needs_review') for e in rows),
                events=rows, sender='SAB', text_filter=PHONE_FILTER)
