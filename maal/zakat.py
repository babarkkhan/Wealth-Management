"""Household inventory and versioned personal assessments, independent of dashboard scope."""
from decimal import Decimal, InvalidOperation
from datetime import date
import copy
from . import model as m, metals, valuations

KINDS = ('gold', 'silver', 'cash', 'brokerage', 'retirement', 'crypto', 'other')
SUGGESTIONS = {}


def number(value, maximum=Decimal('1000000000000')):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or not 0 <= result <= maximum:
            raise ValueError()
        return result
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Enter a finite non-negative number within the supported limit.') from None


def save_item(data, values, item_id=None):
    items = data.setdefault('zakat_items', [])
    old = next((i for i in items if i['id'] == item_id), None)
    if item_id and not old:
        raise ValueError('Zakat item not found.')
    if not old and len(items) >= 500:
        raise ValueError('Inventory limit reached.')
    kind = m.choice(values.get('kind'), KINDS)
    account_id = values.get('account_id') or None
    a = m.account(data, account_id) if account_id else None
    if a and a['type'] != 'asset':
        raise ValueError('Link an asset account. Enter debt separately as a deduction.')
    if a and any(i.get('account_id') == account_id and i['id'] != item_id and not i.get('archived') for i in items):
        raise ValueError('This account is already represented in Zakat inventory.')
    item = dict(id=item_id or m.uid(), name=m.text(values.get('name')), kind=kind,
                owner=m.text(values.get('owner', 'Household')), account_id=account_id,
                currency=a['currency'] if a else m.choice(values.get('currency', (old or {}).get('currency', 'USD')), m.CURRENCIES),
                as_of=m.day(values.get('as_of')), percent=str(number(values.get('percent', SUGGESTIONS.get(kind, '100')), Decimal(100))),
                valuation=m.choice(values.get('valuation', 'value'), ('value','weight')),
                archived=bool(old and old.get('archived')), suggestion='Editable percentage',
                note=m.transaction_note(values.get('note', '')))
    if kind in metals.SYMBOLS and not a:
        cost = values.get('purchase_cost', (old or {}).get('purchase_cost'))
        if cost not in (None, ''):
            item['purchase_cost'] = m.money(number(cost))
    if a:
        item['valuation'] = 'account'
    elif item['valuation'] == 'weight':
        if kind not in ('gold','silver'):
            raise ValueError('Weight valuation is only for gold and silver.')
        price = values.get('price_per_gram')
        fine = values.get('fineness', (old or {}).get('fineness'))
        if fine not in (None, ''):
            item['fineness'] = str(number(fine, Decimal(1000)))
            if not Decimal(item['fineness']):
                raise ValueError('Fineness must be greater than zero.')
        item.update(quantity=str(number(values.get('quantity'))), unit=m.choice(values.get('unit'), ('gram','tola10')),
                    price_per_gram=None if price in (None, '') else str(number(price)))
        purity = values.get('purity') if kind == 'gold' else None
        item['purity'] = None if purity in (None, '') else str(number(purity, Decimal(24)))
        if item['purity'] and not Decimal(item['purity']):
            raise ValueError('Karat must be greater than zero or blank.')
        if item['price_per_gram'] is None and not (metals.fraction(item) and item['currency']=='USD'):
            raise ValueError('Enter a manual price per gram until purity is known.')
    else:
        item['value'] = m.money(values.get('value'))
        number(item['value'])
        item['purity'] = None
    if old:
        old.clear(); old.update(item)
    else:
        items.append(item)
    m.audit(data, 'zakat_item_saved', item['id'])
    return item['id']


def convert(data, value, source, destination, on):
    if source == destination:
        return value, None
    rates = [r for r in data['rates'] if r['date'] <= on]
    if not rates:
        raise ValueError('This historical amount cannot be valued on the assessment date.')
    rate = max(rates, key=lambda r:r['date'])
    converted = value * Decimal(rate['sar_per_usd']) if source == 'USD' else value / Decimal(rate['sar_per_usd'])
    return converted, dict(date=rate['date'], sar_per_usd=rate['sar_per_usd'])


