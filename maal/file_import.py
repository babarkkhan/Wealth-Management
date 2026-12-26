"""Bounded spreadsheet readers. Values only; no macro execution or external I/O."""
import base64
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime, date
from pathlib import Path
from . import model as m
from . import hsbc_pdf, file_accounts, brokerage_csv
from .duplicates import Index, annotate_import

TYPES = ('.pdf', '.csv', '.tsv', '.xlsx', '.xls')


def reject_tax_export(records):
    tax_year = any(len(row) >= 2 and row[0].strip().casefold() == 'tax year'
                   and re.fullmatch(r'\d{4}', row[1].strip()) for row in records[:50])
    tax_section = any(row and re.fullmatch(r'form\s*1099[\s-]*(?:div|b|int|oid|misc)', row[0].strip(), re.I)
                      and not any(cell.strip() for cell in row[1:]) for row in records)
    if tax_year and tax_section:
        raise ValueError('This is a 1099 tax export, not transaction history. Keep it for tax records; '
                         'Maal does not import tax-form totals or tax-sale details into the ledger. '
                         'For Schwab, use Accounts > History > Transactions and export the activity as CSV.')


def decode(values):
    name = m.text(values.get('name'), 200)
    suffix = Path(name).suffix.lower()
    if suffix not in TYPES:
        raise ValueError('Choose PDF, CSV, TSV, XLSX or XLS files.')
    encoded = values.get('content')
    if not isinstance(encoded, str) or len(encoded) > 2800000:
        raise ValueError('Each file must be at most 2 MiB.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError('Invalid file upload.') from None
    if len(raw) > hsbc_pdf.MAX_BYTES:
        raise ValueError('Each file must be at most 2 MiB.')
    return raw, suffix


def cell_text(value):
    if value is None:
        return ''
    if isinstance(value, (date, datetime)):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, bool):
        raise ValueError('Boolean cells are not supported in a transaction table.')
    if isinstance(value, float):
        return format(value, '.15g')
    return str(value)


def spreadsheet(raw, suffix, sheet_name, header_row):
    if type(header_row) is not int or not 1 <= header_row <= 50:
        raise ValueError('Choose a header row between 1 and 50.')
    preamble, unsafe_columns = [], set()
    if suffix == '.xlsx':
        from openpyxl import load_workbook
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if len(archive.infolist()) > 1000 or sum(i.file_size for i in archive.infolist()) > 20*1024*1024:
                raise ValueError('Workbook expands beyond the supported size.')
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            names = book.sheetnames
            if not names or len(names) > 20:
                raise ValueError('Use a workbook with at most 20 sheets.')
            if sheet_name is None:
                return {'sheets': names}
            if sheet_name not in names:
                raise ValueError('Choose a workbook sheet.')
            sheet = book[sheet_name]
            sheet.reset_dimensions()  # Do not trust a stale OOXML dimension marker.
            rows = []
            for i, cells in enumerate(sheet.iter_rows()):
                if i >= header_row+5000 or len(cells) > 60:
                    raise ValueError('Use at most 5,000 data rows and 60 columns per sheet.')
                if any(c.data_type in ('f', 'e') for c in cells):
                    raise ValueError('Formula/error cells require a values-only export before import.')
                text_row = [cell_text(c.value) for c in cells]
                for col, cell in enumerate(cells):
                    if cell.data_type == 'n' and isinstance(cell.value, (float, int)) and abs(cell.value) >= 10**15:
                        unsafe_columns.add(-1 if i < header_row-1 else col)
                if i < header_row-1:
                    preamble.append(text_row)
                else:
                    rows.append(text_row)
        finally:
            book.close()
    else:
        import xlrd
        book = xlrd.open_workbook(file_contents=raw, on_demand=True)
        try:
            names = book.sheet_names()
            if not names or len(names) > 20:
                raise ValueError('Use a workbook with at most 20 sheets.')
            if sheet_name is None:
                return {'sheets': names}
            if sheet_name not in names:
                raise ValueError('Choose a workbook sheet.')
            sheet = book.sheet_by_name(sheet_name)
            if sheet.nrows > header_row+5000 or sheet.ncols > 60:
                raise ValueError('Use at most 5,000 data rows and 60 columns per sheet.')
            rows = []
            for i in range(sheet.nrows):
                row = []
                for col, cell in enumerate(sheet.row(i)):
                    if cell.ctype in (xlrd.XL_CELL_ERROR, xlrd.XL_CELL_BOOLEAN):
                        raise ValueError('Error/boolean cells are unsupported in transaction tables.')
                    value = xlrd.xldate_as_datetime(cell.value, book.datemode) if cell.ctype == xlrd.XL_CELL_DATE else cell.value
                    if cell.ctype == xlrd.XL_CELL_NUMBER and abs(cell.value) >= 10**15:
                        unsafe_columns.add(-1 if i < header_row-1 else col)
                    row.append(cell_text(value))
                if i < header_row-1:
                    preamble.append(row)
                else:
                    rows.append(row)
        finally:
            book.release_resources()
    # Strip unused trailing columns, retaining blank cells inside the table.
    reject_tax_export(preamble + rows)
    width = max((max((i+1 for i, v in enumerate(r) if v.strip()), default=0) for r in rows), default=0)
    rows = [r[:width]+['']*max(0,width-len(r)) for r in rows]
    out = io.StringIO(newline=''); csv.writer(out).writerows(rows)
    content = out.getvalue()
    columns, source = m.load_csv(content)
    return dict(sheets=names, sheet=sheet_name, content=content, columns=columns, sample=source[:3], count=len(source), _account_details=file_accounts.evidence(preamble, columns, source, unsafe_columns))


