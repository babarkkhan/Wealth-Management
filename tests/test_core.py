import copy
import os
from decimal import Decimal
import pytest
from cryptography.exceptions import InvalidTag
from maal import model as m
from maal.vault import Vault, Conflict, decode, empty
from maal.app import create_app


def base():
    data=empty()
    data['accounts']=[dict(id='usd',name='Checking',institution='Example',owner='Owner',currency='USD',type='asset'),
                      dict(id='sar',name='Saudi',institution='Example',owner='Owner',currency='SAR',type='asset'),
                      dict(id='debt',name='Card',institution='Example',owner='Owner',currency='USD',type='liability')]
    return data


def tx(a,amount,kind='expense',date='2026-11-01',status='posted'):
    return dict(id=m.uid(),account_id=a,amount=amount,kind=kind,date=date,description='Example',category='Groceries',status=status)


def test_accounting_fx_and_missing_rates():
    d=base(); d['rates']=[dict(date='2026-10-01',sar_per_usd='3.75',source='Fixture')]
    d['transactions']=[tx('usd','-100'),tx('usd','20','refund'),tx('usd','1000','income'),
                       tx('usd','-700','transfer'),tx('usd','-80','investment'),tx('usd','-20','loan_principal'),
                       tx('usd','-45',status='pending'),tx('sar','-375'),tx('usd','-10','unresolved')]
    for aid,amount in [('usd','1000'),('sar','375'),('debt','200')]:
        d['balances'].append(dict(id=m.uid(),account_id=aid,amount=amount,date='2026-11-01',recorded_at='2026-11-02'))
    s=m.summary(d,'2026-11-01','2026-11-30','USD')
    assert s['spending']=='180.00' and s['income']=='1000.00' and s['cash_flow']=='820.00'
    assert s['net_worth']=='900.00' and s['pending_count']==1 and s['review_count']==1
    d['rates']=[];s=m.summary(d,'2026-11-01','2026-11-30','USD')
    assert s['net_worth_partial'] and s['spending_partial'] and s['missing_count']==2
    assert s['net_worth']=='800.00'  # a visibly partial known total, never pretend SAR is USD


def test_historical_observation_does_not_create_income():
    d=base();d['balances']=[dict(id='b',account_id='usd',amount='4000',date='2023-01-01',recorded_at='2026-11-01')]
    s=m.summary(d,'2023-01-01','2023-12-31','USD')
    assert s['income']=='0.00' and s['net_worth']=='4000.00'
    assert s['accounts'][0]['stale'] and s['net_worth_partial']


def test_latest_fx_on_or_before_transaction_and_balance_report_date():
    d=base();d['rates']=[dict(date='2026-01-01',sar_per_usd='3'),dict(date='2026-11-10',sar_per_usd='4')]
    d['transactions']=[tx('sar','-120',date='2026-11-01'),tx('sar','-120',date='2026-11-20')]
    assert m.summary(d,'2026-11-01','2026-11-30','USD')['spending']=='70.00'


def test_vault_encryption_recovery_tampering_and_conflict(tmp_path):
    key=os.urandom(32);p=tmp_path/'vault.enc';v=Vault(p,key,minimum_free=0)
    v.mutate(0,lambda d:d['accounts'].append({'name':'PRIVATE MERCHANT'}))
    blob=v.backup();assert b'PRIVATE MERCHANT' not in blob
    assert decode(blob,key)['accounts'][0]['name']=='PRIVATE MERCHANT'
    assert Vault(p,key,minimum_free=0).read()==v.read()
    with pytest.raises(InvalidTag):decode(blob[:-1]+bytes([blob[-1]^1]),key)
    with pytest.raises(InvalidTag):decode(blob,os.urandom(32))
    with pytest.raises(Conflict):v.mutate(0,lambda d:d.update(accounts=[]))
    assert len(v.read()['accounts'])==1
    v.mutate(1,lambda d:d.update(accounts=[]))
    assert decode(p.with_suffix('.previous.enc').read_bytes(),key)['accounts']


def test_disk_guard_preserves_state(tmp_path):
    v=Vault(tmp_path/'v.enc',os.urandom(32),minimum_free=10**30)
    with pytest.raises(ValueError,match='disk'):v.mutate(0,lambda d:d.update(accounts=[{'name':'x'}]))
    assert v.read()['revision']==0 and v.read()['accounts']==[]


def import_values(content):
    return dict(content=content,account_id='usd',date_format='%m/%d/%Y',
                mapping=dict(date='Date',description='Description',amount='Amount'),amount_mode='signed')


def test_csv_overlap_and_repeat_file():
    d=base();d['transactions']=[tx('usd','-10.00')]
    v=import_values('Date,Description,Amount\n11/01/2026,Example,-10\n11/02/2026,Shop,-20\n11/02/2026,Shop,-20\n')
    p=m.preview_import(d,v)
    assert [t['possible_duplicate'] for t in p['rows']]==[True,False,False]
    assert all(t['kind']=='unresolved' for t in p['rows'])
    d['imports']=[dict(account_id='usd',digest=p['digest'],undone=False)]
    with pytest.raises(ValueError,match='already imported'):m.preview_import(d,v)
    d['imports'][0]['undone']=True
    assert len(m.preview_import(d,v)['rows'])==3


