import base64
import copy
from email.message import EmailMessage

import pytest
from maal import amazon_mail, flex, model, receipts, receipt_sync, vault


SENDER='shipment-tracking' + '@amazon.com'


def sample(kind='Shipped',number='111-1234567-7654321'):
    return f"""---------- Forwarded message ---------
From: Amazon.com <{SENDER}>
Date: Tue, 5 May 2026 17:10:11 +0000
Subject: {kind}: household items
To: shop@example.test
Your Orders
Buy Again
Example - CITY, ST
Order # {number}
Track package
* Paper towels
Quantity: 2
5.00 USD
* Protein bars
Quantity: 1
10.00 USD
Total
21.01 USD
View related transactions in Your Transactions"""


def mail():
    msg=EmailMessage()
    msg['From']='forward@example.test'
    msg['Subject']='Fwd: Shipped: household items'
    msg['Date']='Wed, 2 Dec 2026 18:00:00 +0000'
    msg.set_content(sample())
    msg.add_alternative('<html><body><div>'+sample().replace('<'+SENDER+'>',
        '&lt;'+SENDER+'&gt;').replace('\n','<br>')+'</div></body></html>',subtype='html')
    return msg.as_bytes()


def fixture():
    d=vault.empty()
    d['accounts']=[dict(id='a',currency='USD',name='Example',type='liability',bank_type='credit')]
    d['transactions']=[dict(id='p',account_id='a',kind='expense',date='2026-05-06',amount='-21.01',
         description='Amazon Marketplace',category='Household purchases',status='posted',reviewed=True)]
    receipts.change(d,dict(action='settings',sender='forward@example.test',recipient='Example - CITY, ST',account='a',auto=True))
    return d


def event():
    return amazon_mail.parse(mail(),trusted='forward@example.test',recipient='Example - CITY, ST',message='msg1')


def test_forward():
    r=event()
    assert r['date']=='2026-05-05' and r['recipient_ok']
    assert r['items'][0]==dict(qty=2,unit=500,title='Paper towels')
    assert receipts.parts(r)==[1051,1050]
    assert amazon_mail.parse(mail(),trusted='wrong@example.test') is None
    assert amazon_mail.extract(sample('Delivered')) is None
    assert amazon_mail.extract(sample().replace('Total','Security code')) is None
    assert amazon_mail.extract(sample()+'\n222-2345678-2345678') is None
    assert amazon_mail.extract(sample('Item cancelled successfully'))['kind']=='cancel'
    assert amazon_mail.extract(sample('Ordered').replace('Total','Grand Total:'))['total']==2101


def test_no_extra_spending():
    d=fixture()
    original=copy.deepcopy(d['transactions'])
    def summary():
        return model.summary(d,'2026-05-01','2026-05-31','USD')
    before=summary()
    assert receipts.ingest(d,[event(),event()])==dict(added=1,automatic=1)
    assert receipts.ingest(d,[dict(event(),message='msg2')])==dict(added=0,automatic=0)
    after=summary()
    assert before['spending']==after['spending']=='21.01'
    assert {c['name']:c['amount'] for c in after['categories']}=={'Groceries':'10.50','Household purchases':'10.51'}
    month=flex.activity(d,'2026','2026-05-31')['2026-05']
    assert month['groups']=={'food':'10.50','other':'10.51'}
    assert month['spent']['everyday']=='21.01'
    assert original==d['transactions']
    receipts.change(d,dict(action='unlink',id='p'))
    assert receipts.automatic(d)==0
    assert summary()==before


def test_ambiguous_and_cancelled():
    for key in ('duplicate','recipient','pending','other','second','cancel','manual','foreign','hidden','merchant'):
        d=fixture()
        r=event()
        items=[r]
        if key=='duplicate':
            d['transactions'].append(dict(d['transactions'][0],id='p2'))
        if key=='recipient':
            r['recipient_ok']=False
        if key=='other':
            d['transactions'][0]['category']='Groceries'
        if key=='pending':
            d['transactions'][0]['status']='pending'
        if key=='second':
            items.append(amazon_mail.extract(sample(number='111-1234567-1111111')))
        if key=='cancel':
            items.append(amazon_mail.extract(sample('Cancelled')))
        if key=='manual':
            r['message']=None
        if key=='foreign':
            r['currency']='SAR'
        if key=='hidden':
            d['accounts'][0]['hidden']=True
        if key=='merchant':
            d['transactions'][0]['description']='Amazon Prime'
        assert not receipts.ingest(d,items)['automatic'],key
    d=fixture()
    receipts.ingest(d,[amazon_mail.extract(sample('Ordered')),event()])
    assert len(d['_receipts']['links'])==1
    assert not receipts.propose(d)
    d['transactions'][0]['amount']='-19.00'
    assert list(receipts.postings(d))==d['transactions']


