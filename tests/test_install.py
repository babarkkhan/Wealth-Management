import secrets
import sys
import pytest
from run import exclusive, settings
from maal.app import create_app
from test_simplefin import FakeBridge, TOKEN, NOW


def configure(monkeypatch, home):
    password = secrets.token_urlsafe(24)
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: True)
    monkeypatch.setattr('getpass.getpass', lambda *args: password)
    config = settings(home, 8767)
    config['MINIMUM_FREE'] = 0
    return password, config


def test_new_install_claim_map_restart_and_signout(monkeypatch, tmp_path):
    with exclusive(tmp_path):
        password, config = configure(monkeypatch, tmp_path)
        origin = config['ORIGIN']
        app = create_app(config)
        connector = app.extensions['simplefin']
        bridge = connector.transport = FakeBridge()
        clock = [NOW]
        connector.clock = lambda: clock[0]
        client = app.test_client()
        def get(path='/api/state'):
            return client.get(path, base_url=origin)
        def post(path, payload):
            state = get().json
            headers = {'Origin':origin, 'If-Match':str(state['revision']), 'X-CSRF-Token':state['csrf']}
            response = client.post(path, json=payload, headers=headers, base_url=origin)
            assert response.status_code == 200, response.json

        def sign_in():
            assert get('/').status_code == 302
            assert get('/login').headers['Referrer-Policy'] == 'same-origin'
            assert get().status_code == 401
            assert get('/api/backup').status_code == 401
            assert client.post('/login', data={'password': password}, base_url=origin).status_code == 403
            assert client.post('/login', data={'password': password}, headers={'Origin':origin}, base_url=origin).status_code == 303
            assert get('/').status_code == 200
        sign_in()
        assert get().json['accounts'] == []
        post('/api/simplefin/connect', {'token':TOKEN})
        post('/api/simplefin/automatic', {})
        post('/api/simplefin/sync', {})
        feed = get().json['simplefin']
        assert feed['unmapped'] == 2
        post('/api/simplefin/map', dict(key=feed['accounts'][0]['key'], create_account=True,
                                       bank_type='checking', balance_sign=1, type='asset', name='Example'))
        assert len(get().json['transactions']) == 2
        assert b'Card autopay' not in (tmp_path/'maal.enc').read_bytes()
        post('/api/logout', {})
        assert get().status_code == 401
        config = settings(tmp_path, 8767)
        config['MINIMUM_FREE'] = 0
        app = create_app(config)
        client = app.test_client()
        sign_in()
        connector = app.extensions['simplefin']
        assert get().json['simplefin']['connected']
        connector.transport = bridge
        connector.clock = lambda: NOW + 86400
        connector.sync()
        assert len(get().json['transactions']) == 2
        assert get('/api/summary').json['net_worth'] == '1000.00'
        post('/api/simplefin/disconnect', {})
        assert not get().json['simplefin']['connected']
        assert len(get().json['transactions']) == 2


def test_fail_closed(tmp_path, monkeypatch):
    with pytest.raises(RuntimeError):
        create_app(settings(tmp_path,8767,proxy=True))
    with pytest.raises(RuntimeError):
        create_app(dict(MODE='local',DATA_DIR=tmp_path, KEY=secrets.token_bytes(32)))
    (tmp_path/'master.key').unlink()
    (tmp_path/'maal.enc').write_bytes(b'fixture')
    with pytest.raises(SystemExit, match='Missing master key'):
        settings(tmp_path,8767)


def test_proxy_requires_both_identity_and_shared_secret(tmp_path):
    origin = 'https://finance.example.com'
    secret = secrets.token_urlsafe(32)
    config = dict(MODE='production', DATA_DIR=tmp_path, KEY=secrets.token_bytes(32),
                  OWNER='owner@example.com', ORIGIN=origin, PROXY_SECRET=secret)
    client = create_app(config).test_client()
    headers = {'X-Auth-Request-Email':'owner@example.com'}
    def read():
        return client.get('/api/state', base_url=origin, headers=headers)
    assert read().status_code == 401
    headers['X-Maal-Proxy-Key'] = secret
    assert read().status_code == 200
    headers['X-Auth-Request-Email'] = 'other@example.com'
    assert read().status_code == 403
