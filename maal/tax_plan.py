"""2026 MFJ scenario. Inputs live in the encrypted workspace, never in source."""
from datetime import date, datetime, timezone
from decimal import Decimal as D, ROUND_HALF_UP, ROUND_CEILING
from hashlib import sha256
import json
import re

from flask import jsonify
from . import model, ownership

YEAR = 2026
PEOPLE = ownership.SCOPES[1:]
ZERO = D(0)
# Rev. Proc. 2025-32, Forms 2555, 8812, 8960, Pub. 590-A worksheet 2-2.
BRACKETS = [(0, 10), (24800, 12), (100800, 22), (211400, 24),
            (403550, 32), (512450, 35), (768700, 37)]
SOURCE = ('Estimate', 'Document', 'Prior return', 'Owner', 'Tax adviser')
GROUPS = {
    'family': ('Household', [
        ('joint', 'Married filing jointly · both under 65', 'check'),
        ('children', 'Qualifying children under 17', 'count'),
        ('catch1', 'First spouse is 50+ at year end', 'check'),
        ('catch2', 'Second spouse is 50+ at year end', 'check')]),
    'earned': ('Pay & earnings', [
        ('foreign', 'Documented foreign pay including allowances'),
        ('forecast', 'Additional foreign pay expected'),
        ('bonus', 'Foreign bonus'),
        ('benefits', 'Other taxable foreign allowances'),
        ('domestic', 'Other taxable wages & earned income')]),
    'abroad': ('Foreign exclusions', [
        ('days', 'Eligible days abroad · one employee', 'days'),
        ('housing', 'Eligible housing costs for those days'),
        ('cap', 'Annual location limit · blank uses general cap'),
        ('eligible', 'Qualifying share of foreign pay · blank uses all')]),
    'other': ('Income & deductions', [
        ('misc', 'Additional ordinary income'),
        ('ordinary', 'Adjustment to interest & ordinary dividends', 'signed'),
        ('qualified', 'Adjustment to qualified dividends', 'signed'),
        ('gains', 'Net long-term gains adjustment', 'signed'),
        ('adjust', 'Other above-the-line deductions that reduce Roth MAGI'),
        ('iraDeduction', 'Deductible traditional IRA contributions'),
        ('taxableConversion', 'Taxable portion of conversions')]),
    'credits': ('Deposits & distributions', []),
    'accounts': ('IRA sources', []),
    'outside': ('IRA adjustments', [
        ('trad1', 'First spouse · traditional adjustment', 'signed'),
        ('roth1', 'First spouse · direct Roth adjustment', 'signed'),
        ('trad2', 'Second spouse · traditional adjustment', 'signed'),
        ('roth2', 'Second spouse · direct Roth adjustment', 'signed')]),
    'payments': ('Federal payments', [
        ('withheld', 'Federal income tax withheld'),
        ('paid', 'Estimated federal payments made'),
        ('additional', 'Other federal tax, including self-employment tax')]),
}
HELP = {
    'family': 'This projection supports a joint federal return only. Confirm filing status, age and dependent eligibility for 2026.',
    'earned': 'Use gross USD amounts before foreign exclusions. Include each amount once. Bank deposits and work transfers are not added automatically.',
    'abroad': 'Use qualifying days and expenses from Form 2555. Enter zero days to turn exclusions off. Use the applicable full-year city limit. Employer housing allowances belong in gross pay.',
    'other': 'Investment adjustments are changes to the ledger figures, not replacement totals. Include short-term gains as ordinary. Confirm Schedule 1 and Form 8606 treatment separately. Use zero for unknown amounts only in a scenario.',
    'credits': 'Use Already included for income counted elsewhere. Other income is ordinary income outside the investment surtax. Leave uncertain items on Hold. A ledger correction resets the affected selection.',
    'accounts': 'Choose each source and verify its owner. Hidden IRAs are excluded unless explicitly selected here. A hidden source contributes tax totals only. Account visibility and bank sync stay unchanged.',
    'outside': 'Add contributions at other providers or subtract documented corrections. Do not add conversions, rollovers or trades. Check against the linked totals before saving.',
    'payments': 'Enter full-year federal payments only. Leave either payment field blank to keep the outstanding balance unknown.',
}


def whole(amount):
    return int(D(amount).quantize(D(1), rounding=ROUND_HALF_UP))


def positive(amount):
    return max(ZERO, D(amount))