def test_partial_refund_and_split():
    d=fixture()
    t=d['transactions'][0]
    t['amount']='-10.51'
    d['transactions'].extend([dict(t,id='p2',amount='-10.50'),dict(t,id='refund',kind='refund',amount='3.00')])
    r=event()
    refund=amazon_mail.extract(sample('Refund issued'))
    receipts.ingest(d,[r,refund])
    rows=[dict(i,id=uid) for i,uid in zip(next(x for x in receipts.propose(d) if x['kind']=='shipment')['items'],['p','p2'])]
    payload=dict(event=r['id'],ids=['p','p2'],rows=rows)
    with pytest.raises(ValueError):
        receipts.allocate(copy.deepcopy(d),dict(payload,rows=[rows[0]]))
    receipts.allocate(d,payload)
    with pytest.raises(ValueError):
        receipts.allocate(d,payload)
    receipts.allocate(d,dict(event=refund['id'],ids=['refund'],rows=[
        dict(id='refund',title='Protein bars',cents=300,category='Groceries',remember=True)]))
    assert receipts.suggestion(d['_receipts'],'protein bars')=='Groceries'
    assert model.summary(d,'2026-05-01','2026-05-31','USD')['spending']=='18.01'
    receipts.change(d,dict(action='unlink',id='p'))
    assert list(d['_receipts']['links'])==['refund']


def extended():
    d=fixture()
    receipts.change(d,dict(d['_receipts']['settings'],action='settings',extended=True))
    return d


def test_new_subject_only_order_and_later_shipment():
    from datetime import date
    d=extended()
    t=d['transactions'].pop()
    day=date.today().isoformat()
    order=dict(event(),kind='order',items=[],hint='Shoes',date=day)
    receipts.ingest(d,[order])
    assert receipts.propose(d)[0]['waiting'] and receipts.review_count(d)==0
    t['date']=day
    d['transactions'].append(t)
    assert receipts.automatic(d)==1 and receipts.automatic(d)==0
    assert list(receipts.postings(d))[0]['category']=='Personal shopping'
    assert t['category']=='Household purchases'
    shipment=dict(order,id='new',kind='shipment')
    receipts.ingest(d,[shipment])
    assert not receipts.review_count(d) and not receipts.propose(d)
    receipts.ingest(d,[dict(shipment,id='second',total=100)])
    assert receipts.review_count(d)==1 and receipts.preview(d)['links']['p']['changed']
    receipts.change(d,dict(action='unlink',id='p'))
    assert not receipts.automatic(d)


def test_extended_retries_on_empty_inbox_and_preserves_approvals():
    d,t,order=waiting()
    receipts.change(d,dict(d['_receipts']['settings'],action='settings',account='a',auto=True,extended=True))
    d['transactions'].append(t)
    assert receipts.automatic(d)==1 and not d['_receipts']['approved']
    assert list(receipts.postings(d))[0]['category']=='Education'


def test_extended_split_and_refund():
    d=extended()
    r=event()
    assert receipts.ingest(d,[dict(r,id='order',kind='order'),r])['automatic']==1
    credit=dict(d['transactions'][0],id='credit',kind='refund',amount='21.01',date='2026-05-12')
    d['transactions'].append(credit)
    refund=dict(r,id='refund',kind='refund',items=[],date='2026-05-10')
    trial=copy.deepcopy(d)
    assert not receipts.ingest(trial,[dict(refund,total=1100)])['automatic']
    assert receipts.review_count(trial)==1
    assert receipts.ingest(d,[refund])['automatic']==1
    rows=list(receipts.postings(d))
    assert [(i['category'],i['amount']) for i in rows]==[
        ('Household purchases','-10.51'),('Groceries','-10.50'),
        ('Household purchases','10.51'),('Groceries','10.50')]
    assert not receipts.review_count(d) and not receipts.automatic(d)


