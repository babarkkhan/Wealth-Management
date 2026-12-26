"""Read-only comparisons against independent evidence, never balancing entries."""
from collections import defaultdict
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal as D
from hashlib import sha256
from flask import jsonify, request
from . import model as m, ownership
from .duplicates import posting, normalized


def activity(rows):
    facts = sorted((posting(t), m.money(t['amount'])) for t in rows)
    amounts = [D(x) for _, x in facts]
    return dict(count=len(facts), credits=m.money(sum(x for x in amounts if x > 0)),
                debits=m.money(-sum(x for x in amounts if x < 0)),
                fingerprint=sha256(repr(facts).encode()).hexdigest())


def check(account, rows, evidence):
    items = [t for t in rows if evidence['start'] <= posting(t) <= evidence['end']]
    actual = activity(items)
    direction = -1 if account['type'] == 'liability' else 1
    computed = D(evidence['opening']) + (1 if evidence.get('activity_only') else direction) * (D(actual['credits']) - D(actual['debits']))
    delta = computed - D(evidence['closing'])
    mismatch = [k for k in ('credits', 'debits', 'count', 'fingerprint')
                if evidence.get(k) is not None and evidence[k] != actual[k]]
    if any(t.get('source_changed') for t in items):
        mismatch.append('bank correction')
    if evidence.get('excluded_count') and 'fingerprint' not in evidence:
        mismatch.append('excluded rows')
    return dict(**evidence, actual=actual, expected=m.money(computed), difference=m.money(delta),
                issues=mismatch, matched=not delta and not mismatch)


def checkable(account):
    return not account.get('hidden') and not account.get('archived') and account.get('bank_type') not in ('brokerage', 'ira')


def file_controls(data, aid):
    for batch in data.get('imports', []):
        if batch['account_id'] == aid and not batch.get('undone') and batch.get('activity_check'):
            yield batch['activity_check']
        s = batch.get('statement') or {}
        if (batch['account_id'] != aid or batch.get('undone') or batch.get('source_type') not in
                ('hsbc_pdf', 'schwab_checking_pdf') or not all(k in s for k in ('start','end','opening','closing'))):
            continue
        yield dict(source='Statement PDF', start=s['start'], end=s['end'], opening=s['opening'],
                   closing=s['closing'], credits=s.get('credits'), debits=s.get('debits'),
                   count=batch.get('total_count'), excluded_count=batch.get('excluded_count'),
                   fingerprint=batch.get('statement_fingerprint'))


def benefit_view(record, rows, today):
    result = dict(record)
    end = record.get('end')
    remaining_days = (date.fromisoformat(end) - today).days if end else None
    result['days'] = remaining_days
    result['due'] = (remaining_days is not None and 0 <= remaining_days <= 30
                     and record['status'] in ('Available', 'Activate', 'Check eligibility'))
    if record.get('limit') is not None:
        phrase = normalized(record.get('match', ''))
        credits = [t for t in rows if phrase and phrase in normalized(t['description'])
                   and t['kind'] not in ('transfer', 'loan_principal') and not t.get('source_changed')
                   and D(t['amount']) > 0 and record['start'] <= posting(t) <= min(end, today.isoformat())]
        detected = sum((D(t['amount']) for t in credits), D(0))
        # A verified used total may already include the same posted credits.
        used = max(detected, D(record['used']))
        result.update(detected=m.money(detected), matches=len(credits),
                      remaining=m.money(max(D(0), D(record['limit']) - used)))
        if record['status'] == 'Used':
            result['remaining'] = '0.00'
        if used >= D(record['limit']):
            result.update(status='Used', due=False)
    if record.get('start','') > today.isoformat():
        result.update(status='Upcoming', due=False)
    if remaining_days is not None and remaining_days < 0 and result['status'] != 'Used':
        result.update(status='Expired', due=False)
    return result


def report(data, today):
    grouped = defaultdict(list)
    for t in data['transactions']:
        if t.get('status') == 'posted':
            grouped[t['account_id']].append(t)
    result = []
    for account in data['accounts']:
        if not checkable(account):
            continue
        aid = account['id']
        rows = grouped[aid]
        saved = [s for s in data.get('statement_controls', []) if s['account_id'] == aid]
        controls = sorted(saved + list(file_controls(data, aid)), key=lambda x:x['end'], reverse=True)
        checks = [check(account, rows, s) for s in controls]
        perks = [dict(record=b, view=benefit_view(b, rows, today))
                 for b in data.get('benefits', []) if b['account_id'] == aid]
        perks.sort(key=lambda x:(not x['view']['due'], x['view'].get('end') or '9999'))
        # A feed observation is provisional. Date alone does not prove a closing time.
        feed = None
        snapshots = [b for b in data['balances'] if b['account_id']==aid and b.get('simplefin_id')]
        if snapshots and checks:
            latest = max(snapshots, key=lambda b:(b['date'], b.get('recorded_at','')))
            anchor = next((s for s in checks if not s.get('activity_only') and s['end'] < latest['date'] and s['matched']), None)
            if anchor:
                start = (date.fromisoformat(anchor['end']) + timedelta(days=1)).isoformat()
                through = (date.fromisoformat(latest['date']) - timedelta(days=1)).isoformat()
                prior = check(account, rows, dict(start=start, end=through, opening=anchor['closing'], closing=latest['amount']))
                same = check(account, rows, dict(start=start, end=latest['date'], opening=anchor['closing'], closing=latest['amount']))
                feed = dict(observed=latest['date'], amount=latest['amount'], prior=prior['expected'],
                            same=same['expected'], aligns=prior['matched'] or same['matched'])
        result.append(dict(id=aid, checks=checks, benefits=perks, feed=feed))
    return dict(accounts=result, as_of=today.isoformat(), revision=data['revision'])


