"""Preserve the verified Schwab-style eight-column cash activity export."""
import csv
import io
import re
from datetime import datetime
from decimal import Decimal
from . import model as m


COLUMNS = {'Date','Action','Symbol','Description','Quantity','Price','Fees & Comm','Amount'}
OUTFLOWS = {'Buy', 'Reinvest Shares', 'Foreign Tax Paid', 'ADR Mgmt Fee'}
INFLOWS = {'Sell', 'Cash Dividend', 'Qualified Dividend', 'Non-Qualified Div', 'Reinvest Dividend', 'Bank Interest',
           'Pr Yr Non Qual Div', 'Pr Yr Non-Qual Div', 'Long Term Cap Gain Reinvest', 'Cash In Lieu',
           'Short Term Cap Gain Reinvest', 'Long Term Cap Gain', 'Cash Merger', 'Qual Div Reinvest', 'ADR Mgmt Fee Adj'}
NONCASH = {'Stock Split', 'Reverse Split', 'Name Change', 'Stock Merger', 'Cash Merger Adj'}


def activity_content(parsed):
    # Retain the original file for provenance. Only normalize the ledger projection.
    delimiter = parsed.get('delimiter', ',')
    fields, rows = m.load_csv(parsed['content'], delimiter)
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fields, delimiter=delimiter)
    writer.writeheader()
    for number, row in enumerate(rows, 2):
        row['Date'] = row['Date'].partition(' as of ')[0]
        if not row['Amount'].strip():
            action = row['Action'].strip()
            zero_sale = (action == 'Sell' and precise(row['Price']) in ('0','0.00')
                         and not row['Fees & Comm'].strip())
            in_kind = (action == 'Security Transfer' and not row['Price'].strip()
                       and not row['Fees & Comm'].strip())
            if not ((action in NONCASH or zero_sale or in_kind) and row['Symbol'].strip() and
                    Decimal(precise(row['Quantity']) or '0') != 0):
                raise ValueError(f'Missing cash amount on CSV row {number}.')
            row['Amount'] = '0.00'
        writer.writerow(row)
    return out.getvalue()


def recognizes(parsed):
    return set(parsed.get('columns', ())) == COLUMNS


def eligible(account):
    return account['currency'] == 'USD' and account['type'] == 'asset' and account.get('bank_type') in ('brokerage','ira')


def destination(data, resolution):
    if resolution.get('needs_account'):
        resolution['account_ids'] = [aid for aid in resolution['account_ids'] if eligible(m.account(data, aid))]
        resolution['message'] += ' Select the matching USD Investment / Brokerage or IRA account.'
    elif not eligible(m.account(data, resolution['account_id'])):
        raise ValueError('This is brokerage activity. Select the matching USD Investment / Brokerage or IRA account.')
    return resolution


def precise(value):
    text = value.strip().replace(',', '')
    if not text:
        return ''
    text = re.sub(r'^\$\s*', '', text)
    if not re.fullmatch(r'[+-]?\d+(?:\.\d{1,12})?', text):
        raise ValueError('Invalid quantity or price.')
    number = Decimal(text)
    if abs(number) > Decimal('1000000000000'):
        raise ValueError('Quantity or price is outside the supported range.')
    return format(number, 'f')


def enrich(data, values, parsed, item):
    destination(data, dict(account_id=item['account_id']))
    if values.get('reverse_sign') is True or values.get('amount_mode', 'signed') != 'signed':
        raise ValueError('Brokerage activity already contains signed net amounts. Use One signed amount without reversing signs.')
    mapping = values.get('mapping', {})
    if any(mapping.get(k) != v for k,v in (('date','Date'),('description','Description'),('amount','Amount'))):
        raise ValueError('For this brokerage export, map Date, Description and Amount to the columns with those names.')
    _, source = m.load_csv(parsed['content'], parsed.get('delimiter', ','))
    for tx, row in zip(item['rows'], source):
        try:
            action = m.text(row['Action'], 100)
            symbol = row['Symbol'].strip()
            if len(symbol) > 100:
                raise ValueError('Symbol is too long.')
            fees = m.parse_amount(row['Fees & Comm']) if row['Fees & Comm'].strip() else None
            tx['brokerage'] = dict(action=action, symbol=symbol, quantity=precise(row['Quantity']),
                                   price=precise(row['Price']), fees=m.money(fees) if fees is not None else '')
            _, separator, effective = row['Date'].partition(' as of ')
            if separator:
                tx['brokerage']['effective_date'] = datetime.strptime(effective.strip(), '%m/%d/%Y').date().isoformat()
            if not row['Amount'].strip():
                tx['brokerage']['noncash'] = True
        except ValueError as error:
            raise ValueError(f'Check brokerage details on CSV row {tx["row"]}: {error}') from None
        amount = Decimal(tx['amount'])
        known = (action in OUTFLOWS and amount <= 0) or (action in INFLOWS and amount >= 0)
        in_kind = action == 'Security Transfer' and tx['brokerage'].get('noncash')
        if known or in_kind or (action in NONCASH and not amount):
            tx.update(kind='investment', category='Investments', reviewed=True,
                      classification_source='Brokerage activity action')
        else:
            tx.update(kind='unresolved', reviewed=False,
                      classification_issue='Review this brokerage action and cash movement.')
    # Amount is the exported net cash movement; never subtract Fees & Comm again.
    return item
