"""Verified text-based Schwab Roth statement layout; fail closed on new activity.

Cash activity enters the ledger once. Sweep repetitions and in-kind securities
never become cash transactions. Positions/noncash movements stay in the source
statement snapshot, not a tax-lot or performance engine.
"""
import hashlib
import re
from datetime import datetime
from decimal import Decimal
from . import model as m

NUM = r'-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d+'
MONEY = r'-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}'
TOKEN = rf'\(?\$?{NUM}\)?'


def decimal(value):
    value = value.strip().replace('$', '').replace(',', '').replace(' ', '')
    if value.startswith('(') and value.endswith(')'):
        value='-'+value[1:-1]
    if not re.fullmatch(r'-?\d+\.\d+', value):
        raise ValueError('Unrecognized Schwab numeric format.')
    return Decimal(value)


def parse_pages(pages):
    text = '\n'.join(pages)
    if re.search(r'^\s*(?:High Yield |Schwab Bank )?Investor Checking[^\n]*Account Number:', text, re.M) and 'schwab.com' in text.lower():
        from .schwab_checking_pdf import parse_pages as checking
        return checking(pages)
    if not pages or not re.search(r'Roth\s+Contributory\s+IRA', text) or 'schwab.com' not in text.lower():
        raise ValueError('This Schwab layout is not verified. Supported PDFs are Investor Checking and Roth Contributory IRA statements.')
    if not re.search(r'Statement\s+Period:', pages[0]):
        return parse_modern(pages)
    periods, numbers = set(), set()
    for i, page in enumerate(pages, 1):
        if re.findall(r'Page\s+(\d+)\s+of\s+(\d+)',page) != [(str(i),str(len(pages)))]:
            raise ValueError('Schwab statement pages are missing, repeated or out of order.')
        account = re.findall(r'Account\s+Number:\s*([\d-]+)',page)
        period = re.findall(r'Statement\s+Period:\s*(\w+\s+\d{1,2},\s*\d{4})\s+to\s+(\w+\s+\d{1,2},\s*\d{4})',page)
        if len(account)!=1 or len(period)!=1:
            raise ValueError('Cannot verify the Schwab account and period on every page.')
        numbers.add(account[0].replace('-',''))
        periods.add(tuple(datetime.strptime(' '.join(d.replace(',', ', ').split()),'%B %d, %Y').date().isoformat() for d in period[0]))
    if len(numbers)!=1 or len(periods)!=1:
        raise ValueError('Schwab statement account or period changes between pages.')
    number=numbers.pop();start,end=periods.pop()
    if len(number)<6 or not 0 <= (datetime.fromisoformat(end)-datetime.fromisoformat(start)).days <= 100:
        raise ValueError('Unsupported Schwab account or statement period.')
    def summary(label):
        pattern=r'\s+'.join(map(re.escape,label.split()))
        hits=re.findall(pattern+rf'\s+\$\s*(\(?{MONEY}\)?)(?!\d)',pages[0])
        if len(hits)!=1:raise ValueError('Cannot read the unique Schwab '+label+'.')
        return decimal(hits[0])
    opening=summary('Starting Account Value');closing=summary('Ending Account Value')
    cash=summary('Cash, Bank Sweep, and Money Market')
    long=summary('Total Investments Long');short=summary('Total Investments Short')
    flows=summary('Transactions & Income');reinvested=summary('Income Reinvested')
    change=summary('Change in Value of Investments')
    if short or reinvested:
        raise ValueError('Short positions or reinvestments require an additional verified Schwab layout; no partial import.')
    if opening+flows+reinvested+change!=closing or cash+long+short!=closing or summary('Total Account Value')!=closing:
        raise ValueError('Schwab account value summaries do not reconcile.')
    sweeps=re.findall(rf'^\s*BANK\s+SWEEP\s+[A-Z,]+\s+({MONEY})\s+({MONEY})\s*$',text,re.M)
    if len(sweeps)!=1:raise ValueError('Cannot verify the opening and closing Schwab cash balance.')
    cash_open,cash_end=map(decimal,sweeps[0])
    if cash_end!=cash:raise ValueError('Schwab cash balances disagree.')
    # Independently printed securities inventory validates its total market value.
    holdings=[];positions=False;columns=None
    for line in text.splitlines():
        if re.search(r'Description\s+Symbol\s+Quantity\s+Price\s+Market\s+Value',line):
            positions=True;columns=[line.index(x) for x in ('Symbol','Quantity','Price','Market')];continue
        if not positions:continue
        if re.search(r'Total\s+Account\s+Value',line):positions=False;continue
        if not line.strip() or line.strip()=='Investments':continue
        holding=re.fullmatch(rf'\s*(.*?)\s{{2,}}([A-Z][A-Z0-9.-]*)\s+({NUM})\s+({NUM})\s+({NUM})\s*',line)
        if holding:
            desc,symbol,qty,price,value=holding.groups()
            desc=' '.join(desc.split())
            if abs(decimal(qty)*decimal(price)-decimal(value))>Decimal('0.01'):
                raise ValueError('Schwab position quantity, price and value do not reconcile.')
            holdings.append(dict(description=desc,symbol=symbol,quantity=str(decimal(qty)),price=str(decimal(price)),market_value=m.fmt(decimal(value))))
        elif holdings and not re.search(r'\d',line) and line[:columns[0]].strip()==line.strip():
            holdings[-1]['description']+=' '+line.strip()
        else:raise ValueError('Unrecognized Schwab holdings row; use a verified layout.')
    if positions or sum((decimal(p['market_value']) for p in holdings),Decimal(0))!=long:
        raise ValueError('Schwab holdings do not reconcile to total investments.')
    rows=[];noncash=[];active=False;section=None;cols=None;last=None;tables=0
    def row_date(value):
        options=[]
        for year in range(int(start[:4]),int(end[:4])+1):
            try:d=datetime.strptime(value+'/'+str(year),'%m/%d/%Y').date().isoformat()
            except ValueError:continue
            if start<=d<=end:options.append(d)
        if len(options)!=1:raise ValueError('Schwab activity date falls outside the statement period.')
        return options[0]
    for page_no,page in enumerate(pages,1):
        for line in page.splitlines():
            stripped=' '.join(line.split())
            if stripped=='Transaction Detail':active=True;tables+=1;continue
            if re.match(r'Bank\s+Sweep\s+Activity',stripped):active=False;section=None;continue
            if not active or not stripped:continue
            if re.search(r'Date\s+Date\s+Transaction\s+Description\s+Quantity\s+Price\s+Total',line):
                cols=[line.index(x) for x in ('Transaction','Description','Quantity','Price','Total')];continue
            if stripped=='Settle Trade':continue
            if stripped=='Cash, Bank Sweep, and Money Market Funds Activity':section='cash';last=None;continue
            if stripped=='Investments Activity':section='investments';last=None;continue
            if not cols or not section:raise ValueError('Unrecognized Schwab transaction table header.')
            if re.match(r'\s*\d',line):
                activity=re.fullmatch(r'\s*(\d{2}/\d{2})\s+(\d{2}/\d{2})\s+(Journaled\s*Funds|Account\s*Transfer|Cash\s*Dividend|Bank\s*Interest[X,Z ]*)\s{2,}(.+)',line)
                if not activity:
                    raise ValueError('Unrecognized Schwab activity row; no partial import.')
                settle,trade,action,body=activity.groups()
                day=row_date(settle);trade=row_date(trade);action=''.join(action.split())
                if action.startswith('BankInterest'):action='BankInterest'
                fields=re.fullmatch(rf'(.*?)\s{{2,}}({NUM})(?:\s{{2,}}({NUM}))?\s*',body)
                if not fields:raise ValueError('Cannot separate Schwab activity description and numeric columns.')
                description,first,second=fields.groups();description=' '.join(description.split())
                quantity,price,total=(first,second,'') if second else ('','',first)
                if not description:raise ValueError('Missing Schwab transaction description.')
                if section=='cash' and action in ('JournaledFunds','AccountTransfer','CashDividend','BankInterest') and total and not quantity and not price:
                    value=decimal(total)
                    if action=='CashDividend' and value<0:raise ValueError('Dividend reversal requires explicit review.')
                    last=dict(date=day,trade_date=trade,description=description,amount=m.fmt(value),action=action,
                              kind='investment' if action in ('CashDividend','BankInterest') else 'transfer',category='Investments' if action in ('CashDividend','BankInterest') else 'Transfers',source_page=page_no)
                    rows.append(last)
                elif section=='investments' and action=='AccountTransfer' and quantity and price and not total:
                    last=dict(date=day,trade_date=trade,description=description,quantity=str(decimal(quantity)),price=str(decimal(price)),
                              reference_value=m.fmt(decimal(quantity)*decimal(price)),action=action,source_page=page_no)
                    noncash.append(last)
                else:
                    raise ValueError('Unverified Schwab activity type '+action+'; use an activity CSV or provide this layout for support.')
            elif last and len(line)-len(line.lstrip())>=cols[1]-2 and len(line.rstrip())<=cols[2] and not re.search(NUM,line):
                last['description']+=' '+' '.join(line.split())
            else:raise ValueError('Unrecognized Schwab continuation line; no partial import.')
    if active or tables!=1:
        raise ValueError('A complete verified Schwab Transaction Detail section is required.')
    cash_net=sum((decimal(r['amount']) for r in rows),Decimal(0))
    in_kind=sum((decimal(r['reference_value']) for r in noncash),Decimal(0))
    if cash_open+cash_net!=cash_end or cash_net+in_kind!=flows:
        raise ValueError('Schwab cash activity and in-kind transfers do not reconcile to the statement summary.')
    incomes=re.findall(rf'^\s*Total\s+Income\s+({MONEY})\s+{MONEY}\s*$',text,re.M)
    dividends=sum((decimal(r['amount']) for r in rows if r['action'] in ('CashDividend','BankInterest')),Decimal(0))
    if len(incomes)!=1 or decimal(incomes[0])!=dividends:
        raise ValueError('Schwab income detail does not reconcile.')
    for row in rows:
        row['description']=row['action']+' · '+row['description']
    return dict(source_type='schwab_pdf',rows=rows,statement=dict(institution='Schwab',account_type='Roth Contributory IRA',
        start=start,end=end,last4=number[-4:],account_fingerprint=hashlib.sha256(('schwab:'+number).encode()).hexdigest(),pages=len(pages),
        opening=m.fmt(opening),closing=m.fmt(closing),cash_opening=m.fmt(cash_open),cash_closing=m.fmt(cash),
        transactions_income=m.fmt(flows),investment_change=m.fmt(change),investments_closing=m.fmt(long),
        holdings=holdings,noncash_activity=noncash,
        warnings=['Bank sweep repetitions are excluded. Share transfers and holdings are preserved as statement details, not cash transactions or tax lots.',
                  'Roth dividends remain investment activity and do not count as household income.']))


