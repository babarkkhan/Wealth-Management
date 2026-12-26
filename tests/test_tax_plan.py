from decimal import Decimal as D
import pytest

from test_core import api
from maal import model, tax_plan as tax
from maal.vault import empty


def example():
    data = empty()
    for key, person, hidden in [('a',0,True), ('b',0,False), ('c',1,False)]:
        data['accounts'].append(dict(id=key, name='Example '+key, bank_type='ira', currency='USD',
            ownership=tax.PEOPLE[person], type='asset', institution='Sample', hidden=hidden))
    def add(key, label, amount='6000', day='2026-03-03', status='posted'):
        data['transactions'].append(dict(id=model.uid(), account_id=key, date=day,
            status=status, description=label, amount=amount, category='Investments',
            sources=[dict(kind='file'),dict(kind='bank')], kind='investment'))
    add('a','IRA REGULAR CONTRIB')
    add('a','Outgoing transfer','-6000')
    add('b','IRA ROTH CONV')
    add('c','Deposit Journaled Funds IRA REGULAR CONTRIB')
    add('c','IRA LAST YEAR CONTRIB')
    add('b','IRA REGULAR CONTRIB',status='pending')
    add('c','Dividend')
    return data


def settings(data):
    groups = tax.schema(data)
    changes = {}
    for key,g in groups.items():
        values = {f['name']:False if f['kind']=='check' else '0' if f['kind'] in ('days','count') else ''
                  for f in g['fields']}
        changes[key] = dict(values=values, note='Illustrative numbers', confirmed=False,
                            source='Estimate', asof='2025-01-01')
    changes['family']['values'].update(joint=True,children='2')
    changes['earned']['values']['domestic']='260000'
    if data['accounts']:
        changes['accounts']['values']={'a':'traditional','b':'roth','c':'roth'}
    return changes


def test_ira_sources_and_conversion():
    data = example()
    assert tax.report(data)['estimate'] is None
    changes = settings(data)
    result = tax.apply(data,changes)
    a,b = result['people']
    assert a['used'] == a['conversion'] == '6000.00'
    assert b['used'] == b['potential'] == '6000.00'
    assert result['estimate']['balance'] is None
    assert result['groups']['earned']['stale']
    data['transactions'][4]['date']='2027-02-01'
    assert tax.report(data)['people'][1]['used']=='12000.00'
    data['accounts'][0]['ownership']=tax.PEOPLE[1]
    changed = tax.report(data)
    assert changed['groups']['accounts']['changed']
    assert changed['people'][0]['used']=='0.00'
    assert changed['people'][1]['used']=='12000.00'


@pytest.mark.parametrize('magi,trad,result', [
    (242000,0,7500),(247000,0,3750),(247001,0,3750),(246999,0,3760),
    (247000,6000,1500),(251999,0,200),(252000,0,0),(220000,7500,0)])
def test_direct(magi,trad,result):
    assert tax.direct_limit(D(magi),D(7500),D(trad))==result


def test_rate_and_stacking():
    income = dict(ordinary=D(0), qualified=D(0), gains=D(0))
    assert tax.ordinary_tax(D(211400))==35932
    assert tax.ordinary_tax(D(403550))==82048
    assert tax.ordinary_tax(D(768700))==D('206583.50')
    v = dict(foreign='200000',days='365',housing='25000',children='2')
    r,_,_ = tax.calculate(v,income)
    assert r['housing']==3736 and r['feie']==132900
    assert r['taxable']==31164
    assert r['federal']==6856 and r['total']==2456
    assert r['magi']==200000
    v.update(iraDeduction='3000', taxableConversion='9000', withheld='4000', paid='0')
    r,_,_=tax.calculate(v,income)
    assert r['magi']==200000 and r['balance']==r['total']-4000
    assert tax.income_tax(D(100000),D(5000),D(0))==D(2480+70200*0.12+165)
    assert tax.income_tax(D(1000),D(1000),D(130000))==150
    assert tax.calculate(dict(domestic='249000'),dict(income, qualified=D(2000)))[0]['niit']==38
    assert tax.calculate(dict(domestic='30000',children='4'),income)[0]['total']==0


def test_investment_sources_and_invalid_estimates():
    d=example()
    d['accounts'].append(dict(id='z',name='Example',bank_type='brokerage',currency='USD',type='asset'))
    changes=settings(d)
    tax.apply(d,changes)
    for act,amt in [('Reinvest Shares','-700'),('Long Term Cap Gain Reinvest','700'),
                    ('Non-Qualified Div','300'),('Qualified Dividend','40'),('Pr Yr Non-Qual Div','40'),
                    ('Cash Dividend','99')]:
        d['transactions'].append(dict(d['transactions'][0],account_id='z', brokerage={'action':act},amount=amt))
    r=tax.report(d)
    assert r['income']==dict(ordinary='300.00',gains='700.00',qualified='40.00')
    assert len(r['review'])==1 and r['groups']['other']['changed']
    for k,name,v in [('earned','bonus','NaN'),('family','children','-1'),('abroad','days','366'),
                     ('outside','trad1','-7000'),('accounts','c','checking')]:
        saved=settings(d)[k]
        saved['values'][name]=v
        with pytest.raises(ValueError):
            tax.apply(d,{k:saved})


def test_preview_storage_and_conflicts(api):
    _, _, req, _ = api
    state=req('/api/state').json
    demo=settings(empty())
    del demo['accounts']
    url='/api/tax/2026'
    assert req(url+'/preview','POST',demo).json['estimate']['magi']==260000
    assert req(url).json['estimate'] is None
    assert req('/api/state').json['revision']==state['revision']
    assert req(url,'POST',demo).status_code==200
    assert req(url).json['estimate']['magi']==260000
    after=req('/api/state').json
    assert '_tax2026' not in after and after['transactions']==state['transactions']
    assert req(url,'POST',{'unexpected':{}}).status_code==400
    assert req(url,'POST',demo,**{'If-Match':str(state['revision'])}).status_code==409


def test_deposit_election_resets_after_correction():
    data=example()
    data['accounts'].append(dict(id='checking', name='Example', currency='USD', bank_type='checking'))
    t=dict(data['transactions'][0], account_id='checking', kind='income', description='Cash deposit')
    data['transactions'].append(t)
    changes=settings(data)
    choice=changes['credits']['values']
    choice[next(iter(choice))]='Earned income'
    r=tax.apply(data,changes)
    assert not r['review'] and r['estimate']['magi']==266000
    t['amount']='8000'
    revised=tax.report(data)
    assert revised['groups']['credits']['changed'] and revised['estimate']['magi']==260000
    assert len(revised['review'])==1
    assert t['kind']=='income'
