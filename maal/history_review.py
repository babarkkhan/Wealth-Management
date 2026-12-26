"""Review one historical entry at a time, including misclassified transfers."""
from datetime import date
from decimal import Decimal
import re

from . import categories, classification, model, transfers

WIRE = re.compile(r'\b(?:wire|hib|fedseq|global transfer)\b', re.I)


def review(data, values):
    rows = {t['id']:t for t in data['transactions']}
    reserved = {i for p in data.get('transfer_pairs', []) if p['status'] in ('paired','needs_review')
                for i in p['ids']}

    def checked(key):
        tid = values.get(key)
        t = rows.get(tid) if isinstance(tid,str) else None
        if (not t or tid in reserved or t['status'] != 'posted' or t.get('source_changed')
                or t.get('possible_duplicate') or t.get('brokerage') or not Decimal(t['amount'])):
            raise ValueError('Check the bank record, duplicates and transfer links first.')
        account = model.account(data,t['account_id'])
        if account.get('hidden') or account.get('archived') or account['currency'] != 'USD':
            raise ValueError('Select a compatible visible account.')
        return t

    t = checked('id')
    if (model.account(data,t['account_id']).get('bank_type') in ('ira','brokerage') or
            not (t['category']=='Other expenses' or WIRE.search(t['description']) or t.get('history_review'))):
        raise ValueError('Choose a wire or an Other expenses entry.')
    action = model.choice(values.get('action'), ('pair','keep','assign'))
    if action == 'pair':
        other = checked('other')
        if abs((date.fromisoformat(t['date'])-date.fromisoformat(other['date'])).days)>3:
            raise ValueError('Check the posting dates before pairing.')
        accounts={a['id']:a for a in data['accounts']}
        if not transfers.compatible(t,other,accounts):
            raise ValueError('The origin or destination conflicts with this match. Verify both accounts first.')
        return transfers.pair(data,[t['id'],other['id']], reviewed_pair=True)

    prior = [t['kind'],t['category']]
    if action == 'keep':
        if t['kind']=='unresolved' or t.get('classification_issue') or t['category'] not in categories.INDEX:
            raise ValueError('Choose a category or skip this record for now.')
        t['reviewed'] = True
    else:
        kind, category = values.get('kind'), values.get('category')
        if not isinstance(category,str) or category not in categories.INDEX:
            raise ValueError('Choose a current category.')
        group = categories.INDEX[category]['group']
        permitted = {'income':('income',), 'refund':('refund',),
                     'movement':('transfer','loan_principal','investment')}.get(group,('expense','refund'))
        if kind not in permitted:
            raise ValueError('Check the accounting treatment for this category.')
        classification.categorize(data, dict(ids=[t['id']], kind=kind, category=category,
                                             preview_revision=data['revision']))
    if data.get('_ai',{}).get('enabled') and t['kind']=='expense':
        t['ai_example'] = True
    t['history_review'] = dict(before=prior, signature=transfers.signature(t), action=action)
    model.audit(data,'history_reviewed',t['id'])
    return t['id']
