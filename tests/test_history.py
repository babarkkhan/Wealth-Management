import unittest

from maal.app import create_app
from maal.valuations import reconcile


class HistoryTests(unittest.TestCase):
    def test_empty_start_and_same_date_sources(self):
        c = create_app().test_client()
        state = lambda: c.get('/api/state').json
        self.assertEqual(state()['accounts'], [])
        body = dict(revision=0, account_id='new', name='Test', type='investment',
                    source='statement', date='2025-01-31', amount='10000')
        res = c.post('/api/observations', json=body)
        body.update(account_id=res.json['account_id'], source='feed', amount='10500', revision=1)
        self.assertEqual(c.post('/api/observations', json=body).status_code, 200)
        self.assertEqual(c.post('/api/observations', json=body).status_code, 400)
        self.assertEqual(state()['summary']['net_worth'], 1000000)
        self.assertEqual(state()['alerts'][0]['difference'], 50000)
        self.assertEqual(len(state()['observations']), 2)
        self.assertEqual(len(state()['history']), 1)
        self.assertEqual(c.post('/api/reset', json=dict(revision=2)).status_code, 200)
        self.assertFalse(state()['accounts'])

    def test_custom_workspace_can_omit_new_fields(self):
        c = create_app(lambda: {'accounts': []}).test_client()
        created = c.post('/api/observations', json=dict(account_id='new', type='checking',
                         name='Test', date='2025-01-01', amount='5', source='statement', revision=0))
        self.assertEqual(created.status_code, 200)
        self.assertEqual(c.get('/api/state').json['summary']['net_worth'], 500)

    def test_ordering_and_alignment(self):
        def row(source, day, amount):
            return dict(account_id='a', date=day, amount=amount, source=source)
        d, later = '2025-01-01', '2025-01-02'
        rows = [row('positions', d, 200000), row('close', d, 220000),
                dict(row('feed', later, 225000), compare_on=d)]
        self.assertEqual(reconcile(rows, d)[0]['a',d]['source'], 'positions')
        chosen, alerts = reconcile(rows, later)
        self.assertEqual(chosen['a', d]['source'], 'close')
        self.assertEqual(chosen['a', later]['source'], 'feed')
        self.assertFalse(alerts)
        rows.append(row('statement', d, 250000))
        self.assertEqual(reconcile(rows, later)[1][0]['difference'], -25000)
        rows[2]['compare_on'] = None
        self.assertFalse(reconcile(rows, later)[1])

    def test_reject_unusable_observation(self):
        c = create_app().test_client()
        body = dict(revision=0, account_id='new', name='Test', type='investment',
                    source='unknown', date='2025-01-31', amount='10000')
        self.assertEqual(c.post('/api/observations', json=body).status_code, 400)
        self.assertFalse(c.get('/api/state').json['accounts'])
