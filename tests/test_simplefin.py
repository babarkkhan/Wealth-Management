import base64
import copy
import json
import os
import socket

import pytest

from maal import simplefin as sf
from maal import model as m
from maal.app import create_app
from maal.vault import Conflict, Vault, decode, empty

NOW = 1_795_305_600  # Synthetic fixture: 2026-11-22 UTC.
SECRET = os.urandom(12).hex()
ACCESS = 'https://fixture:' + SECRET + '@bridge.simplefin.org/simplefin'
TOKEN = base64.b64encode(b'https://bridge.simplefin.org/simplefin/claim/fixture').decode()


def payload():
    return {'errlist': [], 'connections': [{'conn_id': 'bank', 'name': 'Example Bank'}],
            'accounts': [{'id': 'checking', 'conn_id': 'bank', 'name': 'Checking', 'currency': 'USD',
                          'balance': '1000.00', 'balance-date': NOW,
                          'transactions': [{'id': 'wire', 'posted': NOW-86400, 'amount': '-300.00', 'description': 'Wire'},
                                           {'id': 'card', 'posted': NOW-86400, 'amount': '-40.00', 'description': 'Card autopay'},
                                           {'id': 'pending', 'posted': 0, 'amount': '-25.00', 'description': 'Pending', 'pending': True}]}]}


def accounts_data():
    d = empty()
    d['accounts'] = [{'id': 'checking', 'name': 'Checking', 'institution': 'Example', 'owner': 'Owner', 'type': 'asset', 'currency': 'USD'},
                     {'id': 'card', 'name': 'Card', 'institution': 'Example', 'owner': 'Owner', 'type': 'liability', 'currency': 'USD'},
                     {'id': 'sar', 'name': 'SAR', 'institution': 'Example', 'owner': 'Owner', 'type': 'asset', 'currency': 'SAR'}]
    return d


class FakeBridge:
    def __init__(self):
        self.data = payload()
        self.calls = []
        self.failure = None

    def __call__(self, url, **kwargs):
        self.calls.append(kwargs)
        if self.failure:
            raise self.failure
        return ACCESS if kwargs.get('claim') else json.dumps(self.data)


@pytest.fixture
def setup(tmp_path):
    bridge = FakeBridge()
    now = [NOW]
    app = create_app({'MODE': 'test', 'DATA_DIR': tmp_path, 'KEY': os.urandom(32), 'MINIMUM_FREE': 0,
                      'ORIGIN': 'https://maal.test', 'OWNER': 'owner@example.com', 'PROXY_SECRET': 'x'*32,
                      'SIMPLEFIN_TEST_OPTIONS': {'transport': bridge, 'clock': lambda: now[0]}})
    vault = app.extensions['vault']
    vault.mutate(0, lambda d: d.update(accounts=accounts_data()['accounts']))
    client = app.test_client()
    auth = {'Host': 'maal.test', 'X-Maal-Proxy-Key': 'x'*32, 'X-Auth-Request-Email': 'owner@example.com'}
    def get(path='/api/state'):
        return client.get(path, headers=auth)
    def post(path, body, revision=None):
        state = get().get_json()
        return client.post(path, json=body, headers={**auth, 'Origin': 'https://maal.test',
                            'X-CSRF-Token': state['csrf'], 'If-Match': str(state['revision'] if revision is None else revision)})
    return app, bridge, now, get, post


@pytest.mark.parametrize('url', [
    'http://bridge.simplefin.org/simplefin/claim/x',
    'https://127.0.0.1/simplefin/claim/x',
    'https://bridge.simplefin.org.evil.example/simplefin/claim/x',
    'https://' + SECRET + '@'+'bridge.simplefin.org/simplefin/claim/x',
    'https://bridge.simplefin.org:444/simplefin/claim/x',
    'https://bridge.simplefin.org/simplefin/claim/x?redirect=localhost',
    'https://bridge.simplefin.org/simplefin/claim/%2e%2e',
    'https://bridge.simplefin.org/simplefin/claim/x\n',
])
def test_untrusted_setup_urls_rejected_without_network(setup, url):
    app, bridge, _, _, post = setup
    token = base64.b64encode(url.encode()).decode()
    assert post('/api/simplefin/connect', {'token': token}).status_code == 400
    assert not bridge.calls
    assert not app.extensions['simplefin'].access_url()


