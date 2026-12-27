"""Whole-dollar household planning. Transaction categories stay unchanged."""
from decimal import Decimal, ROUND_HALF_UP

from . import categories, model as m


def groups(children=5):
    return [
        ('income', 'Total Income', [('salary','Salary'), ('other_income','Other')]),
        ('savings', 'Savings', [('ira','IRA'), ('emergency','Emergency'), ('travel','Vacation'),
                                ('other_save','Other'), ('charity','Charity')]),
        ('bills', 'Bills', [('utilities','Utilities'), ('communications','Communications'),
                            ('memberships','Memberships'), ('insurance','Insurance')]),
        ('housing', 'Accommodations', [('housing','Housing')]),
        ('food', 'Food and Groceries', [('groceries','Groceries'), ('dining','Dining'), ('coffee','Coffee & cafes')]),
        ('transport', 'Transportation', [('car','Car'), ('fuel','Fuel')]),
        ('education', 'Education', [('child'+str(i),'Child '+str(i)) for i in range(1,children+1)]),
        ('other', 'Other', [('support','Family support'), ('allowance','Personal allowance'),
                            ('household','Household purchases'), ('shopping','Personal shopping'),
                            ('care','Personal care'), ('health','Healthcare'), ('fitness','Fitness'),
                            ('leisure','Entertainment'), ('software','Personal software & services'),
                            ('shared','Shared purchases'), ('fees','Other annual costs'), ('misc','Other expenses'),
                            ('extra','Additional costs')])
    ]


# The itemized amounts feed the same projection, fund and pay-cycle calculations.
POOL = {'income':'salary other_income', 'home':'housing utilities communications',
        'everyday':'groceries dining coffee car fuel memberships household shopping care health fitness leisure software shared misc',
        'annual':'insurance charity fees', 'retirement':'ira emergency other_save',
        **{k:k for k in ('travel','support','allowance','extra')}}
CATEGORIES = {'Housing':'housing','Groceries':'groceries','Food & dining':'dining','Coffee & cafes':'coffee',
              'Memberships':'memberships','Insurance':'insurance','Gifts/Charity':'charity',
              'Household purchases':'household','Personal shopping':'shopping','Personal care':'care',
              'Healthcare':'health','Fitness':'fitness','Entertainment':'leisure',
              'Personal software & services':'software','Shared expense repayments':'shared','Other expenses':'misc'}


def distribute(total, weights):
    """Largest remainders keep every whole dollar, even for uneven splits."""
    if not sum(weights.values()):
        weights=dict.fromkeys(weights,1)
    denom=sum(weights.values())
    parts={k:total*v//denom for k,v in weights.items()}
    for k in sorted(weights,key=lambda k:-(total*weights[k] % denom))[:total-sum(parts.values())]:
        parts[k]+=1
    return parts


def whole(value):
    return int(Decimal(value).quantize(Decimal('1'),rounding=ROUND_HALF_UP))


def breakdown(row, limits, children):
    if 'lines' in row:
        out=dict(row['lines'])
    else:
        weights={k:whole(limits.get(c,0)) for c,k in CATEGORIES.items()}
        weights.update(salary=1,ira=1,other_income=0,emergency=0,other_save=0)
        for category,keys in [('Utilities & communications',('utilities','communications')),
                              ('Transportation',('car','fuel'))]:
            weights.update(distribute(whole(limits.get(category,0)),dict.fromkeys(keys,1)))
        weights['fees']=max(0,whole(row['annual'])-weights['insurance']-weights['charity'])
        out={}
        for field,names in POOL.items():
            out.update(distribute(whole(row[field]),{k:weights.get(k,1) for k in names.split()}))
        out.update(distribute(whole(row['education']),{'child'+str(i):1 for i in range(1,children+1)}))
    if 'cycle' in row:
        weights={k:out[k] for k in ('salary','other_income')}
        if not any(weights.values()):
            weights['salary']=1
        out.update(distribute(whole(row['cycle']),weights))
    return out


def layout(data, year):
    cfg=data.get('flex_plans',{}).get(year,{})
    count=cfg.get('children',5)
    return dict(groups=groups(count), children=count, lines={
        k:breakdown(row,data.get('household_limits',{}).get(k,{}),count)
        for k,row in cfg.get('months',{}).items()})


def apply(cfg, values, key, span):
    count=values.get('children',cfg.get('children',5))
    if type(count) is not int or not 1<=count<=30:
        raise ValueError('Choose between 1 and 30 children.')
    lines=values['lines']
    months=cfg['months']
    if not isinstance(lines,dict) or not lines.keys()<=months.keys():
        raise ValueError('Check the selected months.')
    if count!=cfg.get('children',5) and set(lines)!=set(months):
        raise ValueError('Child lists apply to the full year.')
    fields={k for _,_,items in groups(count) for k,_ in items}
    for month,items in lines.items():
        if not isinstance(items,dict) or set(items)!=fields or any(
                type(v) is not int or not 0<=v<=1_000_000_000 for v in items.values()):
            raise ValueError('Enter whole dollars for each budget line.')
        row=months[month]
        changed={k:sum(items[x] for x in names.split()) for k,names in POOL.items()}
        changed['education']=sum(v for k,v in items.items() if k.startswith('child'))
        for k,v in changed.items():
            old=row.get('cycle',row.get(k)) if k=='income' else row.get(k)
            if old is not None and whole(old)==v:
                continue
            if (span=='month' and month!=key or span=='forward' and month<key):
                raise ValueError('A change falls outside the selected months.')
            if k=='income':
                row.pop('cycle',None)
            row[k]=m.fmt(Decimal(v))
        # An isolated payday override must not become the underlying salary
        # when a different part of the budget is saved.
        saved=dict(items)
        if 'cycle' in row:
            weights={k:items[k] for k in ('salary','other_income')}
            if not any(weights.values()):
                weights['salary']=1
            base=distribute(whole(row['income']),weights)
            for k,v in base.items():
                saved[k]=row.get('lines',{}).get(k,v)
        row['lines']=saved
    cfg['children']=count


def group_for(t,account):
    category=categories.canonical(t['category'])
    group=categories.info(category)['group']
    if group in ('business','refund','movement'):
        return None
    if t['kind']=='income':
        return 'income'
    if account and account==t['account_id']:
        return 'other'
    if category in ('Flights','Accommodation','Gifts/Charity'):
        return 'savings'
    if category in ('Utilities & communications','Memberships','Insurance'):
        return 'bills'
    if category=='Housing':
        return 'housing'
    if group=='food':
        return 'food'
    if category=='Transportation':
        return 'transport'
    if category=='Education':
        return 'education'
    return 'other'