@pytest.mark.parametrize('case',['unknown','mixed','duplicate','wrong_card','competition','different',
                                 'manual','cancel','partial','edited','late','recipient','old','hold','foreign'])
def test_extended_review_exceptions(case):
    d=extended()
    t=d['transactions'][0]
    r=dict(event(),items=[],hint='Household supplies')
    extra=[]
    if case=='unknown':
        r['hint']='Miscellaneous'
    if case=='mixed':
        r['hint']='Shoes and groceries'
    if case=='duplicate':
        d['transactions'].append(dict(t,id='second'))
    if case=='wrong_card':
        d['accounts'].append(dict(d['accounts'][0],id='b'))
        t['account_id']='b'
    if case=='competition':
        extra.append(dict(r,id='other',order='other'))
    if case=='different':
        extra.append(dict(r,id='order',kind='order',hint='Shoes'))
    if case=='manual':
        r['message']=None
    if case=='cancel':
        extra.append(dict(r,id='x',kind='cancel'))
    if case=='partial':
        extra.append(dict(r,id='x',kind='order',total=4202))
    if case=='edited':
        t['classification_source']='Manually classified'
    if case=='late':
        t['date']='2026-05-19'
    if case=='recipient':
        r['recipient_ok']=False
    if case=='old':
        d=fixture()
        receipts.ingest(d,[r],allow_auto=False)
        receipts.change(d,dict(d['_receipts']['settings'],action='settings',extended=True))
    if case=='hold':
        r['hold']=True
    if case=='foreign':
        r['currency']='EUR'
    assert not receipts.ingest(d,[r]+extra)['automatic']
    assert receipts.review_count(d)>0 and not d['_receipts'].get('links')


def test_second_location_is_explicit_exact_and_revocable():
    d=extended()
    current=d['_receipts']['settings']
    opts=dict(current,action='settings',recipient='Example - PRIMARY, ST')
    with pytest.raises(ValueError):
        receipts.change(d,dict(opts,second_recipient='Another - CITY, ST'))
    receipts.change(d,opts)
    assert not receipt_sync.parse_labeled(mail(),'msg',opts)[0]['recipient_ok']
    receipts.change(d,dict(opts,second_recipient='Example - CITY, ST'))
    e=receipt_sync.parse_labeled(mail(),'msg',d['_receipts']['settings'])[0]
    assert e['recipient_ok'] and e['second_recipient']
    assert receipts.ingest(copy.deepcopy(d),[e])['automatic']==1
    receipts.ingest(d,[e],allow_auto=False)
    receipts.change(d,opts)
    assert not receipts.automatic(d)
    assert not d['_receipts']['events'][e['id']]['recipient_ok']


def parcels():
    order=dict(event(),kind='order')
    one=dict(order,kind='shipment',id='one',total=1001,items=order['items'][:1])
    two=dict(order,kind='shipment',id='two',total=1100,items=order['items'][1:])
    return [order,one,two]


def test_itemized_dispatches_use_shipment_cents_and_never_relink():
    d=extended()
    order,one,two=parcels()
    receipts.ingest(d,[order])
    assert receipts.review_count(d)==1
    assert not receipts.ingest(d,[two])['automatic']
    assert receipts.ingest(d,[one])['automatic']==1
    assert [r['amount'] for r in receipts.postings(d)]==['-11.00','-10.01']
    assert not receipts.propose(d)
    receipts.ingest(d,[dict(event(),order='other',id='another',total=100)])
    assert not receipts.preview(d)['links']['p']['changed']
    receipts.change(d,dict(action='unlink',id='p'))
    assert not receipts.automatic(d)


