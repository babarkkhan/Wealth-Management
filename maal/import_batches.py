from datetime import datetime, timezone
from decimal import Decimal
from . import model as m
from . import classification, duplicates, file_accounts, valuations
from .duplicates import Index
from .reconciliation import activity


def balance_conflict(data, item):
    statement = item.get('statement')
    return bool(statement and any(b['account_id']==item['account_id'] and b['date']==statement['end']
        and not valuations.independent_of_statement(item, b)
        and m.money(b['amount']) != statement['closing'] for b in data['balances']))


def review(data, items):
    file_accounts.validate_batch(data, items)
    index = Index(data['transactions'])
    digests = set()
    for item in items:
        identity = item['account_id'], item['digest']
        if identity in digests or any((b['account_id'],b['digest'])==identity and not b['undone'] for b in data['imports']):
            raise ValueError('The batch includes an already imported or repeated file/sheet. Remove it before saving.')
        digests.add(identity)
        item['balance_conflict'] = balance_conflict(data, item)
        duplicates.allocate(item['rows'], index)
        for row in item['rows']:
            if not row['possible_duplicate']:
                index.add(row)
        item['revision'] = data['revision']
    return items


def save(data, items, selections, allow_duplicates=False, confirm_excluded=False):
    file_accounts.validate_batch(data, items)
    index = Index(data['transactions'])
    total = 0
    fingerprints = {b['account_id']: b['statement']['account_fingerprint'] for b in data['imports']
                    if not b['undone'] and b.get('source_type') in ('hsbc_pdf','schwab_pdf','schwab_checking_pdf')}
    digests = {(b['account_id'], b['digest']) for b in data['imports'] if not b['undone']}
    for item, selection in zip(items, selections):
        key = item['account_id'], item['digest']
        if key in digests:
            raise ValueError('A file/sheet was already imported or is repeated in this batch.')
        digests.add(key)
        rows = selection.get('rows')
        links = selection.get('links', [])
        if not isinstance(links,list) or any(not isinstance(x,dict) or type(x.get('row')) is not int or not 0<=x['row']<len(item['rows']) or not isinstance(x.get('target'),str) for x in links):
            raise ValueError('Choose valid source rows and matching transactions.')
        is_pdf = item.get('source_type') in ('hsbc_pdf','schwab_pdf','schwab_checking_pdf')
        add_balance = is_pdf and selection.get('add_balance') is True
        if is_pdf:
            if selection.get('confirmed_account') is not True:
                raise ValueError('Confirm the PDF belongs to the selected account.')
            fp = item['statement']['account_fingerprint']
            if any((a==item['account_id']) != (f==fp) for a,f in fingerprints.items()):
                raise ValueError('PDF account numbers and destination mappings disagree within this batch.')
            fingerprints[item['account_id']] = fp
        if not isinstance(rows, list) or any(type(i) is not int or not 0 <= i < len(item['rows']) for i in rows) or len(rows)!=len(set(rows)):
            raise ValueError('Select valid rows without repeated indices.')
        if len({x['row'] for x in links})!=len(links) or set(rows)&{x['row'] for x in links}:
            raise ValueError('A source row can be imported or linked only once.')
        if len({x['target'] for x in links})!=len(links):
            raise ValueError('Separate rows in one file must link to separate ledger entries.')
        dual_dates = not is_pdf and bool(item['rows']) and all(t.get('post_date') for t in item['rows'])
        duplicates.allocate(item['rows'], index)
        evidence_only = dual_dates and confirm_excluded and all(t['possible_duplicate'] for t in item['rows'])
        if not rows and not add_balance and not links and not evidence_only:
            raise ValueError('Select records or remove this file from the batch.')
        excluded = len(item['rows']) - len(rows) - len(links)
        if excluded and not confirm_excluded:
            raise ValueError('Confirm the excluded row count before saving; unchecked rows will not be imported.')
        if add_balance and balance_conflict(data, item):
            raise ValueError('A different closing balance already exists. Disable this balance and review it separately.')
        if len(data['transactions'])+len(rows)>50000:
            raise ValueError('50,000 transaction limit reached.')
        added=[]
        for i in rows:
            source = item['rows'][i]
            matches = source['duplicate_candidates']
            if any(c['confidence'] != 'weak' for c in matches) and not allow_duplicates:
                raise ValueError('Possible duplicate selected. Exclude it or explicitly confirm it is a separate transaction.')
            tx = {k:v for k,v in source.items() if k not in ('possible_duplicate','duplicate_candidates','duplicate_review_required','row')}
            classification.apply(data, tx)
            tx.update(import_id=item['id'], source_row=source['row'])
            data['transactions'].append(tx)
            if allow_duplicates or not matches:
                # Explicitly confirmed separate purchases should not return to duplicate review.
                decisions = data.setdefault('distinct_transactions', [])
                for candidate in index.matches(source, limit=50000):
                    if candidate['id'] and candidate['id'] != tx['id']:
                        pair = sorted([tx['id'], candidate['id']])
                        if pair not in decisions:
                            decisions.append(pair)
            added.append(tx)
        for tx in added:
            index.add(tx)
        for link in links:
            source = item['rows'][link['row']]
            duplicates.link(data,source,link['target'],dict(kind='file',import_id=item['id'],row=source['row']))
        if add_balance:
            statement = item['statement']
            exists = any(b['account_id']==item['account_id'] and b['date']==statement['end']
                         and not valuations.independent_of_statement(item, b)
                         and m.money(b['amount'])==statement['closing'] for b in data['balances'])
            if not exists:
                data['balances'].append(dict(id=m.uid(),account_id=item['account_id'],date=statement['end'],
                    amount=statement['closing'],source=('Schwab PDF total account value' if item.get('source_type')=='schwab_pdf' else 'Schwab checking PDF closing balance' if item.get('source_type')=='schwab_checking_pdf' else 'HSBC PDF statement closing balance'),
                    recorded_at=datetime.now(timezone.utc).isoformat(),import_id=item['id']))
        data['imports'].append(dict(id=item['id'],account_id=item['account_id'],digest=item['digest'],count=len(rows),linked_count=len(links),
            total_count=len(item['rows']),excluded_count=excluded,
            at=datetime.now(timezone.utc).isoformat(),undone=False,
            **{k:item[k] for k in ('mapping','date_format','amount_mode','reverse_sign','delimiter','source_type','statement','filename','sheet','account_identity','account_currency') if k in item}))
        if is_pdf and item.get('source_type') != 'schwab_pdf':
            data['imports'][-1]['statement_fingerprint'] = activity(item['rows'])['fingerprint']
        if dual_dates:
            dates = [t['post_date'] for t in item['rows']]
            totals = activity(item['rows'])
            data['imports'][-1]['activity_check'] = dict(
                source='File activity', start=min(dates), end=max(dates), activity_only=True,
                opening='0.00', closing=m.money(sum(Decimal(t['amount']) for t in item['rows'])), **totals)
        m.audit(data,'import_committed',item['id'])
        total += len(rows)
    return total
