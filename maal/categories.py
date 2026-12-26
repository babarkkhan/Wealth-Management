"""Approved purpose-based categories. Group headings are never selectable leaves."""
def group(id, name, icon, children, type='spending'):
    return dict(id=id, name=name, icon=icon, type=type, general=None,
                children=[dict(id=key, name=key, icon=symbol) for key,symbol in children])

GROUPS = [
    group('home', 'Home', '🏠', [('Housing','🏠'),('Household purchases','🏠'),('Utilities & communications','💡'),('Education','🎓'),('Family support','🤝'),('Shared expense repayments','🤝'),('Gifts/Charity','🎁')]),
    group('food', 'Food', '🍽️', [('Food & dining','🍽️'),('Groceries','🛒'),('Coffee & cafes','☕')]),
    group('travel', 'Transport & travel', '✈️', [('Transportation','🚗'),('Flights','✈️'),('Accommodation','🏨')]),
    group('health', 'Health & personal', '💚', [('Healthcare','🩺'),('Personal care','✂️'),('Fitness','🏃')]),
    group('leisure', 'Shopping & leisure', '🛍️', [('Personal shopping','🛍️'),('Entertainment','🎬'),
          ('Memberships','🎟️'),('Personal software & services','💻')]),
    group('business', 'Business', '💼', [('Software & services','💻'),('Other business expenses','💼')]),
    group('financial', 'Insurance, taxes & fees', '🛡️', [('Insurance','🛡️'),('Taxes','🧾'),('Bank fees','🏦')]),
    group('other', 'Other expenses', '📋', [('Other expenses','📋')]),
    group('income', 'Income', '💵', [('Work income','💵'),('Rental income','🏘️'),('Other income','💵')], 'income'),
    group('refund', 'Refund adjustments', '↩️', [('Expense reimbursements','↩️')], 'refund'),
    group('movement', 'Money movement', '↔️', [('Transfers','↔️'),('ATM/Cash','🏧'),('Investments','📈')], 'movement'),
]
INDEX = {c['id']:dict(**c,group=g['id'],group_name=g['name']) for g in GROUPS for c in g['children']}
ALIASES = {
    'Dining':'Food & dining', 'Coffee / cafes':'Coffee & cafes',
    'Utilities':'Utilities & communications', 'Phone / internet':'Utilities & communications',
    'Home maintenance':'Housing', 'Tuition':'Education', 'Courses / tutoring':'Education',
    'Gifts':'Gifts/Charity', 'Charity':'Gifts/Charity', 'Transport':'Transportation',
    'Hotels':'Accommodation', 'Health':'Healthcare', 'Shopping':'Personal shopping',
    'Subscriptions':'Software & services', 'Interest / fees':'Bank fees',
    'Salary':'Work income', 'Interest income':'Other income',
    'Reimbursements':'Expense reimbursements', 'ATM withdrawals':'ATM/Cash',
    'Home & bills':'Other expenses', 'Transport & travel':'Other expenses',
    'Health & personal':'Other expenses', 'Family & giving':'Other expenses',
    'Shopping & leisure':'Other expenses', 'Insurance, tax & fees':'Other expenses',
    'Bills':'Other expenses', 'Fun & fitness':'Other expenses', 'Travel':'Other expenses',
    'Money movement':'Transfers',
}
CATEGORIES = ('Uncategorized', *INDEX, *ALIASES)


def canonical(category, kind=None):
    if category == 'Money movement' and kind == 'investment':
        return 'Investments'
    if category == 'Reimbursements' and kind == 'income':
        return 'Other income'  # Preserve uncertain historical income treatment.
    return ALIASES.get(category, category) if isinstance(category, str) else category


def info(category):
    return INDEX.get(canonical(category), dict(id=category, name=category, icon='❔', group='review', group_name='Needs category review'))


def needs_review(category):
    return canonical(category) not in INDEX