@pytest.mark.parametrize('problem',['penny','title','recipient','hold','component','double','cancel','manual'])
def test_combined_order_guards(problem):
    d=extended()
    order,one,two=copy.deepcopy(parcels())
    two['items']=copy.deepcopy(two['items'])
    if problem=='penny':
        two['total']-=1
    if problem=='title':
        two['items'][0]['title']='Other product'
    if problem=='recipient':
        one['recipient_ok']=False
    if problem=='hold':
        order['hold']=True
    if problem in ('component','double'):
        d['transactions'].append(dict(d['transactions'][0],id='p2',amount='-10.01' if problem=='component' else '-21.01'))
    if problem=='cancel':
        receipts.ingest(d,[dict(order,id='cancel',kind='cancel')])
    if problem=='manual':
        one['message']=None
    assert not receipts.ingest(d,[order,one,two])['automatic']
    assert receipts.review_count(d)>0


def test_another_order_can_explain_an_apparent_component_charge():
    d=extended()
    order,one,two=parcels()
    d['transactions'].append(dict(d['transactions'][0],id='other',amount='-11.00'))
    separate=dict(two,id='other-order',kind='order',order='other',
                  items=[dict(title='School supplies',unit=1100,qty=1)])
    shipment=dict(separate,kind='shipment',date='2026-05-06',id='other-package')
    assert receipts.ingest(d,[order,one,two,separate,shipment])['automatic']==2
    assert d['_receipts']['links']['other']['event']=='other-package'
    assert d['_receipts']['links']['p']['event']==order['id']
    assert not receipts.automatic(d)


def test_repeated_heading_does_not_release_a_payment_hold():
    text=sample('Ordered').replace('* Protein','Example - CITY, ST\nOrder # 111-1234567-7654321\nView or edit order\n* Protein')
    for extra in ('','Gift card','Split payment','Payment method'):
        order=amazon_mail.extract(text.replace('Track package',extra+'\nTrack package'),
                                  recipient='Example - CITY, ST',message='m')
        assert order['hold']
        d=extended()
        assert bool(receipts.ingest(d,[order,*parcels()[1:]])['automatic'])==bool(not extra)


def test_combined_confirmation_requires_independent_shipment():
    text=sample('Ordered').split('* Paper')[0]+'Grand Total: 21.01 USD\n'
    combined=text+'Example - CITY, ST\nOrder # 222-1234567-7654321\nView or edit order\nGrand Total: 8 USD'
    group=amazon_mail.extract(combined,many=True,message='m',recipient='Example - CITY, ST')
    assert all(e.get('summary_block') and e['hold'] for e in group)
    d=extended()
    assert not receipts.ingest(d,group)['automatic']
    assert receipts.ingest(d,[event()])['automatic']==1
    blocked=amazon_mail.extract(combined.replace('Example - CITY, ST','Other - CITY, ST',1),
                                many=True,message='m',recipient='Example - CITY, ST')
    assert not receipts.ingest(extended(),blocked+[event()])['automatic']


def test_two_orders_one_dispatch():
    first=dict(event(),kind='order',hint='Bedding',items=[])
    other=dict(first,id='other',order='other',hint='Furniture',total=1500)
    ship=dict(first,id='ship',kind='shipment',hint='Furniture, Bedding',total=3601)
    d=extended()
    d['transactions'].append(dict(d['transactions'][0],id='second',amount='-15.00'))
    for bad in (dict(ship,total=3600),dict(ship,hint='Bedding, Tools'),dict(ship,recipient_ok=False)):
        trial=copy.deepcopy(d)
        receipts.ingest(trial,[first,other,bad])
        assert 'p' not in trial['_receipts']['links']
    assert receipts.ingest(d,[first,other,ship])['automatic']==2
    assert not receipts.review_count(d)


def test_extended_date_conflicts_and_specific_products():
    for days,expected in [(10,0),(11,1),(17,1)]:
        d=extended()
        d['transactions'].append(dict(d['transactions'][0],id='repeat',date=f'2026-05-{5+days}'))
        assert receipts.ingest(d,[event()])['automatic']==expected
        assert 'repeat' not in d['_receipts'].get('links',{})
    assert receipts.suggestion({},'Tablet protective folding case')=='Personal shopping'
    assert receipts.suggestion({},'Acne treatment gel for skin care')=='Healthcare'
    assert not receipts.department({},'Skin care and Apparel')


