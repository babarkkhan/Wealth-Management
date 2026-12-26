from datetime import date
import pytest
from maal import reconciliation as rc, model as m, duplicates as dup, import_batches
from test_core import api, base, tx


def test_dates_and_repeat_multiplicity_and_reimport():
    d = base()
    d['transactions'] = [dict(tx('debt','-14.00',date='2026-02-10'), simplefin_id='feed')]
    content = 'Transaction Date,Post Date,Amount,Description\n' + '02/06/2026,02/10/2026,-14,Example\n'*4
    args = dict(account_id='debt', content=content, mapping=dict(date='Transaction Date',amount='Amount',
                description='Description'), date_format='%m/%d/%Y')
    item = m.preview_import(d,args)
    assert [x['possible_duplicate'] for x in item['rows']]==[True,False,False,False]
    import_batches.review(d,[item])
    import_batches.save(d,[item],[dict(rows=[1,2,3])],confirm_excluded=True)
    assert len(d['transactions'])==4
    assert not dup.candidates(d)['total']
    assert rc.report(d,date.today())['accounts'][-1]['checks'][0]['matched']
    newer=m.preview_import(d,dict(args,content=content+'02/06/2026,02/11/2026,-14,Example\n'))
    assert [x['possible_duplicate'] for x in newer['rows']]==[True]*4+[False]
    replay = m.preview_import(d, dict(args,content=content+'\n'))
    assert import_batches.save(d,[replay],[dict(rows=[])],confirm_excluded=True)==0
    assert d['imports'][-1]['activity_check']['count']==4
    d['transactions'].pop()
    assert not rc.report(d,date.today())['accounts'][-1]['checks'][0]['matched']


def test_distinct_ids_masked_reference_and_no_arbitrary_window():
    t=dict(tx('debt','-5.00'), post_date='2026-11-05',purchase_date='2026-11-01',
           description='Store123456789', simplefin_account='cc', simplefin_id='first')
    idx=dup.Index([t],bank_postings=True)
    b=dict(tx('debt','-5.00',date='2026-11-05'), description='StoreXXXXX6789',source_account='cc',source_id='second')
    assert not idx.contains(b)
    assert not dup.Index([t]).contains(dict(b,date='2026-11-01'))
    assert dup.Index([t]).contains(b)
    assert not dup.Index([t]).contains(dict(b,description='StoreXXXXX0001'))


def test_card_statement_and_provisional_observations():
    d=base()
    d['transactions']=[dict(tx('debt','-7'),post_date='2025-05-01'),tx('debt','2','refund','2025-05-02'),
                       tx('debt','-7',date='2025-05-03',status='pending'),tx('debt','-1',date='2025-06-01')]
    d['balances']=[dict(account_id='debt',date='2025-06-02',amount='16',simplefin_id='sample')]
    rc.save(d,'statement_controls',dict(account_id='debt',start='2025-05-01',end='2025-05-31',
            opening='10',closing='15',credits='2',debits='7'))
    def card():
        return rc.report(d,date.today())['accounts'][-1]
    assert card()['checks'][0]['matched'] and card()['feed']['aligns']
    d['transactions'][0]['amount']='-8'
    d['transactions'][1]['amount']='3'
    assert not card()['checks'][0]['matched'] and not card()['feed']
    assert rc.alerts(d)[0]['issues']==1
    d['accounts'][-1]['hidden']=True
    assert rc.alerts(d)==[] and len(rc.report(d,date.today())['accounts'])==2


def test_benefits_track_credits_but_ignore_payments_and_pending():
    d=base()
    form=dict(account_id='debt',name='Weekend credit',limit='25',used='8',match='Example',
              start='2025-01-01',end='2025-01-31',status='Available')
    rid=rc.save(d,'benefits',form)
    d['transactions']=[tx('debt','6','refund','2025-01-01'),tx('debt','25','transfer','2025-01-01'),
                       tx('debt','6','refund','2025-01-02','pending'),tx('debt','35','refund','2024-12-31')]
    def view(on):
        return rc.report(d,date.fromisoformat(on))['accounts'][-1]['benefits'][0]['view']
    assert view('2025-01-02')['remaining']=='17.00'
    d['transactions'][2]['status']='posted'
    assert view('2025-01-02')['remaining']=='13.00' and view('2025-01-02')['due']
    assert view('2025-02-01')['status']=='Expired'
    with pytest.raises(ValueError):
        rc.save(d,'benefits',dict(form,id=rid,used='26'))
    rc.save(d,'benefits',dict(account_id='debt',id=rid,remove=True))
    assert len(d['transactions'])==4 and not d['benefits']


def test_feed_repeat_capacity_and_provider_identity():
    from maal import simplefin
    d=base()
    t=dict(tx('debt','-2.00'),import_id='batch',source_row=3,post_date='2026-11-05',purchase_date='2026-11-01')
    d['transactions'].append(t)
    sf=simplefin.metadata(d)
    sf['mapping']={'feed':dict(account_id='debt',balance_sign=1)}
    sf['queue']={str(i):dict(source_id=str(i),source_account='feed',description='Example',
                 date='2026-11-05',amount='-2.00',status='posted') for i in range(3)}
    assert simplefin.process_queue(d)==2
    assert simplefin.process_queue(d)==0
    held,=simplefin.queue_rows(d)
    assert held['duplicate_candidates'][0]['id']==t['id']
    simplefin.review_queue(d,dict(action='link',ids=[held['source_id']],links={held['source_id']:t['id']}))
    assert not sf['queue'] and len(d['transactions'])==3
    assert dup.candidates(d)['total']==0


def test_routes_and_optimistic_lock(api):
    _,_,req,_=api
    a=req('/api/accounts','POST',dict(name='Everyday',institution='Example',currency='USD',type='liability')).json['result']
    path='/api/statements/benefits'
    form=dict(account_id=a,name='Travel',status='Active',points='120',as_of='2025-01-01')
    assert req(path,'POST',form).status_code==200
    assert req(path,'POST',form,**{'If-Match':'0'}).status_code==409
    assert req('/api/statements').json['accounts'][0]['benefits'][0]['record']['points']==120
    assert 'benefits' not in req('/api/state').json
    assert req(path,'POST',dict(form,status='bad')).status_code==400