def parse_modern(pages):
    text='\n'.join(pages)
    numbers=set(re.findall(r'\b\d{4}-\d{4}\b',pages[0]))
    if len(numbers)!=1:raise ValueError('Cannot verify a unique Schwab account number.')
    number=numbers.pop().replace('-','')
    periods=set()
    for i,page in enumerate(pages,1):
        if i==len(pages) and re.fullmatch(r'This\s+page\s+intentionally\s+left\s+blank\.',page.strip()):continue
        footer=re.findall(r'^\s*(\d+)\s*of\s*(\d+)\s*$',page,re.M)
        if footer!=[(str(i),str(len(pages)))]:raise ValueError('Schwab statement pages are incomplete or out of order.')
        hits=re.findall(r'\b(January|February|March|April|May|June|July|August|September|October|November|December)\s*(\d{1,2})\s*-\s*(\d{1,2}),\s*(\d{4})',page)
        if len(hits)!=1:raise ValueError('Cannot verify the Schwab period on every page.')
        month,first,last,year=hits[0]
        periods.add((datetime.strptime(f'{month} {first} {year}','%B %d %Y').date().isoformat(),datetime.strptime(f'{month} {last} {year}','%B %d %Y').date().isoformat()))
    if len(periods)!=1:raise ValueError('Schwab statement period changes between pages.')
    start,end=periods.pop()
    def value(label,optional=False):
        hits=re.findall(r'(?<![A-Za-z])'+label+rf'[ \t]{{2,}}({TOKEN})(?=\s|$)',pages[0],re.M)
        if not hits and optional:return Decimal(0)
        if len(hits)!=1:raise ValueError('Cannot verify Schwab account summary: '+label)
        return decimal(hits[0])
    opening=value(r'Beginning\s+(?:Account\s+)?Value')
    closing=value(r'Ending\s+(?:Account\s+)?Value')
    deposits=value('Deposits');withdrawals=value('Withdrawals');income=value(r'Dividends\s+and\s+Interest')
    securities=value(r'Transfer\s+of\s+Securities\s*\(In/Out\)',True)
    change=value(r'(?:Market\s+Value\s+Change|Market\s+Appreciation/\(Depreciation\))')
    fees=value(r'(?:Fees|Expenses)')
    if opening+deposits+withdrawals+income+securities+change+fees!=closing:
        raise ValueError('Schwab account value summary does not reconcile.')
    summary_matches=re.findall(r'Beginning\s+Cash\*[^\n]+\n\s*([^\n]+)',text)
    if len(summary_matches)!=1:raise ValueError('Missing unique Schwab cash transaction summary.')
    summary=[decimal(x) for x in re.findall(TOKEN,summary_matches[0])]
    if len(summary)!=8 or sum(summary[:-1])!=summary[-1]:
        raise ValueError('Schwab cash transaction summary does not reconcile.')
    cash_open,dep,wd,purchases,sales,divs,charges,cash_end=summary
    if (dep,wd,divs,charges)!=(deposits,withdrawals,income,fees):
        raise ValueError('Schwab account and cash summaries disagree.')
    holdings=[];position_section=False
    for page in pages:
        for line in page.splitlines():
            if re.match(r'\s*Positions\s*-\s*(?!Summary)',line):position_section=True;continue
            if re.match(r'\s*(?:Total\s|Transactions\s*-|Estimated\s+Annual)',line):position_section=False
            if not position_section:continue
            p=re.match(rf'^\s*([A-Z][A-Z0-9.-]*)\s{{2,}}(.+?)\s{{2,}}({TOKEN})\s{{2,}}({TOKEN})\s{{2,}}({TOKEN})(?:\s|$)',line)
            if p:
                symbol,description,qty,price,market=p.groups()
                if abs(decimal(qty)*decimal(price)-decimal(market))>Decimal('0.02'):
                    raise ValueError('Schwab position quantity/price/value mismatch.')
                holdings.append(dict(symbol=symbol,description=' '.join(description.split()),quantity=str(decimal(qty)),price=str(decimal(price)),market_value=m.fmt(decimal(market))))
    if cash_end+sum((decimal(p['market_value']) for p in holdings),Decimal(0))!=closing:
        raise ValueError('Schwab positions and cash do not reconcile to account value.')
    rows=[];noncash=[];totals=[];active=False;last=None;current_date=None;centers=None;desc_start=None
    category_totals={k:Decimal(0) for k in ('Deposit','Withdrawal','Purchase','Sale','Dividend','Interest','Fee','Expense')}
    for page_number,page in enumerate(pages,1):
        active=False
        for line in page.splitlines():
            if re.match(r'\s*Transaction\s+Details(?:\s|$)',line):active=True;centers=None;continue
            if not active or not line.strip():continue
            if re.match(r'\s*Total\s+Transactions',line):
                nums=re.findall(TOKEN,line)
                if not nums:raise ValueError('Missing Schwab total transaction amount.')
                totals.append(decimal(nums[0]));active=False;continue
            if re.fullmatch(r'\s*\d+\s*of\s*\d+\s*',line):active=False;continue
            if 'Category' in line and 'Amount($)' in line:
                centers={name:line.index(label)+len(label)/2 for name,label in [('quantity','Quantity'),('price','per'),('charges','Interest($)'),('amount','Amount($)'),('gain','Gain/(Loss)($)')]}
                desc_start=line.index('Description')-2;symbol_start=line.index('CUSIP')-2
                continue
            if centers is None:continue  # the two-line printed column header
            row=re.match(r'^\s*(?:(\d{2}/\d{2})\s+)?(Deposit|Withdrawal|Purchase|Sale|Dividend|Interest|Fee|Expense)\s+',line)
            if row:
                short,category=row.groups()
                if short:
                    current_date=datetime.strptime(short+'/'+start[:4],'%m/%d/%Y').date().isoformat()
                if not current_date or not start<=current_date<=end:raise ValueError('Schwab transaction date is invalid.')
                fields={}
                matches=list(re.finditer(TOKEN,line[desc_start:]))
                for match in matches:
                    center=desc_start+(match.start()+match.end())/2
                    if center<centers['quantity']-12:continue
                    field=min(centers,key=lambda k:abs(centers[k]-center))
                    if field in fields:raise ValueError('Ambiguous Schwab numeric columns.')
                    fields[field]=match.group()
                if 'amount' not in fields:raise ValueError('Missing Schwab cash transaction amount.')
                amount=decimal(fields['amount'])
                if category in ('Purchase','Withdrawal','Fee','Expense') and amount>0 or category in ('Sale','Deposit') and amount<0:
                    raise ValueError('Schwab transaction category and amount sign disagree.')
                # Full left-hand text retains action, symbol and original description.
                financial=[desc_start+m.start() for m in matches if desc_start+(m.start()+m.end())/2>=centers['quantity']-12]
                description=' '.join(line[row.start(2):min(financial)].split())
                last=dict(date=current_date,description=description,amount=m.fmt(amount),kind='transfer' if category in ('Deposit','Withdrawal') else 'investment',
                          category='Transfers' if category in ('Deposit','Withdrawal') else 'Investments',action=category,source_page=page_number,
                          **{k:str(decimal(v)) for k,v in fields.items() if k in ('quantity','price','charges')})
                rows.append(last);category_totals[category]+=amount
            elif last and line.strip()=='Div' and last['action']=='Dividend':
                last['description']+=' Div'
            elif last and re.fullmatch(r'Industry\s*Fee\s+\$'+MONEY,line.strip()):
                fee=decimal(re.search(TOKEN,line).group())
                if last['action']!='Sale' or fee!=decimal(last.get('charges','0.00')):
                    raise ValueError('Schwab fee annotation does not match its trade charge.')
                last['description']+='; industry fee included'
            elif last and line[:desc_start].strip()=='' and not re.search(TOKEN,line):
                last['description']+=' '+' '.join(line.split())
            else:raise ValueError('Unrecognized Schwab transaction detail; no partial import: '+line.strip()[:45])
    if not rows and not totals and not re.search(r'Transaction\s+Details',text) and all(x==0 for x in summary[1:-1]):totals=[Decimal(0)]
    if len(totals)!=1 or totals[0]!=sum(category_totals.values()):
        raise ValueError('Schwab transaction details do not reconcile to their total.')
    if (category_totals['Deposit'],category_totals['Withdrawal'],category_totals['Purchase'],category_totals['Sale'],
        category_totals['Dividend']+category_totals['Interest'],category_totals['Fee']+category_totals['Expense'])!=(dep,wd,purchases,sales,divs,charges):
        raise ValueError('Schwab transaction categories do not reconcile to the cash summary.')
    if securities:
        raise ValueError('This modern Schwab securities-transfer layout needs verification before import.')
    return dict(source_type='schwab_pdf',rows=rows,statement=dict(institution='Schwab',account_type='Roth Contributory IRA',
        start=start,end=end,last4=number[-4:],account_fingerprint=hashlib.sha256(('schwab:'+number).encode()).hexdigest(),pages=len(pages),
        opening=m.fmt(opening),closing=m.fmt(closing),cash_opening=m.fmt(cash_open),cash_closing=m.fmt(cash_end),
        transactions_income=m.fmt(deposits+withdrawals+income+fees),investment_change=m.fmt(change),investments_closing=m.fmt(closing-cash_end),
        holdings=holdings,noncash_activity=noncash,
        warnings=['Bank sweep repetitions and pending/open orders are excluded. Holdings are retained as statement snapshots, not tax lots.',
                  'Roth dividends, interest, purchases and sales remain investment activity outside household income/spending.']))
