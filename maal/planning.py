"""Plans and imported summary history never become bank ledger entries."""
from decimal import Decimal
from calendar import monthrange
from . import model as m, ownership, zakat, flex

KINDS = ('budget', 'planned_income', 'allocation', 'earnings', 'bonus', 'contribution', 'cash_flow', 'modeled_balance', 'reference')


def save(data, values, record_id=None):
    rows = data.setdefault('planning_records', [])
    old = next((r for r in rows if r['id']==record_id), None)
    if record_id and not old:
        raise ValueError('Planning record not found.')
    if not old and len(rows)>=10000:
        raise ValueError('Planning history limit reached.')
    amount=values.get('amount')
    if values.get('kind')=='allocation' and values.get('percent_of_surplus') not in (None,'') and amount in (None,''):
        amount='0'  # Percentage allocations do not require a dummy fixed amount.
    record = dict(id=record_id or m.uid(), date=m.day(values.get('date')),
                  label=m.text(values.get('label')), kind=m.choice(values.get('kind'), KINDS),
                  ownership=m.choice(values.get('ownership', 'household'), ownership.OWNERS),
                  currency=m.choice(values.get('currency', (old or {}).get('currency','USD')), m.CURRENCIES), amount=m.money(amount),
                  basis=m.choice(values.get('basis', 'estimate'), ('estimate','forecast','verified')),
                  category=m.choice(m.canonical_category(values.get('category','Uncategorized'),values.get('kind')), m.CATEGORIES),
                  note=m.transaction_note(values.get('note','')),
                  date_precision=m.choice(values.get('date_precision',(old or {}).get('date_precision','day')),('day','month','year')))
    if record['kind'] in ('budget','planned_income','allocation') and Decimal(record['amount'])<0:
        raise ValueError('Plan amounts must be positive or zero.')
    recurring=values.get('recurring',(old or {}).get('recurring',False))
    if type(recurring) is not bool or (recurring and record['kind'] not in ('budget','planned_income','allocation')):
        raise ValueError('Monthly recurrence is only for budgets, planned income and allocations.')
    record['recurring']=recurring
    fx=values.get('fx_rate',(old or {}).get('fx_rate'))
    if fx not in (None,''):
        rate=zakat.number(fx,Decimal(1000000))
        if rate<=0:raise ValueError('Planning FX must be greater than zero.')
        record['fx_rate']=str(rate)
    until=values.get('until',(old or {}).get('until'))
    record['until']=m.day(until) if until else None
    if record['until'] and (not recurring or record['until'][:7]<record['date'][:7]):
        raise ValueError('A recurring plan must end on or after its starting month.')
    percent=values.get('percent_of_surplus',(old or {}).get('percent_of_surplus'))
    if percent not in (None,''):
        if record['kind']!='allocation': raise ValueError('Surplus percentages are only for allocations.')
        record['percent_of_surplus']=str(zakat.number(percent,Decimal(100)))
    provenance = values.get('provenance') or (old or {}).get('provenance')
    if provenance:
        if not isinstance(provenance, dict):
            raise ValueError('Provide source provenance.')
        record['provenance'] = {k:m.text(provenance.get(k),500) for k in ('source','sheet','cell')}
        if any(r.get('provenance')==record['provenance'] and r['id']!=record['id'] for r in rows):
            raise ValueError('This historical source cell was already imported.')
    if old and old.get('pay_months') and is_pay_plan(record):
        record['pay_months']=old['pay_months']
    if old:
        old.clear(); old.update(record)
    else:
        rows.append(record)
    m.audit(data,'planning_record_saved',record['id'])
    return record['id']


def months(start,end):
    year,month=map(int,start[:7].split('-'))
    while f'{year:04}-{month:02}'<=end[:7]:
        yield f'{year:04}-{month:02}-01'
        year,month=(year+1,1) if month==12 else (year,month+1)


def applies(record,on):
    return record['date'][:7]==on[:7] or (record.get('recurring') and record['date'][:7]<=on[:7] and (not record.get('until') or on[:7]<=record['until'][:7]))


