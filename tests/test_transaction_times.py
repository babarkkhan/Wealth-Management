import json
import pytest
from maal import simplefin as sf, duplicates, model as m
from test_simplefin import accounts_data, payload, NOW, setup, TOKEN


def normalized(occurred=NOW-90000):
    p=payload();p['accounts'][0]['transactions'][0]['transacted_at']=occurred
    return sf.normalize(json.dumps(p))


@pytest.mark.parametrize('optional',[None,0,-1,True,'2026-11-20',float('nan'),float('inf'),4_102_444_800])
def test_invalid_optional_time_does_not_block_valid_financial_data(optional):
    accounts=normalized(optional)
    tx=accounts[0]['transactions'][0]
    assert 'occurred_at' not in tx and tx['posted_at'].endswith('+00:00')
    assert tx['date']==tx['posted_at'][:10]


@pytest.mark.parametrize('automatic',[False,True])
def test_new_bank_rows_retain_both_times_in_provenance(automatic):
    d=accounts_data();accounts=normalized();sf.ingest(d,accounts,NOW)
    sf.map_account(d,dict(key=accounts[0]['key'],account_id='checking',balance_sign=1))
    if automatic:sf.enable_automatic(d)
    else:sf.review_queue(d,dict(ids=[t['source_id'] for t in accounts[0]['transactions']],action='import'))
    tx=d['transactions'][0];source=tx['sources'][0]['snapshot']
    assert source['occurred_at']!=source['posted_at']
    assert source['occurred_at'].endswith('+00:00')
    assert d['transactions'][1]['sources'][0]['snapshot'].get('occurred_at') is None


def test_legacy_and_linked_rows_recover_times_without_reclassifying_or_duplicating():
    d=accounts_data();accounts=normalized();source=accounts[0]['transactions'][0]
    old=m.transaction(dict(account_id='checking',date=source['date'],amount=source['amount'],description='Chosen wording',kind='expense',category='Groceries',reviewed=True,note='Keep this note'),d)
    old.update(simplefin_id=source['source_id'],simplefin_account=source['source_account'])
    d['transactions']=[old]
    # Simulate a previously linked statement with a deliberately different canonical date.
    entries=duplicates.sources(old)
    entries.append(dict(kind='file',import_id='file',row=1,snapshot=duplicates.snapshot(old)))
    duplicates.set_sources(old,entries);old['date']='2026-11-20'
    before={k:v for k,v in old.items() if k!='sources'}
    sf.ingest(d,accounts,NOW)
    assert len(d['transactions'])==1
    assert {k:v for k,v in old.items() if k!='sources'}==before
    latest=old['sources'][0]['latest'];assert latest['occurred_at']==source['occurred_at']
    # Optional timestamps missing from a later response do not erase known evidence.
    accounts[0]['transactions'][0].pop('occurred_at');sf.ingest(d,accounts,NOW+sf.DAY)
    assert old['sources'][0]['latest']['occurred_at']==latest['occurred_at']
    assert not old.get('source_changed')
    # Corrections within the same posted day update evidence without changing classifications.
    accounts[0]['transactions'][0]['posted_at']='2026-11-21T12:00:00+00:00'
    sf.ingest(d,accounts,NOW+2*sf.DAY)
    assert old['sources'][0]['latest']['posted_at']=='2026-11-21T12:00:00+00:00'
    assert old['kind']=='expense' and old['reviewed']


def test_next_sync_recovers_times_through_api_and_keeps_fetch_limits(setup):
    app,bridge,now,get,post=setup
    post('/api/simplefin/connect',dict(token=TOKEN));post('/api/simplefin/sync',{})
    key=get().json['simplefin']['accounts'][0]['key']
    post('/api/simplefin/map',dict(key=key,account_id='checking',balance_sign=1));post('/api/simplefin/automatic',{})
    before=get().json['transactions'];ids=[t['id'] for t in before]
    bridge.data['accounts'][0]['transactions'][0]['transacted_at']=NOW-90000
    now[0]+=sf.DAY
    assert post('/api/simplefin/sync',{}).status_code==200
    after=get().json['transactions'];assert [t['id'] for t in after]==ids
    assert after[0]['sources'][0]['latest']['occurred_at'].endswith('+00:00')
    assert [(t['amount'],t['date'],t['kind'],t['category']) for t in after]==[(t['amount'],t['date'],t['kind'],t['category']) for t in before]
    query=bridge.calls[-1]['query'];assert query['end-date']-query['start-date']==sf.FETCH_DAYS*sf.DAY


def test_explicit_link_preserves_time_without_overwriting_statement_facts():
    d=accounts_data();source=normalized()[0]['transactions'][0]
    target=m.transaction(dict(account_id='checking',date=source['date'],amount=source['amount'],description='Statement description'),d)
    target.update(import_id='statement',source_row=1);d['transactions']=[target]
    duplicates.link(d,dict(source,account_id='checking'),target['id'],dict(kind='bank',id=source['source_id'],account=source['source_account']))
    assert target['description']=='Statement description'
    assert target['sources'][-1]['snapshot']['occurred_at']==source['occurred_at']
    duplicates.undo_file(d,'statement')
    assert d['transactions'][0]['sources'][0]['snapshot']['posted_at']==source['posted_at']
