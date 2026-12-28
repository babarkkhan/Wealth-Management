"""Whole-dollar household planning. Transaction categories stay unchanged."""
from decimal import Decimal, ROUND_HALF_UP
import re

from . import categories, model as m


def groups(children=5, labels=None):
    labels=labels or {}
    return [
        ('income', 'Total Income', [('salary','Salary'), ('other_income','Other')]),
        ('savings', 'Savings', [('ira','IRA'), ('emergency','Emergency'), ('travel','Vacation'),
                                ('other_save','Other'), ('charity','Charity')]),
        ('bills', 'Bills', [('utilities','Utilities'), ('communications','Communications'),
                            ('memberships','Memberships'), ('insurance','Insurance')]),
        ('housing', 'Housing', [('housing','Housing')]),
        ('food', 'Food and Groceries', [('groceries','Groceries'), ('dining','Dining'), ('coffee','Coffee & cafes')]),
        ('transport', 'Transportation', [('car','Car'), ('fuel','Fuel')]),
        ('education', 'Education', [(f'child{i}',labels.get(f'child{i}',f'Child {i}')) for i in range(1,children+1)]),
        ('other', 'Other', [('support','Family support'), ('allowance',labels.get('allowance','Personal allowance')),
                            ('household','Household purchases'),
                            ('care','Personal & lifestyle'), ('health','Healthcare'), ('fitness','Fitness'),
                            ('leisure','Entertainment'), ('software','Personal software & services'),
                            ('extra','Additional costs')])
    ]


# The itemized amounts feed the same projection, fund and pay-cycle calculations.
POOL = {'income':'salary other_income', 'home':'housing utilities communications',
        'everyday':'groceries dining coffee car fuel memberships household care health fitness leisure software shared misc',
        'annual':'insurance charity fees', 'retirement':'ira emergency other_save',
        **{k:k for k in ('travel','support','allowance','extra')}}
CATEGORIES = {'Housing':'housing','Groceries':'groceries','Food & dining':'dining','Coffee & cafes':'coffee',
              'Memberships':'memberships','Insurance':'insurance','Gifts/Charity':'charity',
              'Household purchases':'household','Personal care':'care',
              'Healthcare':'health','Fitness':'fitness','Entertainment':'leisure',
              'Personal software & services':'software'}


def set_labels(cfg, values):
    if 'labels' not in values and 'labels' not in cfg:
        return
    allowed={'allowance',*(f'child{i}' for i in range(1,cfg.get('children',5)+1))}
    changes=values.get('labels',{})
    if not isinstance(changes,dict) or not changes.keys()<=allowed:
        raise ValueError('Choose a child or allowance in this plan.')
    labels={k:v for k,v in cfg.get('labels',{}).items() if k in allowed}
    for key,name in changes.items():
        if name=='':
            labels.pop(key,None)
        else:
            labels[key]=' '.join(m.text(name,40).split())
    names=[name.casefold() for group,_,items in groups(cfg.get('children',5),labels)
           if group=='education' for _,name in items]
    if len(names)!=len(set(names)):
        raise ValueError('Give each child a different name.')
    cfg['labels']=labels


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


def source_lines(row, limits, children):
    if 'lines' in row:
        out=dict(row['lines'])
    else:
        weights={k:whole(limits.get(c,0)) for c,k in CATEGORIES.items()}
        weights['household']+=whole(limits.get('Personal shopping',0))
        weights.update(shared=whole(limits.get('Shared expense repayments',0)),misc=whole(limits.get('Other expenses',0)))
        weights.update(salary=1,ira=1,other_income=0,emergency=0,other_save=0)
        for category,keys in [('Utilities & communications',('utilities','communications')),
                              ('Transportation',('car','fuel'))]:
            weights.update(distribute(whole(limits.get(category,0)),dict.fromkeys(keys,1)))
        weights['fees']=max(0,whole(row['annual'])-weights['insurance']-weights['charity'])
        out={}
        for field,names in POOL.items():
            out.update(distribute(whole(row[field]),{k:weights.get(k,1) for k in names.split()}))
        out.update(distribute(whole(row['education']),{'child'+str(i):1 for i in range(1,children+1)}))
    return out


def breakdown(row, limits, children):
    out=source_lines(row,limits,children)
    out['household']+=out.pop('shopping',0)
    out['extra']+=sum(out.pop(k,0) for k in ('shared','misc','fees'))
    if 'cycle' in row:
        weights={k:out[k] for k in ('salary','other_income')}
        if not any(weights.values()):
            weights['salary']=1
        out.update(distribute(whole(row['cycle']),weights))
    return out


