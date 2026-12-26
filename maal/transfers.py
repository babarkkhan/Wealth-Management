"""Reversible one-to-one transfer links. Matching never deletes either bank entry."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
import re
from . import model as m, ownership

EVIDENCE = re.compile(r'\b(transfer|payment|autopay|pmt|xfer)\b', re.I)
MAX_COMPARISONS = 50000


def compatible(left,right,accounts):
    out,inc = (left,right) if Decimal(left['amount'])<0 else (right,left)
    # External funding and a following domestic transfer can share an amount.
    if re.match(r'^global transfer from\b',inc['description'].strip(),re.I):
        return False
    dest = accounts[inc['account_id']]
    target = re.search(r'\btransfer to brokerage\s*-\s*(\d{3,})\s*$',out['description'],re.I)
    if target:
        if dest.get('bank_type') not in ('brokerage','ira'):
            return False
        suffix = re.search(r'(\d{3})\s*$',dest['name'])
        return bool(suffix and suffix[1]==target[1][-3:])
    return True


def signature(tx):
    return [tx['account_id'], tx['date'], m.money(tx['amount']), tx['status'], tx['kind'], tx.get('category'), tx.get('reviewed')]


def active(data):
    return [p for p in data.get('transfer_pairs', []) if p['status'] == 'paired']


def candidates(data, limit=200):
    accounts = {a['id']: a for a in data['accounts'] if a.get('transfer_eligible') and ownership.owner(a) != 'unassigned'}
    linked = {i for p in data.get('transfer_pairs', []) if p['status'] in ('paired', 'needs_review') for i in p['ids']}
    rejected = {tuple(sorted(p['ids'])) for p in data.get('transfer_pairs', []) if p['status'] == 'rejected'}
    buckets = defaultdict(list)
    for t in data['transactions']:
        if t['kind']=='transfer' and 'history_review' in t and t['history_review']['signature'] == signature(t):
            continue  # A single-entry review deliberately left this transfer unlinked.
        if t['account_id'] in accounts and t['id'] not in linked and t['status'] == 'posted' and not t.get('source_changed') and t['kind'] in ('unresolved', 'transfer') and Decimal(t['amount']):
            buckets[(accounts[t['account_id']]['currency'], abs(Decimal(t['amount'])))].append(t)
    edges = []; degree = defaultdict(int); total = 0; comparisons = 0; complete = True
    for rows in buckets.values():
        rows.sort(key=lambda t: (t['date'], t['id']))
        for i, left in enumerate(rows):
            for j in range(i+1, len(rows)):
                right = rows[j]
                gap = (date.fromisoformat(right['date']) - date.fromisoformat(left['date'])).days
                if gap > 3:
                    break
                comparisons += 1
                if comparisons > MAX_COMPARISONS:
                    complete = False
                    break
                if left['account_id'] == right['account_id'] or Decimal(left['amount']) + Decimal(right['amount']) != 0:
                    continue
                if not compatible(left,right,accounts):
                    continue
                ids = sorted([left['id'], right['id']])
                # Rejected candidates still contribute to ambiguity: rejecting one does not prove another.
                degree[left['id']] += 1; degree[right['id']] += 1
                evidence = all(EVIDENCE.search(' '.join(str(t.get(k, '')) for k in ('description', 'bank_payee', 'bank_memo'))) or t['kind'] == 'transfer' for t in (left, right))
                if tuple(ids) not in rejected:
                    total += 1
                    if len(edges) < limit:
                        edges.append(dict(ids=ids, days=gap, evidence=bool(evidence)))
            if not complete:
                break
        if not complete:
            break
    for e in edges:
        e['automatic'] = e.pop('evidence') and complete and all(degree[i] == 1 for i in e['ids'])
        e['reason'] = 'Unique opposite amounts with transfer evidence on both entries' if e['automatic'] else 'Amount/date overlap; confirm the counterpart and purpose'
    return dict(candidates=edges, total=total, truncated=total > limit or not complete, scan_complete=complete)


def pair(data, ids, automatic=False, fx_confirmed=False, *, reviewed_pair=False):
    if not isinstance(ids, list) or len(ids) != 2 or not all(isinstance(i, str) for i in ids) or len(set(ids)) != 2:
        raise ValueError('Choose two different transfer entries.')
    rows = [next((t for t in data['transactions'] if t['id'] == i), None) for i in ids]
    if any(t is None for t in rows):
        raise ValueError('A transfer entry no longer exists.')
    left, right = rows
    accounts = [m.account(data, t['account_id']) for t in rows]
    if left['account_id'] == right['account_id'] or any(not a.get('transfer_eligible') or ownership.owner(a) == 'unassigned' for a in accounts):
        raise ValueError('Use two explicitly approved household accounts.')
    if any(t['status'] != 'posted' or t.get('source_changed') or
           ((automatic or not reviewed_pair) and t['kind'] not in ('unresolved', 'transfer')) for t in rows):
        raise ValueError('Review existing classifications and bank corrections before pairing.')
    if Decimal(left['amount']) * Decimal(right['amount']) >= 0:
        raise ValueError('Transfers require one outflow and one inflow.')
    cross_currency = accounts[0]['currency'] != accounts[1]['currency']
    if cross_currency:
        if automatic or fx_confirmed is not True:
            raise ValueError('Explicitly confirm both executed foreign-currency amounts.')
    elif Decimal(left['amount']) + Decimal(right['amount']) != 0:
        raise ValueError('Amounts must offset exactly. Record a separate fee before pairing.')
    if any(i in p['ids'] for p in active(data) for i in ids):
        raise ValueError('An entry is already paired.')
    p = dict(id=m.uid(), ids=ids, status='paired', automatic=automatic, cross_currency=cross_currency,
             before={t['id']: {k: t[k] for k in ('kind', 'category', 'reviewed') if k in t} for t in rows})
    for t in rows:
        t.update(kind='transfer', category='Transfers', reviewed=True)
    p['signatures'] = {t['id']: signature(t) for t in rows}
    data.setdefault('transfer_pairs', []).append(p)
    m.audit(data, 'transfer_paired', p['id'])
    return p['id']


def unlink(data, pair_id, rejected=True):
    p = next((p for p in data.get('transfer_pairs', []) if p['id'] == pair_id and p['status'] == 'paired'), None)
    if not p:
        raise ValueError('Transfer pair not found.')
    for t in data['transactions']:
        if t['id'] in p['ids'] and signature(t) == p['signatures'][t['id']] and not t.get('source_changed'):
            t.update(p['before'][t['id']])
            t['category']=m.canonical_category(t['category'],t['kind'])
            if 'reviewed' not in p['before'][t['id']]:
                t.pop('reviewed', None)
    p['status'] = 'rejected' if rejected else 'needs_review'
    m.audit(data, 'transfer_unpaired', p['id'])


def reconcile(data):
    rows = {t['id']: t for t in data['transactions']}
    accounts = {a['id']: a for a in data['accounts']}
    for p in list(active(data)):
        if any(i not in rows or signature(rows[i]) != p['signatures'][i] or rows[i].get('source_changed') or not accounts.get(rows[i]['account_id'], {}).get('transfer_eligible') for i in p['ids']):
            unlink(data, p['id'], rejected=False)
    if data.get('matching', {}).get('automatic_transfers'):
        for c in candidates(data)['candidates']:
            if c['automatic']:
                pair(data, c['ids'], automatic=True)
