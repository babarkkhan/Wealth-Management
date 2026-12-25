import unittest
from copy import deepcopy
from maal.app import create_app
from fixtures import sample
from maal.ledger import asset_allocation, edit_account, summary


class AccountViews(unittest.TestCase):
    def test_hidden_accounts_leave_reports_without_losing_records(self):
        data=sample()
        original=deepcopy(data['transactions'])
        total=summary(data)
        edit_account(data,dict(id='card',name='Renamed card',type='credit',hidden=True))
        hidden=summary(data)
        self.assertNotEqual(hidden['spending'],total['spending'])
        self.assertEqual(hidden['review'],0)
        self.assertEqual(data['transactions'],original)
        edit_account(data,dict(id='card',name='Renamed card',type='credit',hidden=False))
        self.assertEqual(summary(data)['spending'],total['spending'])

    def test_allocation_uses_full_inventory_without_double_counting(self):
        data=sample()
        groups=asset_allocation(data)
        self.assertEqual([g['amount'] for g in groups],[825000,1840000,375000])
        data['accounts'][2]['hidden']=True
        groups=asset_allocation(data)
        self.assertEqual(groups[1]['amount'],0)
        self.assertEqual(groups[2]['amount'],375000)
        data['inventory'][0]['archived']=True
        self.assertEqual(asset_allocation(data)[2]['amount'],250000)

    def test_edit_validates_before_mutating(self):
        data=sample();before=deepcopy(data)
        for changes in [dict(name=' '),dict(type='unknown'),dict(hidden='false'),dict(type='credit')]:
            values=dict(id='everyday',name='New name',type='checking',hidden=False)
            values.update(changes)
            with self.assertRaises(ValueError):edit_account(data,values)
            self.assertEqual(data,before)
        edit_account(data,dict(id='investing',name='New checking',type='checking',hidden=False))
        self.assertEqual(data['accounts'][2]['type'],'checking')
        self.assertEqual(data['accounts'][2]['balance'],before['accounts'][2]['balance'])

    def test_api_edit_revision_guard_and_stable_identity(self):
        c=create_app(sample).test_client()
        before=c.get('/api/state').json
        values=dict(revision=0,id='everyday',name=' My account ',type='savings',hidden=True)
        self.assertEqual(c.post('/api/accounts/edit',json=values).status_code,200)
        after=c.get('/api/state').json
        self.assertEqual(after['transactions'],before['transactions'])
        self.assertEqual(after['accounts'][0]['name'],'My account')
        self.assertEqual(after['accounts'][0]['id'],'everyday')
        self.assertEqual(c.post('/api/accounts/edit',json=values).status_code,400)
        self.assertEqual(c.get('/api/state').json,after)