def calculate(data, values):
    on = m.day(values.get('date')); currency = m.choice(values.get('currency', 'USD'), m.CURRENCIES)
    deduction = number(values.get('deduction', '0'))
    rate = number(values.get('rate', '2.5'), Decimal(100))
    lines = []; issues = []; eligible = Decimal(0)
    for item in data.get('zakat_items', []):
        if item.get('archived'):
            continue
        try:
            observed = item['as_of']
            spot = None
            if item.get('account_id'):
                balances = [b for b in valuations.report_rows(data['accounts'], data['balances']) if b['account_id']==item['account_id'] and b['date']<=on]
                if not balances:
                    raise ValueError('No account balance on or before the assessment date.')
                b = max(balances, key=valuations.order)
                raw = Decimal(b['amount']); observed = b['date']
                if raw < 0:
                    raise ValueError('Negative asset balance needs review; enter a deduction explicitly.')
            elif item['valuation'] == 'weight':
                raw, observed, spot = metals.weight_value(data, item, on)
            else:
                raw = Decimal(item['value'])
            if observed > on:
                raise ValueError('Valuation is after the assessment date.')
            amount, fx = convert(data, raw, item['currency'], currency, on)
            portion = amount * Decimal(item['percent']) / 100
            eligible += portion
            lines.append(dict(item=copy.deepcopy(item), native_value=m.fmt(raw), market_value=m.fmt(amount),
                              eligible=m.fmt(portion), as_of=observed, fx=fx,
                              stale=(date.fromisoformat(on)-date.fromisoformat(observed)).days>31))
            if spot:
                lines[-1]['spot'] = dict(spot, source='Gold API')
        except ValueError as e:
            if Decimal(item['percent']) == 0:
                lines.append(dict(item=copy.deepcopy(item), native_value=None, market_value=None,
                                  eligible='0.00', as_of=item['as_of'], fx=None, stale=False, excluded=True))
            else:
                issues.append(dict(id=item['id'], name=item['name'], error=str(e)))
    if not lines and not issues:
        issues.append(dict(error='Add household inventory before calculating.'))
    base = max(Decimal(0), eligible-deduction)
    return dict(date=on, currency=currency, rate=str(rate), deduction=m.fmt(deduction),
                deduction_note=m.transaction_note(values.get('deduction_note','')), lines=lines, issues=issues,
                eligible=m.fmt(eligible), base=m.fmt(base), due=m.fmt(base*rate/100) if not issues else None,
                scope='household', method='Personal household method; editable inclusion percentages', version=1)


def save_assessment(data, values, assessment_id=None):
    entries = data.setdefault('zakat_assessments', [])
    old = next((a for a in entries if a['id']==assessment_id), None)
    if assessment_id and (not old or old['status']!='draft'):
        raise ValueError('Only a draft can be refreshed. Final assessments preserve their snapshot.')
    result = calculate(data, {**({'currency':old['currency']} if old else {}), **values})
    result.update(id=assessment_id or m.uid(), label=m.text(values.get('label')), status='draft')
    if old:
        old.clear(); old.update(result)
    else:
        entries.append(result)
    m.audit(data, 'zakat_draft_saved', result['id'])
    return result['id']


def finalize(data, assessment_id):
    a = next((a for a in data.get('zakat_assessments', []) if a['id']==assessment_id), None)
    if not a or a['status']!='draft' or a['issues'] or a['due'] is None:
        raise ValueError('Resolve missing valuations and rates before finalizing a draft.')
    # Recalculate at the finalizing revision so a stale draft cannot silently become final.
    current = calculate(data, a)
    if any(current[k] != a[k] for k in ('lines','issues','due','base')):
        raise ValueError('Inventory or balances changed. Refresh and review the draft first.')
    a['status'] = 'final'
    m.audit(data, 'zakat_finalized', assessment_id)