def save(data, section, values):
    account = m.account(data, values.get('account_id'))
    if not checkable(account):
        raise ValueError('Choose a visible bank account or card.')
    key = m.choice(section, ('benefits', 'statement_controls'))
    records = data.setdefault(key, [])
    rid = values.get('id')
    record = next((r for r in records if r['id']==rid and r['account_id']==account['id']), None)
    if rid and (not record or record.get('locked')):
        raise ValueError('This record cannot be edited.')
    if values.get('remove') is True:
        if not record:
            raise ValueError('Choose a saved record.')
        records.remove(record)
        m.audit(data, key+'_removed', rid)
        return rid
    item = dict(id=rid or m.uid(), account_id=account['id'], updated=datetime.now(timezone.utc).isoformat())
    if key == 'statement_controls':
        item.update(start=m.day(values.get('start')), end=m.day(values.get('end')), source='Entered statement',
                    opening=m.money(values.get('opening')), closing=m.money(values.get('closing')))
        if item['end'] > m.today():
            raise ValueError('Enter a completed period.')
        if any(r['account_id']==account['id'] and r['id']!=rid and r['source']==item['source']
               and r['start']==item['start'] and r['end']==item['end'] for r in records):
            raise ValueError('Edit the existing statement for this period.')
        for field in ('credits','debits'):
            if values.get(field) not in ('',None):
                item[field] = m.money(values[field])
                if D(item[field]) < 0:
                    raise ValueError('Enter positive totals for credits and debits.')
    else:
        item.update(name=m.text(values.get('name'),80), note=m.transaction_note(values.get('note','')),
                    status=m.choice(values.get('status'), ('Available','Activate','Active','Used','Check eligibility')))
        if values.get('points') not in (None,''):
            points = str(values['points'])
            if not points.isascii() or not points.isdecimal() or len(points)>10:
                raise ValueError('Enter points as a positive whole number or zero.')
            item.update(points=int(points), as_of=m.day(values.get('as_of')))
            if item['as_of'] > m.today():
                raise ValueError('Enter a current or past points date.')
        for field in ('start','end'):
            if values.get(field):
                item[field] = m.day(values[field])
        if values.get('limit') not in (None, ''):
            if not item.get('start') or not item.get('end'):
                raise ValueError('A credit needs both dates for its benefit period.')
            item.update(limit=m.money(values['limit']), used=m.money(values.get('used') or '0'),
                        match=m.text(values['match'],100) if values.get('match') else '')
            if not 0 <= D(item['used']) <= D(item['limit']) or D(item['limit']) <= 0:
                raise ValueError('Check the credit amount and how much has been used.')
            if item['match'] and len(normalized(item['match'])) < 5:
                raise ValueError('Use a specific credit description of at least five characters.')
        elif values.get('match') or values.get('used'):
            raise ValueError('Enter a credit limit before tracking usage.')
    if item.get('start','') > item.get('end','9999'):
        raise ValueError('The end date must be on or after the start date.')
    if record:
        record.clear()
        record.update(item)
    else:
        if len(records) >= 1000:
            raise ValueError('Record limit reached.')
        records.append(item)
    m.audit(data,key+'_saved',item['id'])
    return item['id']


def alerts(data):
    notices = []
    for a in report(data, date.today())['accounts']:
        due = [b['view']['end'] for b in a['benefits'] if b['view']['due']]
        issues = sum(not c['matched'] for c in a['checks'])
        if due or issues:
            notices.append(dict(account_id=a['id'], due=min(due) if due else None, issues=issues))
    return notices


def register(app, vault, mutate, body):
    @app.get('/api/statements')
    def statements():
        scoped = ownership.scoped(vault.report_snapshot(), request.args.get('scope','household'))
        return jsonify(report(scoped, date.today()))

    @app.post('/api/statements/<section>')
    def update_statement(section):
        values = body()
        return mutate(lambda data: save(data, section, values))