def waiting():
    d=fixture()
    d['_receipts']['settings'].update(auto=False,account='')
    t=d['transactions'].pop()
    order=dict(event(),kind='order',items=[],hint='Books')
    receipts.ingest(d,[order])
    receipts.change(d,dict(action='approve',event=order['id'],account='a',category='Education'))
    return d,t,order


def test_one_time_shipment():
    d,t,order=waiting()
    d['transactions'].append(t)
    other=dict(t,id='else',amount='-12.00')
    d['transactions'].append(other)
    other_receipt=dict(event(),order='other',id='else',total=1200)
    ship=dict(order,kind='shipment',message='msg2',id='parcel')
    assert receipts.ingest(d,[ship,other_receipt])['automatic']==1
    view=receipts.preview(d)
    assert not view['approved'] and not view['settings']['auto']
    assert list(view['links'])==['p'] and view['links']['p']['receipt']==ship
    assert view['links']['p']['rows']==[dict(title='Books',category='Education',amount='-21.01')]
    assert t['category']=='Household purchases' and receipts.automatic(d)==0
    receipts.change(d,dict(action='unlink',id='p'))
    assert not receipts.automatic(d)


@pytest.mark.parametrize('case',['duplicate','competing','wrong_card','changed','split','cancel',
                                 'refund','hold','recipient','foreign','late','edited','revoke','ignore'])
def test_pending_safety(case):
    d,t,order=waiting()
    d['transactions'].append(t)
    store=d['_receipts']
    if case=='duplicate':
        d['transactions'].append(dict(t,id='second'))
    if case=='wrong_card':
        d['accounts'].append(dict(d['accounts'][0],id='x'))
        t['account_id']='x'
    if case=='late':
        t['date']='2026-06-15'
    if case=='edited':
        t['classification_source']='Manually classified'
    if case in ('revoke','ignore'):
        receipts.change(d,dict(action=case,event=order['id']))
        assert not store['approved']
    ship=dict(order,kind='shipment',id='new')
    changes={'competing':dict(order='other'),'changed':dict(total=1200),'cancel':dict(kind='cancel'),
             'refund':dict(kind='refund'),'hold':dict(hold=True),'recipient':dict(recipient_ok=False),
             'foreign':dict(currency='EUR')}
    if case in changes:
        ship.update(changes[case])
    if case=='split':
        store['events']['extra']=dict(ship,id='extra',total=501)
    assert not receipts.ingest(d,[ship])['automatic']
    assert not store.get('links')


def test_approved_poll_without_new_mail(tmp_path,monkeypatch):
    d,t,order=waiting()
    v=vault.Vault(tmp_path/'test.enc',bytes(32),0)
    v.mutate(0,lambda state:state.update(d))
    inbox=receipt_sync.Inbox(v,'https://example.test')
    inbox.keys.mutate(0,lambda k:k.update(grant={'refresh_token':'sample'}))
    responses=dict(token=dict(access_token='sample'),labels=dict(labels=[dict(name=receipt_sync.LABEL,id='label')]),
                   messages={})
    monkeypatch.setattr(receipt_sync,'google',lambda path,**kw:responses[path])
    inbox.tick()
    assert v.read()['revision']==1
    v.mutate(1,lambda state:state['transactions'].append(t))
    inbox.tick()
    inbox.tick()
    final=v.read()
    assert final['revision']==3 and not inbox.message
    assert not final['_receipts']['approved'] and final['_receipts']['links']['p']['automatic']
    assert list(receipts.postings(final))[0]['category']=='Education'


def test_read_only_poll_and_replay(tmp_path,monkeypatch):
    v=vault.Vault(tmp_path/'test.enc',bytes(32),0)
    v.mutate(0,lambda d:d.update(fixture()))
    inbox=receipt_sync.Inbox(v,'https://example.test')
    inbox.keys.mutate(0,lambda d:d.update(grant={'refresh_token':'sample'}))
    reads=[]
    def fetch(path,**kwargs):
        if path=='token':
            return {'access_token':'sample'}
        if path=='labels':
            return {'labels':[dict(name='Wealth/Amazon',id='label')]}
        if path=='messages':
            assert kwargs['params']['labelIds']=='label'
            return {'messages':[dict(id='msg1')]}
        assert path=='messages/msg1'
        reads.append(path)
        return dict(labelIds=['label'],raw=base64.urlsafe_b64encode(mail()).decode())
    monkeypatch.setattr(receipt_sync,'google',fetch)
    inbox.tick()
    inbox.tick()
    assert not inbox.message and len(reads)==1
    assert len(v.read()['_receipts']['links'])==1
    assert len(v.read()['transactions'])==1