def test_public_dns_only(monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))])
    with pytest.raises(sf.FeedError, match='network address'):
        sf.PublicHTTPS('bridge.simplefin.org').connect()


def test_redirect_is_not_followed_or_given_credentials(monkeypatch):
    calls = []
    class Connection:
        def __init__(self, *args, **kwargs): pass
        def request(self, *args, **kwargs): calls.append((args, kwargs))
        def getresponse(self): return type('Response', (), {'status': 302})()
        def close(self): pass
    monkeypatch.setattr(sf, 'PublicHTTPS', Connection)
    with pytest.raises(sf.FeedError): sf.request_bridge(ACCESS)
    assert len(calls) == 1
    assert calls[0][0][1].startswith('/simplefin/accounts?')
    assert SECRET not in calls[0][0][1]


def test_connect_secret_is_separate_encrypted_and_never_in_state_or_download(setup):
    app, bridge, _, get, post = setup
    assert post('/api/simplefin/connect', {'token': TOKEN}).status_code == 200
    connector = app.extensions['simplefin']
    assert connector.access_url() == ACCESS
    assert SECRET.encode() not in connector.secrets.path.read_bytes()
    response = get().get_data()
    assert SECRET.encode() not in response and b'access_url' not in response and b'_simplefin' not in response
    data = decode(get('/api/backup').data, app.extensions['vault'].key)
    assert ACCESS not in json.dumps(data)
    assert post('/api/simplefin/connect', {'token': TOKEN}).status_code == 400
    assert len(bridge.calls) == 1  # Do not consume another one-use token when connected.


def test_stale_connect_rejected_before_claim(setup):
    _, bridge, _, _, post = setup
    assert post('/api/simplefin/connect', {'token': TOKEN}, revision=0).status_code == 409
    assert not bridge.calls


def test_sync_stages_posted_only_then_maps_and_imports_unresolved(setup):
    app, bridge, now, get, post = setup
    assert post('/api/simplefin/connect', {'token': TOKEN}).status_code == 200
    assert post('/api/simplefin/sync', {}).status_code == 200
    state = get().json
    assert len(state['transactions']) == 0 and state['simplefin']['queued'] == 2
    assert state['simplefin']['last_success'] == NOW
    assert bridge.calls[-1]['query']['end-date'] - bridge.calls[-1]['query']['start-date'] == 45*sf.DAY
    assert get('/api/simplefin/queue').json['total'] == 0  # Unmapped records cannot be imported.
    key = state['simplefin']['accounts'][0]['key']
    assert post('/api/simplefin/map', {'key': key, 'account_id': 'checking', 'balance_sign': 1}).status_code == 200
    queue = get('/api/simplefin/queue').json
    ids = [t['source_id'] for t in queue['rows']]
    assert post('/api/simplefin/review', {'ids': ids, 'action': 'import'}).status_code == 200
    state = get().json
    assert len(state['transactions']) == 2 and len(state['balances']) == 1
    assert all(t['kind'] == 'unresolved' and t['status'] == 'posted' for t in state['transactions'])
    assert m.summary(state, '2026-11-01', '2026-11-30', 'USD')['spending'] == '0.00'
    now[0] += sf.DAY
    assert post('/api/simplefin/sync', {}).status_code == 200
    state = get().json
    assert len(state['transactions']) == 2 and state['simplefin']['queued'] == 0 and len(state['balances']) == 1


def test_cooldown_survives_recreation_and_failures_preserve_data(setup):
    app, bridge, now, get, post = setup
    post('/api/simplefin/connect', {'token': TOKEN})
    post('/api/simplefin/sync', {})
    before = app.extensions['vault'].read()
    assert post('/api/simplefin/sync', {}).status_code == 400
    recreated = sf.Connector(app.extensions['vault'], bridge, lambda: now[0])
    with pytest.raises(sf.FeedError, match='wait'): recreated.sync(before['revision'])
    now[0] += sf.DAY
    bridge.data['errlist'] = [{'msg': 'Reconnect at https://example.com/private/' + SECRET}]
    response = post('/api/simplefin/sync', {})
    assert response.status_code == 400 and SECRET.encode() not in response.data
    after = app.extensions['vault'].read()
    assert before['_simplefin']['queue'] == after['_simplefin']['queue']
    assert after['_simplefin']['last_success'] == NOW and after['_simplefin']['last_attempt'] == now[0]
    assert after['_simplefin']['last_error']


