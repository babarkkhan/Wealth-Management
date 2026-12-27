"""Owner-approved description rules and narrow, explainable bank labels."""
import re
from decimal import Decimal
from . import model as m
from . import categories, grouped_review, transfers


def normalized(text):
    return ' '.join(text.casefold().split())


def sign(tx):
    return 'outflow' if Decimal(tx['amount']) < 0 else 'inflow'


# Some feeds shorten a thank-you acknowledgement. Match the whole label so
# purchase descriptions and reversal suffixes cannot trigger a transfer.
CARD_AUTOPAY = re.compile(
    r'(?:automatic payment|autopay)(?: | ?[-–—:] ?)(?:received|thank(?: you)?)'
)


def card_payment_credit(data, tx, description):
    if not CARD_AUTOPAY.fullmatch(description):
        return False
    if tx.get('status') != 'posted' or Decimal(tx['amount']) <= 0:
        return False
    if any(tx.get(flag) for flag in ('reviewed', 'classification_source', 'classification_issue',
                                     'possible_duplicate', 'brokerage', 'ai_decision')):
        return False
    card = m.account(data, tx['account_id'])
    return card.get('type') == 'liability' and card.get('bank_type') == 'credit'


def apply(data, tx):
    if tx['kind'] != 'unresolved' or tx.get('source_changed'):
        return tx
    description = normalized(tx['description'])
    matches = [r for r in data.get('rules', []) if r['account_id'] == tx['account_id'] and r['direction'] == sign(tx)
               and (description == r['pattern'] if r['match'] == 'exact' else r['pattern'] in description)
               and not any(p in description for p in r.get('exclude_patterns', []))]
    # A deliberate per-description correction overrides a broader merchant rule.
    exact = [r for r in matches if r['match'] == 'exact']
    matches = exact or matches
    classifications = {(r['kind'], categories.canonical(r['category'],r['kind'])) for r in matches}
    if len(classifications) == 1:
        kind, category = classifications.pop()
        checked = m.transaction(dict(tx, kind=kind, category=category), data)
        tx.pop('classification_issue', None)
        tx.update(kind=checked['kind'], category=checked['category'], classification_source='Your saved rule', reviewed=True)
    elif len(classifications) > 1:
        tx['classification_issue'] = 'Conflicting saved rules'
    elif card_payment_credit(data, tx, description):
        tx.update(kind='transfer', category='Transfers', reviewed=True,
                  classification_source='Automatic card payment')
    elif sign(tx) == 'inflow' and re.match(r'^(interest paid|interest credit|credit interest)(\b|$)', description):
        tx.update(kind='income', category='Other income', classification_source='Bank interest label', reviewed=True)
    elif not data.get('_ai', {}).get('enabled') and sign(tx) == 'outflow' and re.fullmatch(r'(monthly service fee|overdraft fee|wire transfer fee|maintenance fee)', description):
        tx.update(kind='expense', category='Bank fees', classification_source='Explicit bank fee label', reviewed=True)
    return tx


def save_rule(data, values):
    if data.get('_ai', {}).get('enabled'):
        raise ValueError('Rule creation is paused while AI categorization is enabled.')
    m.account(data, values.get('account_id'))
    rule = dict(id=m.uid(), account_id=values['account_id'], pattern=normalized(m.text(values.get('pattern'), 500)),
                match=m.choice(values.get('match', 'exact'), ('exact', 'contains')),
                direction=m.choice(values.get('direction'), ('inflow', 'outflow')),
                kind=m.choice(values.get('kind'), tuple(k for k in m.KINDS if k != 'unresolved')),
                category=m.choice(categories.canonical(values.get('category'), values.get('kind')), m.CATEGORIES))
    if rule['match'] == 'contains' and len(rule['pattern']) < 4:
        raise ValueError('Use at least four characters for a contains rule.')
    m.transaction(dict(account_id=rule['account_id'], date=m.today(), description=rule['pattern'],
                       amount='-1' if rule['direction']=='outflow' else '1', kind=rule['kind'], category=rule['category']), data)
    rules = data.setdefault('rules', [])
    old = next((r for r in rules if all(r[k] == rule[k] for k in ('account_id', 'pattern', 'match', 'direction'))), None)
    exclusions = values.get('exclude_patterns', old.get('exclude_patterns', []) if old else [])
    if not isinstance(exclusions, list) or len(exclusions)>20:
        raise ValueError('Use a list of up to 20 description exclusions.')
    exclusions = sorted({normalized(m.text(p, 500)) for p in exclusions})
    if any(len(p)<4 for p in exclusions):
        raise ValueError('Each description exclusion needs at least four characters.')
    if exclusions or (old and 'exclude_patterns' in old):
        rule['exclude_patterns'] = exclusions
    if old:
        rule['id'] = old['id']; old.update(rule)
    else:
        if len(rules) >= 1000:
            raise ValueError('Rule limit reached. Remove unused rules first.')
        rules.append(rule)
    changed = 0
    if values.get('apply_existing') is True:
        for tx in data['transactions']:
            before = tx['kind']
            apply(data, tx)
            changed += before != tx['kind']
    m.audit(data, 'classification_rule_saved', rule['id'])
    return dict(id=rule['id'], classified=changed)


