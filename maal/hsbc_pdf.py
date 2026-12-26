"""Strict HSBC Premier USA checking statement reader; documents are data only.

Only the verified text-based layout is supported. Every row must reconcile with
its running balance AND the statement's independently printed summary totals.
An unfamiliar layout fails the entire preview; it never yields a partial import.
"""
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from . import model as m

MAX_BYTES = 2 * 1024 * 1024
MAX_PAGES = 20
PARSER_LOCK = threading.Lock()
NUMBER = r"\$?-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}"
PAIR = re.compile(rf"(?P<amount>{NUMBER})\s{{2,}}(?P<balance>{NUMBER})\s*$")
SINGLE = re.compile(rf"(?P<balance>{NUMBER})\s*$")
DATE = re.compile(r"\d{2}/\d{2}/\d{2}")


def amount(value):
    return Decimal(m.money(value.replace('$', '').replace(',', '')))


def date(value):
    try:
        result = datetime.strptime(value, '%m/%d/%y').date()
    except ValueError:
        raise ValueError('Unrecognized statement date.') from None
    if not 2000 <= result.year <= 2068:
        raise ValueError('Unsupported statement year.')
    return result.isoformat()


def parse_pages(pages):
    if not pages or len(pages) > MAX_PAGES or any(not p.strip() for p in pages):
        raise ValueError('Use the original text-based HSBC PDF; scanned or empty pages are unsupported.')
    text = '\n'.join(pages)
    if 'HSBC PREMIER' not in text or 'HSBC Bank USA' not in text:
        raise ValueError('Only HSBC Premier USA checking statements are supported here.')
    # Page completeness matters even when omitted transactions would net to zero.
    for n, page in enumerate(pages, 1):
        numbers = re.findall(r'Page\s+(\d+)\s+of\s+(\d+)', page, re.I)
        if numbers != [(str(n), str(len(pages)))]:
            raise ValueError('Statement pages are missing, repeated, or out of order.')
    accounts = set(re.findall(r'ACCOUNT NUMBER\s+([\d-]+)', text))
    periods = set(re.findall(r'STATEMENT PERIOD\s+(\d{2}/\d{2}/\d{2})\s+TO\s+(\d{2}/\d{2}/\d{2})', text))
    if len(accounts) != 1 or len(periods) != 1:
        raise ValueError('Upload a complete statement for one checking account and one period.')
    number = re.sub(r'\D', '', accounts.pop())
    if len(number) < 6:
        raise ValueError('Cannot verify the statement account.')
    start, end = map(date, periods.pop())
    if start > end or (datetime.fromisoformat(end)-datetime.fromisoformat(start)).days > 62:
        raise ValueError('Unsupported statement period.')
    summary = {}
    for key, title in [('opening', 'BEGINNING BALANCE'), ('credits', 'DEPOSITS & OTHER ADDITIONS'),
                       ('debits', 'WITHDRAWALS & OTHER SUBTRACTIONS'), ('closing', 'ENDING BALANCE')]:
        matches = re.findall(rf'^\s*{re.escape(title)}\s+({NUMBER})\s*$', text, re.M)
        if len(matches) != 1:
            raise ValueError('Cannot read a unique checking statement summary.')
        summary[key] = amount(matches[0])
    rows, begun, closed = [], False, False
    running, current_date = summary['opening'], start
    credits = debits = Decimal('0')
    for page_number, page in enumerate(pages, 1):
        active = False
        for line in page.splitlines():
            if re.search(r'POSTED\s+DESCRIPTION OF TRANSACTIONS\s+ADDITIONS\s+SUBTRACTIONS\s+BALANCE', line):
                if closed:
                    raise ValueError('Unexpected additional transaction table.')
                active = True
                description_column = line.index('DESCRIPTION')
                numeric_column = line.index('ADDITIONS') - 12
                continue
            if not active or not line.strip():
                continue
            if re.fullmatch(r'\s*(?:CONTINUED ON NEXT PAGE|Page\s+\d+\s+of\s+\d+)\s*', line, re.I):
                active = False
                continue
            date_text = line[:description_column].strip()
            if date_text:
                if not DATE.fullmatch(date_text):
                    raise ValueError('Unrecognized transaction row; no records were imported.')
                row_date = date(date_text)
                if not current_date <= row_date <= end:
                    raise ValueError('Transaction dates do not match the statement period/order.')
                current_date = row_date
            body = line[description_column:].strip()
            if body.startswith(('BEGINNING BALANCE', 'ENDING BALANCE')):
                match = SINGLE.search(line)
                if not match or match.start() < numeric_column:
                    raise ValueError('Cannot read the table balance.')
                if body.startswith('BEGINNING BALANCE'):
                    if begun or rows or current_date != start or amount(match['balance']) != running:
                        raise ValueError('Opening balance does not reconcile.')
                    begun = True
                else:
                    if not begun or current_date != end or amount(match['balance']) != running:
                        raise ValueError('Closing balance does not reconcile.')
                    closed, active = True, False
                continue
            pair = PAIR.search(line)
            if pair and pair.start() >= numeric_column:
                if not begun:
                    raise ValueError('Missing opening balance row.')
                printed = amount(pair['amount'])
                balance = amount(pair['balance'])
                delta = balance - running
                if printed <= 0 or abs(delta) != printed:
                    raise ValueError('A transaction amount does not reconcile with its running balance.')
                description = line[description_column:pair.start()].strip()
                if not description:
                    raise ValueError('Missing transaction description.')
                rows.append(dict(date=current_date, description=description, amount=m.fmt(delta), source_page=page_number))
                running = balance
                credits += max(delta, Decimal('0'))
                debits -= min(delta, Decimal('0'))
            else:
                # Only indented text can continue a description. Unparsed numeric
                # columns or dated rows must not disappear into a description.
                if date_text or not rows or line[numeric_column:].strip():
                    raise ValueError('An unrecognized transaction line prevents a complete import.')
                rows[-1]['description'] += ' ' + body
            if len(rows) > 5000 or (rows and len(rows[-1]['description']) > 500):
                raise ValueError('Statement exceeds the supported transaction or description limit.')
    if not begun or not closed:
        raise ValueError('Missing complete transaction table and closing balance.')
    if (running != summary['closing'] or credits != summary['credits'] or debits != summary['debits']
            or summary['opening'] + credits - debits != summary['closing']):
        raise ValueError('Statement totals do not reconcile; no records were imported.')
    return dict(rows=rows, statement=dict(start=start, end=end, last4=number[-4:],
                account_fingerprint=hashlib.sha256(('hsbc-usa:' + number).encode()).hexdigest(),
                pages=len(pages), **{k: m.fmt(v) for k, v in summary.items()}))