def ordinary_tax(amount):
    return sum((positive(amount-start)*D(rate-(BRACKETS[i-1][1] if i else 0))/100
                for i, (start, rate) in enumerate(BRACKETS)), ZERO)


def income_tax(taxable, pref, excluded):
    """Preferential income sits on top of ordinary income including excluded pay."""
    top = taxable + excluded
    base = top - min(pref, taxable)
    at15 = positive(min(top, 613700) - max(base, 98900))
    at20 = positive(top - max(base, 613700))
    mixed = ordinary_tax(base) + at15 * D('.15') + at20 * D('.20')
    return positive(min(ordinary_tax(top), mixed) - ordinary_tax(excluded))


def direct_limit(magi, limit, traditional):
    if magi >= 252000:
        return ZERO
    ratio = positive(magi-242000)/10000
    partial = (limit*(1-ratio)/10).to_integral_value(rounding=ROUND_CEILING)*10
    return min(max(D(200), partial), positive(limit-traditional))


def calculate(values, income):
    def n(k):
        return D(values.get(k) or '0')

    gross = n('foreign')+n('forecast')+n('bonus')+n('benefits')
    eligible = min(gross, n('eligible')) if values.get('eligible') else gross
    portion = n('days')/365
    ceiling = (n('cap') if values.get('cap') else D(39870))*portion
    housing = min(eligible, positive(min(n('housing'), ceiling)-D(21264)*portion))
    feie = min(positive(eligible-housing), D(132900)*portion)
    excluded = feie + housing
    ordinary, qualified, gains = [income[k]+n(k) for k in ('ordinary', 'qualified', 'gains')]
    if min(ordinary, qualified, gains) < 0:
        raise ValueError('Adjustments cannot make investment totals negative. Net capital losses need separate review.')
    investment = ordinary + qualified + gains
    pay = gross + n('domestic') + income.get('work', ZERO)
    agi = pay + investment + n('misc') + income.get('misc', ZERO) + n('taxableConversion') - excluded - n('adjust') - n('iraDeduction')
    magi = agi + excluded + n('iraDeduction') - n('taxableConversion')
    taxable = positive(agi - 32200)
    federal = income_tax(taxable, qualified+gains, excluded)
    reduction = (positive(agi+excluded-400000)/1000).to_integral_value(rounding=ROUND_CEILING)*50
    child = min(federal, positive(n('children')*2200-reduction))
    niit = min(investment, positive(agi+feie-250000))*D('.038')
    total = federal - child + niit + n('additional')
    paid = n('paid') + n('withheld') if values.get('paid') and values.get('withheld') else None
    amounts = dict(pay=pay, investment=investment, ordinary=ordinary, qualified=qualified, gains=gains,
                   housing=housing, feie=feie, excluded=excluded, agi=agi, magi=magi, taxable=taxable,
                   federal=federal, child=child, niit=niit, total=total, paid=paid,
                   balance=total-paid if paid is not None else None)
    return {k: whole(v) if v is not None else None for k, v in amounts.items()}, magi, positive(pay-excluded)


def schema(data):
    names = [ownership.LABELS[o] for o in PEOPLE]
    result = {}
    for key, (title, fields) in GROUPS.items():
        specs = []
        for name, label, *kind in fields:
            label = label.replace('First spouse', names[0]).replace('Second spouse', names[1])
            specs.append(dict(name=name, label=label, kind=kind[0] if kind else 'money'))
        result[key] = dict(title=title, help=HELP[key], fields=specs)
    for a in data['accounts']:
        if a.get('bank_type') == 'ira' and a['currency'] == 'USD' and not a.get('archived'):
            person = ownership.owner(a)
            if person in PEOPLE:
                label = 'Hidden IRA' if a.get('hidden') else a['name']
                result['accounts']['fields'].append(dict(name=a['id'], kind='role',
                    label=ownership.LABELS[person]+' · '+label, owner=person, hidden=bool(a.get('hidden'))))
    for row in held_credits(data):
        result['credits']['fields'].append(dict(name=row['key'], label=row['date']+' · '+row['label'],
                                                 kind='treatment', amount=row['amount']))
    return result


