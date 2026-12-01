"""Example category catalog. Customize this module for your own product."""
def group(id, name, icon, children, type='spending'):
    return dict(id=id, name=name, icon=icon, type=type, general=None,
                children=[dict(id=key, name=key, icon=symbol) for key,symbol in children])

GROUPS = [
    group('home', 'Home', '🏠', [('Housing','🏠'),('Household purchases','🏠'),('Utilities & communications','💡'),('Education','🎓'),('Family support','🤝'),('Gifts/Charity','🎁')]),
    group('food', 'Food', '🍽️', [('Food & dining','🍽️'),('Groceries','🛒'),('Coffee & cafes','☕')]),
    group('travel', 'Transport & travel', '✈️', [('Transportation','🚗'),('Flights','✈️'),('Accommodation','🏨')]),
    group('health', 'Health & personal', '💚', [('Healthcare','🩺'),('Personal care','✂️'),('Fitness','🏃')]),
    group('leisure', 'Shopping & leisure', '🛍️', [('Personal shopping','🛍️'),('Entertainment','🎬'),('Software & services','💻')]),
    group('financial', 'Insurance, taxes & fees', '🛡️', [('Insurance','🛡️'),('Taxes','🧾'),('Bank fees','🏦')]),
    group('other', 'Other expenses', '📋', [('Other expenses','📋')]),
    group('income', 'Income', '💵', [('Work income','💵'),('Rental income','🏘️'),('Other income','💵')], 'income'),
    group('refund', 'Refund adjustments', '↩️', [('Expense reimbursements','↩️')], 'refund'),
    group('movement', 'Money movement', '↔️', [('Transfers','↔️'),('ATM/Cash','🏧'),('Investments','📈')], 'movement'),
]
INDEX = {c['id']:dict(**c,group=g['id'],group_name=g['name']) for g in GROUPS for c in g['children']}
