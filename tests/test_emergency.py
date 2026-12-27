from copy import deepcopy

import pytest

from maal import budget, emergency, ownership, planning
from test_core import api, base


def fixture():
    d = base()
    for a, kind in zip(d['accounts'], ('checking', 'savings', 'credit')):
        a['bank_type'] = kind
    for key, kind in [('ira', 'ira'), ('broker', 'brokerage'), ('hidden', 'debit'), ('archive', 'checking')]:
        d['accounts'].append(dict(d['accounts'][0], id=key, bank_type=kind, hidden=key == 'hidden',
                                  archived=key == 'archive'))
    for a in d['accounts']:
        value = {'usd': '400', 'sar': '375', 'debt': '100'}.get(a['id'], '900')
        d['balances'].append(dict(account_id=a['id'], amount=value, date='2025-12-26'))
    d['rates'] = [dict(date='2025-12-25', sar_per_usd='3.75'), dict(date='2026-01-01', sar_per_usd='5')]
    budget.set_limits(d, dict(month='2026-01', span='year', limits={'Housing': '70', 'Groceries': '40'}))
    return d


def test_available_cash_current_dates_and_essential_overrides():
    d = fixture()
    d['balances'].append(dict(account_id='usd', date='2026-01-01', amount='999'))
    before = deepcopy(d)
    values = dict(target=6, reserved='50', essentials={'Housing': None, 'Groceries': '30'})
    r = emergency.report(d, '2025-12-27', values)
    assert d == before
    assert r['month'] == '2026-01' and r['monthly'] == '100.00'
    assert r['liquid'] == '500.00' and r['available'] == '450.00'
    assert r['months'] == '4.50' and r['after_cards'] == '3.50'
    assert r['goal'] == '600.00' and r['difference'] == '-150.00'
    assert len(r['balances']) == 3 and not r['partial']
    emergency.save(d, values)
    budget.set_limits(d, dict(month='2026-02', span='month', limits={'Housing': '60', 'Groceries': '90'}))
    r = emergency.report(d, '2026-02-01')
    assert r['monthly'] == '90.00' and r['partial']
    assert r['month'] == '2026-02' and d['emergency_fund']['month'] is None
    assert emergency.report(d, '2026-02-01', dict(values, month='2026-01'))['monthly'] == '100.00'


def test_incomplete_balances_unset_category_overdraft_and_zero():
    d = fixture()
    d['rates'] = []
    d['balances'] = [dict(account_id='usd', amount='-20', date='2025-12-26')]
    def view(v):
        return emergency.report(d, '2025-12-27', dict(target=3, essentials=v))
    assert view({})['months'] is None
    assert view({'Education': None})['missing'] == ['Education']
    assert view({'Education': '0'})['goal'] is None
    r = view({'Housing': None})
    assert r['months'] == '0.00' and r['after_cards'] is None and r['partial']
    d['balances'] = []
    assert view({'Housing': None})['months'] is None


def test_existing_budget_overrides_and_missing_rates():
    d = fixture()
    rid = planning.save(d, dict(date='2026-01-01', label='Medical', kind='budget', amount='45',
                                 category='Healthcare', recurring=True))
    planning.adjust_month(d, rid, dict(month='2026-01', amount='65'))
    emergency.save(d, dict(essentials={'Healthcare': None}, target=3))
    assert emergency.report(d, '2026-01-05')['monthly'] == '65.00'
    d['rates'] = []
    planning.save(d, dict(date='2026-01-01', label='Second', kind='budget', amount='55',
                          category='Healthcare', currency='SAR'))
    assert emergency.report(d, '2026-01-05')['monthly'] is None


def test_preview_privacy_validation_persistence_and_revision(api):
    app, client, req, _ = api
    path = '/api/planning/emergency'
    preview = path + '/preview'
    year = '/api/planning/year?month=2026-03'
    body = dict(essentials={'Groceries': '35.40'}, target=4)
    assert client.post(path, json=body, base_url='https://maal.test').status_code == 401
    before = app.extensions['vault'].read()
    assert req(preview, 'POST', body).json['monthly'] == '35.40'
    for patch in (dict(target=True), dict(target=0), dict(target=37), dict(month='2026-15'),
                  dict(reserved='-1'), dict(essentials={'Transfers': None}), dict(essentials=[]),
                  dict(essentials={'Groceries': '1.005'}), dict(essentials={'Education': '-1'})):
        assert req(path, 'POST', {**body, **patch}).status_code == 400
    assert app.extensions['vault'].read() == before
    assert req(path, 'POST', body).status_code == 200
    assert req(path, 'POST', body, **{'If-Match': '0'}).status_code == 409
    assert req(year).json['emergency']['monthly'] == '35.40'
    assert 'emergency' not in req(year + '&scope=' + ownership.SCOPES[1]).json


def test_home_uses_current_after_card_coverage_and_tracks_new_balances(api):
    app, _, req, _ = api
    vault = app.extensions['vault']
    def home():
        return req('/api/state').json['workspace']['emergency']
    assert home() is None
    def seed(data):
        d = fixture()
        data.update(accounts=d['accounts'], balances=d['balances'], rates=d['rates'])
        emergency.save(data, dict(target=6, reserved='50', essentials={'Housing': '100'}))
    vault.mutate(vault.read()['revision'], seed)
    year = req('/api/planning/year?month=2024-01').json['emergency']
    assert home() == dict(after_cards=year['after_cards'], partial=year['partial'])
    assert year['after_cards'] != year['months']
    def card_change(data):
        next(b for b in data['balances'] if b['account_id'] == 'debt')['amount'] = '900'
    vault.mutate(vault.read()['revision'], card_change)
    assert home()['after_cards'] == '0.00'
    vault.mutate(vault.read()['revision'], lambda d: d.update(balances=[]))
    assert home() == dict(after_cards=None, partial=True)