def held_credits(data):
    items = []
    active = {a['id']:a for a in data['accounts'] if not a.get('hidden') and not a.get('archived')
              and a['currency']=='USD'}
    for t in data['transactions']:
        a = active.get(t['account_id'])
        if not a or t.get('status') != 'posted' or t.get('source_changed') or t['date'][:4] != str(YEAR):
            continue
        kind = a.get('bank_type')
        if kind in ('checking','saving','savings') and t['kind']=='income':
            if re.match(r'^(INTEREST PAID|INTEREST CREDIT|CREDIT INTEREST)\b', t['description'].strip(), re.I):
                continue
            label = t['description'][:56]
        elif kind=='brokerage' and (t.get('brokerage') or {}).get('action')=='Cash Dividend':
            label = ((t.get('brokerage') or {}).get('symbol') or a['name'])+' · Cash distribution'
        else:
            continue
        if D(t['amount']) <= 0:
            continue
        stamp = [t['id'],a['id'],t['date'],t['amount'],t['description'],t['kind'],t.get('category'),label]
        key = 'row_'+sha256(json.dumps(stamp).encode()).hexdigest()[:24]
        items.append(dict(key=key, date=t['date'], label=label, amount=t['amount']))
    return sorted(items, key=lambda x:abs(D(x['amount'])), reverse=True)


def clean(group, raw):
    if not isinstance(raw, dict) or not isinstance(raw.get('values'), dict):
        raise ValueError('Check these fields.')
    values = raw['values']
    if set(values) != {f['name'] for f in group['fields']}:
        raise ValueError('Fields changed. Reopen this section.')
    for f in group['fields']:
        v, kind = values[f['name']], f['kind']
        if kind == 'check':
            ok = type(v) is bool
        elif kind == 'treatment':
            ok = v in ('Hold', 'Already included', 'Non-taxable', 'Earned income', 'Other income',
                       'Ordinary dividend', 'Qualified dividend', 'Long-term distribution')
        elif kind == 'role':
            ok = v in ('exclude', 'roth', 'traditional')
        elif kind in ('days', 'count'):
            ok = isinstance(v, str) and bool(re.fullmatch('[0-9]{1,3}', v)) and int(v) <= (365 if kind == 'days' else 20)
        else:
            pattern = ('-?' if kind == 'signed' else '') + r'[0-9]{1,8}(?:\.[0-9]{1,2})?'
            ok = isinstance(v, str) and (not v or re.fullmatch(pattern, v))
        if not ok:
            raise ValueError('Check '+f['label']+'.')
    source = model.choice(raw.get('source'), SOURCE)
    confirmed = raw.get('confirmed')
    if type(confirmed) is not bool:
        raise ValueError('Choose a review status.')
    if confirmed and source in ('Estimate', 'Prior return'):
        raise ValueError('Choose the current source before marking this confirmed.')
    stamp = model.day(raw.get('asof'))
    if stamp > model.today():
        raise ValueError('A source date cannot be in the future.')
    note = model.text(raw.get('note'), 460)
    return dict(values=values, source=source, confirmed=confirmed, asof=stamp, note=note,
                updated=datetime.now(timezone.utc).isoformat(timespec='seconds'))