def is_pay_plan(row):
    return (row['kind']=='planned_income' and row.get('recurring') and
            row.get('category')=='Work income' and row['currency']=='USD' and
            row.get('basis')=='estimate' and row.get('date_precision')=='day')


def adjust_pay(data, record_id, values):
    from .coverage import month
    key=month(values.get('month'))
    row=next((r for r in data.get('planning_records',[]) if r['id']==record_id),None)
    if not row or not is_pay_plan(row) or not applies(row,key):
        raise ValueError('Choose an active monthly work pay estimate.')
    last=monthrange(*map(int,key.split('-')))[1]
    due=key+'-%02d'%min(last,int(row['date'][8:]))
    if row.get('until') and due>row['until']:
        raise ValueError('This payday falls after the plan ends.')
    simple=data.get('flex_plans',{}).get(key[:4])
    if simple and simple.get('pay_id')==record_id:
        target=simple['months'][key]
        if values.get('reset') is True:
            target.pop('cycle',None)
        else:
            target['cycle']=flex.amount(values.get('amount'))
    elif values.get('reset') is True:
        row.get('pay_months',{}).pop(key,None)
    else:
        amount=m.money(values.get('amount'))
        if Decimal(amount)<0:
            raise ValueError('Pay must be zero or positive.')
        row.setdefault('pay_months',{})[key]=amount
    m.audit(data,'pay_estimate_adjusted',record_id+':'+key)


def plan_value(data, record, on, currency, fx_on):
    override=data.get('budget_overrides',{}).get(record['id']+':'+on[:7]) if record['kind']=='budget' else None
    if override is not None:
        return zakat.convert(data,Decimal(override['amount']),'USD',currency,fx_on)[0]
    base=record.get('year_pay',{}).get(on[:7],record['amount'])
    value=Decimal(record.get('pay_months',{}).get(on[:7],base))
    if record.get('fx_rate') and record['currency']!=currency:
        rate=Decimal(record['fx_rate'])
        return value*rate if record['currency']=='USD' else value/rate
    return zakat.convert(data,value,record['currency'],currency,fx_on)[0]


def adjust_month(data, record_id, values):
    from .coverage import month
    on=month(values.get('month'))
    record=next((r for r in data.get('planning_records',[]) if r['id']==record_id),None)
    if not record or record['kind']!='budget' or not applies(record,on):
        raise ValueError('Choose a spending budget active in this month.')
    key=record_id+':'+on
    overrides=data.setdefault('budget_overrides',{})
    if values.get('reset') is True:
        overrides.pop(key,None)
    else:
        amount=m.money(values.get('amount'))
        if Decimal(amount)<0:raise ValueError('Budget must be zero or positive.')
        overrides[key]=dict(amount=amount,note=m.transaction_note(values.get('note','')))
    m.audit(data,'monthly_budget_adjusted',key)


