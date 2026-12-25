import unittest
from copy import deepcopy
from maal.app import create_app
from maal.ledger import cents, classify, preview_csv, summary
from fixtures import sample


class LedgerTests(unittest.TestCase):
    def test_exact_money(self):
        self.assertEqual(cents('12.34'), 1234)
        self.assertEqual(cents('-0.01'), -1)
        for value in ('NaN', 'Infinity', '1.001', None, 'abc', '1e50'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                cents(value)

    def test_transfers_and_investments_do_not_inflate_spending(self):
        state = sample()
        expected = summary(state)
        state['transactions'] = [t for t in state['transactions'] if t['kind'] not in ('transfer', 'investment')]
        self.assertEqual(summary(state), expected)
        self.assertEqual(expected['net_worth'], 2617000)
        self.assertEqual(expected['spending'], 150125)

    def test_refund_is_adjustment_and_balances_are_independent(self):
        state = sample()
        old = summary(state)
        row = dict(state['transactions'][0], amount=1000, category='Uncategorized', kind='unresolved')
        state['transactions'].append(classify(row, 'Expense reimbursements'))
        new = summary(state)
        self.assertEqual(new['income'], old['income'])
        self.assertEqual(new['spending'], old['spending']-1000)
        self.assertEqual(new['net_worth'], old['net_worth'])

    def test_pending_and_unresolved_excluded(self):
        state = sample()
        base = summary(state)
        state['transactions'] += [dict(state['transactions'][0], status='pending'),
                                  dict(state['transactions'][0], kind='unresolved')]
        result = summary(state)
        for key in ('income', 'spending', 'cash_flow', 'net_worth'):
            self.assertEqual(result[key], base[key])

    def test_classification_sign_and_movement(self):
        row = sample()['transactions'][1]
        for category in ('Work income', 'Expense reimbursements', 'Home', [], None):
            with self.subTest(category=category), self.assertRaises(ValueError):
                classify(row, category)
        self.assertEqual(classify(row, 'Transfers')['kind'], 'transfer')
        self.assertEqual(classify(row, 'Investments')['kind'], 'investment')

    def test_preview_deduplicates_files_and_normalized_descriptions(self):
        state = sample()
        before = deepcopy(state)
        text = 'date,description,amount\n2026-06-23,  DAYBREAK   CAFE ,-8.50\n2026-07-01,Test shop,-10.00\n'
        proposal = preview_csv(state, [dict(content=text), dict(content=text)], 'card')
        self.assertEqual(len(proposal['rows']), 1)
        self.assertEqual(len(proposal['duplicates']), 3)
        self.assertEqual(state, before)
        self.assertEqual(len(preview_csv(state, [dict(content=text)], 'everyday')['rows']), 2)

    def test_invalid_rows_reported_without_partial_writes(self):
        state = sample()
        text = 'date,description,amount\n2026-02-30,Invalid date,-4\n2026-07-01,Valid,-5\n2026-07-01,Invalid amount,NaN\n'
        result = preview_csv(state, [dict(content=text)], 'card')
        self.assertEqual(len(result['issues']), 2)
        self.assertEqual(len(result['rows']), 1)

    def test_bad_csv_shape_and_limits(self):
        for files in ([], [dict(content='wrong,columns\n')], [dict(content='x'*200001)], [None], [{}]):
            with self.subTest(files=str(files)[:30]), self.assertRaises(ValueError):
                preview_csv(sample(), files, 'card')


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app(sample).test_client()

    def state(self):
        return self.client.get('/api/state').get_json()

    def test_batch_all_or_nothing(self):
        before = self.state()
        result = self.client.post('/api/categorize', json=dict(revision=0, ids=['1', '2'], category='Work income'))
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self.state(), before)

    def test_stale_revision_rejected(self):
        payload = dict(revision=0, ids=['3', '4'], category='Coffee & cafes')
        self.assertEqual(self.client.post('/api/categorize', json=payload).status_code, 200)
        before = self.state()
        self.assertEqual(self.client.post('/api/categorize', json=payload).status_code, 400)
        self.assertEqual(self.state(), before)
        self.assertEqual(before['summary']['review'], 1)

    def test_import_preview_commit_and_repeated_file(self):
        payload = dict(files=[dict(content='date,description,amount\n2026-07-01,Example shop,-7.25\n')], account_id='card')
        before = self.state()
        preview = self.client.post('/api/import/preview', json=payload).get_json()
        self.assertEqual(self.state(), before)
        result = self.client.post('/api/import/commit', json=dict(payload, revision=preview['revision']))
        self.assertEqual(result.get_json()['imported'], 1)
        self.assertEqual(self.state()['transactions'][-1]['kind'], 'unresolved')
        self.assertEqual(len(self.client.post('/api/import/preview', json=payload).get_json()['duplicates']), 1)
        self.assertEqual(self.client.post('/api/import/commit', json=dict(payload, revision=0)).status_code, 400)

    def test_invalid_import_atomic(self):
        before = self.state()
        payload = dict(revision=0, account_id='card', files=[dict(content='date,description,amount\n2026-07-01,Valid,-7\n2026-07-02,Bad,no\n')])
        self.assertEqual(self.client.post('/api/import/commit', json=payload).status_code, 400)
        self.assertEqual(self.state(), before)

    def test_local_request_boundaries(self):
        self.assertEqual(self.client.get('/api/state', headers={'Host':'untrusted.example'}).status_code, 403)
        self.assertEqual(self.client.post('/api/reset', json={'revision':0}, headers={'Origin':'https://untrusted.example'}).status_code, 403)
        self.assertEqual(self.client.post('/api/reset', data='revision=0').status_code, 415)
        self.assertEqual(self.client.post('/api/reset', json=[]).status_code, 400)

    def test_reset_and_served_assets(self):
        self.client.post('/api/categorize', json=dict(revision=0, ids=['3'], category='Coffee & cafes'))
        self.assertEqual(self.client.post('/api/reset', json={'revision':1}).status_code, 200)
        self.assertEqual(self.state()['transactions'], sample()['transactions'])
        self.assertEqual(self.state()['revision'], 2)
        for url in ('/', '/static/app.js', '/static/style.css'):
            result = self.client.get(url)
            self.assertEqual(result.status_code, 200)
            self.assertIn("default-src 'self'", result.headers['Content-Security-Policy'])
            result.close()


if __name__ == '__main__':
    unittest.main()