def read_sheet(raw, suffix, sheet=None, header_row=1):
    if not hsbc_pdf.PARSER_LOCK.acquire(blocking=False):
        raise ValueError('Another document is being read. Try again shortly.')
    try:
        env = {k:v for k,v in os.environ.items() if k in ('SYSTEMROOT','WINDIR','PATH','LANG','LC_ALL','TEMP','TMP')}
        payload = json.dumps(dict(content=base64.b64encode(raw).decode(), suffix=suffix, sheet=sheet, header_row=header_row)).encode()
        result = subprocess.run([sys.executable, '-m', 'maal.sheet_worker'], input=payload, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=20, cwd=Path(__file__).resolve().parent.parent, env=env,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode or len(result.stdout) > 3*1024*1024:
            raise ValueError('Workbook exceeds parser resource limits.')
        value = json.loads(result.stdout)
        if 'error' in value:
            raise ValueError(value['error'])
        return value
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        raise ValueError('Workbook could not be read within resource limits.') from None
    finally:
        hsbc_pdf.PARSER_LOCK.release()


def inspect(values):
    raw, suffix = decode(values)
    if suffix == '.pdf':
        return dict(type='pdf')
    if suffix in ('.xlsx', '.xls'):
        return dict(type=suffix[1:], **read_sheet(raw, suffix, values.get('sheet'), values.get('header_row', 1)))
    encoding = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'
    try:
        content = raw.decode(encoding)
    except UnicodeError:
        raise ValueError('Export CSV as UTF-8 or Unicode (UTF-16).') from None
    delimiter = values.get('delimiter', '\t' if suffix == '.tsv' else ',')
    header = values.get('header_row', 1)
    if type(header) is not int or not 1 <= header <= 50:
        raise ValueError('Choose a header row between 1 and 50.')
    # Header offsets for CSV count parsed records, not physical lines inside quoted fields.
    records = []
    for record in csv.reader(io.StringIO(content), delimiter=m.choice(delimiter, (',',';','\t'))):
        if len(records) >= 5051 or len(record) > 60:
            raise ValueError('Use at most 5,000 data rows and 60 columns per file.')
        records.append(record)
    reject_tax_export(records)
    out = io.StringIO(newline=''); csv.writer(out, delimiter=delimiter).writerows(records[header-1:])
    content = out.getvalue()
    columns, rows = m.load_csv(content, delimiter)
    return dict(type=suffix[1:], content=content, columns=columns, sample=rows[:3], count=len(rows), delimiter=delimiter,
                _account_details=file_accounts.evidence(records[:header-1], columns, rows))


def preview(data, values, batch_items=()):
    raw, suffix = decode(values)
    if suffix == '.pdf':
        item = hsbc_pdf.preview_import(data, values, batch_items)
    else:
        parsed = inspect(values)
        if 'content' not in parsed:
            raise ValueError('Choose the transaction sheet first.')
        details = parsed['_account_details']
        resolution = file_accounts.resolve(data, details, '' if values.get('auto_account') is True else values.get('account_id'), batch_items)
        if brokerage_csv.recognizes(parsed):
            resolution = brokerage_csv.destination(data, resolution)
        if resolution.get('needs_account'):
            raise file_accounts.AccountChoiceRequired(resolution)
        content = brokerage_csv.activity_content(parsed) if brokerage_csv.recognizes(parsed) else parsed['content']
        item = m.preview_import(data, dict(values, account_id=resolution['account_id'], content=content, delimiter=parsed.get('delimiter', ',')))
        if brokerage_csv.recognizes(parsed):
            brokerage_csv.enrich(data, values, parsed, item)
        item['account_match'] = resolution['account_match']
        item['account_currency'] = details['currency']
        if details['identity']:
            item['account_identity'] = details['identity']
        # Identity includes sheet/header selection so separate sheets can be imported.
        item['digest'] = hashlib.sha256(raw + json.dumps([values.get('sheet'), values.get('header_row', 1)]).encode()).hexdigest()
        item['source_type'] = suffix[1:]
        item['sheet'] = values.get('sheet')
    item['filename'] = m.text(values.get('name'), 200)
    if any(b['digest']==item['digest'] and b['account_id']==item['account_id'] and not b['undone'] for b in data['imports']):
        raise ValueError('This file/sheet was already imported. Undo that batch before replacing it.')
    index = Index(data['transactions'])
    for row in item['rows']:
        annotate_import(row, index)
    return item


def inspect_account(data, values, batch_items=()):
    parsed = inspect(values)
    details = parsed.pop('_account_details', None)
    if details is not None:
        resolution = file_accounts.resolve(data, details, '' if values.get('auto_account') is True else values.get('account_id'), batch_items)
        if brokerage_csv.recognizes(parsed):
            resolution = brokerage_csv.destination(data, resolution)
        parsed.update(resolution)
    return parsed
