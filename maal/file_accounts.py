"""Conservative account evidence from labeled export fields, never descriptions."""
import hashlib
import re

from . import model as m


def label(value):
    return re.sub(r'[^a-z0-9]', '', value.casefold())


ACCOUNT_LABELS = {'account', 'accountnumber', 'accountno', 'accountid', 'iban', 'transactionsforaccount'}
BANK_LABELS = {'bank', 'bankname', 'institution', 'financialinstitution'}
CURRENCY_LABELS = {'currency', 'accountcurrency'}
BANKS = {
    'hsbc': 'hsbc', 'hsbcbankusa': 'hsbc', 'hsbcbankusanationalassociation': 'hsbc',
    'schwab': 'schwab', 'charlesschwab': 'schwab', 'charlesschwabcoinc': 'schwab',
    'charlesschwabbank': 'schwab', 'charlesschwabbankssb': 'schwab',
    'chase': 'chase', 'jpmorganchase': 'chase', 'chasebank': 'chase',
    'sab': 'sab', 'saudiawwalbank': 'sab',
}


def bank_name(value):
    normalized = label(value)
    return BANKS.get(normalized, normalized)


def identifier(value):
    compact = re.sub(r'[\s-]', '', value).upper()
    if re.fullmatch(r'\d{6,20}', compact):
        return compact, 'number'
    if re.fullmatch(r'[A-Z]{2}\d{2}[A-Z0-9]{11,30}', compact):
        rearranged = compact[4:] + compact[:4]
        digits = ''.join(str(ord(c)-55) if c.isalpha() else c for c in rearranged)
        if int(digits) % 97 == 1:
            return compact, 'iban'
    return None


def evidence(preamble, columns, rows, unsafe_columns=()):
    values = {'account': [], 'bank': [], 'currency': []}
    groups = [(ACCOUNT_LABELS, 'account'), (BANK_LABELS, 'bank'), (CURRENCY_LABELS, 'currency')]
    # Only explicitly labeled metadata before the selected transaction header.
    for row in preamble:
        for i, cell in enumerate(row):
            parts = cell.split(':', 1)
            key = label(parts[0])
            for names, group in groups:
                if key in names:
                    value = parts[1].strip() if len(parts) == 2 else (row[i+1].strip() if i+1 < len(row) else '')
                    if value:
                        values[group].append(value)
            if label(cell) in BANKS:
                values['bank'].append(cell)
    incomplete = -1 in unsafe_columns
    for i, column in enumerate(columns):
        for names, group in groups:
            if label(column) not in names:
                continue
            column_values = [r[column].strip() for r in rows]
            if group == 'account' and (not all(column_values) or i in unsafe_columns):
                incomplete = True
            values[group].extend(v for v in column_values if v)
    numbers = {re.sub(r'[\s-]', '', v).upper() for v in values['account']}
    banks = {bank_name(v) for v in values['bank']}
    currencies = {v.upper() for v in values['currency']}
    if len(numbers) > 1 or len(banks) > 1 or len(currencies) > 1:
        raise ValueError('This export contains conflicting account, bank or currency fields. Export each account and currency separately.')
    currency = next(iter(currencies), '')
    if currency and currency not in m.CURRENCIES:
        raise ValueError('This export has an unsupported currency. Use a separate USD or SAR export.')
    result = dict(currency=currency, identity=None)
    number = identifier(next(iter(numbers), ''))
    bank = next(iter(banks), '')
    if incomplete or not number or (not bank and number[1] != 'iban'):
        return result
    full, kind = number
    namespace = 'iban' if kind == 'iban' else bank + ':number'
    digest = lambda value: hashlib.sha256(value.encode()).hexdigest()
    prefixes = {'hsbc': ['hsbc-usa:'], 'schwab': ['schwab:', 'schwab-bank:']}.get(bank, [])
    result['identity'] = dict(key=digest('export-v1:' + namespace + ':' + full), namespace=namespace,
                              institution=bank, last4=full[-4:],
                              pdf_fingerprints=[digest(prefix + full) for prefix in prefixes])
    return result


def active_links(data, batch_items=()):
    return [b for b in data['imports'] if not b.get('undone')] + list(batch_items)


def matches(identity, link):
    other = link.get('account_identity')
    return bool((other and other['key'] == identity['key']) or
                link.get('statement', {}).get('account_fingerprint') in identity['pdf_fingerprints'])


def incompatible(identity, link):
    other = link.get('account_identity')
    if other:
        same_kind = (other['namespace'] == 'iban') == (identity['namespace'] == 'iban')
        return same_kind and other['key'] != identity['key']
    return bool(link.get('statement', {}).get('account_fingerprint') and not matches(identity, link))


def resolve(data, details, selected='', batch_items=()):
    identity, currency = details.get('identity'), details.get('currency')
    links = active_links(data, batch_items)
    candidates = [a['id'] for a in data['accounts'] if (not currency or a['currency'] == currency)
                  and (not identity or not any(b['account_id'] == a['id'] and incompatible(identity, b) for b in links))]
    matched = {b['account_id'] for b in links if identity and matches(identity, b)}
    if selected:
        m.account(data, selected)
        if selected not in candidates or (matched and matched != {selected}):
            raise ValueError('The account details in this export conflict with the selected destination. Choose the matching account.')
        return dict(account_id=selected, account_match='selected')
    if len(matched) == 1 and next(iter(matched)) in candidates:
        return dict(account_id=next(iter(matched)), account_match='statement_link')
    return dict(needs_account=True, account_ids=candidates, remember_account=bool(identity),
                statement={k: identity[k] for k in ('institution', 'last4')} if identity else {},
                message='Choose the account for this export. ' +
                ('Its account identifier has no unique saved link.' if identity else
                 'A complete labeled account number and bank, or valid IBAN, could not be verified. This choice applies only to this file.'))


def validate_batch(data, items):
    # Check against the whole batch, irrespective of the file order, again at save.
    for item in items:
        fingerprint = item.get('statement', {}).get('account_fingerprint')
        if fingerprint:
            for link in active_links(data, [other for other in items if other is not item]):
                identity = link.get('account_identity')
                if identity and ((link['account_id'] == item['account_id']) != (fingerprint in identity['pdf_fingerprints'])):
                    raise ValueError('PDF and export account links conflict. Recheck the destination accounts.')
        if item.get('account_identity') or item.get('account_currency'):
            resolve(data, dict(identity=item.get('account_identity'), currency=item.get('account_currency')),
                    item['account_id'], [other for other in items if other is not item])


class AccountChoiceRequired(ValueError):
    def __init__(self, details):
        super().__init__(details['message'])
        self.details = details
