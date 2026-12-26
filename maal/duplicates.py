"""Explainable overlap candidates and explicit, reversible source reconciliation."""
import copy
from collections import defaultdict
from datetime import date, timedelta
import hashlib
import json
import re
from . import model as m


def normalized(value):
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', str(value).casefold())).strip()


def posting(row):
    return row.get('post_date') or row['date']


def same_payee(left, right):
    a, b = normalized(left), normalized(right)
    if a == b:
        return bool(a)
    # Feeds sometimes mask the middle digits of a reference.
    for masked, full in ((a, b), (b, a)):
        match = re.fullmatch(r'(.{3,}?)x{4,}(\d{4})', masked)
        if match and re.fullmatch(re.escape(match[1]) + r'\d{4,}' + match[2], full):
            return True
    return False


def has_posting(row):
    return row.get('post_date') or row.get('simplefin_id') or row.get('source_id')


class Index:
    def __init__(self, rows=(), *, bank_postings=False, manual=False, nearby_days=7):
        self.rows = defaultdict(list)
        self.bank_postings = bank_postings
        self.manual = manual
        self.nearby_days = nearby_days
        for row in rows:
            self.add(row)

    def key(self, row):
        return row['account_id'], row['date'], m.money(row['amount'])

    def add(self, row):
        self.rows[self.key(row)].append(row)
        if not self.manual:
            for on in {row.get('post_date'), row.get('purchase_date')} - {None, row['date']}:
                self.rows[(row['account_id'], on, m.money(row['amount']))].append(row)

    def matches(self, row, limit=20, reserved=()):
        aid, on, amount = self.key(row)
        day = date.fromisoformat(on)
        result = []
        dates = ([(day+timedelta(days=i)).isoformat() for i in range(-self.nearby_days, self.nearby_days+1)]
                 if self.manual else dict.fromkeys((posting(row), on, row.get('purchase_date'))))
        seen = set()
        for candidate_date in dates:
            for other in self.rows.get((aid, candidate_date, amount), []):
                identity = other.get('id') or other.get('source_id') or id(other)
                if identity in seen or identity in reserved:
                    continue
                seen.add(identity)
                if not self.manual:
                    if has_posting(row) and has_posting(other) and posting(row) != posting(other):
                        continue
                    if row.get('purchase_date') and other.get('purchase_date') and row['purchase_date'] != other['purchase_date']:
                        continue
                if row.get('id') and other.get('id') == row['id']:
                    continue
                if not self.manual and distinct_file_rows(row, other):
                    continue
                if self.bank_postings and distinct_bank_posting(row, other):
                    continue
                same_description = same_payee(row.get('description', ''), other.get('description', ''))
                if not self.manual and not same_description:
                    continue
                exact = (not self.manual or other['date'] == on) and same_description
                result.append(dict(id=other.get('id'), date=other['date'], description=other.get('description', ''),
                                   reason='Same account, amount, purchase or posting date and matching description' if exact else
                                   f'Same account, amount and normalized description within {self.nearby_days} days' if same_description else
                                   'Amount/date only; description or reference differs',
                                   confidence='likely' if exact else 'possible' if same_description else 'weak'))
        # Do not let a crowded amount/date bucket hide a stronger match behind the cap.
        result.sort(key=lambda c: ({'likely':0, 'possible':1, 'weak':2}[c['confidence']],
                                  abs((date.fromisoformat(c['date'])-day).days), c['date'], c['id'] or ''))
        return result[:limit]

    def contains(self, row):
        return bool(self.matches(row, 1))


def distinct_file_rows(left, right):
    """A statement can contain multiple real postings with identical facts."""
    a, b = left.get('verified_line'), right.get('verified_line')
    if a and b and a[0] == b[0] and a[1] != b[1]:
        return True
    def entries(tx):
        return {(s.get('import_id'), s.get('row')) for s in sources(tx)
                if s['kind']=='file' and s.get('import_id') and s.get('row') is not None}
    return any(a==b and i!=j for a,i in entries(left) for b,j in entries(right))