def test_recheck_all_pages_and_retry_counts(tmp_path,monkeypatch):
    v=vault.Vault(tmp_path/'test.enc',bytes(32),0)
    d=fixture()
    ids=[f'msg{i}' for i in range(75)]
    d['_receipts'].update(seen=dict.fromkeys(ids,False),recheck=ids)
    v.mutate(0,lambda state:state.update(d))
    inbox=receipt_sync.Inbox(v,'https://example.test')
    inbox.keys.mutate(0,lambda a:a.update(grant={'refresh_token':'sample'},skipped=75))
    encoded=base64.urlsafe_b64encode(mail()).decode()
    reads=[]
    def fetch(path,**kwargs):
        if path=='token':
            return dict(access_token='sample')
        if path=='labels':
            return dict(labels=[dict(name=receipt_sync.LABEL,id='label')])
        if path=='messages':
            if kwargs['params'].get('pageToken'):
                return dict(messages=[dict(id=k) for k in ids[50:]])
            return dict(messages=[dict(id=k) for k in ids[:50]],nextPageToken='second')
        reads.append(path)
        return dict(labelIds=['label'],raw=encoded)
    monkeypatch.setattr(receipt_sync,'google',fetch)
    for count in (35,0):
        inbox.tick()
        assert not inbox.message
        status=inbox.status({})
        assert status['skipped']==count and status['more']==bool(count)
        assert not v.read()['_receipts'].get('links')
    inbox.tick()
    assert len(reads)==75 and len(v.read()['_receipts']['events'])==1


def test_manual_import_never_auto_applies_and_handles_unknown_mail():
    d=fixture()
    encoded=base64.b64encode(mail()).decode()
    result=receipts.import_messages(d,dict(files=[encoded,encoded,'invalid']))
    assert result==dict(added=1,automatic=0,repeated=1,skipped=[2])
    assert not receipts.automatic(d)
    assert len(receipts.propose(d))==1


def test_consent_state_and_disconnect(tmp_path,monkeypatch):
    from flask import Flask
    from urllib.parse import parse_qs,urlsplit
    app=Flask(__name__)
    app.secret_key='test'
    inbox=receipt_sync.Inbox(vault.Vault(tmp_path/'test.enc',bytes(32),0),'https://example.test')
    def fake(path,**kw):
        if path=='token':
            assert kw['params']['code_verifier']
            return dict(scope=receipt_sync.SCOPE,refresh_token='sample')
        assert path=='revoke'
    monkeypatch.setattr(receipt_sync,'google',fake)
    with app.test_request_context('/'):
        from flask import session
        url=inbox.begin(dict(client='sample.apps.googleusercontent.com',secret='example-only'))
        args=parse_qs(urlsplit(url).query)
        assert args['scope']==[receipt_sync.SCOPE] and args['access_type']==['offline']
        assert args['state']==[session['receipt_state']]
        with pytest.raises(ValueError):
            inbox.finish()
        assert not inbox.status({})['connected']
        url=inbox.begin(dict(client='sample.apps.googleusercontent.com',secret='example-only'))
        value=session['receipt_state']
    with app.test_request_context('/?code=test&state='+value):
        session['receipt_state']=value
        inbox.finish()
        assert inbox.status({})['connected'] and 'grant' not in inbox.status({})
        with pytest.raises(ValueError):
            inbox.finish()
        inbox.disconnect()
        assert not inbox.status({})['connected']


