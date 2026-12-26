"""Validated, revision-bound snapshots. A position never creates an activity entry."""
import csv
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import io
import re

from flask import jsonify
from . import model, valuations

HEADERS = {
    'lots': ['symbol', 'description', 'asset_type', 'opened', 'quantity', 'basis', 'price'],
    'history': ['date', 'value'],
    'performance': ['date', 'value'],
}


def numeric(text, places=2):
    if not re.fullmatch(r'[0-9]{1,10}(?:[.][0-9]{1,' + str(places) + '})?', text):
        raise ValueError('Use positive decimal numbers without separators or currency symbols.')
    return Decimal(text)


def cents(value):
    return value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)


def snapshot(rows, day, role):
    books = {}
    assets = {}
    for line, fields in enumerate(rows, 2):
        symbol, description, asset_type, opened, qty, basis, price = fields
        symbol = symbol.upper()
        if not re.fullmatch('[A-Z][A-Z0-9.-]{0,15}', symbol) or not 1 <= len(description) <= 180:
            raise ValueError(f'Check the symbol and description on row {line}.')
        if asset_type not in ('Equity', 'ETF', 'Mutual Fund', 'Partnership'):
            raise ValueError(f'Check the asset type on row {line}.')
        if model.day(opened) > day or opened < '1900-01-01':
            raise ValueError(f'Check the acquisition date on row {line}.')
        q, cost, px = numeric(qty, 6), numeric(basis), numeric(price, 6)
        if q <= 0 or px <= 0:
            raise ValueError(f'Quantity and price must be positive on row {line}.')
        if assets.setdefault(symbol, (description, asset_type, px)) != (description, asset_type, px):
            raise ValueError(f'Inconsistent position details on row {line}.')
        records = books.setdefault(symbol, dict(records=[], filename='the uploaded CSV'))['records']
        value = cents(q * px)
        records.append(dict(line=line, opened=opened, qty=qty, unit=format(cost/q, '.6f'),
                            basis=model.money(cost), value=model.money(value), gain=model.money(value-cost),
                            term='Open'))
    securities = []
    total = Decimal(0)
    for symbol, book in books.items():
        description, kind, px = assets[symbol]
        quantity = sum(Decimal(x['qty']) for x in book['records'])
        if quantity >= 10**12:
            raise ValueError('Total share count exceeds planner limits.')
        cost = sum(Decimal(x['basis']) for x in book['records'])
        value = cents(quantity * px)
        total += value
        book.update(quantity=format(quantity, 'f'), basis=model.money(cost))
        securities.append(dict(symbol=symbol, description=description, asset_type=kind,
                               quantity=book['quantity'], price=format(px, 'f'), basis=book['basis'],
                               value=model.money(value), gain=model.money(value-cost)))
    report = dict(role=role, date=day, start=day, open=books, forms=[], closed=[], openOnly=True)
    return dict(date=day, total=model.money(total), securities=securities, taxReport=report, source='Lot CSV')


def prepare(data, values):
    account = model.account(data, values.get('account_id'))
    if (account.get('archived') or account.get('hidden') or account['type'] != 'asset'
            or account['currency'] != 'USD' or account.get('bank_type') not in ('ira', 'brokerage')):
        raise ValueError('Choose a visible USD investment account.')
    kind = model.choice(values.get('format'), tuple(HEADERS))
    text = values.get('csv')
    if not isinstance(text, str) or len(text.encode()) > 1024 * 1024 or '\x00' in text:
        raise ValueError('Use a UTF-8 file of at most 1 MiB.')
    try:
        reader = csv.reader(io.StringIO(text.lstrip('\ufeff'), newline=''), strict=True)
        if next(reader, []) != HEADERS[kind]:
            raise ValueError('Expected header ' + ','.join(HEADERS[kind]))
        rows = []
        for row in reader:
            if not row:
                continue
            if len(rows) >= 5000 or len(row) != len(HEADERS[kind]):
                raise ValueError('Check the columns and limit the file to 5,000 records.')
            rows.append([f.strip() for f in row])
    except csv.Error:
        raise ValueError('Check the CSV formatting.') from None
    if not rows:
        raise ValueError('No records found.')
    now = datetime.now(timezone.utc)
    account_id = account['id']
    batch = dict(id=model.uid(), account_id=account_id, source_type=kind, count=0, undone=False,
                 at=now.isoformat(), filename=kind.title()+' CSV', digest=sha256(text.encode()).hexdigest())
    if kind == 'lots':
        day = model.day(values.get('date'))
        if day > now.astimezone(valuations.EASTERN).date().isoformat():
            raise ValueError('Use an as-of date through today.')
        role = 'taxable' if account['bank_type'] == 'brokerage' else 'roth'
        if role == 'roth' and values.get('roth') is not True:
            raise ValueError('Confirm this IRA is a Roth before using the Roth planner.')
        previous = [b for b in data['imports'] if b['account_id'] == account_id and not b.get('undone') and b.get('positions')]
        if any(b['positions']['date'] == day for b in previous):
            raise ValueError('A snapshot for this day exists. Undo that import before replacing it.')
        batch['positions'] = snapshot(rows, day, role)
        return batch, [], dict(count=len(rows), symbols=len(batch['positions']['securities']),
                               total=batch['positions']['total'], repeated=len(rows)-len(set(map(tuple, rows))))
    if len({r[0] for r in rows}) != len(rows):
        raise ValueError('Use one value per date.')
    readings = [(account_id, model.day(on), int(numeric(v)*100)) for on,v in rows]
    candidate = dict(data, balances=list(data['balances']), audit=[])
    save = valuations.add_history if kind == 'history' else valuations.add_closes
    if not save(candidate, readings, now):
        raise ValueError('All these observations are already recorded.')
    pending = [dict(b, import_id=batch['id']) for b in candidate['balances'][len(data['balances']):]]
    return batch, pending, dict(count=len(pending), skipped=len(readings)-len(pending))


def register(app, vault, mutate, body):
    @app.post('/api/investments/check')
    def check_investments():
        data = vault.report_snapshot()
        _, _, proposal = prepare(data, body())
        return jsonify(revision=data['revision'], **proposal)

    @app.post('/api/investments/save')
    def save_investments():
        values = body()
        def change(data):
            if values.get('preview_revision') != data['revision']:
                raise ValueError('Check this file against the current workspace first.')
            batch, pending, proposal = prepare(data, values)
            data['imports'].append(batch)
            data['balances'].extend(pending)
            model.audit(data, 'investment_snapshot_saved', batch['id'])
            return proposal
        return mutate(change)
