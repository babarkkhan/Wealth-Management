from copy import deepcopy
from decimal import Decimal
from collections import Counter
from maal import categories, flex, plan_lines, zakat
from test_core import tx, base, api
from test_simple_budget import setup_plan


def test_all_categories_and_legacy_names_resolve_once():
    d=base()
    ids=[]
    for category in [*categories.INDEX,*categories.ALIASES]:
        info=categories.info(category)
        group=info['group']
        kinds={'income':['income'],'refund':['refund'],'movement':['transfer']}.get(group,['expense','refund'])
        for kind in kinds:
            t=dict(tx('usd','-2' if kind=='expense' else '1',kind),category=category)
            d['transactions'].append(t)
            if group not in ('movement','refund','business'):
                ids.append(t['id'])
    before=deepcopy(d)
    month=flex.activity(d,'2026','2026-12-31')['2026-11']
    assert d==before
    assert Counter(i for items in month['activity'].values() for i in items)==Counter(ids)
    for parent,_,lines in plan_lines.groups():
        valid=dict(lines)
        amounts=[]
        for uid in month['activity'].get(parent,[]):
            row=month['detail'][uid]
            assert row['line'] is None or row['line'] in valid
            assert set(row['choices'])<=valid.keys()
            amounts.append(Decimal(row['amount']))
        assert sum(amounts)==Decimal(month['groups'].get(parent,0))


def test_parent_fallback_refunds_and_allowance():
    d=base()
    setup_plan(d)
    d['flex_plans']['2027']['account']='usd'
    cases=[
        ('Transportation','Local train','transport',None),
        ('Transportation','Fuel station','transport','fuel'),
        ('Transportation','City parking','transport','car'),
        ('Utilities & communications','Wireless provider','bills','communications'),
        ('Utilities & communications','Power company','bills','utilities'),
        ('Utilities & communications','Unclear merchant','bills',None),
        ('Personal shopping','Store','other','shopping'),
        ('Shared expense repayments','Payment','other','shared'),
        ('Gifts/Charity','Florist','savings',None),
        ('Flights','Airline','savings','travel'),
        ('Accommodation','Hotel','savings','travel'),
        ('Housing','Rent','housing','housing'),
        ('Education','School','education',None)]
    for category,description,_,_ in cases:
        d['transactions'].append(dict(tx('debt','-15',date='2027-01-03'),description=description,category=category))
    d['transactions'].extend([
        dict(tx('debt','7.12','refund','2027-01-06'),category='Personal shopping'),
        tx('usd','-8',date='2027-01-07'),tx('debt','-9',date='2027-01-08',status='pending'),
        dict(tx('debt','-17',date='2027-01-09'),category='Uncategorized')])
    r=flex.report(d,'2027','2027-01-18')['months']['2027-01']
    for t,(_,_,parent,line) in zip(d['transactions'],cases):
        assert t['id'] in r['activity'][parent]
        assert r['detail'][t['id']]['line']==line
    refund,allowance,pending,unknown=d['transactions'][-4:]
    assert r['detail'][refund['id']]['amount']=='-7.12'
    assert r['detail'][refund['id']]['line']=='shopping'
    assert r['detail'][allowance['id']]['line']=='allowance'
    assert r['unknown']==1 and unknown['id'] not in r['detail']
    assert pending['id'] not in r['detail'] and r['pending']['everyday']=='9.00'


def test_refine_history_without_creating_budget(api):
    app,_,req,_=api
    t=dict(tx('usd','-21',date='2021-11-01'),category='Education')
    def seed(d):
        d['accounts']=base()['accounts']
        d['transactions']=[t]
    app.extensions['vault'].mutate(0,seed)
    path='/api/planning/detail'
    payload={'id':t['id'],'line':'child2','parent':'education'}
    def check(expected):
        year=req('/api/planning/year?month=2021-11').json
        assert year['simple'] is None
        month=year['group_history']['2021-11']
        assert month['groups']=={'education':'21.00'}
        assert month['detail'][t['id']]['line']==expected
    check(None)
    assert req(path,'POST',payload).status_code==200
    check('child2')
    assert req(path,'POST',payload,**{'If-Match':'0'}).status_code==409
    for bad in [dict(parent='other'),dict(line='child6'),dict(line='fuel'),dict(id='absent')]:
        assert req(path,'POST',{**payload,**bad}).status_code==400
    assert req(path,'POST',dict(payload,line=None)).status_code==200
    check(None)
    assert app.extensions['vault'].read()['transactions']==[t]


def test_only_full_confirmed_giving_links_refine():
    d=base()
    t=dict(tx('usd','-45'),category='Gifts/Charity')
    d['transactions']=[t]
    p=dict(transaction_id=t['id'],transaction_snapshot=zakat.payment_signature(d,t),amount='45')
    d['zakat_payments']=[p]
    assert plan_lines.giving_links(d)=={t['id']}
    p['amount']='25'
    assert not plan_lines.giving_links(d)
    p.update(amount='45',void=True)
    assert not plan_lines.giving_links(d)
