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
