"""Read-only matching, minimized purchase context and revision-bound review."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from itertools import combinations
import hashlib
import hmac
import json
import re

from flask import jsonify, request

from . import ai, duplicates, model, ownership, transfers
from .vault import Conflict

WINDOW = 90
FIELDS = ('kind','category','reviewed','classification_source','ai_example')
REVIEW_SOURCE = 'Confirmed in AI review'


def identity(label):
    # Preserve word boundaries. A processor or substring is not a merchant.
    return ' '.join(re.findall(r'[^\W_]+', label.casefold()))


def blocked(data):
    skip = {i for p in data.get('transfer_pairs',[]) if p['status'] in ('paired','needs_review') for i in p['ids']}
    skip.update(p['transaction_id'] for p in data.get('zakat_payments',[]) if not p.get('void') and p.get('transaction_id'))
    for report in (transfers.candidates(data),duplicates.candidates(data)):
        if report['truncated']:
            return None
        skip.update(i for p in report['candidates'] for i in p['ids'])
    return skip


def safe(t):
    return (t['status']=='posted' and not any(t.get(k) for k in
            ('source_changed','classification_issue','possible_duplicate','brokerage')))


def example(t):
    d=t.get('ai_decision',{})
    seed=(d.get('category')==ai.HOLD and 'version' not in d and
          t.get('classification_source')=='Your category assignment')
    return (safe(t) and t.get('reviewed') and t.get('ai_example',seed) and t['kind']=='expense'
            and t['category'] in ai.CHOICES and t['category']!='Other expenses'
            and t.get('classification_source') not in (ai.SOURCE,'Your saved rule'))


def merchant_key(t):
    if Decimal(t['amount'])>0:
        # Credit statements often prepend REFUND. Keep the other movement checks.
        t={k:re.sub(r'\b(refund|return|reversal)\b',' ',v,flags=re.I)
           for k,v in t.items() if k in ('description','bank_payee') and v} | {'account_id':t['account_id']}
    return t['account_id'],identity(ai.merchant(t))


def ordinary(t):
    # Recurrence is derived from the installer's own archived rules.
    if t.get('classification_source') == 'Your saved rule' and t.get('category') in ai.CHOICES:
        label = ai.merchant(t)
        if label:
            return label, t['category']


def context_key(t):
    return merchant_key(t)


def refund_descriptor(t):
    if ai.MOVEMENT.search(t.get('bank_memo') or '') or not ai.merchant(t):
        return None
    return t['account_id'], ' '.join(t['description'].casefold().split())


def refund_contexts(data, credits, skipped):
    """Keep refund evidence separate from purchases, retired rules and AI predictions."""
    keys = {refund_descriptor(t) for t in credits} - {None}
    if not keys:
        return {}
    history = defaultdict(list)
    for t in data['transactions']:
        if (t['id'] in skipped or not safe(t) or Decimal(t['amount']) <= 0 or
                not t.get('reviewed') or t.get('classification_source') in (ai.SOURCE, 'Your saved rule')):
            continue
        key = refund_descriptor(t)
        if key in keys:
            history[key].append(t)
    contexts = {}
    for t in credits:
        prior = history.get(refund_descriptor(t), [])
        categories = {p['category'] for p in prior}
        if len(categories) != 1 or not categories.issubset(ai.CHOICES) or any(p['kind'] != 'refund' for p in prior):
            continue
        count = sum(p['date'] < t['date'] and p.get('classification_source') in
                    ('Your category assignment', 'Manually classified', REVIEW_SOURCE) for p in prior)
        if count >= 3:
            contexts[t['id']] = dict(merchant=ai.merchant(t), direction='refund',
                                     confirmed={next(iter(categories)): count})
    if contexts:
        # Keep exact, split and combined matches available for explicit linking.
        for match in review(data, 'household', skipped=skipped)['refunds']:
            for tid in match['credits']:
                contexts.pop(tid, None)
    return contexts


def inputs(data, items):
    """Use earlier activity as facts, never use earlier automatic categories as votes."""
    by_id={t['id']:t for t in data['transactions']}
    keys={context_key(by_id[i]) for i,name in items if not isinstance(name,dict)}
    if not keys:
        return [context for _,context in items]
    related=defaultdict(list)
    skipped=blocked(data)
    if skipped is None:
        raise ValueError('Resolve outstanding duplicate and transfer candidates first.')
    accounts={key[0] for key in keys}
    for t in data['transactions']:
        if (t['account_id'] not in accounts or t['id'] in skipped or not safe(t)
                or t['kind'] not in ('expense','refund')):
            continue
        key=context_key(t)
        if key in keys and key[1]:
            related[key].append(t)
    hints=ai.archived_hints(data.get('_ai',{}))
    result=[]
    for tid,name in items:
        if isinstance(name,dict):
            result.append(name)
            continue
        t=by_id[tid]
        key=context_key(t)
        profile=ordinary(t)
        votes=Counter()
        stats=Counter()
        for other in related[key]:
            if other['id']==tid:
                continue
            if example(other):
                votes[other['category']]+=1
            if other['date']>=t['date']:
                continue
            days=(date.fromisoformat(t['date'])-date.fromisoformat(other['date'])).days
            if days>365:
                continue
            if other['kind']=='refund':
                stats['prior_refunds']+=1
            else:
                stats['prior_purchases']+=1
                if days<=30:
                    stats['recent_purchases']+=1
                if Decimal(t['amount'])==Decimal(other['amount']):
                    stats['same_price']+=1
        row=dict(merchant=profile[0] if profile else name)
        if votes:
            row['confirmed']=dict(votes)
        elif profile:
            row['preference']=profile[1]
        elif (key[0],name.casefold()) in hints:
            row['archived_hint']=hints[key[0],name.casefold()]
        if stats:
            row['activity']=dict(stats)
        result.append(row if len(row)>1 else row['merchant'])
    return result


def matches(groups):
    """Bounded exact sums, including split refunds and combined returns."""
    found=[]
    for rows in groups.values():
        credits=[t for t in rows if t['kind']=='unresolved' and Decimal(t['amount'])>0 and
                 t['category']=='Uncategorized' and not t.get('reviewed') and
                 not any(t.get(k) for k in ('ai_decision','classification_source','history_review','ai_review'))]
        if not credits:
            continue
        days={t['id']:date.fromisoformat(t['date']).toordinal() for t in rows}
        previous=[t for t in rows if t['kind']=='refund']
        if len(credits)>10:
            continue
        debits=[t for t in rows if t['kind']=='expense' and Decimal(t['amount'])<0 and
                t['category'] in ai.CHOICES and t['category']!='Other expenses' and
                any(0<=days[c['id']]-days[t['id']]<=WINDOW for c in credits) and
                not any(0<=days[r['id']]-days[t['id']]<=WINDOW for r in previous)]
        # Avoid making uniqueness claims from a partial search.
        if not debits or len(debits)>14:
            continue
        totals=defaultdict(list)
        for n in range(1,min(4,len(debits))+1):
            for purchases in combinations(debits,n):
                totals[-sum(Decimal(p['amount']) for p in purchases)].append(purchases)
        options=[]
        for n in range(1,min(4,len(credits))+1):
            for refunds in combinations(credits,n):
                amount=sum(Decimal(r['amount']) for r in refunds)
                for purchases in totals.get(amount,()):
                    if len(purchases)>1 and len(refunds)>1:
                        continue
                    if not all(0<=days[r['id']]-days[p['id']]<=WINDOW for r in refunds for p in purchases):
                        continue
                    options.append((purchases,refunds,amount))
        degree=Counter(t['id'] for purchases,refunds,_ in options for t in purchases+refunds)
        for purchases,refunds,amount in options:
            if len({t['category'] for t in purchases})!=1 or any(degree[t['id']]!=1 for t in purchases+refunds):
                continue
            found.append(dict(purchases=[t['id'] for t in purchases],credits=[t['id'] for t in refunds],
                              amount=model.money(amount),category=purchases[0]['category']))
    return found


def review(data,scope,*,skipped=None):
    view=ownership.scoped(ownership.visible(data),scope)
    ids={a['id'] for a in view['accounts'] if a['currency']=='USD' and not a.get('archived')
         and a.get('bank_type') not in ('ira','brokerage')}
    skip=blocked(data) if skipped is None else skipped
    if skip is None:
        raise ValueError('Resolve outstanding duplicate and transfer candidates first.')
    groups=defaultdict(list)
    history=[]
    memory=[]
    applied=[]
    batches={}
    reserved=set()
    for t in view['transactions']:
        if t['account_id'] not in ids:
            continue
        change=t.get('ai_review')
        if change:
            if 'batch_size' in change:
                batches.setdefault(change['group'],[]).append(t['id'])
            elif change['group'] not in reserved:
                applied.append(dict(group=change['group'],ids=change['ids'],purchases=change['purchases']))
                reserved.add(change['group'])
    applied.extend(dict(group=key,ids=ids,purchases=[]) for key,ids in batches.items())
    used={i for a in applied for i in a['purchases']}
    for t in view['transactions']:
        if (t['account_id'] not in ids or not safe(t) or t['id'] in skip
                or t['kind'] not in ('expense','refund','unresolved')):
            continue
        key=merchant_key(t)
        if key[1]:
            groups[key].append(t)
    refunds=matches({key:[t for t in rows if t['id'] not in used] for key,rows in groups.items()})
    linked=used.union(i for r in refunds for i in r['purchases'])
    merchants=defaultdict(list)
    recurring=[]
    for group in groups.values():
        for t in group:
            merchants[context_key(t)].append(t)
    for (account,name),rows in merchants.items():
        confirmed=[t for t in rows if example(t)]
        votes=Counter(t['category'] for t in confirmed)
        if votes:
            profile=ordinary(confirmed[0])
            memory.append(dict(account=account,merchant=profile[0] if profile else ai.merchant(confirmed[0]),counts=dict(votes),
                               ids=[t['id'] for t in confirmed]))
        aligned=[]
        for t in rows:
            if (t['id'] in linked or t.get('ai_review') or t.get('history_review') or example(t)
                    or Decimal(t['amount'])>=0 or t.get('ai_decision',{}).get('undone')):
                continue
            reason=None
            if t['kind']=='unresolved' and t.get('ai_decision',{}).get('category')==ai.HOLD:
                reason='Previously held by AI'
            elif t['kind']=='expense' and t['category'] in ai.CHOICES:
                if votes and t['category'] not in votes:
                    reason='Differs from your corrections'
                elif t['category']=='Other expenses':
                    reason='Broad category'
                elif t.get('classification_source')=='Your saved rule':
                    reason='Assigned by a retired rule'
            if reason:
                history.append(dict(id=t['id'],reason=reason))
                profile=ordinary(t)
                if (profile and reason=='Assigned by a retired rule' and t['category']==profile[1]
                        and (not votes or set(votes)=={profile[1]})):
                    aligned.append(t)
        if len(aligned)>=2 and len({t['category'] for t in aligned}) == 1:
            profile=ordinary(aligned[0])
            members=[t['id'] for t in sorted(aligned,key=lambda item:item['date'],reverse=True)]
            recurring.append(dict(id=duplicates.digest(members),ids=members,account=account,
                                  merchant=profile[0],category=profile[1],confirmed=dict(votes)))
    by_id={t['id']:t for t in view['transactions']}
    history.sort(key=lambda x:(x['reason']!='Assigned by a retired rule',by_id[x['id']]['date'],x['id']),reverse=True)
    recurring.sort(key=lambda item:-len(item['ids']))
    return dict(revision=data['revision'],scope=scope,refunds=refunds,recurring=recurring,
                history=history,memory=memory,applied=applied)


def signature(secret,revision,scope,entry):
    raw=json.dumps([revision,scope,entry],sort_keys=True).encode()
    return hmac.digest(secret,raw,'sha256').hex()


def preview(agent,data,scope,ids,mode='history'):
    candidates={r['id']:r for r in review(data,scope)[mode]}
    if (not isinstance(ids,list) or not 1<=len(ids)<=ai.BATCH or
            not all(isinstance(i,str) and i in candidates for i in ids) or len(set(ids))!=len(ids)):
        raise ValueError('Choose eligible historical purchases.')
    if mode=='recurring':
        contexts=[]
        for i in ids:
            batch=candidates[i]
            context=dict(merchant=batch['merchant'],group_size=len(batch['ids']))
            if batch['confirmed']:
                context['confirmed']=batch['confirmed']
            else:
                context['preference']=batch['category']
            contexts.append(context)
    else:
        by_id={t['id']:t for t in data['transactions']}
        items=[(i,ai.merchant(by_id[i])) for i in ids]
        contexts=inputs(data,items)
    key=agent.keys.read().get('key')
    if not key or not data.get('_ai',{}).get('enabled'):
        raise ValueError('Connect AI before requesting a historical preview.')
    decisions=agent.predict(key,contexts)
    if agent.vault.report_snapshot()['revision']!=data['revision']:
        raise Conflict('Your ledger changed. Refresh and preview again.')
    result=[]
    for i,(category,reason),context in zip(ids,decisions,contexts,strict=True):
        entry=dict(id=i,category=category,reason=reason,mode=mode)
        result.append({**entry,'context':context if isinstance(context,dict) else {},
                       'token':signature(agent.review_key,data['revision'],scope,entry)})
    return result


def fingerprint(t):
    return duplicates.digest({k:v for k,v in t.items() if k!='ai_review'})


def apply(data,scope,values,secret):
    if values.get('revision')!=data['revision']:
        raise Conflict('Refresh and review the latest entries.')
    report=review(data,scope)
    rows={t['id']:t for t in data['transactions']}
    plans=[]
    selected=values.get('refunds',[])
    decisions=values.get('decisions',[])
    if (not isinstance(selected,list) or not isinstance(decisions,list) or
            not 1<=len(selected)+len(decisions)<=ai.BATCH):
        raise ValueError('Select up to one batch of changes.')
    for match in selected:
        if match not in report['refunds']:
            raise ValueError('Refund match changed. Refresh and check again.')
        plans.append((match['credits'],match['purchases'],'refund',match['category']))
    eligible={r['id'] for r in report['history']}
    recurring={r['id']:r for r in report['recurring']}
    for row in decisions:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str):
            raise ValueError('Review the purchase again.')
        entry={k:row.get(k) for k in ('id','category','reason','mode')}
        token=signature(secret,data['revision'],scope,entry)
        if not hmac.compare_digest(token.encode(),str(row.get('token','')).encode()):
            raise ValueError('Preview the proposed changes again.')
        if entry['category'] not in ai.CHOICES or entry['category']=='Other expenses':
            raise ValueError('Held purchases require manual review.')
        if entry['mode']=='recurring':
            batch=recurring.get(entry['id'])
            if not batch or batch['category']!=entry['category']:
                raise ValueError('Review these purchases individually.')
            plans.append((batch['ids'],[],'expense',entry['category']))
        elif entry['mode']=='history' and entry['id'] in eligible:
            plans.append(([row['id']],[],'expense',entry['category']))
        else:
            raise ValueError('Review the purchase again.')
    touched=set()
    for ids,purchases,kind,category in plans:
        group=model.uid()
        for i in ids:
            if i in touched:
                raise ValueError('Do not select the same entry twice.')
            touched.add(i)
            t=rows[i]
            model.transaction(dict(t,kind=kind,category=category),data)
            before={k:t[k] for k in FIELDS if k in t}
            if kind=='expense' and len(ids)>1:
                # A group approval confirms existing categories. Never turn
                # hundreds of old rule outcomes into individual examples.
                t['reviewed']=True
                t['ai_review']=dict(group=group,batch_size=len(ids),before=before,after=fingerprint(t))
                continue
            t.update(kind=kind,category=category,classification_source=REVIEW_SOURCE,
                     reviewed=True,ai_example=kind=='expense')
            t['ai_review']=dict(group=group,ids=ids,purchases=purchases,before=before,after=fingerprint(t))
        model.audit(data,'refund_matched' if purchases else 'ai_history_confirmed',group)
    return len(touched)


def undo(data,scope,group):
    view=ownership.scoped(ownership.visible(data),scope)
    rows=[t for t in view['transactions'] if group and t.get('ai_review',{}).get('group')==group]
    record=rows[0]['ai_review'] if rows else {}
    if (not rows or (len(rows)!=record['batch_size'] if 'batch_size' in record
                    else set(record['ids'])!={t['id'] for t in rows})):
        raise ValueError('Review group no longer available.')
    protected=blocked(data)
    if protected is None or any(t['id'] in protected or fingerprint(t)!=t['ai_review']['after'] for t in rows):
        raise ValueError('A reviewed entry has changed. Inspect it before editing.')
    for t in rows:
        record=t.pop('ai_review')
        for k in FIELDS:
            t.pop(k,None)
        t.update(record['before'])
    model.audit(data,'ai_review_undone',group)


def automation(data, scope, skip):
    view = ownership.visible(ownership.scoped(data,scope))
    accounts = {a['id']:a for a in view['accounts'] if not a.get('archived')}
    contexts = {}
    batch = dict(ai.candidates(data, skipped=skip, explain=contexts))
    rows = []
    for t in view['transactions']:
        if t['kind']!='unresolved' or t['account_id'] not in accounts:
            continue
        tid = t['id']
        decision = t.get('ai_decision',{})
        route = decision.get('route')
        if t['status']!='posted':
            reason = 'Waiting for posting'
        elif tid in skip:
            reason = 'Check possible transfer, duplicate or linked payment'
        elif decision:
            reason = 'Undone by you' if decision.get('undone') else 'Held by AI · '+decision['reason']
        elif not safe(t) or t.get('reviewed') or t.get('classification_source'):
            reason = 'Protected entry or changed bank data'
        elif tid in contexts:
            context = contexts[tid] if isinstance(contexts[tid],dict) else {}
            route = context.get('route') or ('refund' if context.get('direction')=='refund' else 'purchase')
            reason = 'Next AI batch' if tid in batch else 'Waiting for a later batch'
            if context.get('group_size',0)>ai.BATCH:
                reason='Group too large for one AI check'
            if not data.get('_ai',{}).get('enabled'):
                reason='AI is off'
            if context.get('review_only'):
                reason+=' · '+context['review_only']
        elif accounts[t['account_id']].get('bank_type') in ('ira','brokerage'):
            reason = 'Check money movement or missing security details'
        elif Decimal(t['amount'])>0:
            reason = 'Credit needs a confirmed source or refund match'
        else:
            reason = 'No verified merchant or recurring payment pattern'
        rows.append(dict(id=tid, reason=reason, route=route, date=t['date']))
    rows.sort(key=lambda r:r['date'],reverse=True)
    return dict(eligibility=rows, offsets=ai.activity.groups_for_review(view,skip))


def register(app,agent,mutate,body,demo):
    # One owner per Maal installation. Keep only the current revision in RAM.
    cache={}

    @app.get('/api/ai/review')
    def ai_review():
        scope=request.args.get('scope','household')
        data=agent.vault.report_snapshot()
        skip=blocked(data)
        if skip is None:
            raise ValueError('Resolve outstanding duplicate and transfer candidates first.')
        summary=review(data,scope,skipped=skip)
        summary.update(automation(data,scope,skip))
        summary['decisions']=[]
        for mode in ('history','recurring'):
            stored=cache.get((data['revision'],scope,mode),{})
            summary['decisions'].extend(stored[r['id']] for r in summary[mode] if r['id'] in stored)
        return jsonify(summary)

    @app.post('/api/ai/review/preview')
    def ai_preview():
        v=body()
        if demo or not agent.lock.acquire(blocking=False):
            raise ValueError('AI unavailable or busy. Try again shortly.')
        try:
            data=agent.vault.report_snapshot()
            if str(data['revision'])!=request.headers.get('If-Match'):
                raise Conflict('Refresh before previewing.')
            scope=model.choice(v.get('scope'),ownership.SCOPES)
            ids=v.get('ids')
            if (not isinstance(ids,list) or not 1<=len(ids)<=ai.BATCH or
                    not all(isinstance(i,str) for i in ids) or len(set(ids))!=len(ids)):
                raise ValueError('Select a valid batch.')
            for key in list(cache):
                if key[0]!=data['revision']:
                    del cache[key]
            mode=model.choice(v.get('mode','history'),('history','recurring'))
            stored=cache.setdefault((data['revision'],scope,mode),{})
            missing=[i for i in ids if i not in stored]
            if missing:
                new=preview(agent,data,scope,missing,mode)
                stored.update({d['id']:d for d in new})
            return jsonify(decisions=[stored[i] for i in ids])
        finally:
            agent.lock.release()

    @app.post('/api/ai/review/apply')
    def ai_review_apply():
        v=body()
        return mutate(lambda data:apply(data,v.get('scope'),v,agent.review_key))

    @app.post('/api/ai/review/undo')
    def ai_review_undo():
        v=body()
        return mutate(lambda data:undo(data,v.get('scope'),v.get('group')))