def test_bank_errors_do_not_commit_partial_accounts():
    p = payload()
    p['errlist'] = [{'code': 'act.missingdata', 'msg': 'Missing data'}]
    with pytest.raises(sf.FeedError, match='Missing data'): sf.normalize(json.dumps(p))


def test_duplicate_candidates_dismissal_and_corrected_sources():
    d = accounts_data()
    incoming = sf.normalize(json.dumps(payload()))
    sf.ingest(d, incoming, NOW)
    key = incoming[0]['key']
    sf.map_account(d, {'key': key, 'account_id': 'checking', 'balance_sign': 1})
    d['transactions'].append(m.transaction({'account_id':'checking', 'date': incoming[0]['transactions'][0]['date'],
                                          'amount':'-300', 'description':incoming[0]['transactions'][0]['description']}, d))
    rows = sf.queue_rows(d)
    duplicate = next(t for t in rows if t['amount'] == '-300.00')
    assert duplicate['possible_duplicate']
    sf.review_queue(d, {'ids':[duplicate['source_id']], 'action':'dismiss'})
    sf.ingest(d, incoming, NOW+sf.DAY)
    assert duplicate['source_id'] not in d['_simplefin']['queue']
    incoming[0]['transactions'][0]['amount'] = '-301.00'
    sf.ingest(d, incoming, NOW+2*sf.DAY)
    assert duplicate['source_id'] in d['_simplefin']['queue']  # Changed dismissed source needs another review.


def test_user_classification_preserved_until_money_or_date_changes():
    d = accounts_data();incoming = sf.normalize(json.dumps(payload()))
    sf.ingest(d, incoming, NOW)
    sf.map_account(d, {'key':incoming[0]['key'], 'account_id':'checking', 'balance_sign':1})
    row = sf.queue_rows(d)[0]
    sf.review_queue(d, {'ids':[row['source_id']], 'action':'import'})
    tx = d['transactions'][0];tx.update(kind='transfer', category='Money movement', reviewed=True)
    sf.ingest(d, incoming, NOW+sf.DAY)
    assert tx['kind'] == 'transfer'
    original = next(t for t in incoming[0]['transactions'] if t['source_id'] == tx['simplefin_id'])
    original['amount'] = '-99.00'
    sf.ingest(d, incoming, NOW+2*sf.DAY)
    assert tx['kind'] == 'unresolved' and tx['source_changed'] and tx['amount'] == '-99.00'
    assert tx['previous_classification']['kind'] == 'transfer'


def test_mapping_currency_debt_sign_uniqueness_and_same_day_updates():
    d = accounts_data();incoming = sf.normalize(json.dumps(payload()))
    incoming[0]['balance'] = '-100.00'
    sf.ingest(d, incoming, NOW);key=incoming[0]['key']
    with pytest.raises(ValueError, match='currency'): sf.map_account(d, {'key':key, 'account_id':'sar', 'balance_sign':1})
    sf.map_account(d, {'key':key, 'account_id':'card', 'balance_sign':-1})
    assert d['balances'][0]['amount'] == '100.00'
    with pytest.raises(ValueError, match='already mapped'): sf.map_account(d, {'key':key, 'account_id':'checking', 'balance_sign':1})
    incoming[0]['balance_timestamp'] += 60;incoming[0]['balance'] = '-120.00'
    sf.ingest(d, incoming, NOW+60)
    assert len(d['balances']) == 1 and d['balances'][0]['amount'] == '120.00'


def test_malformed_response_is_atomic(setup):
    app, bridge, _, get, post = setup
    post('/api/simplefin/connect', {'token':TOKEN})
    bridge.data['accounts'].append(copy.deepcopy(bridge.data['accounts'][0]))
    assert post('/api/simplefin/sync', {}).status_code == 400
    state = get().json
    assert state['simplefin']['queued'] == 0 and not state['balances']


def test_namespace_separates_same_ids_in_different_connections():
    p = payload();other=copy.deepcopy(p['accounts'][0]);other['conn_id']='other-bank';p['accounts'].append(other)
    rows = sf.normalize(json.dumps(p))
    assert rows[0]['key'] != rows[1]['key']
    assert rows[0]['transactions'][0]['source_id'] != rows[1]['transactions'][0]['source_id']


