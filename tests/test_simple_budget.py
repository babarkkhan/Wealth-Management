from copy import deepcopy
import pytest
from maal import budget, emergency, flex, planning
from test_core import base, api, tx


def setup_plan(d):
    fields = dict.fromkeys(flex.FIELDS, '0')
    fields.update(income='4000', everyday='1500', education='280', annual='120',
                  travel='200', retirement='300', home='1000', support='100', allowance='120')
    flex.save(d, dict(month='2027-01', span='year', amounts=fields, payday=20, reserve=True,
                      opening={'education':'90'}, bills={'education':dict(date='2027-02-12', amount='500')}))


def test_one_pool_funds_pending_and_ownership():
    d=base()
    d['accounts'][0]['bank_type']='checking'
    d['accounts'][1]['hidden']=True
    setup_plan(d)
    d['transactions']=[
        tx('debt','-60',date='2027-01-05'), tx('debt','10','refund','2027-01-06'),
        tx('debt','-13',date='2027-01-07',status='pending'),
        tx('debt','-4',date='2027-01-08',kind='unresolved',status='pending'),
        tx('debt','-8',date='2027-01-09',kind='unresolved'),
        tx('debt','-11',date='2027-01-31'),tx('sar','-52',date='2027-01-08'),
        tx('usd','-65',date='2027-01-01'),tx('usd','-65','transfer','2027-01-02'),
        dict(tx('debt','-90',date='2027-01-11'),category='Flights'),
        dict(tx('debt','-31',date='2027-01-12'),category='Accommodation'),
        dict(tx('debt','15','refund','2027-01-13'),category='Flights'),
        dict(tx('debt','-25',date='2027-01-12'),category='Personal care'),
        dict(tx('debt','-5',date='2027-01-12'),category='Personal shopping'),
        dict(tx('debt','-81',date='2027-01-01'),category='Shared expense repayments'),
        dict(tx('debt','-95',date='2027-01-01'),category='Bank fees'),
        dict(tx('debt','-12',date='2027-01-01'),category='Taxes'),
        dict(tx('debt','-50',date='2027-01-01'),category='Other business expenses'),
        dict(tx('debt','55','refund','2027-01-03'),category='Expense reimbursements')]
    flex.save(d,dict(month='2027-01',span='year',amounts={},account='usd'))
    before=deepcopy(d)
    report=flex.report(d,'2027','2027-01-19')
    jan=report['months']['2027-01']
    assert jan['spent']==dict(everyday='161.00',travel='106.00',annual='107.00',allowance='65.00')
    assert jan['left']=='1322.00' and jan['unknown']==2
    assert jan['funds']['travel']['balance']=='-106.00'
    assert report['gaps']=={'education':'130.00'}
    feb=flex.report(d,'2027','2027-02-20')['months']['2027-02']
    assert feb['funds']['travel']['balance']=='294.00' and feb['left']=='1500.00'
    assert d==before
    assert emergency.report(d,'2027-01-19')['earmarked']=='90.00'
    assert emergency.report(d,'2027-01-20')['earmarked']=='477.00'


def test_pay_link_and_legacy_limits_do_not_stack():
    d=base()
    uid=planning.save(d,dict(kind='planned_income',category='Work income',date='2026-01-20',
                             recurring=True,amount='3000',label='Pay'))
    planning.save(d,dict(kind='allocation',date='2026-01-01',amount='250',label='Payroll',recurring=True))
    budget.set_limits(d,dict(month='2027-01',span='year',limits={'Education':'1500'}))
    old=deepcopy(d)
    setup_plan(d)
    flex.save(d,dict(month='2027-03',span='forward',amounts={'travel':'300'}))
    flex.save(d,dict(month='2027-03',span='month',amounts={'income':'4500','retirement':'0'}))
    def plan(key):
        return planning.report(d,key+'-01',key+'-28','USD','household')
    assert plan('2026-12')['plan']['income']=='3000.00'
    assert plan('2028-01')['plan']['income']=='3000.00'
    assert plan('2027-02')['plan']['surplus']=='380.00'
    assert plan('2027-03')['plan']['surplus']=='1080.00'
    assert plan('2027-04')['plan']['surplus']=='280.00'
    assert plan('2027-04')['plan_rows'][0]['year_pay']['2027-03']=='4500.00'
    linked=plan('2027-04')['plan_rows'][0]
    assert planning.plan_value(d,linked,'2027-03-20','USD','2027-03-20')==4500
    planning.adjust_pay(d,uid,dict(month='2027-03',amount='0'))
    assert plan('2027-03')['plan']['income']=='0.00'
    assert flex.report(d,'2027','2027-01-09')['months']['2027-03']['plan']['income']=='0.00'
    planning.adjust_pay(d,uid,dict(month='2027-03',reset=True))
    annual=budget.annual(d,'2027-01','household','2026-12-21')
    assert annual['months'][2]['budget']=='3420.00'
    assert annual['full']['budget']=='40840.00'
    assert flex.report(d,'2027','2027-03-29')['totals']['income']=='48500.00'
    assert old['planning_records']==d['planning_records'] and old['household_limits']==d['household_limits']


def test_new_plan_api_and_versioning(api):
    app,_,req,_=api
    path='/api/planning/simple'
    params=dict(month='2027-01',span='year',amounts=dict.fromkeys(flex.FIELDS,'20'))
    assert req(path,'POST',params).status_code==200
    assert req(path,'POST',params,**{'If-Match':'0'}).status_code==409
    for bad in [dict(amounts={'extra':'-1'}),dict(amounts={'other':'5'}),dict(payday=32),
                dict(payday=True),dict(account='missing'),dict(bills={'annual':{'date':'2028-01-02','amount':'1'}})]:
        assert req(path,'POST',{**params,**bad}).status_code==400
    result=req('/api/planning/year?month=2027-01').json
    assert result['simple']['totals']['left']=='-1920.00'
    assert not app.extensions['vault'].read()['transactions']
