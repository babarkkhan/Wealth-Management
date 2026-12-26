"""Schwab Investor Checking: verify pages, gross totals and every running balance."""
import hashlib
import re
from datetime import datetime
from decimal import Decimal

from . import model as m
from .schwab_pdf import decimal, MONEY

AMOUNT = rf'\(?\$?{MONEY}\)?'
MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December)'
FULL_DATE = rf'{MONTH}\s+\d{{1,2}},\s*\d{{4}}'


def iso(value):
    return datetime.strptime(' '.join(value.replace(',', ', ').split()), '%B %d, %Y').date().isoformat()


def parse_pages(pages):
    text = '\n'.join(pages)
    if not pages or not re.search(r'(?:High Yield )?Investor Checking', text) or 'schwab.com' not in text.lower():
        raise ValueError('Use a complete text-based Schwab Investor Checking statement.')
    periods, numbers = set(), set()
    for i, page in enumerate(pages, 1):
        if re.findall(r'Page\s+(\d+)\s+of\s+(\d+)', page) != [(str(i), str(len(pages)))]:
            raise ValueError('Schwab checking pages are missing, repeated or out of order.')
        header = '\n'.join(page.splitlines()[:7])
        accounts = set(re.findall(r'\b\d{8,16}\b', header))
        dates = re.findall(FULL_DATE, header)
        compact = re.findall(rf'({MONTH})\s+(\d{{1,2}})-(\d{{1,2}}),\s*(\d{{4}})', header)
        if len(accounts) != 1 or 'Account Number' not in header or 'Statement Period' not in header:
            raise ValueError('Cannot verify the Schwab checking account on every page.')
        if len(dates) == 2 and not compact:
            period = tuple(map(iso, dates))
        elif not dates and len(compact) == 1:
            month, start, end, year = compact[0]
            period = (iso(f'{month} {start}, {year}'), iso(f'{month} {end}, {year}'))
        else:
            raise ValueError('Cannot verify the Schwab checking period on every page.')
        numbers.update(accounts); periods.add(period)
    if len(numbers) != 1 or len(periods) != 1:
        raise ValueError('Schwab checking account or period changes between pages.')
    number = numbers.pop(); start, end = periods.pop()
    if not 0 <= (datetime.fromisoformat(end)-datetime.fromisoformat(start)).days <= 62:
        raise ValueError('Unsupported Schwab checking statement period.')
    if any(n != number for n in re.findall(r'Account Number:\s*(\d+)', text)):
        raise ValueError('Schwab checking account headers disagree.')
    summary = {}
    for key, label in [('opening', 'Beginning Balance'), ('deposits', 'Deposits and Credits'),
                       ('interest', 'Interest Paid'), ('withdrawals', 'Withdrawals and Other Debits'),
                       ('fees', 'Other Fees'), ('closing', 'Ending Balance')]:
        hits = re.findall(rf'^\s*{label}\s+({AMOUNT})\s*$', text, re.M)
        if len(hits) != 1:
            raise ValueError('Cannot read the unique Schwab checking '+label+'.')
        summary[key] = decimal(hits[0])
    if summary['deposits'] < 0 or summary['interest'] < 0 or summary['withdrawals'] > 0 or summary['fees'] > 0:
        raise ValueError('Schwab checking summary signs are inconsistent.')
    if sum(summary[k] for k in ('opening','deposits','interest','withdrawals','fees')) != summary['closing']:
        raise ValueError('Schwab checking summary does not reconcile.')
    rows = []; running = summary['opening']; current_date = start
    begun = closed = False; credits = debits = interest = Decimal(0)
    for page_no, page in enumerate(pages, 1):
        active = False; columns = None
        for line in page.splitlines():
            if re.search(r'Posted\s+Description\s+Debits\s+Credits\s+Balance', line):
                if closed:
                    raise ValueError('Unexpected Schwab activity after the closing balance.')
                active = True
                columns = {k:line.index(label)+len(label) for k,label in
                           [('debit','Debits'),('credit','Credits'),('balance','Balance')]}
                desc_start = line.index('Description')
                numeric_start = columns['debit']-20
                continue
            if not active or not line.strip():
                continue
            if re.fullmatch(r'\s*(?:(?:©|\ufffd)\s+\d{4}\s+Charles Schwab Bank[^\n]*?\s+)?Page\s+\d+\s+of\s+\d+\s*', line):
                active = False; continue
            date_text = line[:desc_start].strip()
            if date_text:
                if not re.fullmatch(r'\d{2}/\d{2}', date_text):
                    raise ValueError('Unrecognized Schwab checking activity row.')
                choices = []
                for year in range(int(start[:4]), int(end[:4])+1):
                    try: day = datetime.strptime(f'{date_text}/{year}', '%m/%d/%Y').date().isoformat()
                    except ValueError: continue
                    if start <= day <= end: choices.append(day)
                if len(choices) != 1 or choices[0] < current_date:
                    raise ValueError('Schwab checking activity dates are out of order or outside the period.')
                current_date = choices[0]
                numeric = line[numeric_start:]
                matches = list(re.finditer(AMOUNT, numeric))
                if not matches or re.sub(AMOUNT, '', numeric).strip():
                    raise ValueError('Unrecognized Schwab checking amount columns.')
                values = {}
                for match in matches:
                    position = numeric_start+match.end()
                    key = min(columns, key=lambda k:abs(columns[k]-position))
                    if key in values or abs(columns[key]-position) > 10:
                        raise ValueError('Ambiguous Schwab checking amount columns.')
                    values[key] = decimal(match.group())
                description = ' '.join(line[desc_start:numeric_start].split())
                if description in ('Beginning Balance', 'Ending Balance'):
                    if set(values) != {'balance'} or values['balance'] != running:
                        raise ValueError('Schwab checking table balance does not reconcile.')
                    if description == 'Beginning Balance':
                        if begun or rows or current_date != start:
                            raise ValueError('Invalid Schwab checking opening balance row.')
                        begun = True
                    else:
                        if not begun or current_date != end or running != summary['closing']:
                            raise ValueError('Schwab checking closing balance does not reconcile.')
                        closed = True; active = False
                    continue
                if not begun or not description or set(values) not in ({'debit','balance'}, {'credit','balance'}):
                    raise ValueError('A Schwab checking row needs one debit/credit and its running balance.')
                key = 'debit' if 'debit' in values else 'credit'
                if values[key] <= 0:
                    raise ValueError('Schwab checking debit/credit amounts must be positive magnitudes.')
                amount = -values[key] if key == 'debit' else values[key]
                running += amount
                if running != values['balance']:
                    raise ValueError('Schwab checking transaction running balance does not reconcile.')
                if key == 'credit': credits += amount
                else: debits -= amount
                kind, category = 'unresolved', 'Uncategorized'
                if description == 'Interest Paid' and amount > 0:
                    interest += amount; kind, category = 'income', 'Other income'
                elif re.fullmatch(r'Funds Transfer (?:to|from) Brokerage -\d+', description):
                    kind, category = 'transfer', 'Transfers'
                rows.append(dict(date=current_date, description=description, amount=m.fmt(amount),
                                 kind=kind, category=category, source_page=page_no))
            else:
                # Preserve bank/recipient/reference continuations, never infer their category.
                if not rows or line[numeric_start:].strip():
                    raise ValueError('Unrecognized Schwab checking description continuation.')
                continuation = ' '.join(line[desc_start:numeric_start].split())
                if not continuation:
                    raise ValueError('Empty Schwab checking description continuation.')
                rows[-1]['description'] += ' '+continuation
    if not begun or not closed or credits != summary['deposits']+summary['interest'] or debits != -summary['withdrawals']-summary['fees'] or interest != summary['interest']:
        raise ValueError('Schwab checking activity does not reconcile to gross credits, debits and interest.')
    return dict(source_type='schwab_checking_pdf', rows=rows, statement=dict(
        institution='Schwab', account_type='Investor Checking', start=start, end=end, last4=number[-4:],
        account_fingerprint=hashlib.sha256(('schwab-bank:'+number).encode()).hexdigest(), pages=len(pages),
        credits=m.fmt(credits), debits=m.fmt(debits), **{k:m.fmt(v) for k,v in summary.items()}))
