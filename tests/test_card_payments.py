import json

import pytest

from maal import classification, model, simplefin
from test_core import api, import_values
from test_simplefin import NOW, accounts_data, payload


def test_csv_import_in_empty_workspace(api):
    _, _, request, _ = api
    account = request('/api/accounts', 'POST', dict(
        name='Everyday card', institution='Example', type='liability', bank_type='credit'
    )).json['result']
    values = import_values('Date,Description,Amount\n01/02/2026,Autopay received,28\n')
    values['account_id'] = account
    preview = request('/api/import/preview', 'POST', values).json
    assert request('/api/import/commit', 'POST', dict(id=preview['id'], rows=[0])).status_code == 200
    payment, = request('/api/state').json['transactions']
    assert payment['reviewed'] and payment['kind'] == 'transfer' and payment['category'] == 'Transfers'


@pytest.mark.parametrize('ai', [False, True])
def test_feed_payment_and_correction(ai):
    data = accounts_data()
    data['_ai'] = {'enabled': ai}
    sample = payload()
    sample['accounts'][0].update(name='Example card', balance='-12', transactions=[
        dict(id='credit', posted=NOW, amount='15', description=' Automatic  Payment – Thank You '),
        dict(id='charge', posted=NOW, amount='-12', description='Autopay received'),
    ])
    feed = simplefin.normalize(json.dumps(sample))
    simplefin.enable_automatic(data)
    simplefin.ingest(data, feed, NOW)
    simplefin.map_account(data, dict(key=feed[0]['key'], account_id='card', bank_type='credit', balance_sign=-1))
    simplefin.ingest(data, feed, NOW+10)
    assert len(data['transactions']) == 2
    payment, purchase = sorted(data['transactions'], key=lambda t: t['amount'], reverse=True)
    assert payment['automatic_import'] and payment['kind'] == 'transfer'
    assert purchase['kind'] == 'unresolved'
    summary = model.summary(data, '2026-01-01', '2026-12-31', 'USD')
    assert summary['income'] == summary['spending'] == '0.00'
    sample['accounts'][0]['transactions'][0]['amount'] = '16'
    simplefin.ingest(data, simplefin.normalize(json.dumps(sample)), NOW+20)
    assert payment['source_changed'] and payment['kind'] == 'unresolved'


def test_only_unambiguous_card_credits_and_saved_rules_take_priority():
    data = accounts_data()
    card = model.account(data, 'card')
    card['bank_type'] = 'credit'
    label = 'Autopay - Thank'
    row = model.transaction(dict(account_id='card', description=label, amount='19', date='2026-01-02'), data)
    assert classification.apply(data, row.copy())['kind'] == 'transfer'
    for patch in (dict(account_id='checking'), dict(status='pending'), dict(amount='0'),
                  dict(description='Autopay'), dict(description='Autopay received reversal'),
                  dict(description='Example Shop Autopay received'), dict(reviewed=True),
                  dict(possible_duplicate=True), dict(source_changed=True), dict(kind='refund')):
        candidate = {**row, **patch}
        assert classification.apply(data, candidate.copy()) == candidate
    classification.save_rule(data, dict(account_id='card', pattern=label, direction='inflow',
                                        kind='refund', category='Groceries'))
    assert classification.apply(data, row)['kind'] == 'refund'
