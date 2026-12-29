"""Receipt evidence and reversible reporting allocations. Never creates postings."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
import re

from . import categories, amazon_mail

CHOICES=[c['id'] for g in categories.GROUPS if g['type']=='spending' for c in g['children']]
RULES=[
    ('Personal care',r'massage guns?|hair brushes?|skin care|skincare|body wash|sunscreen'),
    ('Healthcare',r'acne treatment|blood pressure monitor|medical tape'),
    ('Personal shopping',r'passport holders?|earpods|screen protectors|keyboard cases|(?:ipad|tablet|phone) cases?|luggage|suitcases?|jeans|hoodies'),
    ('Household purchases',r'surge protectors?|vacuum cleaners?|bed sheets?|pillowcases?|bath towels?|laundry detergent'),
    ('Education',r'school supplies|workbook|textbook|phonics|flash cards'),
    ('Groceries',r'protein bars?|cereal|olive oil|pasta|snacks?|oatmeal'),
    ('Entertainment',r'board game|gaming controller|video game|puzzle|lego'),
    ('Personal care',r'shampoo|conditioner|moisturizer|hair gel|nail clippers|deodorant|back scrubber|perfume'),
    ('Healthcare',r'splint|bandages?|thermometer|first aid|hand brace'),
    ('Personal shopping',r't.shirt|shoes|socks|slippers|headphones|screen protector|keyboard case|earbuds|sneakers'),
    ('Household purchases',r'detergent|paper towels|soap dispenser|dish soap|batteries|bed frame|space heater|trash bags')
]

# Subject labels are whole phrases. Never guess from part of a mixed department.
DEPARTMENTS={
    'Household purchases':('household supplies','household essentials','furniture','kids furniture',
        'furniture hardware','hardware','tools','bedding','vacuums','vacuum cleaners','kitchenware',
        'bathroom fixtures','garden','surge protectors','space heaters','cleaning supplies'),
    'Personal shopping':('shoes','apparel','clothing','luggage','laptop accessories',
        'computer accessories','wireless accessories','device accessories','headphones'),
    'Personal care':('personal care','skincare','skin care','hair care','oral care','bath & body'),
    'Groceries':('groceries','grocery','snacks','pantry staples'),
    'Education':('school supplies','textbooks','workbooks'),
    'Entertainment':('board games','video games','toys & games'),
    'Healthcare':('first aid','medical supplies'),
}


def department(store,title):
    return store.get('rules',{}).get(product(title)) or next(
        (cat for cat,labels in DEPARTMENTS.items() if title.casefold() in labels),None)


def eligible(data):
    accounts={a['id'] for a in data['accounts'] if not a.get('hidden') and
              not a.get('archived') and a['currency']=='USD'}
    for t in data['transactions']:
        if (t['account_id'] in accounts and t['status']=='posted' and not t.get('source_changed')
                and t['kind'] in ('expense','refund') and t['category'] in CHOICES
                and re.search(r'\b(?:amazon|amzn)\b', t['description']+' '+(t.get('bank_payee') or ''),re.I)
                and not re.search(r'\b(?:prime|audible|digital|video|kindle|aws)\b',t['description'],re.I)):
            yield t


def tag(t):
    return [t.get(k) for k in ('account_id','date','amount','kind','category','description')]


def active(t,link):
    return link and t.get('status')=='posted' and not t.get('source_changed') and tag(t)==link['tag']


def postings(data):
    """Transient category lines only for reports. Bank matching always sees originals."""
    links=data.get('_receipts',{}).get('links',{})
    if not links:
        yield from data['transactions']
        return
    for t in data['transactions']:
        link=links.get(t.get('id'))
        if not active(t,link):
            yield t
            continue
        for idx,row in enumerate(link['rows']):
            yield dict(t,id=t['id']+'~'+str(idx),receipt_parent=t['id'],description=row['title'],
                       category=row['category'],amount=row['amount'],budget_detail={})


def product(title):
    return sha256(' '.join(title.casefold().split()).encode()).hexdigest()[:24]


def suggestion(store,title):
    saved=store.get('rules',{}).get(product(title))
    if saved:
        return saved
    found={cat for cat,words in RULES if re.search(r'\b(?:'+words+r')\b',title,re.I)}
    if re.search(r'\b(?:ipad|tablet)\b.{0,60}\bcase\b',title,re.I):
        found.add('Personal shopping')
    if found=={'Healthcare','Personal care'} and re.search(r'\bacne treatment\b',title,re.I):
        return 'Healthcare'
    return next(iter(found)) if len(found)==1 else None


def parts(event):
    """Allocate the net difference by item value, distributing spare cents exactly."""
    total=event['total']
    if not total or not event['items'] or event['currency']!='USD':
        return []
    weights=[(i['unit'] or 0)*i['qty'] for i in event['items']]
    if len(weights)==1:
        return [total]
    if not all(weights):
        return []
    base=sum(weights)
    amounts=[w*total//base for w in weights]
    for i in sorted(range(len(weights)),key=lambda i:-(weights[i]*total%base))[:total-sum(amounts)]:
        amounts[i]+=1
    return amounts


def verified(e):
    return (e.get('message') and e.get('recipient_ok') and e.get('total') and e['currency']=='USD'
            and not (e.get('hold') or e.get('ignored') or e.get('last4')))


def nearby_charge(e,t):
    return (t['kind']=='expense' and -Decimal(t['amount'])*100==e['total']
            and -2<=(date.fromisoformat(t['date'])-date.fromisoformat(e['date'])).days<=10)


def combined_rows(store,order,ships):
    """Use actual shipment amounts when their contents and cents reconcile to one order."""
    if (not 2<=len(ships)<=12 or not all(verified(s) for s in ships)
            or not verified(dict(order,hold=order.get('hold') and not order.get('repeated_heading')))
            or sum(s['total'] for s in ships)!=order['total']
            or any(not 0<=(date.fromisoformat(s['date'])-date.fromisoformat(order['date'])).days<=10
                   for s in ships)):
        return
    if not order['items']:
        label=order.get('hint','')
        cat=department(store,label)
        if cat and all(not s['items'] and s.get('hint')==label for s in ships):
            return [dict(title=label,category=cat,cents=s['total']) for s in ships]
        return
    def contents(items):
        return Counter((i['title'],i['unit'],i['qty']) for i in items)
    if contents(order['items'])!=contents(i for s in ships for i in s['items']):
        return
    rows=[]
    for s in ships:
        amounts=parts(s)
        base=sum((i['unit'] or 0)*i['qty'] for i in s['items'])
        if not amounts or not base<=s['total']<=base*1.15:
            return
        for item,n in zip(s['items'],amounts):
            cat=suggestion(store,item['title'])
            if not cat:
                return
            rows.append(dict(title=item['title'],category=cat,cents=n))
    return rows


def purchase_evidence(store,groups,group,tx,linked):
    """Choose stronger order evidence only when the bank independently confirms it."""
    orders=[e for e in group if e['kind']=='order']
    ships=[e for e in group if e['kind']=='shipment']
    if (len(orders)!=1 or not ships or len(group)!=1+len(ships)
            or len({bool(e.get('second_recipient')) for e in group})>1
            or any(e['id'] in linked or e.get('ignored') or e['id'] in store.get('prior_receipts',[]) for e in group)
            or orders[0]['order'] in store.get('approved',{})):
        return group
    order=orders[0]
    account=store['settings']['account']
    def posting(e):
        found=[t for t in tx if nearby_charge(e,t)]
        if len(found)==1 and found[0]['account_id']==account:
            return found[0]
    t=posting(order)
    if not t or t['id'] in store.get('links',{}):
        return group
    if len(ships)==1:
        s=ships[0]
        if not verified(s):
            return group
        if (order.get('summary_block') and order['hold'] and order['currency']=='USD'
                and order['total']==s['total'] and s['date']>=order['date'] and nearby_charge(s,t)):
            return [s]
        # A single dispatch can contain two separately billed orders.
        labels=[x.strip().casefold() for x in s.get('hint','').split(',')]
        label=order.get('hint','').casefold()
        if (len(set(labels))==len(labels)==2 and label in labels and verified(order)
                and not order['items'] and department(store,label)
                and 0<=(date.fromisoformat(s['date'])-date.fromisoformat(order['date'])).days<=4
                and not any(nearby_charge(s,x) for x in tx)):
            others=[g[0] for g in groups.values() if len(g)==1 and g[0]['kind']=='order'
                    and bool(g[0].get('second_recipient'))==bool(order.get('second_recipient'))
                    and verified(g[0]) and g[0]['date']==order['date'] and not g[0]['items']
                    and g[0].get('hint','').casefold() in set(labels)-{label}
                    and g[0]['total']+order['total']==s['total']]
            if len(others)==1 and department(store,others[0]['hint'])==department(store,label):
                other=posting(others[0])
                if (other and other['id']!=t['id'] and other['date']==t['date']
                        and (other['id'] not in store.get('links',{})
                             or store['links'][other['id']]['event']==others[0]['id'])):
                    return [dict(order,dispatch=[s['id']])]
        return group
    rows=combined_rows(store,order,ships)
    if not rows:
        return group
    # A separate component charge is ambiguous unless another complete order
    # and its shipment independently explain that exact posting.
    for s in ships:
        for part in tx:
            if not nearby_charge(s,part):
                continue
            pairs=[g for g in groups.values() if len(g)==2 and {e['kind'] for e in g}=={'order','shipment'}
                   and all(verified(e) and e['items'] and e['total']==s['total'] and nearby_charge(e,part) for e in g)
                   and g[0]['items']==g[1]['items'] and g[0]['items']!=s['items']
                   and any(e['kind']=='shipment' and e['date']==part['date'] for e in g)]
            if (len(pairs)!=1 or posting(pairs[0][0])!=part or
                    (part['id'] in store.get('links',{}) and
                     store['links'][part['id']]['event'] not in {e['id'] for e in pairs[0]})):
                return group
    return [dict(order,hold=False,billed_rows=rows,dispatch=sorted(s['id'] for s in ships))]


def propose(data):
    store=data.get('_receipts',{})
    links=store.get('links',{})
    linked={v['event'] for v in links.values()}
    groups=defaultdict(list)
    for r in store.get('events',{}).values():
        groups[r['order']].append(r)
    tx=list(eligible(data))
    counts=Counter()
    offers=[]
    config=store.get('settings',{})
    extended=config.get('auto') and config.get('extended')
    evidence={}
    for group in groups.values():
        if extended:
            group=purchase_evidence(store,groups,group,tx,linked)
        evidence[group[0]['order']]=group
        shipped=any(r['kind']=='shipment' for r in group)
        cancelled=any(r['kind']=='cancel' for r in group)
        for r in group:
            if r['kind']=='cancel' or r.get('ignored') or r['id'] in linked:
                continue
            if r['kind']=='order' and (shipped or cancelled):
                continue
            if r['kind']=='shipment' and any(e['kind']=='order' and e['id'] in linked for e in group):
                continue
            rows=[dict(i,category=suggestion(store,i['title'])) for i in r['items']]
            want='refund' if r['kind']=='refund' else 'expense'
            def distance(t):
                return (date.fromisoformat(t['date'])-date.fromisoformat(r['date'])).days
            nearby=[t for t in tx if t['id'] not in links and t['kind']==want and -2<=distance(t)<=30]
            nearby.sort(key=lambda t:abs(distance(t)))
            matches=[t for t in nearby if r['currency']=='USD' and abs(Decimal(t['amount']))*100==r['total']]
            if extended and r['order'] not in store.get('approved',{}):
                matches=[t for t in matches if distance(t)<=10]
            counts.update(t['id'] for t in matches)
            amounts=parts(r)
            for i,val in zip(rows,amounts):
                i['cents']=val
            reason='Confirm this purchase'
            if cancelled:
                reason='Cancellation on this order'
            elif r.get('hold') or r.get('last4'):
                reason='Verify payment and order details'
            elif not matches:
                reason='No exact posted amount'
            elif len(matches)>1:
                reason='Multiple matching charges'
            elif not r['recipient_ok']:
                reason='Verify recipient'
            elif not rows or not all(i['category'] for i in rows):
                reason='Check item categories'
            offers.append(dict(**{**r,'items':rows},matches=[t['id'] for t in matches],
                               candidates=[t['id'] for t in nearby],reason=reason))
    indexed={t['id']:t for t in tx}
    for offer in offers:
        if len(offer['matches'])==1 and counts[offer['matches'][0]]>1:
            offer['reason']='Competing receipts'
        entry=store.get('approved',{}).get(offer['order'])
        if entry:
            if not offer['matches'] and same_purchase(store,offer,entry):
                wait_for_posting(offer,30)
        elif config.get('auto') and config.get('extended'):
            plan_purchase(store,offer,evidence[offer['order']],indexed,counts)
    return sorted(offers,key=lambda r:r['date'],reverse=True)


def wait_for_posting(r,days):
    if (date.today()-date.fromisoformat(r['date'])).days<=days:
        r.update(waiting=True,reason='Waiting for a posted amount')
    else:
        r['reason']='No matching posting in the expected window'


def plan_purchase(store,r,group,tx,claims):
    """Compute both the review explanation and the allocation from the same evidence."""
    def flag(reason):
        r['reason']=reason
    account=store['settings']['account']
    credit=r['kind']=='refund'
    if not r.get('message') or not r.get('recipient_ok'):
        return flag('Verify recipient and email source')
    if r['currency']!='USD' or not r['total'] or r.get('last4') or r.get('hold'):
        return flag('Check payment details and total')
    if r['id'] in store.get('prior_receipts',[]):
        return flag('Received before automatic matching was enabled')
    if any(e['kind']=='cancel' for e in group):
        return flag('Cancellation on this order')
    if len(r['matches'])>1 or any(claims[k]!=1 for k in r['matches']):
        return
    if credit:
        originals=[(tx[k],link) for k,link in store.get('links',{}).items()
                   if k in tx and store['events'][link['event']]['order']==r['order']]
        if len(originals)!=1 or sum(e['kind']=='refund' for e in group)!=1:
            return flag('Verify the original purchase')
        original,link=originals[0]
        if (not active(original,link) or original['kind']!='expense' or original['account_id']!=account
                or original['date']>r['date'] or -Decimal(original['amount'])*100!=r['total']
                or store['events'][link['event']]['total']!=r['total']):
            return flag('Check partial or changed refund')
        rows=[dict(title=i['title'],category=i['category'],cents=int(-Decimal(i['amount'])*100))
              for i in link['rows']]
    elif r.get('billed_rows'):
        rows=r['billed_rows']
    else:
        if not same_purchase(store,r,dict(event=r['id'],total=r['total']),group):
            return flag('Check split shipments or different order totals')
        # Prefer itemized evidence even when the shipment only names a department.
        details=[e for e in group if e['items']]
        hints={e['hint'].casefold() for e in group if e.get('hint')}
        if details:
            e=details[0]
            if any(x['items']!=e['items'] for x in details):
                return flag('Order and shipment items differ')
            base=sum((i['unit'] or 0)*i['qty'] for i in e['items'])
            amounts=parts(e)
            if not amounts or not base<=r['total']<=base*1.15:
                return flag('Check the item prices and adjustments')
            rows=[dict(title=i['title'],category=suggestion(store,i['title']),cents=n)
                  for i,n in zip(e['items'],amounts)]
            if r['kind']=='order' and base!=r['total'] and len({row['category'] for row in rows})>1:
                return flag('Verify the split when the shipments arrive')
            for hint in hints:
                cat=department(store,hint)
                if cat and any(row['category']!=cat for row in rows):
                    return flag('Check conflicting product categories')
        elif len(hints)==1:
            title=next(e['hint'] for e in group if e.get('hint'))
            rows=[dict(title=title,category=department(store,title),cents=r['total'])]
        else:
            return flag('Check missing or mixed product details')
    if (not 1<=len(rows)<=80 or any(i['category'] not in CHOICES or not 0<i['cents']<100_000_000
            or not 1<=len(i['title'].strip())<=450 or re.search(r'@|\d{10,}',i['title']) for i in rows)):
        return flag('Choose a category for the unrecognized items')
    if not r['matches']:
        return wait_for_posting(r,10)
    t=tx[r['matches'][0]]
    if t['account_id']!=account:
        return flag('Exact amount on another account')
    if (Decimal(t['amount'])*100!=(r['total'] if credit else -r['total'])
            or not -2<=(date.fromisoformat(t['date'])-date.fromisoformat(r['date'])).days<=10
            or not re.search(r'\b(?:amazon(?:\.com)?|amzn)(?=[\s*]|$)',t['description'],re.I)):
        return flag('Verify merchant, payment direction and posting date')
    if (t['category']!='Household purchases' and any(i['category']!=t['category'] for i in rows)
            or t.get('classification_source')=='Manually classified' or t.get('budget_detail')
            or t.get('classification_issue')):
        return flag('Check the existing bank category')
    r.update(waiting=True,reason='Ready for the next receipt sync',allocation=rows)


def allocate(data,values,auto=False):
    store=data.setdefault('_receipts',{})
    links=store.setdefault('links',{})
    event=store.get('events',{}).get(values.get('event'))
    if not event or event['kind']=='cancel' or event.get('ignored'):
        raise ValueError('Choose an active receipt.')
    ids=values.get('ids')
    if not isinstance(ids,list) or not 1<=len(ids)<=12 or not all(isinstance(x,str) for x in ids) or len(set(ids))!=len(ids):
        raise ValueError('Choose one or more distinct charges.')
    tx={t['id']:t for t in eligible(data)}
    if any(uid not in tx or uid in links for uid in ids) or any(l['event']==event['id'] for l in links.values()):
        raise ValueError('Receipt or charge already linked or unavailable.')
    credit=event['kind']=='refund'
    if len({tx[i]['account_id'] for i in ids})!=1 or any((tx[i]['kind']=='refund')!=credit for i in ids):
        raise ValueError('Use one account and the correct payment direction.')
    for uid in ids:
        if not -2<=(date.fromisoformat(tx[uid]['date'])-date.fromisoformat(event['date'])).days<=30:
            raise ValueError('Check the original receipt date.')
    rows=values.get('rows')
    if not isinstance(rows,list) or not 1<=len(rows)<=80:
        raise ValueError('Add at least one product.')
    buckets=defaultdict(list)
    for item in rows:
        if not isinstance(item,dict) or item.get('id') not in ids or item.get('category') not in CHOICES:
            raise ValueError('Choose a charge and spending category for each item.')
        title=item.get('title')
        if not isinstance(title,str) or not 1<=len(title.strip())<=450 or '@' in title or re.search(r'\d{10,}',title):
            raise ValueError('Enter a short product name without personal details.')
        cents=item.get('cents')
        if type(cents)!=int or not 0<cents<100_000_000:
            raise ValueError('Enter a positive item amount in dollars and cents.')
        category=item['category']
        buckets[item['id']].append(dict(title=title.strip(),category=category,
            amount=format(Decimal(cents if credit else -cents)/100,'.2f')))
        if not auto and item.get('remember') is True:
            store.setdefault('rules',{})[product(title)]=category
    for uid in ids:
        t=tx[uid]
        if not buckets[uid] or sum(Decimal(i['amount']) for i in buckets[uid])!=Decimal(t['amount']):
            raise ValueError('Item totals must match each bank record exactly.')
        links[uid]=dict(event=event['id'],tag=tag(t),rows=buckets[uid],automatic=auto)
    store.get('approved',{}).pop(event['order'],None)


def same_purchase(store,r,approval,group=None):
    """Only an unchanged order or its single matching shipment can use an approval."""
    if group is None:
        group=[e for e in store['events'].values() if e['order']==r['order']]
    ids={e['id'] for e in group}
    return (approval['event'] in ids and len(group)==len({e['kind'] for e in group})
            and len({bool(e.get('second_recipient')) for e in group})==1
            and not any(link['event'] in ids for link in store.get('links',{}).values())
            and all(e['kind'] in ('order','shipment') and e['currency']=='USD'
                    and e['total']==approval['total'] and e.get('message') and e.get('recipient_ok')
                    and not (e.get('last4') or e.get('hold') or e.get('ignored')) for e in group))


def approve(data,v):
    store=data['_receipts']
    r=next((e for e in propose(data) if e['id']==v.get('event')),None)
    if (not r or not store.get('settings',{}).get('recipient') or not r.get('hint')
            or not 0<(r['total'] or 0)<100_000_000 or r['matches']
            or v.get('category') not in CHOICES
            or not any(a['id']==v.get('account') and a['currency']=='USD'
                       and not a.get('hidden') and not a.get('archived') for a in data['accounts'])):
        raise ValueError('Choose a pending receipt, a visible USD account and a category.')
    entry=dict(event=r['id'],total=r['total'],account=v['account'],category=v['category'],title=r['hint'])
    if not same_purchase(store,r,entry):
        raise ValueError('Verify the order and payment details manually.')
    store.setdefault('approved',{})[r['order']]=entry


def match_approved(data,r,entry,tx,claims):
    store=data['_receipts']
    if (len(r['matches'])!=1 or claims[r['matches'][0]]!=1 or not same_purchase(store,r,entry)
            or (r.get('hint') and r['hint'].casefold()!=entry['title'].casefold())):
        return False
    t=tx[r['matches'][0]]
    original=store['events'][entry['event']]
    if (t['account_id']!=entry['account'] or t['kind']!='expense'
            or Decimal(t['amount'])*100!=-entry['total']
            or t['category'] not in ('Household purchases',entry['category'])
            or t.get('classification_source')=='Manually classified' or t.get('budget_detail')
            or not re.search(r'\b(?:amazon(?:\.com)?|amzn)(?=[\s*]|$)',t['description'],re.I)
            or not -2<=(date.fromisoformat(t['date'])-date.fromisoformat(original['date'])).days<=30):
        return False
    row=dict(id=t['id'],title=entry['title'],category=entry['category'],cents=entry['total'])
    allocate(data,dict(ids=[t['id']],event=r['id'],rows=[row]),True)
    return True


def automatic(data):
    store=data.get('_receipts',{})
    config=store.get('settings',{})
    approved=dict(store.get('approved',{}))
    if not (config.get('auto') or approved) or not config.get('recipient'):
        return 0
    tx={t['id']:t for t in eligible(data)}
    count=0
    offers=propose(data)
    claims=Counter(uid for offer in offers for uid in offer['matches'])
    for r in offers:
        if r['order'] in approved:
            count+=match_approved(data,r,approved[r['order']],tx,claims)
            continue
        if not config.get('auto'):
            continue
        if config.get('extended'):
            if r.get('allocation'):
                uid=r['matches'][0]
                rows=[dict(i,id=uid) for i in r['allocation']]
                allocate(data,dict(ids=[uid],event=r['id'],rows=rows),True)
                if r.get('dispatch'):
                    store['links'][uid]['dispatch']=r['dispatch']
                count+=1
            continue
        if (r['kind']!='shipment' or not r.get('message') or r['reason']!='Confirm this purchase'
                or not r['items'] or any(not i.get('cents') for i in r['items'])
                or r.get('hold') or not r.get('recipient_ok') or r.get('last4')):
            continue
        uid=r['matches'][0]
        t=tx[uid]
        if (t['account_id']!=config.get('account') or t['category']!='Household purchases'
                or abs((date.fromisoformat(t['date'])-date.fromisoformat(r['date'])).days)>4
                or any(e['kind']=='order' and e['order']==r['order'] and
                       any(link['event']==e['id'] for link in store.get('links',{}).values())
                       for e in store.get('events',{}).values())):
            continue
        base=sum(i['unit']*i['qty'] for i in r['items'])
        if not base<=r['total']<=base*1.15:
            continue
        allocate(data,dict(ids=[uid],event=r['id'],rows=[dict(i,id=uid) for i in r['items']]),True)
        count+=1
    return count


def ingest(data,events,*,allow_auto=True):
    store=data.setdefault('_receipts',{})
    existing=store.setdefault('events',{})
    added=0
    for e in events:
        if e and e['id'] not in existing:
            existing[e['id']]=e
            added+=1
    cancelled={e['order'] for e in existing.values() if e['kind']=='cancel'}
    for link in store.get('links',{}).values():
        original=existing[link['event']]
        if original['order'] in cancelled:
            link['cancel_warning']=True
        if added and link['automatic'] and original['kind']=='order':
            shipments=[e for e in existing.values() if e['order']==original['order'] and e['kind']=='shipment']
            if link.get('dispatch')==sorted(e['id'] for e in shipments):
                continue
            if len(shipments)>1 or any(e['total']!=original['total'] or e['currency']!='USD'
                    or bool(e.get('second_recipient'))!=bool(original.get('second_recipient'))
                    or e.get('hold') or not e.get('recipient_ok') or e.get('last4')
                    or (e.get('hint') and original.get('hint') and e['hint'].casefold()!=original['hint'].casefold())
                    or (e['items'] and e['items']!=original['items']) for e in shipments):
                link['shipment_warning']=True
    return dict(added=added,automatic=automatic(data) if allow_auto else 0)


def change(data,v):
    store=data.setdefault('_receipts',{})
    action=v.get('action')
    if action=='approve':
        return approve(data,v)
    if action=='revoke':
        order=store.get('events',{}).get(v.get('event'),{}).get('order')
        if not store.get('approved',{}).pop(order,None):
            raise ValueError('Choose a pending approval.')
        return
    if action=='apply':
        return allocate(data,v)
    if action=='unlink':
        links=store.setdefault('links',{})
        link=links.get(v.get('id'))
        if not link:
            raise ValueError('Refresh receipts.')
        for uid in list(links):
            if links[uid]['event']==link['event']:
                del links[uid]
        store['events'][link['event']]['hold']=True
        store['events'][link['event']].pop('repeated_heading',None)
        store['events'][link['event']].pop('summary_block',None)
        return
    if action=='ignore':
        event=store.get('events',{}).get(v.get('event'))
        if not event or any(l['event']==event['id'] for l in store.get('links',{}).values()):
            raise ValueError('Choose an unlinked receipt.')
        event.update(ignored=not event.get('ignored'),hold=True)
        event.pop('repeated_heading',None)
        event.pop('summary_block',None)
        store.get('approved',{}).pop(event['order'],None)
        return
    if action=='settings':
        account=v.get('account','')
        recipient=' '.join(str(v.get('recipient','')).split())[:120]
        sender=str(v.get('sender','')).strip().casefold()
        if sender and not re.fullmatch(r'[^@\s]{1,64}@[^@\s]{1,160}',sender):
            raise ValueError('Enter the forwarding address.')
        if v.get('auto') and (not account or not recipient or ' - ' not in recipient):
            raise ValueError('Choose a payment account and enter the complete recipient line.')
        if account and account not in {a['id'] for a in data['accounts'] if not a.get('hidden') and
                                       not a.get('archived') and a['currency']=='USD'}:
            raise ValueError('Choose a visible USD account.')
        old=store.get('settings',{})
        other=' '.join(str(v.get('second_recipient','')).split())
        if other and (len(other)>120 or ' - ' not in recipient or ' - ' not in other
                      or other.casefold()==recipient.casefold()
                      or other.split(' - ')[0].casefold()!=recipient.split(' - ')[0].casefold()):
            raise ValueError('Use the same recipient name with a different exact delivery location.')
        if old.get('recipient')!=recipient or old.get('sender')!=sender:
            store.pop('approved',None)
            for e in store.get('events',{}).values():
                e['recipient_ok']=False
                e.pop('summary_block',None)
        elif old.get('second_recipient') and old['second_recipient']!=other:
            for e in store.get('events',{}).values():
                if e.get('second_recipient'):
                    e['recipient_ok']=False
                    e.pop('summary_block',None)
                    store.get('approved',{}).pop(e['order'],None)
        extended=v.get('auto') is True and v.get('extended') is True
        if extended and (not old.get('extended') or account!=old.get('account')):
            store['prior_receipts']=list(store.get('events',{}))
        store['settings']=dict(recipient=recipient,account=account,sender=sender,auto=v.get('auto') is True,
                               extended=extended)
        if other:
            store['settings']['second_recipient']=other
        return
    raise ValueError('Unknown receipt action.')


def review_count(data):
    store=data.get('_receipts',{})
    if not store.get('events'):
        return 0
    links=store.get('links',{})
    return sum(not r.get('waiting') for r in propose(data))+sum(
        1 for t in eligible(data) if (link:=links.get(t['id'])) and
        (not active(t,link) or link.get('cancel_warning') or link.get('shipment_warning')))


def preview(data):
    store=data.get('_receipts',{})
    linked=store.get('links',{})
    tx=list(eligible(data))
    ids={t['id'] for t in tx}
    events=store.get('events',{})
    links={t['id']:dict(rows=l['rows'],automatic=l['automatic'],receipt=events[l['event']],
                    changed=l.get('shipment_warning',False),cancelled=l.get('cancel_warning',False),stale=not active(t,l))
           for t in tx if (l:=linked.get(t['id']))}
    return dict(offers=propose(data),links=links,transactions=sorted(ids),choices=CHOICES,
                approved=store.get('approved',{}),
                ignored=[e for e in events.values() if e.get('ignored')],
                cancelled=sum(e['kind']=='cancel' for e in events.values()),
                settings=store.get('settings',{}))


def import_messages(data,values):
    import base64
    files=values.get('files')
    if not isinstance(files,list) or not 1<=len(files)<=24:
        raise ValueError('Choose up to 24 emails.')
    events=[]
    skipped=[]
    for index,encoded in enumerate(files):
        try:
            raw=base64.b64decode(encoded,validate=True)
            if not re.search(rb'(?im)^(?:mime-version|content-type|subject|from):',raw[:2000]) or raw.lstrip().startswith(b'---'):
                batch=amazon_mail.extract(raw.decode(),many=True)
            else:
                batch=amazon_mail.parse(raw,many=True)
        except Exception:
            batch=None
        if batch:
            events.extend(batch)
        else:
            skipped.append(index)
    result=ingest(data,events,allow_auto=False)
    return dict(result,skipped=skipped,repeated=len(events)-result['added'])


def refresh_messages(data,batch):
    """Replace matching Gmail evidence only. Preserve manual decisions and links."""
    store=data.setdefault('_receipts',{})
    events=store.setdefault('events',{})
    linked={link['event'] for link in store.get('links',{}).values()}
    prior={(e['message'],e['order'],e['kind']):e for e in events.values() if e.get('message')}
    fresh=[]
    for uid,group in batch.items():
        for e in group or ():
            old=prior.get((uid,e['order'],e['kind']))
            if old:
                if old['id'] in linked or old.get('ignored'):
                    continue
                if (old['items'] and not e['items']) or (old['total'] and not e['total']):
                    continue
                if old.get('hold'):
                    e['hold']=True
                    for key in ('repeated_heading','summary_block'):
                        if not old.get(key):
                            e.pop(key,None)
                events.pop(old['id'],None)
            fresh.append(e)
    ingest(data,fresh,allow_auto=False)


def register(app,vault,mutate,body,demo,origin):
    from flask import jsonify
    from . import receipt_sync, ai
    sync=receipt_sync.register(app,vault,mutate,body,demo,origin)

    @app.get('/api/receipts')
    def receipts_list():
        data=vault.report_snapshot()
        return jsonify(**preview(data),sync=sync.status(data),revision=data['revision'])

    @app.post('/api/receipts')
    def receipts_change():
        v=body()
        if v.get('action')=='import':
            return mutate(lambda d:import_messages(d,v))
        if v.get('action')=='suggest':
            if demo:
                raise ValueError('Connect AI first.')
            data=vault.report_snapshot()
            event=data.get('_receipts',{}).get('events',{}).get(v.get('event'))
            if not event or not data.get('_ai',{}).get('enabled'):
                raise ValueError('Connect AI in Settings first.')
            key=app.extensions['ai'].keys.read().get('key')
            if not key:
                raise ValueError('Connect AI first.')
            names=[re.sub(r'[^A-Za-z ]',' ',i['title'])[:96] for i in event['items'][:20]]
            if not names:
                raise ValueError('No product titles found.')
            try:
                decisions=ai.validate(ai.classify(key,names),len(names))
            except Exception:
                raise ValueError('AI suggestions unavailable. No changes made.') from None
            return jsonify(suggestions=[c if c in CHOICES else None for c,_ in decisions])
        return mutate(lambda d:change(d,v))