def distinct_bank_posting(row, other):
    """Separate provider IDs represent separate postings, even when facts match."""
    def identities(tx):
        if tx.get('source_id'):
            return {(tx.get('source_account'),tx['source_id'])}
        return {(s.get('account'),s['id']) for s in sources(tx) if s['kind']=='bank' and s.get('id')}
    left,right=identities(row),identities(other)
    return any(a and a==b and i!=j for a,i in left for b,j in right) and not left.intersection(right)


def allocate(rows, index):
    """Each existing posting can cover only one line per source file."""
    reserved = set()
    for row in rows:
        matches = index.matches(row, reserved=reserved)
        if matches and matches[0]['id']:
            reserved.add(matches[0]['id'])
        row['possible_duplicate'] = bool(matches)
        row['duplicate_candidates'] = matches
        row['duplicate_review_required'] = bool(matches)


def annotate_import(row, index):
    matches = index.matches(row)
    row['possible_duplicate'] = bool(matches)
    row['duplicate_candidates'] = matches
    row['duplicate_review_required'] = any(c['confidence'] != 'weak' for c in matches)


def sources(tx):
    if 'sources' in tx:
        return copy.deepcopy(tx['sources'])
    result = []
    if tx.get('simplefin_id'):
        result.append(dict(kind='bank', id=tx['simplefin_id'], account=tx.get('simplefin_account'), snapshot=snapshot(tx)))
    if tx.get('import_id'):
        result.append(dict(kind='file', import_id=tx['import_id'], row=tx.get('source_row'), snapshot=snapshot(tx)))
    return result or [dict(kind='manual', id=tx.get('id'))]


def snapshot(tx):
    return {k: tx[k] for k in ('date', 'amount', 'description', 'bank_payee', 'bank_memo', 'status', 'occurred_at', 'posted_at', 'purchase_date', 'post_date') if k in tx}


def bank_ids(tx):
    return [s['id'] for s in sources(tx) if s['kind'] == 'bank']


def set_sources(tx, entries):
    unique = {json.dumps(s, sort_keys=True): s for s in entries}
    tx['sources'] = list(unique.values())
    for key in ('simplefin_id', 'simplefin_account', 'import_id', 'source_row'):
        tx.pop(key, None)
    bank = next((s for s in tx['sources'] if s['kind'] == 'bank'), None)
    file = next((s for s in tx['sources'] if s['kind'] == 'file'), None)
    if bank:
        tx.update(simplefin_id=bank['id'], simplefin_account=bank.get('account'))
    if file:
        tx.update(import_id=file['import_id'], source_row=file.get('row'))


def link(data, source, target_id, provenance):
    target = next((t for t in data['transactions'] if t['id'] == target_id), None)
    if target is None or not (Index([target],manual=True).contains(source) or Index([target]).contains(source)):
        raise ValueError('Choose a same-account, same-amount candidate within seven days.')
    if source.get('source_issue') or target.get('source_changed'):
        raise ValueError('Review the bank correction before linking records.')
    if provenance['kind'] == 'bank' and distinct_bank_posting(source, target):
        raise ValueError('Separate postings from the same provider need separate entries.')
    if provenance['kind'] == 'bank' and any(provenance['id'] in bank_ids(t) for t in data['transactions']):
        raise ValueError('This bank record is already linked.')
    if provenance['kind'] == 'bank' and not target.get('post_date') and not bank_ids(target):
        target.update(post_date=source['date'], purchase_date=target['date'])
    if source.get('post_date') and not target.get('post_date') and not bank_ids(target):
        target.update(post_date=source['post_date'], purchase_date=source['purchase_date'])
    set_sources(target, sources(target) + [{**provenance, 'snapshot':snapshot(source)}])
    if any(s['kind'] == 'sms' for s in target.get('sources', [])) and source.get('status') == 'posted':
        target['status'] = 'posted'  # Explicit statement/bank match confirms SMS posting.
    m.audit(data, 'duplicate_source_linked', target_id)
    return target_id


