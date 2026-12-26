"""Evidence for special AI routes. Raw amounts, references and IDs stay local."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import re

from . import brokerage_csv

INVEST = 'Investments'
MOVE = re.compile(
    r'\b(?:wire|ach|withdrawal|deposit|transfer|xfer|journal(?:ed)?|contribution|rollover|'
    r'disbursement|payment|pmt|autopay|zelle|paypal|venmo|p2p|cashapp|remittance|'
    r'loan|check|cheque|routing|account|iban|payroll|refund|reversal|reversed|void|'
    r'correction|adjustment|cancel(?:led)?|returned|atm|toa|banking|margin|fee)\b'
    r'|accounttransfer|journaledfunds|cash transfer|@|https?://', re.I)
SECURITY = re.compile(r'\b(?:ETF|REIT|CLASS [AB]|MUTUAL FUND|INDEX FUND|COMMON STOCK)\b')
INTEREST = re.compile(r'BANK INT [\d/-]+ SCHWAB BANK')
ACTION = re.compile(r'^(?:BUY|SELL|PURCHASE|SALE|QUALIFIED DIVIDEND|CASH DIVIDEND|'
                    r'REINVEST(?:ED)? (?:SHARES|DIVIDEND))[\s:·-]+')
CONFIRMED = {'Your category assignment', 'Manually classified', 'Confirmed in AI review'}
PAYPAL = re.compile(r'^(?:PAYPAL|PP)\s*\*\s*(.+)$', re.I)
PROCESSOR = re.compile(r'\b(?:PAYPAL|PP\s*\*)', re.I)
UNSAFE_PAYEE = re.compile(r'\b(?:friends?|family|money|cash|balance|send|sent|personal|'
                           r'person|recurring payment|inst(?:ant)?|debit|credit|card|topup|'
                           r'funding|direct|bill|payout|pymt|payin|pay|donation)\b', re.I)


def text(t):
    return ' '.join(t['description'].upper().split())


def protected(t):
    return t['status'] != 'posted' or any(t.get(k) for k in
            ('source_changed', 'possible_duplicate', 'classification_issue'))


def invest_account(a):
    return (a.get('bank_type') in ('ira', 'brokerage') and a.get('type') == 'asset'
            and a.get('currency') == 'USD')


def security(t):
    # Group identical descriptions only. Strip explicit action prefixes, never
    # merge different securities just because the bank payee is the same.
    return ACTION.sub('', text(t)).strip()


def label(raw):
    clean = re.sub(r'\S*\d{4,}\S*|\d+|[^\w .&-]', ' ', raw)
    return ' '.join(clean.split())[:72]


def group_key(t):
    return t['account_id'], t['date'], security(t)


def offset_groups(transactions, accounts):
    buckets = defaultdict(list)
    for t in transactions:
        if (t['account_id'] in accounts and invest_account(accounts[t['account_id']])
                and t['status']=='posted' and Decimal(t['amount']) and security(t)
                and not MOVE.search(text(t))):
            buckets[group_key(t)].append(t)
    result = {}
    for key, rows in buckets.items():
        amounts = Counter(Decimal(t['amount']) for t in rows)
        if any(-amount in amounts for amount in amounts):
            unique = all(n == amounts[-value] == 1 for value,n in amounts.items())
            result[key] = (rows, unique)
    return result


def groups_for_review(view, skipped):
    accounts = {a['id']:a for a in view['accounts'] if not a.get('archived')}
    result = []
    for (_, day, name), (rows, unique) in offset_groups(view['transactions'], accounts).items():
        if not all(t['kind'] in ('unresolved','investment') for t in rows):
            continue
        complete = unique and all(t['id'] not in skipped and not protected(t) for t in rows)
        result.append(dict(date=day, security=name, ids=[t['id'] for t in rows],
                           complete=complete, reviewed=all(t['kind']=='investment' for t in rows)))
    return sorted(result, key=lambda r:(r['reviewed'], -date.fromisoformat(r['date']).toordinal()))


def investment_contexts(data, accounts, rows, skip):
    """Propose only the broad investment kind. Never infer tax lots or trade subtypes."""
    targets = {t['id'] for t in rows if invest_account(accounts[t['account_id']])}
    if not targets:
        return {}
    history = defaultdict(list)
    for p in data['transactions']:
        if (p['account_id'] in accounts and invest_account(accounts[p['account_id']])
                and p['id'] not in skip and not protected(p) and p['kind']!='unresolved'
                and p.get('classification_source') != 'Your saved rule'
                and not (p.get('ai_decision') and p.get('classification_source') not in CONFIRMED)):
            history[p['account_id'],security(p)].append(p)
    groups = offset_groups(data['transactions'],accounts)
    result = {}
    for t in rows:
        if t['id'] not in targets:
            continue
        amount = Decimal(t['amount'])
        credit = amount > 0
        name = security(t)
        raw = text(t)
        interest = credit and INTEREST.fullmatch(raw)
        if (not amount or not name or MOVE.search(raw) or
                MOVE.search((t.get('bank_memo') or '')+' '+(t.get('bank_payee') or ''))):
            continue
        before = [p for p in history[t['account_id'],name] if p['date'] < t['date']]
        same = [p for p in before if (Decimal(p['amount'])>0)==credit]
        conflicts = any(p['kind']!='investment' for p in same)
        known = any(p['kind']=='investment' for p in before)
        broker_action = any(p.get('brokerage',{}).get('action') in brokerage_csv.INFLOWS for p in same)
        approved = any(p.get('reviewed') and p.get('classification_source') in CONFIRMED for p in same)
        explicit = bool(re.match(r'^(?:CASH DIVIDEND|QUALIFIED DIVIDEND|SELL|SALE|REINVEST DIVIDEND)\b'
                                 if credit else r'^(?:BUY|PURCHASE|REINVEST(?:ED)? SHARES)\b',raw))
        marker = bool(SECURITY.search(name))
        if not (interest or explicit or marker or known or group_key(t) in groups or re.search(
                r'\b(?:CORP|INC|FUND|TRUST|SHARES|HLDGS|STOCK|BOND|DIVIDEND|INVESTOR|LTD|PLC)\b',name)):
            continue
        context = dict(route='investment', merchant='Bank interest' if interest else label(name),
                       direction='credit' if credit else 'debit', prior_investments=sum(p['kind']=='investment' for p in same))
        if not context['merchant']:
            continue
        if interest:
            context['evidence']='Brokerage bank interest'
        elif explicit:
            context['evidence']='Explicit security action'
        elif credit and (broker_action or approved):
            context['evidence']='Previously classified security credit'
        elif not credit and (marker or same):
            context['evidence']='Security purchase or investment debit'
        else:
            context['review_only']='Unverified investment activity'
        group = groups.get(group_key(t))
        if group:
            members, unique = group
            context.update(route='offset', group_size=len(members))
            if not unique or any(p['id'] not in targets for p in members):
                context['review_only']='Incomplete or ambiguous offsets'
            elif (known or marker or all('REINVEST' in text(p) for p in members)) and all(
                    p['kind']=='investment' for p in before):
                context.pop('review_only',None)
                context['evidence']='Same security and day, unique equal opposite entries'
            else:
                context['review_only']='Unverified offsetting activity'
        if conflicts:
            context['review_only']='Conflicting security history'
        result[t['id']]=context
    return result


def paypal_name(t):
    match = PAYPAL.fullmatch(text(t))
    if not match:
        return None
    raw = match[1].strip()
    payee = (t.get('bank_payee') or '').strip().upper()
    if payee in ('PAYPAL','PAYPAL INC'):
        payee = ''
    if (MOVE.search(raw+' '+payee+' '+(t.get('bank_memo') or '')) or
            UNSAFE_PAYEE.search(raw+' '+payee) or not re.fullmatch(r"[A-Z0-9 .&'-]{3,60}", raw)):
        return None
    merchant = label(raw)
    stem = re.sub('[^A-Z]', '', merchant)
    if len(stem)<3:
        return None
    if payee:
        alias = re.sub('[^A-Z]', '', payee)
        if len(alias)<3 or not (stem.startswith(alias) or alias.startswith(stem)):
            return None
    return merchant


def paypal_contexts(data,rows,skip):
    names = {t['id']:paypal_name(t) for t in rows
             if Decimal(t['amount'])<0 and PAYPAL.match(text(t))}
    if not any(names.values()):
        return {}
    history = defaultdict(list)
    for p in data['transactions']:
        if (p['id'] not in skip and p.get('reviewed') and not protected(p)
                and p.get('classification_source') in CONFIRMED and Decimal(p['amount'])<0
                and PAYPAL.match(text(p)) and (name:=paypal_name(p))):
            history[p['account_id'],name].append(p)
    result={}
    for t in rows:
        name=names.get(t['id'])
        if not name:
            continue
        past=[p for p in history[t['account_id'],name] if p['date']<t['date']]
        votes=Counter(p['category'] for p in past if p['kind']=='expense' and p.get('ai_example'))
        context=dict(route='paypal',merchant=name)
        if votes:
            context['confirmed']=dict(votes)
        if any(p['kind']!='expense' for p in past) or len({p['category'] for p in past})>1:
            context['review_only']='Conflicting PayPal history'
        elif re.search(r'\b(?:EBAY|ETSY|MARKETPLACE|AMAZON)\b', name) and sum(votes.values())<2:
            context['review_only']='Confirm marketplace purchase purpose'
        elif not votes and re.fullmatch(r'[A-Z]+ [A-Z]+', name) and not re.search(
                r'\b(?:GAMES|SHOP|STORE|SERVICES|SOFTWARE|MARKET|LLC|INC|LTD|CO|TECH)\b', name):
            context['review_only']='Check possible personal PayPal payment'
        result[t['id']]=context
    return result


def batch(rows, contexts, limit):
    """Never split an offset group across provider requests or apply a partial set."""
    batches = {}
    for t in sorted(rows,key=lambda t:t['date'],reverse=True):
        context=contexts.get(t['id'])
        if not context:
            continue
        grouped=isinstance(context,dict) and context.get('route')=='offset'
        key=group_key(t) if grouped else t['id']
        batches.setdefault(key,[]).append((t['id'],context))
    result=[]
    for group in batches.values():
        if len(result)+len(group)<=limit:
            result.extend(group)
    return result