def test_disconnect_stops_fetch_and_keeps_review_records(setup):
    app, bridge, _, get, post = setup
    post('/api/simplefin/connect', {'token':TOKEN});post('/api/simplefin/sync', {})
    assert post('/api/simplefin/disconnect', {}).status_code == 200
    assert not app.extensions['simplefin'].access_url()
    assert get().json['simplefin']['queued'] == 2
    calls=len(bridge.calls)
    assert post('/api/simplefin/sync', {}).status_code == 400 and len(bridge.calls) == calls


def test_new_endpoints_require_owner_and_csrf(setup):
    app, bridge, _, get, post = setup
    client=app.test_client()
    for path in ('/api/simplefin/connect','/api/simplefin/sync','/api/simplefin/map','/api/simplefin/review','/api/simplefin/disconnect'):
        assert client.post(path, json={}, headers={'Host':'maal.test'}).status_code == 401
        assert client.post(path, json={}, headers={'Host':'maal.test','X-Maal-Proxy-Key':'x'*32,
                           'X-Auth-Request-Email':'owner@example.com'}).status_code == 403
    assert client.get('/api/simplefin/queue', headers={'Host':'maal.test'}).status_code == 401
    assert not bridge.calls


def test_range_advisory_retains_valid_data_and_is_visible(setup):
    _, bridge, _, get, post = setup
    post('/api/simplefin/connect', {'token': TOKEN})
    bridge.data['errors'] = [sf.RANGE_ADVISORY]
    bridge.data['errlist'] = [{'code': 'gen.', 'msg': sf.RANGE_ADVISORY}]
    assert post('/api/simplefin/sync', {}).status_code == 200
    status = get().json['simplefin']
    assert status['queued'] == 2 and status['last_success'] == NOW
    assert not status['last_error'] and status['last_warning'] == sf.RANGE_ADVISORY


@pytest.mark.parametrize('field', ['errlist', 'errors'])
def test_range_advisory_never_hides_real_errors_in_either_field(field):
    p = payload()
    p['errlist'] = [{'code': 'gen.', 'msg': sf.RANGE_ADVISORY}]
    p['errors'] = [sf.RANGE_ADVISORY]
    p[field].append({'code': 'act.missingdata', 'msg': 'Incomplete bank data'})
    with pytest.raises(sf.FeedError, match='Incomplete bank data'):
        sf.normalize(json.dumps(p), [])


def test_failed_legacy_range_gets_one_corrected_retry_not_unlimited_fetches(setup):
    app, bridge, _, get, post = setup
    post('/api/simplefin/connect', {'token': TOKEN})
    vault = app.extensions['vault']
    def previous_failure(d):
        sf.metadata(d).update(last_attempt=NOW, last_error='SimpleFIN reported: ' + sf.RANGE_ADVISORY + '. Previous data retained; check SimpleFIN.')
    vault.mutate(vault.read()['revision'], previous_failure)
    assert post('/api/simplefin/sync', {}).status_code == 200
    assert bridge.calls[-1]['query']['end-date']-bridge.calls[-1]['query']['start-date'] == 45*sf.DAY
    assert post('/api/simplefin/sync', {}).status_code == 400
    assert vault.read()['_simplefin']['last_request_days'] == 45


def test_shorter_window_warns_about_history_gap(setup):
    app, _, now, get, post = setup
    post('/api/simplefin/connect', {'token': TOKEN})
    post('/api/simplefin/sync', {})
    now[0] += 46*sf.DAY
    assert post('/api/simplefin/sync', {}).status_code == 200
    assert get().json['simplefin']['history_gap']