def intentional_blank_page(page):
    """Recognize Schwab's text-only closing sheet, including inherited form fonts.

    Some older downloads omit Form resources. pypdf's plain reader can read them
    after resolving the page resources; its layout reader still drops this text.
    Never use this fallback to read financial tables or skip painted images.
    """
    from pypdf.generic import ContentStream, NameObject
    if page.get('/Annots'):
        return False
    def inspect(stream, resources, depth=0):
        if depth > 8 or len(stream.get_data()) > MAX_BYTES:
            return False
        for operands, operator in ContentStream(stream, page.pdf).operations:
            if operator == b'INLINE IMAGE':
                return False
            if operator != b'Do':
                continue
            obj = resources.get('/XObject', {}).get(operands[0])
            if obj is None:
                return False
            obj = obj.get_object()
            if obj.get('/Subtype') != '/Form':
                return False
            if not obj.get('/Resources'):
                obj[NameObject('/Resources')] = resources
            if not inspect(obj, obj['/Resources'], depth + 1):
                return False
        return True
    if not inspect(page.get_contents(), page['/Resources']):
        return False
    return ' '.join(page.extract_text().split()) == 'This page intentionally left blank.'


def extract(raw):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(raw.lstrip()))
    if reader.is_encrypted:
        raise ValueError('Password-protected statements are unsupported. Use an unlocked bank download.')
    if not 1 <= len(reader.pages) <= MAX_PAGES:
        raise ValueError('Use one complete statement of at most 20 pages.')
    source_pages = list(reader.pages)
    # Some bank downloads append a genuinely blank PDF sheet after "Page N of N".
    # Never skip content streams, annotations, or blank sheets inside the statement.
    while len(source_pages) > 1 and source_pages[-1].get_contents() is None and not source_pages[-1].get('/Annots'):
        source_pages.pop()
    pages = []
    for page_number, page in enumerate(source_pages, 1):
        contents = page.get_contents()
        if contents is None or len(contents.get_data()) > MAX_BYTES:
            raise ValueError('Scanned, empty, or unusually complex PDF pages are unsupported.')
        text = page.extract_text(extraction_mode='layout')
        if (not text.strip() and page_number == len(source_pages)
                and any('schwab.com' in p.lower() for p in pages)
                and intentional_blank_page(page)):
            text = 'This page intentionally left blank.'
        if len(text) > MAX_BYTES // MAX_PAGES:
            raise ValueError('PDF page text exceeds the supported size.')
        if not text.strip():
            raise ValueError('A blank or scanned statement page cannot be verified.')
        pages.append(text)
    if any("schwab.com" in p.lower() for p in pages):
        from .schwab_pdf import parse_pages as parse_schwab
        return parse_schwab(pages)
    return parse_pages(pages)