def candidates(data, limit=200):
    index = Index(bank_postings=True); found = []; total = 0
    decisions = {tuple(sorted(x)) for x in data.get('distinct_transactions', [])}
    for tx in sorted(data['transactions'], key=lambda t: (t['date'], t['id'])):
        for candidate in index.matches(tx):
            ids = sorted([tx['id'], candidate['id']])
            if tuple(ids) not in decisions:
                total += 1
                if len(found) < limit:
                    found.append(dict(ids=ids, reason=candidate['reason'], confidence=candidate['confidence']))
        index.add(tx)
    return dict(candidates=found, total=total, truncated=total > limit)


def digest(tx):
    return hashlib.sha256(json.dumps(tx, sort_keys=True).encode()).hexdigest()


def merge(data, keep_id, remove_id):
    if keep_id == remove_id:
        raise ValueError('Choose two different entries.')
    keep = next((t for t in data['transactions'] if t['id'] == keep_id), None)
    remove = next((t for t in data['transactions'] if t['id'] == remove_id), None)
    if not keep or not remove or not Index([keep],manual=True).contains(remove):
        raise ValueError('Choose an existing duplicate candidate.')
    if any(t.get('source_changed') for t in (keep, remove)):
        raise ValueError('Review bank corrections first.')
    if keep['status'] != remove['status']:
        raise ValueError('Posting statuses differ. Review pending versus posted entries before merging.')
    if any(p.get('transaction_id') in (keep_id, remove_id) and not p.get('void') for p in data.get('zakat_payments', [])):
        raise ValueError('Void the linked Zakat payment allocation before merging; record it again against the retained entry.')
    if any(i in p['ids'] for p in data.get('transfer_pairs', []) if p['status'] == 'paired' for i in (keep_id, remove_id)):
        raise ValueError('Unpair transfers before resolving their duplicate entries.')
    if keep.get('note') and remove.get('note') and keep['note'] != remove['note']:
        raise ValueError('Notes differ. Consolidate the notes before merging.')
    if keep['kind'] != 'unresolved' and remove['kind'] != 'unresolved' and (keep['kind'],keep['category']) != (remove['kind'],remove['category']):
        raise ValueError('Classifications differ. Resolve them before merging.')
    archive = dict(id=m.uid(), before=copy.deepcopy(keep), removed=copy.deepcopy(remove), status='merged')
    set_sources(keep, sources(keep) + sources(remove))
    if keep['kind'] == 'unresolved' and remove['kind'] != 'unresolved':
        keep.update({k:remove[k] for k in ('kind','category','reviewed') if k in remove})
    for key in ('note','bank_payee','bank_memo'):
        if not keep.get(key) and remove.get(key):
            keep[key] = remove[key]
    data['transactions'] = [t for t in data['transactions'] if t['id'] != remove_id]
    archive['after_digest'] = digest(keep)
    data.setdefault('duplicate_archive', []).append(archive)
    m.audit(data, 'duplicate_merged', archive['id'])
    return archive['id']


def undo_merge(data, archive_id):
    entry = next((a for a in data.get('duplicate_archive', []) if a['id'] == archive_id and a['status']=='merged'), None)
    if not entry:
        raise ValueError('Merge not found.')
    tx = next((t for t in data['transactions'] if t['id']==entry['before']['id']), None)
    if not tx or digest(tx) != entry['after_digest']:
        raise ValueError('The merged transaction changed. Reconcile newer edits before restoring.')
    tx.clear(); tx.update(copy.deepcopy(entry['before']))
    data['transactions'].append(copy.deepcopy(entry['removed']))
    for restored in (tx, data['transactions'][-1]):
        restored['category']=m.canonical_category(restored['category'],restored['kind'])
    entry['status'] = 'undone'
    m.audit(data, 'duplicate_merge_undone', archive_id)


def undo_file(data, batch_id):
    kept = []
    for tx in data['transactions']:
        entries = sources(tx)
        remaining = [s for s in entries if s.get('import_id') != batch_id]
        if len(remaining) == len(entries):
            kept.append(tx)
        elif remaining:
            set_sources(tx, remaining); kept.append(tx)
    data['transactions'] = kept