@pytest.mark.parametrize('automatic', [False, True])
def test_bank_details_and_owner_note_survive_sync_without_recategorizing(automatic):
    d = accounts_data(); raw = payload()
    raw['accounts'][0]['transactions'][0].update(payee='Recipient name', memo='Destination bank ending 4321')
    incoming = sf.normalize(json.dumps(raw)); key = incoming[0]['key']
    sf.ingest(d, incoming, NOW)
    sf.map_account(d, {'key':key, 'account_id':'checking', 'balance_sign':1})
    if automatic:
        sf.enable_automatic(d)
    else:
        sf.review_queue(d, {'ids':[incoming[0]['transactions'][0]['source_id']], 'action':'import'})
    t = next(t for t in d['transactions'] if t['amount']=='-300.00')
    assert t['bank_payee']=='Recipient name' and t['bank_memo']=='Destination bank ending 4321'
    t.update(note='Example note', kind='expense', category='Family support', reviewed=True)
    count = len(d['transactions'])
    raw['accounts'][0]['transactions'][0]['memo']='Updated bank reference'
    sf.ingest(d, sf.normalize(json.dumps(raw)), NOW+sf.DAY)
    assert len(d['transactions'])==count and t['note']=='Example note'
    assert t['description']=='Wire' and t['bank_memo']=='Updated bank reference'
    assert t['kind']=='expense' and t['category']=='Family support' and not t.get('source_changed')
    raw['accounts'][0]['transactions'][0]['amount']='-301.00'
    sf.ingest(d, sf.normalize(json.dumps(raw)), NOW+2*sf.DAY)
    assert t['source_changed'] and t['kind']=='unresolved' and t['note']=='Example note'
    raw['accounts'][0]['transactions'][0]['memo']=''
    sf.ingest(d, sf.normalize(json.dumps(raw)), NOW+3*sf.DAY)
    assert t['bank_memo']==''


def test_optional_bank_details_do_not_break_valid_financial_rows():
    raw=payload();row=raw['accounts'][0]['transactions'][0]
    row.update(payee={'unsupported':'object'},extra={'memo':'Extra memo'})
    normalized=sf.normalize(json.dumps(raw))[0]['transactions'][0]
    assert 'bank_payee' not in normalized and normalized['bank_memo']=='Extra memo'


def test_background_interval_and_jitter_survive_restart(setup):
    app, bridge, now, get, post = setup
    post('/api/simplefin/connect', {'token': TOKEN})
    post('/api/simplefin/sync', {})
    status = get().json['simplefin']
    due = status['next_auto_fetch']
    assert NOW + sf.SYNC_INTERVAL + 60 <= due < NOW + sf.SYNC_INTERVAL + 600
    assert status['sync_interval_seconds'] == 7200
    recreated = sf.Connector(app.extensions['vault'], bridge, lambda: now[0])
    now[0] = due - 1
    count = len(bridge.calls)
    with pytest.raises(sf.FeedError, match='wait'):
        recreated.sync()
    assert len(bridge.calls) == count
    now[0] = due
    recreated.sync()
    assert get().json['simplefin']['last_success'] == due
    assert app.extensions['vault'].read()['_simplefin']['fetch_attempts'] == [NOW, due]


def test_rolling_fetch_cap_counts_failures_and_recovers(setup):
    app, bridge, now, get, post = setup
    post('/api/simplefin/connect', {'token': TOKEN})
    bridge.failure = sf.FeedError('Provider unavailable')
    for i in range(sf.MAX_DAILY_FETCHES):
        now[0] = NOW + i * sf.COOLDOWN
        assert post('/api/simplefin/sync', {}).status_code == 400
    vault = app.extensions['vault']
    assert len(vault.read()['_simplefin']['fetch_attempts']) == sf.MAX_DAILY_FETCHES
    recreated = sf.Connector(vault, bridge, lambda: now[0])
    count = len(bridge.calls)
    now[0] = NOW + 23 * sf.COOLDOWN
    for revision in [None, vault.read()['revision']]:
        with pytest.raises(sf.FeedError, match='allowance'):
            recreated.sync(revision)
    assert len(bridge.calls) == count
    now[0] = NOW + sf.DAY
    bridge.failure = None
    recreated.sync()
    assert get().json['simplefin']['last_success'] == now[0]
    assert len(vault.read()['_simplefin']['fetch_attempts']) == sf.MAX_DAILY_FETCHES


def test_legacy_daily_state_upgrades_without_waiting_a_day(setup):
    app, bridge, now, get, post = setup
    post('/api/simplefin/connect', {'token': TOKEN})
    vault = app.extensions['vault']
    vault.mutate(vault.read()['revision'], lambda d: sf.metadata(d).update(last_attempt=NOW))
    now[0] = NOW + sf.SYNC_INTERVAL
    app.extensions['simplefin'].sync()
    assert get().json['simplefin']['last_success'] == now[0]