def parse_isolated(raw):
    if not PARSER_LOCK.acquire(blocking=False):
        raise ValueError('Another PDF is being read. Try again in a moment.')
    try:
        # No original PDF or extracted text is written to disk. The subprocess has
        # no bank/vault environment variables and cannot execute PDF attachments.
        env = {k: v for k, v in os.environ.items() if k in
               ('SYSTEMROOT', 'WINDIR', 'PATH', 'LANG', 'LC_ALL', 'TEMP', 'TMP')}
        result = subprocess.run([sys.executable, '-m', 'maal.pdf_worker'], input=raw,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                cwd=Path(__file__).resolve().parent.parent, env=env, timeout=20,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode or len(result.stdout) > MAX_BYTES:
            raise ValueError('PDF could not be read within the supported resource limits.')
        value = json.loads(result.stdout)
        if 'error' in value:
            raise ValueError(value['error'])
        return value
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        raise ValueError('PDF could not be read within the supported resource limits.') from None
    finally:
        PARSER_LOCK.release()


PDF_SOURCES = ('hsbc_pdf', 'schwab_pdf', 'schwab_checking_pdf')


class AccountChoiceRequired(ValueError):
    def __init__(self, statement, candidates):
        super().__init__('Choose the account for this statement. No unique saved account link was found.')
        # Do not expose full account numbers or their stable fingerprints.
        self.details = dict(needs_account=True, message=str(self), account_ids=candidates,
                            statement={k: statement[k] for k in ('institution', 'account_type', 'last4', 'start', 'end') if k in statement})


def linked_fingerprints(link):
    fingerprint = link.get('statement', {}).get('account_fingerprint')
    return [fingerprint] if fingerprint else link.get('account_identity', {}).get('pdf_fingerprints', [])


def resolve_account(data, values, statement, source_type, links):
    if values.get('account_id'):
        return m.account(data, values['account_id']), 'selected'
    fingerprint = statement['account_fingerprint']
    matches = {b['account_id'] for b in links if fingerprint in linked_fingerprints(b)}
    expected_type = 'ira' if source_type == 'schwab_pdf' else 'checking'
    candidates = [a['id'] for a in data['accounts'] if a['currency'] == 'USD' and a['type'] == 'asset'
                  and a.get('bank_type') == expected_type
                  and not any(b['account_id'] == a['id'] and fingerprint not in linked_fingerprints(b) for b in links)]
    if len(matches) == 1 and next(iter(matches)) in candidates:
        return m.account(data, next(iter(matches))), 'statement_link'
    # Bank name, owner name and last four digits alone cannot identify an account.
    raise AccountChoiceRequired(statement, candidates)


def preview_import(data, values, batch_items=()):
    encoded = values.get('content')
    if not isinstance(encoded, str) or len(encoded) > (MAX_BYTES + 2) // 3 * 4:
        raise ValueError('Upload a PDF of at most 2 MiB.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError('Invalid PDF upload.') from None
    if len(raw) > MAX_BYTES or not raw.lstrip().startswith(b'%PDF-'):
        raise ValueError('Upload an original PDF of at most 2 MiB.')
    digest = hashlib.sha256(raw).hexdigest()
    previous = [b for b in data['imports'] if not b['undone']]
    if any(b['digest'] == digest for b in previous):
        raise ValueError('This file was already imported. Undo its batch first if it needs replacing.')
    parsed = parse_isolated(raw)
    statement = parsed['statement']
    source_type = parsed.get('source_type', 'hsbc_pdf')
    links = [b for b in previous + list(batch_items) if b.get('source_type') in PDF_SOURCES or b.get('account_identity')]
    account, account_match = resolve_account(data, values, statement, source_type, links)
    if account['currency'] != 'USD' or account['type'] != 'asset':
        raise ValueError('Select the matching asset account for this statement.')
    if source_type == 'schwab_pdf' and account.get('bank_type') != 'ira':
        raise ValueError('Select the matching Investment / IRA account for this Schwab Roth statement.')
    if source_type == 'schwab_checking_pdf' and account.get('bank_type') != 'checking':
        raise ValueError('Select the matching Checking account for this Schwab bank statement.')
    for batch in links:
        same_bank_account = statement['account_fingerprint'] in linked_fingerprints(batch)
        same_maal_account = batch['account_id'] == account['id']
        if same_bank_account != same_maal_account:
            raise ValueError('This statement account does not match the previous PDF-to-account mapping.')
    existing = {(t['date'], m.money(t['amount'])) for t in data['transactions'] if t['account_id'] == account['id']}
    rows = []
    for i, row in enumerate(parsed['rows']):
        tx = m.transaction(dict(row, account_id=account['id']), data)
        key = (tx['date'], tx['amount'])
        tx.update(row=i + 1, source_page=row['source_page'], possible_duplicate=key in existing)
        tx.update({k:row[k] for k in ('trade_date','action','quantity','price','charges') if k in row})
        rows.append(tx)
        existing.add(key)
    return dict(id=m.uid(), account_id=account['id'], digest=digest, rows=rows,
                revision=data['revision'], source_type=source_type, statement=statement, account_match=account_match)
