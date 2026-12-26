from maal import categories, classification


def test_shared_repayments_are_spending_and_incoming_reimbursements_are_refunds():
    outgoing = dict(id='a', account_id='checking', date='2026-01-01', description='Shared bill',
                    status='posted', amount='-22.00', category='Other expenses', kind='expense')
    incoming = dict(outgoing, id='b', amount='12.00', kind='refund')
    data = dict(revision=1, accounts=[dict(id='checking', bank_type='checking', currency='USD')],
                transactions=[outgoing, incoming], audit=[])
    for tx, category in [(outgoing, 'Shared expense repayments'), (incoming, 'Expense reimbursements')]:
        classification.categorize(data, dict(ids=[tx['id']], category=category, preview_revision=1))
        assert tx['category'] == category
    assert categories.info(outgoing['category'])['group'] == 'home'
    assert outgoing['kind'] == 'expense' and incoming['kind'] == 'refund'
    assert not data.get('rules')