def category_plan(data, values):
    """Preview the exact same change set used by the atomic commit."""
    ids = values.get('ids')
    limit = 50000 if 'group_key' in values else 500
    if not isinstance(ids, list) or not 1 <= len(ids) <= limit or any(not isinstance(i, str) for i in ids):
        raise ValueError(f'Select between 1 and {limit} transactions.')
    selected_ids = set(ids)
    selected = [t for t in data['transactions'] if t['id'] in selected_ids]
    if len(selected) != len(selected_ids):
        raise ValueError('A selected transaction no longer exists.')
    if 'group_key' in values:
        grouped_review.validate_selection(selected, values['group_key'], values)
    category = m.choice(categories.canonical(values.get('category'), values.get('kind')), m.CATEGORIES)
    mode = m.choice(values.get('kind', 'auto'), ('auto', 'keep', *m.KINDS))
    if category not in categories.INDEX:
        raise ValueError('Choose a current category before applying.')
    group = categories.INDEX[category]['group']
    def kind_for(tx):
        if values.get('category') == 'Money movement' and mode == 'auto':
            raise ValueError('Choose Transfers or Investments explicitly for money movement.')
        if mode == 'keep':
            return tx['kind']
        if mode != 'auto':
            return mode
        if m.account(data, tx['account_id']).get('bank_type') in ('brokerage', 'ira'):
            raise ValueError('Choose an explicit accounting kind for investment account activity.')
        if tx['kind'] in ('transfer', 'investment', 'loan_principal'):
            raise ValueError('Choose an explicit kind to change money movement, or keep its existing kind.')
        if category in ('ATM/Cash','Transfers'):
            return 'transfer'
        if category == 'Investments':
            return 'investment'
        if group == 'refund':
            return 'refund'
        if group == 'movement':
            raise ValueError('Choose Transfer, Investment or Loan principal for money movement.')
        if group == 'income':
            return 'income'
        return 'expense' if sign(tx) == 'outflow' else 'refund'
    signatures = {}
    for tx in selected:
        if tx.get('source_changed'):
            raise ValueError('A selected bank record changed. Open Review to verify its amount/date first.')
        key = (tx['account_id'], normalized(tx['description']), sign(tx))
        kind = kind_for(tx)
        if kind != 'transfer' and any(p['status'] == 'paired' and tx['id'] in p['ids'] for p in data.get('transfer_pairs', [])):
            raise ValueError('Unpair this transfer before changing its accounting kind.')
        if key in signatures and signatures[key] != kind:
            raise ValueError('Matching selected descriptions have different kinds. Select one kind explicitly.')
        signatures[key] = kind
    changes, skipped = [], 0
    for tx in data['transactions']:
        key = (tx['account_id'], normalized(tx['description']), sign(tx))
        if tx['id'] not in selected_ids:
            if values.get('harmonize') is not True or key not in signatures:
                continue
            if tx.get('source_changed') or (tx['kind'] in ('transfer', 'investment', 'loan_principal') and tx['kind'] != signatures[key]):
                skipped += 1
                continue
        target = categories.canonical(values.get('category'), signatures[key])
        checked = m.transaction(dict(tx, kind=signatures[key], category=target), data)
        changes.append(dict(id=tx['id'], kind=checked['kind'], category=checked['category']))
    rules = [dict(account_id=a, pattern=p, direction=d, match='exact', kind=k, category=categories.canonical(values.get('category'), k))
             for (a,p,d),k in signatures.items() if k != 'unresolved'] if values.get('remember') is True and not data.get('_ai',{}).get('enabled') else []
    rule_keys = {(r['account_id'], r['pattern'], r['direction'], r['match']) for r in data.get('rules', [])}
    rule_keys.update((r['account_id'], r['pattern'], r['direction'], r['match']) for r in rules)
    if len(rule_keys) > 1000 and rules:
        raise ValueError('Too many future description rules. Uncheck Remember or remove unused rules before applying.')
    return dict(changes=changes, rules=rules, selected=len(selected), historical=len(changes)-len(selected), skipped=skipped)


def category_summary(plan):
    return dict(selected=plan['selected'], historical=plan['historical'], skipped=plan['skipped'],
                rules=len(plan['rules']), kinds={k:sum(t['kind']==k for t in plan['changes']) for k in sorted({t['kind'] for t in plan['changes']})})


def categorize(data, values):
    if values.get('preview_revision') != data['revision']:
        raise ValueError('The workspace changed. Preview the category changes again before applying.')
    plan = category_plan(data, values)
    changes = {t['id']:t for t in plan['changes']}
    for tx in data['transactions']:
        if tx['id'] in changes:
            tx.update(changes[tx['id']], reviewed=changes[tx['id']]['kind'] != 'unresolved', classification_source='Your category assignment')
            if data.get('_ai',{}).get('enabled') or 'ai_example' in tx:
                tx['ai_example'] = bool(data.get('_ai',{}).get('enabled') and len(values['ids']) == 1
                                        and tx['id'] == values['ids'][0] and tx['kind'] == 'expense')
            tx.pop('classification_issue', None)
    for rule in plan['rules']:
        save_rule(data, rule)
    m.audit(data, 'categories_harmonized', str(len(changes)))
    return category_summary(plan)
