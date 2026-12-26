from datetime import date, timedelta

from maal import model, ownership
from test_core import api, base


def test_comparable_balance_history_handles_debt_dated_fx_and_incomplete_start():
    d = base()
    d['rates'] = [dict(date='2026-11-01', sar_per_usd='4'), dict(date='2026-11-09', sar_per_usd='3')]
    for aid, on, amount, time in [('usd','01','100','10'), ('usd','01','125','11'),
                                   ('sar','02','120','12'), ('debt','03','40','10'), ('usd','09','180','10')]:
        d['balances'].append(dict(account_id=aid, date='2026-11-'+on, amount=amount, recorded_at=time))
    def history(data):
        start,end='2026-11-01','2026-11-30'
        current=model.summary(data,start,end,'USD')
        points=model.worth_history(data,start,end,current['accounts'])
        assert points[-1]['value']==current['net_worth']
        return [(p['date'],p['value']) for p in points]
    assert history(d)==[('2026-11-03','115.00'),('2026-11-09','180.00'),('2026-11-30','180.00')]
    d['rates'].append(dict(date='2026-11-12', sar_per_usd='4'))
    assert history(d)[-2:] == [('2026-11-12', '170.00'), ('2026-11-30', '170.00')]
    d['accounts'][1]['hidden']=True
    assert history(ownership.visible(d))[-1][1]=='140.00'
    d['rates']=[]
    assert model.worth_history(d,'2026-11-01','2026-11-30',model.summary(d,'2026-11-01','2026-11-30','USD')['accounts'])==[]


def test_dashboard_keeps_daily_history_across_leap_day_and_short_report(api):
    app, _, req, _ = api

    def seed(d):
        d['accounts'] = [dict(id='a', name='Checking', type='asset', currency='USD'),
                         dict(id='b', name='Hidden', type='asset', currency='USD', hidden=True)]
        d['balances'] = [dict(account_id='b', date='2022-01-01', amount='999', recorded_at='2022-01-01')]
        for i in range(734):
            day = (date(2022, 2, 27) + timedelta(days=i)).isoformat()
            d['balances'].append(dict(account_id='a', date=day, recorded_at=day, amount=str(10000+i)))

    app.extensions['vault'].mutate(0, seed)
    url = '/api/summary?start=2024-02-27&end=2024-02-29&scope=household'
    regular = req(url).json
    trend = req(url+'&trend=2y').json
    history = trend['worth_history']
    assert len(regular['worth_history']) == 3
    assert len(history) == 732
    assert history[0]['date'] == '2022-02-28'
    assert history[-3:] == regular['worth_history']
    assert history[-1]['value'] == regular['net_worth'] == '10732.00'
    assert trend['start'] == regular['start'] == '2024-02-27'


def test_month_end_comparison_uses_reconciled_postings_and_constant_membership(api):
    app, _, req, _ = api

    def seed(d):
        d['accounts'] = [
            dict(id=k, name=k, currency='USD', ownership='primary', hidden=k=='hidden',
                 type='liability' if k=='card' else 'asset',
                 bank_type='checking' if k=='bank' else 'credit' if k=='card' else 'ira')
            for k in ('bank', 'ira', 'card', 'gap', 'hidden')]
        for i in range(26):
            day = (date(2024, 12, 25) + timedelta(days=30*i)).isoformat()
            for k in ('ira', 'card', 'gap', 'hidden'):
                if k == 'gap' and 4 <= i <= 12:
                    continue
                d['balances'].append(dict(account_id=k, date=day, recorded_at=day, amount='10' if k=='card' else '100'))
        d['balances'].append(dict(account_id='bank', date='2026-12-25', recorded_at='2026-12-25', amount='120'))
        d['imports'].append(dict(id='sample', account_id='bank', source_type='hsbc_pdf',
                                 statement=dict(start='2024-12-20', end='2025-01-13',
                                                opening='100', closing='120', credits='25', debits='5')))
        for i in range(24):
            day = (date(2025, 1, 13) + timedelta(days=30*i)).isoformat()
            d['balances'].append(dict(account_id='bank', date=day, recorded_at=day, amount='120'))
        for dt, amount, status in [('2024-12-24','25','posted'),('2024-12-29','-5','posted'),
                                   ('2024-12-30','-70','pending')]:
            d['transactions'].append(dict(account_id='bank', date=dt, amount=amount, status=status, kind='transfer'))

    app.extensions['vault'].mutate(0, seed)
    url = '/api/summary?start=2026-12-01&end=2026-12-25&scope=household'
    regular = req(url).json
    trend = req(url+'&trend=2y').json
    assert 'worth_comparisons' not in regular
    assert regular['net_worth'] == trend['net_worth']
    assert trend['worth_history'][0]['date'] == '2025-01-13'
    comparison = trend['worth_comparisons']['2024-12-25']
    assert set(comparison['ids']) == {'bank', 'ira', 'card'}
    points = comparison['points']
    assert len(points) == 26
    assert points[0]['value'] == '215.00'
    assert points[1]['value'] == '210.00'
    assert points[1]['parts'][comparison['ids'].index('bank')]['source'] == 'reconstructed'
    assert points[1]['parts'][comparison['ids'].index('ira')]['source'] == 'carried'
    assert points[-1]['date'] == '2026-12-25'
    assert len(app.extensions['vault'].read()['balances']) == 120


def test_invalid_statement_or_trade_activity_never_creates_balances():
    from maal.worth_backfill import _samples
    days = [date(2025, 1, 1), date(2025, 1, 31)]
    statement = dict(start='2025-01-01', end='2025-01-31', credits='100', debits='100', opening='10', closing='10')
    saved = [dict(date='2025-01-31', amount='10', recorded_at='2025-01-31')]
    account = dict(type='asset')
    # Net change is zero even with both postings missing.
    result = _samples(account, days, saved, [statement], [])
    assert list(result) == ['2025-01-31']
    assert result['2025-01-31']['source'] == 'balance'
    trades = [dict(date='2025-01-01', amount='100'), dict(date='2025-01-02', amount='-100')]
    assert not _samples(account, days, [], [], trades)
    assert not _samples(account, days, [], [statement, statement], trades)