def layout(data, year):
    cfg=data.get('flex_plans',{}).get(year,{})
    count=cfg.get('children',5)
    return dict(groups=groups(count,cfg.get('labels')), children=count, lines={
        k:breakdown(row,data.get('household_limits',{}).get(k,{}),count)
        for k,row in cfg.get('months',{}).items()})


def apply(cfg, values, key, span, limits):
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
        # Older plans can have nonzero commitments under retired lines.
        # Preserve their funding schedules when the combined amount is saved.
        items=dict(items)
        old_lines=source_lines(row,limits.get(month,{}),count) if row else {}
        remainder={k:old_lines.get(k,0) for k in ('extra','shared','misc','fees')}
        if not any(remainder.values()):
            remainder['extra']=1
        items.update(distribute(items['extra'],remainder))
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
        saved={k:v for k,v in items.items() if k in fields or v}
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
    category=categories.canonical(t['category'],t['kind'])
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


# The parent is determined by the ledger. Only refine within that parent.
DIRECT = {**CATEGORIES, 'Other income':'other_income', 'Rental income':'other_income',
          'Family support':'support', 'Flights':'travel', 'Accommodation':'travel',
          'Personal shopping':'household'}
OPTIONS = {'Utilities & communications':('utilities','communications'),
           'Transportation':('car','fuel'), 'Work income':('salary','other_income'),
           'Gifts/Charity':('charity',)}


def detail(t, parent, cfg, linked_giving=False):
    """Return the line, available refinements and automatic match for a posting."""
    category=categories.canonical(t['category'],t['kind'])
    description=' '.join(t['description'].casefold().split())
    if parent=='other' and cfg.get('account')==t['account_id']:
        return 'allowance', (), 'allowance'
    options=OPTIONS.get(category,())
    default=DIRECT.get(category)
    if parent=='income' and category not in ('Other income','Rental income','Work income'):
        return None, (), None
    if parent!='income' and categories.info(category)['group']=='income':
        return None, (), None
    if category=='Education':
        options=tuple('child'+str(i) for i in range(1,cfg.get('children',5)+1))
    elif category=='Transportation':
        if re.search(r'\b(fuel|gasoline|petrol|gas station|diesel|gas pump)\b',description):
            default='fuel'
        elif re.search(r'\b(auto repair|auto detailing|car wash|oil change|tyre service|tire service|car rental|parking|tolls?)\b',description):
            default='car'
    elif category=='Utilities & communications':
        if re.search(r'\b(telecom|mobile|cellular|internet|broadband|wireless|phone bill|esim|airalo|mobily)\b',description):
            default='communications'
        elif re.search(r'\b(electricity|electric co|water bill|water utility|power company|sewer|natural gas)\b',description):
            default='utilities'
    elif category=='Work income' and re.search(r'\b(payroll|salary|paycheck)\b',description):
        default='salary'
    elif category=='Gifts/Charity' and not linked_giving and not re.search(r'\b(donation|charity|zakah|zakat)\b',description):
        default=None
    saved=t.get('budget_detail',{})
    if (options and saved.get('category')==category and saved.get('year')==t['date'][:4]
            and saved.get('line') in (*options,None)):
        return saved['line'],options,default
    return default,options,default


def giving_links(data):
    from . import zakat
    linked={}
    for p in data.get('zakat_payments',[]):
        uid=p.get('transaction_id')
        if uid and not p.get('void') and not zakat.payment_issue(data,p):
            linked[uid]=linked.get(uid,Decimal(0))+Decimal(p['amount'])
    return {t['id'] for t in data['transactions'] if t['id'] in linked
            and linked[t['id']]==-Decimal(t['amount'])} if linked else set()


def assign_detail(data,values):
    t=next((t for t in data['transactions'] if t['id']==values.get('id')),None)
    if (not t or t['status']!='posted' or t['kind'] not in ('expense','income','refund')
            or categories.needs_review(t['category']) or t.get('source_changed')):
        raise ValueError('Choose a categorized posted transaction.')
    a=m.account(data,t['account_id'])
    if a.get('hidden') or a.get('archived'):
        raise ValueError('Choose an active account.')
    year=t['date'][:4]
    cfg=data.get('flex_plans',{}).get(year,{})
    parent=group_for(t,cfg.get('account'))
    _,options,default=detail(t,parent,cfg,t['id'] in giving_links(data))
    line=values.get('line')
    if (not parent or parent!=values.get('parent') or not options or 'line' not in values
            or line not in (*options,None)):
        raise ValueError('Choose a line in the current budget group.')
    if line==default:
        t.pop('budget_detail',None)
    else:
        t['budget_detail']=dict(year=year,category=categories.canonical(t['category'],t['kind']),line=line)
    m.audit(data,'budget_detail_updated',t['id'])