def evidence(data, groups, saved):
    """One observation per posted ledger row, never one per attached source."""
    totals = dict(ordinary=ZERO, qualified=ZERO, gains=ZERO)
    people = {p: dict(name=ownership.LABELS[p], traditional=ZERO, roth=ZERO, conversion=ZERO,
                      linked=0, events=[]) for p in PEOPLE}
    accounts = {a['id']: a for a in data['accounts'] if not a.get('archived') and a['currency'] == 'USD'}
    roles = saved.get('accounts', {}).get('values', {})
    owners = saved.get('accounts', {}).get('owners', {})
    sources = {}
    review = []
    for f in groups['accounts']['fields']:
        key, person = f['name'], f['owner']
        role = roles.get(key)
        if role in ('traditional', 'roth') and person == owners.get(key):
            sources[key] = (person, role)
            people[person]['linked'] += 1
    files = {x['id']: x for x in data['imports'] if not x.get('undone')}
    details = []
    types = {'Earned income':'work', 'Other income':'misc', 'Ordinary dividend':'ordinary',
             'Qualified dividend':'qualified', 'Long-term distribution':'gains'}
    decisions = saved.get('credits',{}).get('values',{})
    for row in held_credits(data):
        choice = decisions.get(row['key'],'Hold')
        if choice in types:
            key = types[choice]
            totals[key] = totals.get(key,ZERO)+D(row['amount'])
            details.append(dict(date=row['date'], label=row['label'], kind=key, amount=row['amount']))
        elif choice=='Hold':
            review.append(row)
    for t in data['transactions']:
        a = accounts.get(t['account_id'])
        if not a or t.get('status') != 'posted' or t.get('source_changed'):
            continue
        when = t['date']
        desc = ' '.join(t['description'].upper().split())
        amt = D(t['amount'])
        if t['account_id'] in sources:
            person, role = sources[t['account_id']]
            last = bool(re.search(r'\bIRA (?:LAST|PRIOR) YEAR CONTRIB(?:UTION)?\b', desc))
            regular = bool(re.search(r'\bIRA (?:REGULAR|CURRENT YEAR) CONTRIB(?:UTION)?\b', desc))
            conv = role == 'roth' and re.search(r'\bIRA ROTH CONV(?:ERSION)?\b', desc)
            if int(when[:4]) - int(last) != YEAR:
                continue
            if (amt <= 0 or not (last or regular or conv)
                    or re.search(r'\b(REVERSAL|RETURN|REVERSED|EXCESS|RECHARACTERIZATION)\b', desc)):
                if re.search(r'CONTRIB|RECHARACTER|EXCESS|ROTH CONV', desc):
                    review.append(dict(date=when, label=people[person]['name']+' · verify IRA entry', amount=model.fmt(amt)))
                continue
            kind = 'conversion' if conv else role
            imp = files.get(t.get('import_id'), {})
            source = imp.get('source_type', '')
            label = 'Statement' if 'pdf' in source else 'File import' if source else 'Bank feed' if t.get('simplefin_id') else 'Ledger'
            people[person][kind] += amt
            people[person]['events'].append(dict(kind=kind, amount=model.fmt(amt), date=when,
                source=label, captured=imp.get('at', '')[:10], prior=last))
            continue
        if a.get('hidden') or when[:4] != str(YEAR) or amt <= 0:
            continue
        kind = a.get('bank_type')
        if kind == 'brokerage':
            broker = t.get('brokerage') or {}
            action = broker.get('action', '')
            if action in ('Qualified Dividend', 'Long Term Cap Gain Reinvest', 'Long Term Cap Gain'):
                key = 'qualified' if action == 'Qualified Dividend' else 'gains'
            elif action in ('Non-Qualified Div', 'Reinvest Dividend', 'Short Term Cap Gain Reinvest',
                            'Short Term Cap Gain', 'Credit Interest', 'Bank Interest'):
                key = 'ordinary'
            elif action in ('Cash Dividend', 'Buy', 'Reinvest Shares', 'Journal', 'MoneyLink Transfer', 'Pr Yr Non-Qual Div',
                            'Pr Yr Cash Div', 'Pr Yr Qual Div') or t.get('kind') == 'transfer':
                continue
            else:
                label = 'Check tax character' if action == 'Cash Dividend' else 'Check brokerage activity'
                review.append(dict(date=when, label=(broker.get('symbol') or a['name'])+' · '+label, amount=model.fmt(amt)))
                continue
        elif kind in ('checking', 'saving', 'savings') and t['kind'] == 'income':
            if re.match(r'^(INTEREST PAID|INTEREST CREDIT|CREDIT INTEREST)\b', desc):
                key = 'ordinary'
            else:
                continue
        else:
            continue
        totals[key] += amt
        details.append(dict(date=when, label=(t.get('brokerage') or {}).get('symbol') or a['name'],
                            kind=key, amount=model.fmt(amt)))
    review.sort(key=lambda x: abs(D(x['amount'])), reverse=True)
    details.sort(key=lambda x: x['date'], reverse=True)
    return people, totals, review, details


def ledger_stamp(review, details):
    return sha256(json.dumps([review, details], sort_keys=True).encode()).hexdigest()