@pytest.mark.parametrize('amount',['NaN','Infinity','1.234','-Infinity','garbage',str(10**12+1)])
def test_invalid_amounts(amount):
    with pytest.raises(ValueError):m.money(amount)


def test_blank_amount_is_not_zero_and_ambiguous_dates_are_explicit():
    with pytest.raises(ValueError,match='rows'):m.preview_import(base(),import_values('Date,Description,Amount\n11/01/2026,Example,\n'))
    value=import_values('Date,Description,Amount\n04/05/2026,Example,10\n')
    assert m.preview_import(base(),value)['rows'][0]['date']=='2026-04-05'
    value['date_format']='%d/%m/%Y'
    assert m.preview_import(base(),value)['rows'][0]['date']=='2026-05-04'


@pytest.fixture
def api(tmp_path):
    app=create_app(dict(MODE='test',OWNER='owner@example.com',DATA_DIR=tmp_path,KEY=os.urandom(32),ORIGIN='https://maal.test',PROXY_SECRET='s'*40,MINIMUM_FREE=0))
    client=app.test_client()
    auth={'X-Maal-Proxy-Key':'s'*40,'X-Auth-Request-Email':'owner@example.com'}
    def request(path,method='GET',body=None,**overrides):
        headers=dict(auth)
        if body is not None:
            state=client.get('/api/state',base_url='https://maal.test',headers=auth).json
            headers.update({'Origin':'https://maal.test','X-CSRF-Token':state['csrf'],'If-Match':str(state['revision'])})
        headers.update(overrides)
        return client.open(path,method=method,json=body,headers=headers,base_url='https://maal.test')
    return app,client,request,auth


def test_auth_all_financial_paths_csrf_and_spoof(api):
    app,c,req,auth=api
    for path in ['/', '/static/app.js','/api/state','/api/backup','/api/export']:
        assert c.get(path,base_url='https://maal.test').status_code==401
        assert req(path,**{'X-Auth-Request-Email':'other@example.com'}).status_code==403
        assert req(path,**{'X-Maal-Proxy-Key':'bad'}).status_code==401
    assert c.get('/healthz').status_code==200
    assert req('/api/accounts','POST',{},Origin='https://evil.test').status_code==403
    assert req('/api/accounts','POST',{},**{'X-CSRF-Token':'bad'}).status_code==403
    assert c.get('/api/state',base_url='https://evil.test',headers=auth).status_code==400


def test_import_edit_export_undo_full_flow(api):
    app,c,req,auth=api
    r=req('/api/accounts','POST',dict(name='Checking',institution='Test',currency='USD',type='asset'))
    assert r.status_code==200
    aid=r.json['result']
    value=import_values('Date,Description,Amount\n11/01/2026,Example,-10\n11/02/2026,=HYPERLINK(1),20\n')
    value['account_id']=aid
    p=req('/api/import/preview','POST',value).json
    assert req('/api/import/commit','POST',dict(id=p['id'],rows=[0,1])).status_code==200
    assert req('/api/import/commit','POST',dict(id=p['id'],rows=[0,1])).status_code==400
    state=req('/api/state').json
    tid=state['transactions'][0]['id']
    assert req('/api/transactions/'+tid,'PATCH',dict(kind='expense',category='Groceries')).status_code==200
    before=req('/api/state').json
    # Bulk classification that would turn a positive income into expense must be atomic.
    ids=[t['id'] for t in before['transactions']]
    assert req('/api/transactions/bulk','POST',dict(ids=ids,kind='expense',category='Housing')).status_code==400
    assert req('/api/state').json['transactions']==before['transactions']
    assert "'=HYPERLINK" in req('/api/export').text
    assert req('/api/import/'+p['id']+'/undo','POST',{}).status_code==200
    assert req('/api/state').json['transactions']==[]
    assert req('/api/state').json['imports'][0]['undone']


def test_stale_preview_and_revision_rejected(api):
    app,c,req,auth=api
    aid=req('/api/accounts','POST',dict(name='x',institution='x',currency='USD',type='asset')).json['result']
    v=import_values('Date,Description,Amount\n11/01/2026,Example,-10\n');v['account_id']=aid
    p=req('/api/import/preview','POST',v).json
    req('/api/balances','POST',dict(account_id=aid,date='2026-11-01',amount='100',source='Test'))
    assert req('/api/import/commit','POST',dict(id=p['id'],rows=[0])).status_code==409
    assert req('/api/accounts','POST',dict(name='x',institution='x',currency='USD',type='asset'),**{'If-Match':'0'}).status_code==409
