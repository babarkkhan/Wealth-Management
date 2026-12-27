from test_core import api
from maal import planning
import pytest


def test_cycle_edit_and_reset(api):
    app,_,req,_=api
    vault=app.extensions['vault']
    plan=dict(kind='planned_income',category='Work income',date='2026-01-31',
              amount='200',label='Pay',recurring=True,until='2026-04-09')
    uid=vault.mutate(0,lambda d:planning.save(d,plan))
    path='/api/planning/'+uid+'/pay'
    for month,amount in [('2025-02','10'),('2026-04','1'),('2026-02','-1'),('2026-02','0.101')]:
        assert req(path,'POST',dict(month=month,amount=amount)).status_code==400
    for edit,total in [({'amount':'41.29'},'441.29'),({'amount':'0'},'400.00'),({'reset':True},'600.00')]:
        assert req(path,'POST',dict(month='2026-02',**edit)).status_code==200
        data=vault.read()
        report=planning.report(data,'2026-01-01','2026-03-31','USD','household')
        assert report['plan']['income']==total
        assert report['plan_rows'][0]['amount']=='200.00'
        assert not data['transactions'] and not data['balances']
    assert req(path,'POST',dict(month='2026-02',amount='1'),**{'If-Match':'0'}).status_code==409
    with pytest.raises(ValueError):
        planning.adjust_pay({'planning_records':[dict(plan,id='test',kind='budget')]},'test',dict(month='2026-02',amount='1'))


def test_archive_requires_confirmation_and_no_references(api):
    app,_,req,_=api
    vault=app.extensions['vault']
    def seed(d):
        a=dict(id='unused',name='Unused',institution='Example',owner='Owner',type='asset',currency='USD')
        d['accounts']=[dict(a,archived=True),dict(a,id='active'),dict(a,id='linked',archived=True)]
        d['audit'].append(dict(action='added',id='unused'))
        d['_sms']=dict(enabled=False,mapping={'old':'unused'},events=[])
        d['rules']=[dict(account_id='linked')]
    vault.mutate(0,seed)
    def remove(uid,confirm=True):
        return req('/api/accounts/'+uid+'/delete','POST',dict(confirm=confirm)).status_code
    assert remove('unused',False)==remove('active')==remove('linked')==400
    assert remove('unused')==200
    data=vault.read()
    assert [a['id'] for a in data['accounts']]==['active','linked']
    assert not data['_sms']['mapping'] and data['audit'][-1]['action']=='setup_account_deleted'