def test_price_precision_and_repeated_headers():
    text=sample().replace('5.00 USD','5 USD').replace('21.01 USD','21.0 USD')
    for value in ('21','21.0','21.00','21.00'+'0'*10+'1','20.'+'9'*14):
        result=amazon_mail.extract(text.replace('21.0 USD',value+' USD'))
        assert result['total']==2100 and result['items'][0]['unit']==500
    for value in ('21.005','21.235','21.0.3','21'):
        assert amazon_mail.extract(text.replace('21.0 USD',value+(' USD' if '.' in value else '')))['total'] is None
    text=text.replace('* Protein','Arriving Friday\nOrder # 111-1234567-7654321\nView or edit order\n* Protein')
    result=amazon_mail.extract(text)
    assert result['hold'] and [i['title'] for i in result['items']]==['Paper towels','Protein bars']


def test_distinct_orders_and_subject_only():
    text=sample('Ordered').split('* Paper')[0]+'Grand Total:\n21.1 USD\n'
    combined=text+'Order #\n222-1234567-7654321\nView or edit order\nGrand Total:\n8 USD'
    group=amazon_mail.extract(combined,many=True)
    assert [e['total'] for e in group]==[2110,800]
    assert all(e['hold'] and not e['items'] and not e['recipient_ok'] for e in group)
    assert amazon_mail.extract(combined.replace('8 USD',''),many=True) is None
    assert amazon_mail.extract(combined.replace('Ordered','Shipped'),many=True) is None
    f=base64.b64encode(combined.encode()).decode()
    assert receipts.import_messages(fixture(),dict(files=[f,'invalid']))==dict(added=2,automatic=0,skipped=[1],repeated=0)
    for subject in ('Shipped 2 items: Home supplies','Ordered: 2 Home supplies items'):
        e=amazon_mail.extract(text.replace('Ordered: household items',subject))
        assert e['hint']=='Home supplies' and not e['items'] and not receipts.parts(e)


def test_recheck_enriches_once_and_protects_review():
    d=fixture()
    old=dict(event(),id='old',items=[],hold=True)
    receipts.ingest(d,[old],allow_auto=False)
    for _ in range(2):
        receipts.refresh_messages(d,{'msg1':[event()]})
    e,=d['_receipts']['events'].values()
    assert e['items'] and e['hold'] and not receipts.automatic(d)
    for flag in ('ignored','linked'):
        other=fixture()
        receipts.ingest(other,[event()],allow_auto=flag=='linked')
        if flag=='ignored':
            receipts.change(other,dict(action='ignore',event=event()['id']))
        before=copy.deepcopy(other)
        receipts.refresh_messages(other,{'msg1':[dict(event(),id='new')]})
        assert other==before


def test_replace_client_requires_same_mailbox_and_refresh(tmp_path,monkeypatch):
    from flask import Flask,session
    app=Flask(__name__)
    app.secret_key='test'
    inbox=receipt_sync.Inbox(vault.Vault(tmp_path/'test.enc',bytes(32),0),'https://example.test')
    prior=dict(client_id='first-app.apps.googleusercontent.com',refresh_token='old')
    inbox.keys.mutate(0,lambda d:d.update(grant=prior))
    revoked=[]
    def fake(path,**kw):
        if path=='token':
            if 'code' in kw['params']:
                return dict(scope=receipt_sync.SCOPE,refresh_token='new')
            return dict(access_token=kw['params']['refresh_token'])
        if path=='profile':
            return dict(emailAddress='other@example.test' if wrong and kw['token']=='new' else 'owner@example.test')
        if path=='labels':
            return dict(labels=[dict(name=receipt_sync.LABEL)])
        assert path=='revoke'
        revoked.append(kw['params']['token'])
    monkeypatch.setattr(receipt_sync,'google',fake)
    client=dict(client='second-app.apps.googleusercontent.com',secret='example-only')
    for wrong in (True,False):
        with app.test_request_context('/'):
            with pytest.raises(ValueError):
                inbox.begin(client)
            inbox.begin(dict(client,replace=True))
            state=session['receipt_state']
        with app.test_request_context('/?code=test&state='+state):
            session['receipt_state']=state
            if wrong:
                with pytest.raises(ValueError):
                    inbox.finish()
                assert inbox.keys.read()['grant']==prior and not revoked
            else:
                inbox.finish()
                assert inbox.keys.read()['grant']['client_id']==client['client'] and revoked==['old']
