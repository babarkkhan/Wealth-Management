"""A full monthly plan with posted actuals and per-record monthly adjustments."""
from calendar import monthrange
from decimal import Decimal
from . import model as m, ownership, planning, categories, coverage


def report(data, on, scope, today=None):
    on=coverage.month(on); today=today or m.today()
    start=on+'-01'; end=f'{on}-{monthrange(int(on[:4]),int(on[5:]))[1]:02}'
    scoped=ownership.scoped(data,scope)
    scoped={**scoped,'transactions':[t for t in scoped['transactions'] if t['date']<=today],
            'rates':[r for r in scoped['rates'] if r['date']<=today]}
    plan=planning.report(scoped,start,end,'USD',scope)
    actual=m.summary(scoped,start,end,'USD')
    records=[]
    for r in plan['plan_rows']:
        if r['kind']!='budget':continue
        try:value=m.fmt(planning.plan_value(scoped,r,start,'USD',min(end,today)))
        except ValueError:value=None
        records.append(dict(id=r['id'],label=r['label'],category=r['category'],ownership=ownership.owner(r),
                            amount=value,override=data.get('budget_overrides',{}).get(r['id']+':'+on)))
    # Keep an unconvertible plan editable even if it has no actual spending yet.
    seen={r['category'] for r in plan['comparisons']}
    for r in records:
        if r['category'] not in seen:
            plan['comparisons'].append(dict(category=r['category'],budget=None,actual='0.00',remaining=None))
            seen.add(r['category'])
    grouped={}
    for row in plan['comparisons']:
        meta=categories.info(row['category']);gid=meta['group']
        g=grouped.setdefault(gid,dict(id=gid,name=meta['group_name'],rows=[],budget=Decimal(0),actual=Decimal(0),unbudgeted=0,has_budget=False))
        g['rows'].append({**row,'records':[r for r in records if r['category']==row['category']]})
        g['actual']+=Decimal(row['actual'])
        if row['budget'] is None:g['unbudgeted']+=1
        else:g['has_budget']=True;g['budget']+=Decimal(row['budget'])
    groups=[]
    for g in grouped.values():
        groups.append(dict(id=g['id'],name=g['name'],rows=g['rows'],budget=m.fmt(g['budget']) if g['has_budget'] else None,
                           actual=m.fmt(g['actual']),remaining=m.fmt(g['budget']-g['actual']) if g['has_budget'] else None,
                           unbudgeted=g['unbudgeted']))
    budget=plan['plan']['spending']
    return dict(month=on,scope=scope,currency='USD',revision=data['revision'],groups=groups,records=records,
                plan=plan['plan'],income=actual['income'],spending=actual['spending'],
                remaining=m.fmt(Decimal(budget)-Decimal(actual['spending'])) if budget is not None else None,
                pending=actual['pending_count'],review=actual['review_count'],
                missing_conversions=plan['missing_conversions'],partial=actual['spending_partial'],
                as_of=min(end,today) if start<=today else None,
                unbudgeted=sum(g['unbudgeted'] for g in groups))