def add_payment(data, values):
    a = next((a for a in data.get('zakat_assessments', []) if a['id']==values.get('assessment_id')), None)
    if not a or a['status'] not in ('final','historical'):
        raise ValueError('Finalize the assessment before recording a payment.')
    amount = m.money(values.get('amount'))
    if Decimal(amount) <= 0:
        raise ValueError('Payment must be positive.')
    payment = dict(id=m.uid(), assessment_id=a['id'], date=m.day(values.get('date')), amount=amount,
                   currency=a['currency'], recipient=m.text(values.get('recipient')), void=False,
                   transaction_id=values.get('transaction_id') or None)
    payments = data.setdefault('zakat_payments', [])
    if payment['transaction_id']:
        t = next((t for t in data['transactions'] if t['id']==payment['transaction_id']), None)
        if not t or t['status']!='posted' or t['kind']!='expense' or m.account(data,t['account_id'])['currency'] != a['currency']:
            raise ValueError('Choose a compatible posted expense.')
        allocated = sum(Decimal(p['amount']) for p in payments if p.get('transaction_id')==t['id'] and not p.get('void'))
        if allocated+Decimal(amount) > -Decimal(t['amount']):
            raise ValueError('Payment allocations exceed the bank transaction amount.')
        if t.get('source_changed'):
            raise ValueError('Review the bank correction before allocating a Zakat payment.')
        payment['transaction_snapshot'] = payment_signature(data, t)
    payments.append(payment)
    m.audit(data, 'zakat_payment_recorded', payment['id'])
    return payment['id']


def payment_signature(data, tx):
    return {k:tx.get(k) for k in ('account_id','date','amount','status','kind')} | {'currency':m.account(data,tx['account_id'])['currency']}


def set_settlement(data, assessment_id, values):
    a=next((a for a in data.get('zakat_assessments',[]) if a['id']==assessment_id),None)
    if not a or a['status']!='historical': raise ValueError('Settlement confirmation is for historical assessments.')
    if type(values.get('settled')) is not bool: raise ValueError('Choose settled or reopened.')
    a['settlement']=dict(settled=values['settled'],confirmed_on=m.day(values.get('confirmed_on')),
        note=m.transaction_note(values.get('note','')),basis='Owner confirmation; payment amounts and dates not inferred')
    m.audit(data,'zakat_settlement_confirmed' if values['settled'] else 'zakat_settlement_reopened',assessment_id)


def payment_issue(data, payment):
    if not payment.get('transaction_id'):
        return None
    tx = next((t for t in data['transactions'] if t['id']==payment['transaction_id']), None)
    if not tx:
        return 'Linked ledger entry was removed. Review and re-record this allocation.'
    if tx.get('source_changed') or payment.get('transaction_snapshot') != payment_signature(data,tx):
        return 'Linked ledger entry changed. Review and re-record this allocation.'
    return None


def view(data):
    result = []
    for a in data.get('zakat_assessments', []):
        payments = [{**p, 'review_issue':payment_issue(data,p)} for p in data.get('zakat_payments', []) if p['assessment_id']==a['id'] and not p.get('void')]
        paid = sum((Decimal(p['amount']) for p in payments), Decimal(0))
        unknown = a['status']=='historical' and not payments
        difference=m.fmt(Decimal(a['due'])-paid) if a['due'] is not None and not unknown else None
        settled=a.get('settlement',{}).get('settled') is True
        result.append({**a, 'payments':payments, 'payment_review':any(p['review_issue'] for p in payments),
                       'payment_history':'unknown' if unknown else 'unverified' if a['status']=='historical' else 'recorded',
                       'paid':None if unknown else m.fmt(paid),
                       'settled':settled,'recorded_difference':difference,'remaining':'0.00' if settled else difference})
    return dict(items=data.get('zakat_items', []), assessments=result, suggestions=SUGGESTIONS, scope='household')
