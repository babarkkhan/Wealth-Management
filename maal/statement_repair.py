"""Restore verified missing rows from an already imported original PDF."""
import base64
import hashlib
from datetime import datetime, timezone
from . import model as m, hsbc_pdf, duplicates, classification


def inspect(data, batch_id, values):
    batch = next((b for b in data['imports'] if b['id'] == batch_id and not b['undone']), None)
    if not batch or batch.get('source_type') not in hsbc_pdf.PDF_SOURCES:
        raise ValueError('Choose an active PDF import.')
    encoded = values.get('content')
    if not isinstance(encoded, str) or len(encoded) > (hsbc_pdf.MAX_BYTES + 2) // 3 * 4:
        raise ValueError('Upload the original PDF, at most 2 MiB.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError('Invalid PDF upload.') from None
    if len(raw) > hsbc_pdf.MAX_BYTES or hashlib.sha256(raw).hexdigest() != batch['digest']:
        raise ValueError('The PDF must exactly match the original imported file.')
    parsed = hsbc_pdf.parse_isolated(raw)
    if 'total_count' in batch and batch['total_count'] != len(parsed['rows']):
        raise ValueError('Statement row count differs from the original import. Reconcile the parser change first.')
    statement = parsed['statement']
    if (parsed.get('source_type', 'hsbc_pdf') != batch['source_type'] or
            any(statement.get(k) != batch['statement'].get(k) for k in
                ('account_fingerprint', 'start', 'end', 'closing'))):
        raise ValueError('Statement identity or balances differ from the original import.')
    m.account(data, batch['account_id'])
    ledger = [t for t in data['transactions'] if t['account_id'] == batch['account_id']]
    bound = {}
    for t in ledger:
        for source in duplicates.sources(t):
            if source.get('kind') == 'file' and source.get('import_id') == batch_id:
                row = source.get('row')
                if row in bound and bound[row]['id'] != t['id']:
                    raise ValueError('Multiple entries claim the same statement row. Reconcile their sources first.')
                bound[row] = t
    if any(type(i) is not int or not 1 <= i <= len(parsed['rows']) for i in bound):
        raise ValueError('Existing statement row references are inconsistent.')
    # Reserve explicit provenance before matching unlinked bank-feed entries.
    used = {t['id'] for t in bound.values()}
    if len(used) != len(bound):
        raise ValueError('One entry represents multiple statement rows. Reconcile the prior merge first.')
    rows = []
    for number, row in enumerate(parsed['rows'], 1):
        tx = m.transaction(dict(row, account_id=batch['account_id']), data)
        tx.update({k: row[k] for k in ('source_page', 'trade_date', 'action', 'quantity', 'price', 'charges') if k in row})
        status = 'missing'
        if number in bound:
            current = bound[number]
            if current['date'] != tx['date'] or current['amount'] != tx['amount']:
                raise ValueError('A linked entry has changed date or amount. Review that correction first.')
            status = 'covered'
        else:
            same = [t for t in ledger if t['id'] not in used and t['date'] == tx['date'] and t['amount'] == tx['amount']]
            exact = [t for t in same if duplicates.normalized(t['description']) == duplicates.normalized(tx['description'])]
            if exact:
                used.add(exact[0]['id']); status = 'represented'
            elif same:
                status = 'ambiguous'
        rows.append(dict(row=number, status=status, transaction=tx))
    return batch, rows


def preview(data, batch_id, values):
    batch, rows = inspect(data, batch_id, values)
    return dict(revision=data['revision'], filename=batch.get('filename'), rows=[
        dict(row=r['row'], status=r['status'], **{k: r['transaction'][k] for k in
             ('date', 'description', 'amount', 'source_page') if k in r['transaction']}) for r in rows])


def restore(data, batch_id, values):
    batch, rows = inspect(data, batch_id, values)
    selected = values.get('rows')
    if (not isinstance(selected, list) or not selected or len(selected) > 5000 or
            any(type(i) is not int for i in selected) or len(set(selected)) != len(selected)):
        raise ValueError('Choose distinct missing statement row numbers.')
    missing = {r['row']: r['transaction'] for r in rows if r['status'] == 'missing'}
    if any(i not in missing for i in selected):
        raise ValueError('Only missing rows can be restored; covered or ambiguous rows require reconciliation.')
    if len(data['transactions']) + len(selected) > 50000:
        raise ValueError('50,000 transaction limit reached.')
    added = []
    for number in selected:
        tx = missing[number]
        classification.apply(data, tx)
        tx.update(import_id=batch_id, source_row=number,
                  note=f'Restored from original statement: {batch.get("filename", "PDF")}, page {tx.get("source_page", "?")}, row {number}.')
        added.append(tx)
    data['transactions'].extend(added)
    batch.setdefault('restorations', []).append(dict(at=datetime.now(timezone.utc).isoformat(),
        rows=selected, transaction_ids=[t['id'] for t in added]))
    # Keep original count/excluded_count as the historical import decision.
    # Restoration provenance is separate and disappears with an explicit batch undo.
    m.audit(data, 'statement_rows_restored', batch_id)
    return dict(restored=len(added), ids=[t['id'] for t in added], rows=selected)