def report(data, editing=False):
    groups = schema(data)
    saved = data.get('_tax2026', {})
    values = {}
    for key, group in groups.items():
        record = saved.get(key, {})
        group['record'] = record
        if record and key not in ('accounts','credits'):
            values.update(record['values'])
        group['stale'] = bool(record and (date.fromisoformat(model.today()) -
                                        date.fromisoformat(record['asof'])).days > 60)
    people, income, review, details = evidence(data, groups, saved)
    groups['credits']['changed'] = (set(saved.get('credits',{}).get('values',{})) !=
                                   {f['name'] for f in groups['credits']['fields']})
    links = saved.get('accounts', {})
    mapping_changed = links.get('owners', {}) != {f['name']: f['owner'] for f in groups['accounts']['fields']}
    # A new import or source correction must surface a previously reviewed assumption again.
    signature = ledger_stamp(review, details)
    changed = bool(saved.get('other') and saved['other'].get('basis') != signature)
    groups['other']['changed'] = changed
    groups['accounts']['changed'] = mapping_changed
    ready = bool(values.get('joint') and 'earned' in saved and 'abroad' in saved)
    issues = []
    try:
        calc, magi, compensation = calculate(values, income)
    except ValueError as err:
        if editing:
            raise
        issues.append(str(err))
        ready = False
        calc, magi, compensation = {}, ZERO, ZERO
    if not ready:
        issues.append('Check Household, Pay and Foreign exclusions to start the joint projection.')
    if ready and not any(values.get(k) for k in ('domestic','foreign','forecast','benefits','bonus')) and not income.get('work'):
        issues.append('No earnings entered. Check pay and taxable compensation.')
    if ready and any(p['conversion'] for p in people.values()) and not values.get('taxableConversion'):
        issues.append('Verify conversion basis on Form 8606. The current estimate assumes no taxable conversion income.')
    total_used = ZERO
    for i, p in enumerate(people.values(), 1):
        cap = D(8600 if values.get('catch'+str(i)) else 7500)
        trad = p['traditional'] + D(values.get('trad'+str(i)) or '0')
        direct = p['roth'] + D(values.get('roth'+str(i)) or '0')
        if min(trad, direct) < 0:
            if editing:
                raise ValueError('An adjustment exceeds the available contributions.')
            issues.append('An IRA source changed. Check the manual adjustments.')
            ready = False
        total_used += direct + trad
        p.update(trad=trad, direct=direct, cap=cap, used=trad+direct)
    limited = ready and compensation < max(total_used, sum(p['cap'] for p in people.values()))
    if limited:
        issues.append('Projected taxable compensation may not support both contributions. Verify spousal IRA eligibility.')
    if ready and D(values.get('iraDeduction') or '0') > sum(p['trad'] for p in people.values()):
        issues.append('The IRA deduction is higher than the traditional contributions tracked.')
    if ready and D(values.get('taxableConversion') or '0') > sum(p['conversion'] for p in people.values()):
        issues.append('Verify conversions outside the linked accounts.')
    for p in people.values():
        if ready and not limited:
            cap = direct_limit(magi, p['cap'], p['trad'])
            p.update(directCap=cap, potential=max(ZERO, p['direct']-cap, p['used']-p['cap']))
        p['events'].sort(key=lambda x: x['date'])
        for key, value in list(p.items()):
            if isinstance(value, D):
                p[key] = model.fmt(value)
    def alternative(**replace):
        if not ready:
            return None
        scenario = calculate({**values, **replace}, income)[0]
        return {k: scenario[k] for k in ('total', 'magi')}
    return dict(order=list(GROUPS), year=YEAR, today=model.today(), revision=data['revision'], groups=groups, sources=SOURCE,
                estimate=calc if ready else None, issues=issues, people=list(people.values()),
                withoutBenefits=alternative(benefits='0') if D(values.get('benefits') or '0') else None,
                withoutExclusion=alternative(days='0') if int(values.get('days') or '0') else None,
                review=review, details=details, income={k:model.fmt(v) for k,v in income.items()},
                sync=data.get('_simplefin', {}).get('last_success'))


def apply(data, changes):
    if not isinstance(changes, dict) or not changes or changes.keys()-GROUPS.keys():
        raise ValueError('Select a 2026 tax section.')
    groups = schema(data)
    updates = {key:clean(groups[key], raw) for key,raw in changes.items()}
    if 'accounts' in updates:
        updates['accounts']['owners'] = {f['name']:f['owner'] for f in groups['accounts']['fields']}
    saved = {**data.get('_tax2026', {}), **updates}
    candidate = {**data, '_tax2026':saved}
    if 'other' in updates:
        _, _, review, details = evidence(candidate, groups, saved)
        updates['other']['basis'] = ledger_stamp(review, details)
    preview = report(candidate, editing=True)
    data['_tax2026'] = saved
    return preview


def register(app, vault, mutate, body):
    @app.get('/api/tax/2026')
    def tax_report():
        return jsonify(report(vault.report_snapshot()))

    @app.post('/api/tax/2026/preview')
    def tax_preview():
        return jsonify(apply(vault.report_snapshot(), body()))

    @app.post('/api/tax/2026')
    def tax_save():
        changes = body()
        def write(data):
            apply(data, changes)
            model.audit(data, 'tax_plan_updated', ','.join(sorted(changes)))
        return mutate(write)
