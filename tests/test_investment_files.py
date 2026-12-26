from test_core import api

LOTS = ('symbol,description,asset_type,opened,quantity,basis,price\n'
        'EXM,Example company,Equity,2022-01-01,2,20.00,14.25\n'
        'EXM,Example company,Equity,2023-02-01,0.5,6.00,14.25\n')


def account(req, kind='brokerage'):
    return req('/api/accounts', 'POST', dict(name='Example', institution='Example',
               currency='USD', type='asset', bank_type=kind)).json['result']


def test_investment_snapshot(api):
    _, _, req, _ = api
    body = dict(account_id=account(req), date='2023-03-01', format='lots', csv=LOTS)
    preview = req('/api/investments/check', 'POST', body).json
    assert preview['total'] == '35.63' and preview['count'] == 2
    assert not req('/api/state').json['imports']
    body['preview_revision'] = preview['revision']
    assert req('/api/investments/save', 'POST', body).status_code == 200
    assert req('/api/investments/check', 'POST', body).status_code == 400
    d = req('/api/state').json
    assert not d['transactions'] and not d['balances']
    batch = d['imports'][0]
    b = batch['positions']['taxReport']['open']['EXM']
    assert b['basis'] == '26.00' and b['quantity'] == '2.5'
    assert req('/api/import/'+batch['id']+'/undo', 'POST', {}).status_code == 200
    assert not req('/api/state').json['portfolios']


def test_verify_type_dates_and_atomic_errors(api):
    _, _, req, _ = api
    body = dict(account_id=account(req, 'ira'), date='2023-03-01', format='lots', csv=LOTS)
    assert req('/api/investments/check', 'POST', body).status_code == 400
    body['roth'] = True
    assert req('/api/investments/check', 'POST', body).status_code == 200
    for bad in ('', LOTS.replace('0.5', '-1'), LOTS.replace('14.25','99',1), LOTS.replace('2022','2024')):
        assert req('/api/investments/check', 'POST', dict(body,csv=bad)).status_code == 400
    assert not req('/api/state').json['imports']


def test_balance_sources_and_undo(api):
    _, _, req, _ = api
    aid = account(req)
    for kind, amount in [('performance', '800'), ('history', '500')]:
        body = dict(account_id=aid, format=kind, csv='date,value\n2023-01-01,'+amount)
        res = req('/api/investments/check', 'POST', body).json
        assert res['count'] == 1
        assert req('/api/investments/save', 'POST', dict(body, preview_revision=res['revision'])).status_code == 200
    summary = lambda: req('/api/summary?start=2023-01-01&end=2023-01-01').json
    assert summary()['net_worth'] == '500.00'
    assert summary()['balance_differences'][0]['difference'] == '300.00'
    batch = req('/api/state').json['imports'][-1]
    assert req('/api/import/'+batch['id']+'/undo', 'POST', {}).status_code == 200
    assert summary()['net_worth'] == '800.00'
