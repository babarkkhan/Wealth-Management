"""Evidence of historical coverage; only the owner can confirm reconciliation."""
import hashlib
import json
from calendar import monthrange
from datetime import datetime, timezone
from collections import defaultdict
from . import model as m, ownership, categories


def month(value):
    if not isinstance(value, str) or len(value) != 7:
        raise ValueError('Choose a month in YYYY-MM format.')
    m.day(value+'-01')
    return value


def profile(data, account_id, values):
    m.account(data, account_id)
    enabled = values.get('tracked', True)
    if type(enabled) is not bool:
        raise ValueError('Choose whether to track this account.')
    start = month(values['start']) if values.get('start') else None
    end = month(values['end']) if values.get('end') else None
    if start and end and start > end:
        raise ValueError('The end month must follow the start month.')
    data.setdefault('coverage_profiles', {})[account_id] = dict(tracked=enabled, start=start, end=end)
    m.audit(data, 'coverage_range_saved', account_id)


def cell(data, account, on, today):
    start = on+'-01'; end = f'{on}-{monthrange(int(on[:4]),int(on[5:]))[1]:02}'
    aid = account['id']; config = data.get('coverage_profiles', {}).get(aid, {})
    txs = [t for t in data['transactions'] if t['account_id']==aid and start<=t['date']<=end]
    balances = [b for b in data['balances'] if b['account_id']==aid and start<=b['date']<=end]
    imports = [b for b in data['imports'] if b['account_id']==aid and not b.get('undone')]
    source_ids = {t.get('import_id') for t in txs}
    source_ids.update(s.get('import_id') for t in txs for s in t.get('sources',[]))
    files = [b for b in imports if b['id'] in source_ids or (b.get('statement',{}).get('start','9999')<=end and b.get('statement',{}).get('end','')>=start)]
    intervals = []; warnings = []
    for b in files:
        statement = b.get('statement',{})
        if b.get('excluded_count',0):
            warnings.append(f"{b.get('filename','Statement')}: {b['excluded_count']} excluded rows")
        if statement and 'excluded_count' not in b:
            warnings.append(f"{b.get('filename','Statement')}: original exclusion count unavailable")
        if statement and b.get('excluded_count')==0:
            intervals.append((max(start,statement['start']),min(end,statement['end'])))
    days=set()
    from datetime import date, timedelta
    for a,b in intervals:
        cursor=date.fromisoformat(a)
        while cursor.isoformat()<=b:
            days.add(cursor.isoformat());cursor+=timedelta(days=1)
    bank_only = sum(bool(t.get('simplefin_id') or any(s.get('kind')=='bank' for s in t.get('sources',[]))) for t in txs)
    fingerprint = hashlib.sha256(json.dumps(dict(
        transactions=[{k:t.get(k) for k in ('id','date','amount','description','status','import_id','source_row','sources','simplefin_id')} for t in sorted(txs,key=lambda x:x['id'])],
        balances=sorted(balances,key=lambda x:x['id']), imports=sorted(files,key=lambda x:x['id'])),sort_keys=True).encode()).hexdigest()
    confirmation=data.get('coverage_confirmations',{}).get(aid+':'+on)
    expected=config.get('tracked',True) and (not config.get('start') or config['start']<=on) and (not config.get('end') or on<=config['end'])
    current=on==today[:7]; future=on>today[:7]
    changed=bool(confirmation and confirmation['fingerprint']!=fingerprint)
    status=('not_expected' if not expected else 'future' if future else 'in_progress' if current else
            'changed' if changed else 'reconciled' if confirmation else
            'statement' if len(days)==int(end[-2:]) else 'partial' if txs or balances or files else 'missing')
    return dict(month=on,status=status,expected=expected,transactions=len(txs),bank_records=bank_only,
        needs_category=sum(t.get('kind')=='unresolved' or categories.needs_review(t.get('category')) or bool(t.get('source_changed')) for t in txs),
        pending=sum(t.get('status')=='pending' for t in txs),balance_dates=sorted({b['date'] for b in balances}),
        covered_days=len(days),days=int(end[-2:]),warnings=warnings,
        files=[dict(id=b['id'],filename=b.get('filename','Imported file'),start=b.get('statement',{}).get('start'),end=b.get('statement',{}).get('end'),excluded=b.get('excluded_count')) for b in files],
        confirmation=confirmation,fingerprint=fingerprint)


def report(data, year, scope, today=None):
    if type(year) is not int or not 1900<=year<=2100:
        raise ValueError('Choose a year from 1900 to 2100.')
    today=today or m.today(); rows=[]
    # Partition once instead of scanning every transaction for every account/month.
    txs, balances, files = defaultdict(list), defaultdict(list), defaultdict(list)
    for records, index in ((data['transactions'], txs), (data['balances'], balances)):
        for record in records:
            if record['date'][:4] == str(year):
                index[record['account_id'], record['date'][:7]].append(record)
    for batch in data['imports']:
        files[batch['account_id']].append(batch)

    def month_cell(account, on):
        aid = account['id']
        subset = {**data, 'transactions': txs[aid, on], 'balances': balances[aid, on], 'imports': files[aid]}
        return cell(subset, account, on, today)

    for account in data['accounts']:
        if account.get('archived') or not ownership.includes(account,scope):continue
        config=data.get('coverage_profiles',{}).get(account['id'],{})
        # Include quiet and hidden accounts so missing history remains visible.
        rows.append(dict(account_id=account['id'],name=account['name'],hidden=account.get('hidden',False),
                         profile=config,months=[month_cell(account,f'{year}-{i:02}') for i in range(1,13)]))
    counts={s:sum(c['status']==s for r in rows for c in r['months']) for s in ('missing','partial','statement','reconciled','changed','in_progress')}
    return dict(year=year,scope=scope,accounts=rows,counts=counts,revision=data['revision'])


def confirm(data, account_id, values):
    account=m.account(data,account_id);on=month(values.get('month'));key=account_id+':'+on
    if values.get('reopen') is True:
        data.setdefault('coverage_confirmations',{}).pop(key,None)
        m.audit(data,'coverage_reopened',key);return
    evidence=cell(data,account,on,m.today())
    if on>=m.today()[:7] or not evidence['expected']:
        raise ValueError('Only completed months inside the expected range can be reconciled.')
    if values.get('confirmed') is not True or values.get('fingerprint')!=evidence['fingerprint']:
        raise ValueError('Review the current evidence and confirm this month first.')
    data.setdefault('coverage_confirmations',{})[key]=dict(fingerprint=evidence['fingerprint'],
        note=m.transaction_note(values.get('note','')),at=datetime.now(timezone.utc).isoformat())
    m.audit(data,'coverage_reconciled',key)
