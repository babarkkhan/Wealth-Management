from copy import deepcopy
from decimal import Decimal

import pytest

from maal import budget, planning, ownership
from test_core import api, base, tx


def test_year_report_refunds_visibility_actual_cutoff_and_year_to_date():
    d = base()
    d['accounts'][2]['hidden'] = True
    d['transactions'] = [
        tx('usd', '-80', date='2024-01-02'),
        tx('usd', '10', 'refund', date='2024-01-03'),
        tx('usd', '-15', date='2024-02-29'),
        tx('usd', '-400', date='2024-03-01'),
        tx('usd', '-50', date='2024-02-12', status='pending'),
        tx('debt', '-190', date='2024-02-12'),
        tx('usd', '-80', 'transfer', date='2024-01-04'),
        tx('usd', '-40', 'investment', date='2024-01-04'),
        dict(tx('usd', '-21', date='2024-01-02'), category='Other business expenses'),
        dict(tx('usd', '6', 'refund', date='2024-01-02'), category='Expense reimbursements'),
        dict(tx('usd', '-9', date='2024-02-02'), category='Housing'),
    ]
    budget.set_limits(d, dict(month='2024-02', span='year', limits={'Groceries': '60'}))
    before = deepcopy(d)
    y = budget.annual(d, '2024-11', 'household', '2024-02-29')
    assert d == before
    assert y['through'] == '2024-02-29' and y['ytd']['pending'] == 1
    assert y['months'][0]['remaining'] == '-10.00'
    assert y['ytd']['actual'] == '94.00' and y['ytd']['budget'] == '120.00'
    assert y['ytd']['net'] == '109.00' and y['ytd']['remaining'] == '26.00'
    assert y['full']['budget'] == '720.00' and y['full']['remaining'] == '626.00'
    assert y['months'][2]['actual'] is None and y['months'][2]['remaining'] is None
    assert budget.annual(d, '2024-02', 'household', '2024-02-27')['ytd']['actual'] == '79.00'


def test_household_limits_override_multiple_records_reversibly_with_year_boundary():
    d = base()
    for amount in ('25', '40'):
        planning.save(d, dict(kind='budget', label='Older plan', category='Groceries', amount=amount,
                              date='2024-01-01', recurring=True, ownership=ownership.SCOPES[1]))
    before = deepcopy(d['planning_records'])
    def change(span, value):
        budget.set_limits(d, dict(month='2024-10', span=span, limits={'Groceries': value}))
    change('forward', '20')
    change('month', '0')
    y = budget.annual(d, '2024-11', 'household', '2024-07-01')
    assert y['months'][9]['budget'] == '0.00'
    assert y['months'][8]['budget'] == '65.00'
    assert y['full']['budget'] == '625.00'
    assert planning.report(d, '2024-09-01', '2024-12-31', 'USD', 'household')['plan']['spending'] == '105.00'
    assert budget.annual(d, '2024-11', ownership.SCOPES[1])['full']['budget'] == '780.00'
    assert budget.annual(d, '2025-01', 'household')['full']['budget'] == '780.00'
    change('month', None)
    assert budget.annual(d, '2024-11', 'household')['months'][9]['budget'] == '65.00'
    assert d['planning_records'] == before


def test_budget_year_no_data_unknown_fx_and_zero():
    d = base()
    d['transactions'] = [tx('sar', '-35')]
    y = budget.annual(d, '2026-11', 'household', '2026-11-01')
    assert y['months'][10]['partial'] and y['ytd']['partial']
    assert y['full']['budget'] is None and y['full']['remaining'] is None
    budget.set_limits(d, dict(month='2027-01', span='year', limits={'Housing': '0.01'}))
    y = budget.annual(d, '2027-01', 'household', '2026-12-01')
    assert not y['through'] and y['full']['actual'] is None
    assert y['ytd']['budget'] is None and Decimal(y['full']['budget']) == Decimal('0.12')


def test_bulk_limits_api_validation_and_stale_edits(api):
    _, client, req, _ = api
    path = '/api/planning/limits'
    url = '/api/planning/year?month=2028-02'
    assert client.get(url, base_url='https://maal.test').status_code == 401
    body = dict(month='2028-02', span='year', limits={'Education': '10', 'Housing': '4'})
    for patch in [dict(month='2028-13'), dict(span='forever'), dict(limits={}), dict(limits={'Transfers': 1}),
                  dict(limits={'Housing': 5, 'Education': -2}), dict(limits={'Housing': '1.233'})]:
        assert req(path, 'POST', {**body, **patch}).status_code == 400
    assert req(url).json['full']['budget'] is None
    assert req(path, 'POST', body).status_code == 200
    assert req(path, 'POST', body, **{'If-Match': '0'}).status_code == 409
    assert req(url).json['full']['budget'] == '168.00'
