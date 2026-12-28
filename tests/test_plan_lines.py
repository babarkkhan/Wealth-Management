from copy import deepcopy
import pytest
from maal import emergency, flex, plan_lines
from test_core import base, tx, api
from test_simple_budget import setup_plan


def test_existing_plan_roundtrip_and_family_size():
    d=base()
    setup_plan(d)
    d['household_limits']={'2027-01':{'Transportation':'230','Housing':'510','Groceries':'540',
                                     'Utilities & communications':'140','Insurance':'90'}}
    before=deepcopy(d)
    model=plan_lines.layout(d,'2027')
    lines=model['lines']
    assert len(model['groups'])==8 and model['children']==5
    assert lines['2027-01']['child1']==56
    assert lines['2027-01']['travel']==200
    assert d==before
    params=dict(month='2027-01',span='year',lines=lines)
    flex.save(d,params)
    for key,old in before['flex_plans']['2027']['months'].items():
        assert flex.totals(old)==flex.totals(flex.monthly(d,key))
    lines=deepcopy(lines)
    for row in lines.values():
        row.update(child1=50,child6=6)
    flex.save(d,dict(params,lines=lines,children=6))
    assert plan_lines.layout(d,'2027')['children']==6
    assert flex.monthly(d,'2027-02')['education']=='280.00'
    assert plan_lines.layout(d,'2027')['lines']==lines
    row=dict(lines['2027-01'],salary=3500,other_income=320,ira=270,emergency=35,other_save=17,
             travel=180,car=90,fuel=30,child6=12)
    flex.save(d,dict(month='2027-01',span='month',lines={'2027-01':row}))
    jan=flex.monthly(d,'2027-01')
    assert jan['income']=='3820.00' and jan['retirement']=='322.00'
    assert jan['travel']=='180.00' and jan['education']=='286.00'
    assert emergency.report(d,'2027-01-10')['limits']['Transportation']=='120.00'
    assert flex.monthly(d,'2027-02')['income']=='4000.00'
    assert d['household_limits']==before['household_limits']


def test_cycle_override_never_replaces_the_salary_split():
    d=base()
    setup_plan(d)
    jan=flex.monthly(d,'2027-01')
    jan['cycle']='3600.00'
    lines=plan_lines.layout(d,'2027')['lines']
    assert lines['2027-01']['salary']==3600
    lines['2027-01']['travel']=75
    flex.save(d,dict(month='2027-01',span='month',lines=lines))
    assert jan.pop('cycle')=='3600.00'
    assert plan_lines.layout(d,'2027')['lines']['2027-01']['salary']==4000


def test_compact_plan_keeps_older_totals_and_renames_children():
    d=base()
    setup_plan(d)
    cfg=d['flex_plans']['2027']
    jan=cfg['months']['2027-01']
    jan['lines']=plan_lines.source_lines(jan,{},5)
    row=jan['lines']
    row['shopping']=24
    row['household']-=24
    before=deepcopy(d)
    layout=plan_lines.layout(d,'2027')
    assert d==before
    assert layout['lines']['2027-01']['household']==row['household']+24
    assert not set(layout['lines']['2027-01']).intersection({'shopping','shared','misc','fees'})
    assert plan_lines.detail(dict(category='Personal care',kind='expense',description='Haircut',account_id='usd'),
                             'other',cfg)[0]=='care'
    flex.save(d,dict(month='2027-01',span='year',labels={'allowance':'Monthly allowance','child1':'Alex & Jo'},
                     lines=layout['lines']))
    again=plan_lines.layout(d,'2027')
    assert again['lines']==layout['lines']
    assert dict(again['groups'][6][2])['child1']=='Alex & Jo'
    assert dict(again['groups'][7][2])['allowance']=='Monthly allowance'
    assert again['groups'][3][1]=='Housing'
    assert dict(again['groups'][7][2])['care']=='Personal & lifestyle'
    assert 'shopping' not in jan['lines']
    assert all(jan[k]==before['flex_plans']['2027']['months']['2027-01'][k] for k in flex.FIELDS)
    assert cfg['bills']==before['flex_plans']['2027']['bills']


def test_names_are_year_scoped_and_settings_keep_monthly_amounts():
    d=base()
    setup_plan(d)
    cfg=d['flex_plans']['2027']
    months=deepcopy(cfg['months'])
    for invalid in [{'child1':'Child 2'},{'child9':'Name'},{'child1':'x'*41},{'household':'X'}]:
        with pytest.raises(ValueError):
            flex.save(d,dict(month='2027-01',span='year',amounts={},labels=invalid))
    flex.save(d,dict(month='2027-01',span='year',amounts={},labels={'child1':'First'}))
    flex.save(d,dict(month='2027-01',span='year',amounts={},labels={'allowance':'Partner'},payday=15))
    assert cfg['months']==months and cfg['labels']=={'child1':'First','allowance':'Partner'}
    assert dict(plan_lines.layout(d,'2026')['groups'][6][2])['child1']=='Child 1'
    flex.save(d,dict(month='2027-01',span='year',amounts={},labels={'child1':''}))
    assert cfg['labels']=={'allowance':'Partner'}


def test_group_activity_preserves_categories_and_counts_once():
    d=base()
    setup_plan(d)
    def entry(c,value,kind='expense'):
        return dict(tx('usd',value,kind,'2027-01-02'),category=c)
    d['transactions']=[entry('Work income','500','income'),entry('Rental income','27','income'),
        entry('Insurance','-220'),entry('Food & dining','-40'),entry('Groceries','5','refund'),
        entry('Housing','-100'),entry('Accommodation','-30'),entry('Gifts/Charity','-9'),
        entry('Education','-300'),entry('Transportation','-60'),entry('Personal care','-20'),
        entry('Expense reimbursements','52','refund'),entry('Transfers','-15','transfer'),
        entry('Other business expenses','-70')]
    old=deepcopy(d)
    month=flex.report(d,'2027','2027-01-08')['months']['2027-01']
    assert month['groups']==dict(income='527.00',bills='220.00',food='35.00',housing='100.00',
                                 savings='39.00',education='300.00',transport='60.00',other='20.00')
    assert len({i for ids in month['activity'].values() for i in ids})==11
    assert month['left']=='1385.00'
    assert d==old


def test_new_plan_lines_and_validation(api):
    _,_,request,_=api
    url='/api/planning/year?month=2028-01'
    path='/api/planning/simple'
    layout=request(url).json['layout']
    row={k:0 for _,_,items in layout['groups'] for k,_ in items}
    row.update(salary=3000,travel=100)
    params=dict(month='2028-01',span='year',lines={f'2028-{n:02}':row for n in range(1,13)})
    assert request(path,'POST',params).status_code==200
    assert request(url).json['simple']['totals']['left']=='34800.00'
    for bad in [dict(children=0),dict(children=True),dict(lines=[]),dict(lines={'2027-02':row}),
                dict(span='month',lines={'2028-03':dict(row,travel=320)}),
                *[dict(lines={'2028-02':dict(row,salary=v)}) for v in (-1,True,20.12,'500')]]:
        assert request(path,'POST',{**params,**bad}).status_code==400
    assert request(url).json['layout']['lines']==params['lines']
