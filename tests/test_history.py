from datetime import date, timedelta
import unittest

from maal.sample import sample


class DemoHistoryTests(unittest.TestCase):
    def test_complete_history_ends_at_current_balances(self):
        state = sample()
        rows = state['history']
        self.assertEqual(len(rows), 731)
        accounts = {a['id']: a['balance'] for a in state['accounts']}
        self.assertEqual(rows[-1]['balances'], accounts)
        start = date.fromisoformat(rows[0]['date'])
        for i, row in enumerate(rows):
            self.assertEqual(row['date'], (start + timedelta(days=i)).isoformat())
            self.assertEqual(row['balances'].keys(), accounts.keys())
            self.assertTrue(all(isinstance(n, int) for n in row['balances'].values()))

    def test_lots_tie_to_fictional_investment_balance(self):
        state = sample()
        account, = [a for a in state['accounts'] if a['type'] == 'investment']
        self.assertEqual({lot['account_id'] for lot in state['lots']}, {account['id']})
        self.assertEqual(sum(lot['price'] * lot['shares'] for lot in state['lots']),
                         account['balance'])