def report(data, start, end, currency, scope):
    rows = [r for r in data.get('planning_records',[]) if ownership.includes(r,scope)]
    # Present the linked payday with its year-specific amount, leaving the
    # recurring record and earlier years intact. Include the prior cycle too.
    pay_rows = {}
    for cfg in data.get('flex_plans',{}).values():
        if cfg.get('pay_id'):
            pay_rows.setdefault(cfg['pay_id'],{}).update(cfg['months'])
    for idx,row in enumerate(rows):
        if row['id'] in pay_rows and is_pay_plan(row):
            rates=pay_rows[row['id']]
            custom=dict(row.get('pay_months',{}))
            for key,values in rates.items():
                custom.pop(key,None)
                if 'cycle' in values:
                    custom[key]=values['cycle']
            rows[idx]=dict(row,year_pay={k:v['income'] for k,v in rates.items()},pay_months=custom)
    budgets = {}; issues = []; plan_issues=[]; active_ids=set()
    income=Decimal(0); fixed=Decimal(0); distributions={}; surplus=Decimal(0)
    has_income=False; has_budget=False
    simple_spend=Decimal(0); simple_months=[]
    for on in months(start,end):
        simple=flex.monthly(data,on[:7]) if scope=='household' and currency=='USD' else None
        if simple:
            totals=flex.totals(simple)
            simple_months.append(on[:7])
            has_income=has_budget=True
            income+=Decimal(totals['income'])
            fixed+=Decimal(totals['retirement'])
            simple_spend+=Decimal(totals['spending'])
            surplus+=Decimal(totals['left'])
            active_ids.add(data['flex_plans'][on[:4]]['pay_id'])
            continue
        year,month=map(int,on[:7].split('-'))
        fx_on=min(end,f'{on[:7]}-{monthrange(year,month)[1]:02}')
        monthly_income=Decimal(0); monthly_spend=Decimal(0); monthly_fixed=Decimal(0); percentage_rows=[]
        limits = data.get('household_limits', {}).get(on[:7], {}) if scope == 'household' else {}
        for category, amount in limits.items():
            try:
                value = zakat.convert(data, Decimal(amount), 'USD', currency, fx_on)[0]
            except ValueError:
                issues.append(category)
                plan_issues.append(category)
                continue
            has_budget = True
            monthly_spend += value
            budgets[category] = budgets.get(category, Decimal(0)) + value
        for r in rows:
            if r['kind'] not in ('budget','planned_income','allocation') or not applies(r,on): continue
            if r['kind'] == 'budget' and r['category'] in limits:
                continue
            active_ids.add(r['id'])
            if 'percent_of_surplus' in r:
                percentage_rows.append(r);continue
            try:
                value=plan_value(data,r,on,currency,fx_on)
                if r['kind']=='budget':
                    has_budget=True;monthly_spend+=value
                    budgets[r['category']]=budgets.get(r['category'],Decimal(0))+value
                elif r['kind']=='planned_income':has_income=True;monthly_income+=value
                else:monthly_fixed+=value
            except ValueError:
                issues.append(r['id']);plan_issues.append(r['id'])
        available=max(Decimal(0),monthly_income-monthly_spend-monthly_fixed)
        if sum(Decimal(r['percent_of_surplus']) for r in percentage_rows)>100:
            plan_issues.append('Surplus percentages exceed 100% for '+on[:7])
        for r in percentage_rows:
            distributions[r['id']]=distributions.get(r['id'],Decimal(0))+available*Decimal(r['percent_of_surplus'])/100
        income+=monthly_income;fixed+=monthly_fixed;surplus+=monthly_income-monthly_spend-monthly_fixed
    actual = {}
    from .receipts import postings
    for t in postings(data):
        if t['status']!='posted' or t['kind'] not in ('expense','refund') or not start<=t['date']<=end:
            continue
        try:
            value,_ = zakat.convert(data,-Decimal(t['amount']),m.account(data,t['account_id'])['currency'],currency,t['date'])
            actual[t['category']] = actual.get(t['category'],Decimal(0))+value
        except ValueError:
            issues.append(t['id'])
    return dict(rows=rows, comparisons=[dict(category=c,budget=m.fmt(budgets.get(c)),actual=m.fmt(actual.get(c,Decimal(0))),
                remaining=m.fmt(budgets[c]-actual.get(c,Decimal(0))) if c in budgets else None) for c in sorted(budgets.keys()|actual.keys())],
                missing_conversions=issues, budget_period='Whole monthly budgets; actuals use the selected dates',
                simple_months=simple_months, plan_rows=[r for r in rows if r['id'] in active_ids],
                plan=dict(income=m.fmt(income) if has_income and not plan_issues else None,
                    spending=m.fmt(simple_spend+sum(budgets.values())) if has_budget and not plan_issues else None,
                    fixed_allocations=m.fmt(fixed) if not plan_issues else None,
                    surplus=m.fmt(surplus) if has_income and has_budget and not plan_issues else None,
                    distributions={i:m.fmt(v) if has_income and has_budget and not plan_issues else None for i,v in distributions.items()},issues=plan_issues))
