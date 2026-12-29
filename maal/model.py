import csv
import hashlib
import io
import json
import re
import uuid
from . import valuations
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CURRENCIES = ("USD", "SAR")
BANK_TYPES = ("checking", "savings", "debit", "credit", "brokerage", "ira")
KINDS = ("unresolved", "expense", "income", "refund", "transfer", "investment", "loan_principal")
from .categories import CATEGORIES, info as category_info, canonical as canonical_category



def uid():
    return uuid.uuid4().hex


def today():
    return date.today().isoformat()


def text(value, maximum=200):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(f"Enter text between 1 and {maximum} characters.")
    return value.strip()


def transaction_note(value):
    if not isinstance(value, str) or len(value) > 1000:
        raise ValueError("Notes must be text of at most 1,000 characters.")
    return value.strip()


def day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Use dates in YYYY-MM-DD format.")
    date.fromisoformat(value)
    return value


def money(value, precision="0.01"):
    try:
        number = Decimal(str(value))
        if not number.is_finite() or abs(number) > Decimal("1000000000000"):
            raise ValueError("Amount is outside the supported range.")
        rounded = number.quantize(Decimal(precision), rounding=ROUND_HALF_UP)
        if rounded != number:
            raise ValueError("Amounts must use at most two decimal places.")
        return format(rounded, "f")
    except (InvalidOperation, TypeError):
        raise ValueError("Enter a valid amount.") from None


def choice(value, options):
    if value not in options:
        raise ValueError("Choose a supported value.")
    return value


def account(data, account_id):
    found = next((a for a in data["accounts"] if a["id"] == account_id), None)
    if not found:
        raise ValueError("Account not found.")
    if found.get('archived'):
        raise ValueError('Restore this archived setup account before adding or changing records.')
    return found


def audit(data, action, record_id):
    data["audit"].append({"at": datetime.now(timezone.utc).isoformat(), "action": action, "id": record_id})
    data["audit"] = data["audit"][-2000:]


def transaction(values, data):
    a = account(data, values.get("account_id"))
    result = {"id": uid(), "account_id": a["id"], "date": day(values.get("date")),
              "description": text(values.get("description"), 500), "amount": money(values.get("amount")),
              "kind": choice(values.get("kind", "unresolved"), KINDS),
              "category": choice(canonical_category(values.get("category", "Uncategorized"), values.get("kind")), CATEGORIES),
              "status": choice(values.get("status", "posted"), ("posted", "pending")),
              "reviewed": bool(values.get("reviewed", False))}
    if "note" in values:
        result["note"] = transaction_note(values["note"])
    if result["category"] == "ATM/Cash" and result["kind"] not in ("transfer", "unresolved"):
        raise ValueError("Use Transfer for ATM withdrawals; record cash purchases separately as expenses.")
    if result['category']=='Expense reimbursements' and result['kind'] not in ('refund','unresolved'):
        raise ValueError('Use Refund for expense reimbursements, not income or spending.')
    if result['category']=='Transfers' and result['kind'] not in ('transfer','loan_principal','unresolved'):
        raise ValueError('Use Transfer or Loan principal for money transferred; choose Investments for securities.')
    if result['category']=='Investments' and result['kind'] not in ('investment','unresolved'):
        raise ValueError('Use Investment for security activity; contributions between accounts use Transfers.')
    amount = Decimal(result["amount"])
    if result["kind"] == "expense" and amount > 0:
        raise ValueError("Expenses must have a negative amount. Use refund for money returned.")
    if result["kind"] in ("income", "refund") and amount < 0:
        raise ValueError("Income and refunds must have a positive amount.")
    return result


def load_csv(content, delimiter=","):
    if not isinstance(content, str) or len(content.encode()) > 2 * 1024 * 1024:
        raise ValueError("CSV must be UTF-8 and no larger than 2 MB.")
    choice(delimiter, (",", ";", "\t"))
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")), delimiter=delimiter)
    headers = reader.fieldnames or []
    if not headers or len(headers) > 60 or len(set(headers)) != len(headers) or any(not h for h in headers):
        raise ValueError("CSV needs a unique, non-empty header for each column.")
    rows = []
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("CSV row widths do not match the headers.")
        if all(not x.strip() for x in row.values()):
            continue
        rows.append(row)
        if len(rows) > 5000:
            raise ValueError("Import at most 5,000 rows at a time; split larger files by period.")
    if not rows:
        raise ValueError("CSV contains no data rows.")
    return headers, rows


def parse_amount(raw):
    raw = raw.strip().replace(",", "")
    raw = re.sub(r"^(?:USD|SAR|\$)\s*", "", raw, flags=re.I)
    if raw.startswith("(") and raw.endswith(")"):
        inner = raw[1:-1].strip()
        if '+' in inner or '-' in inner:
            raise ValueError("Use one amount sign.")
        raw = "-" + inner
    raw = re.sub(r"^([+-]?)\s*(?:USD|SAR|\$)\s*", r"\1", raw, flags=re.I)
    return Decimal(money(raw or "0"))


def fingerprint(tx):
    return (tx["account_id"], tx["date"], tx["amount"], tx["description"].strip().casefold())


def preview_import(data, values):
    account(data, values.get("account_id"))
    headers, source = load_csv(values.get("content"), values.get("delimiter", ","))
    mapping = values.get("mapping", {})
    for required in ("date", "description"):
        if mapping.get(required) not in headers:
            raise ValueError(f"Map the {required} column.")
    mode = choice(values.get("amount_mode", "signed"), ("signed", "debit_credit"))
    for required in (("amount",) if mode == "signed" else ("debit", "credit")):
        if mapping.get(required) not in headers:
            raise ValueError(f"Map the {required} column.")
    date_format = choice(values.get("date_format", "%Y-%m-%d"), ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"))
    digest = hashlib.sha256(values["content"].encode()).hexdigest()
    previous = next((b for b in data["imports"] if b["account_id"] == values["account_id"]
                     and b["digest"] == digest and not b.get("undone")), None)
    if previous:
        raise ValueError("This exact file was already imported for this account. Undo that import before remapping it.")
    from .duplicates import Index, allocate
    dual = {'Transaction Date','Post Date'} <= set(headers) and mapping['date'] in ('Transaction Date','Post Date')
    rows, errors = [], []
    for i, source_row in enumerate(source):
        try:
            if mode == "signed":
                if not source_row[mapping["amount"]].strip():
                    raise ValueError("A missing amount is not zero.")
                amount = parse_amount(source_row[mapping["amount"]])
                if values.get("reverse_sign") is True:
                    amount = -amount
            else:
                if not source_row[mapping["debit"]].strip() and not source_row[mapping["credit"]].strip():
                    raise ValueError("A missing debit and credit is not zero.")
                debit = parse_amount(source_row[mapping["debit"]])
                credit = parse_amount(source_row[mapping["credit"]])
                if debit < 0 or credit < 0 or (debit and credit):
                    raise ValueError("Debit/credit columns must be positive, with only one non-zero per row.")
                amount = credit - debit
            tx = transaction({"account_id": values["account_id"],
                              "date": datetime.strptime(source_row[mapping["date"]].strip(), date_format).date().isoformat(),
                              "description": source_row[mapping["description"]], "amount": str(amount)}, data)
            if dual and source_row['Post Date'].strip() and source_row['Transaction Date'].strip():
                tx['purchase_date'] = datetime.strptime(source_row['Transaction Date'].strip(), date_format).date().isoformat()
                tx['post_date'] = datetime.strptime(source_row['Post Date'].strip(), date_format).date().isoformat()
            tx["row"] = i + 2
            rows.append(tx)
        except (ValueError, InvalidOperation):
            errors.append(i + 2)
    if errors:
        raise ValueError("Check dates, amounts and descriptions on CSV rows: " + ", ".join(map(str, errors[:20])))
    allocate(rows, Index(data["transactions"]))
    return {"id": uid(), "account_id": values["account_id"], "digest": digest,
            "rows": rows, "mapping": mapping, "revision": data["revision"],
            "date_format": date_format, "amount_mode": mode,
            "reverse_sign": values.get("reverse_sign") is True, "delimiter": values.get("delimiter", ",")}


def worth_history(data, start, end, accounts, extra_dates=(), *, limit=120):
    """USD snapshots on comparable dates, using the same balance policy as summary."""
    active = [a for a in accounts if not a.get('archived')]
    if not active or any(a['converted'] is None for a in active):
        return []
    ids = {a['id'] for a in active}
    rows = sorted((b for b in valuations.report_rows(active, data['balances']) if b['account_id'] in ids and b['date'] <= end),
                  key=valuations.order)
    events = {b['date'] for b in rows if b['date'] >= start}
    if any(a['currency'] != 'USD' for a in active):
        events.update(r['date'] for r in data['rates'] if start <= r['date'] <= end)
    dates = sorted({start, end} | {d for d in extra_dates if start <= d <= end} | events)
    latest, points = {}, []
    # Bound all-history payloads while retaining both endpoints.
    if len(dates) > limit:
        dates = [dates[round(i * (len(dates) - 1) / (limit - 1))] for i in range(limit)]
    cursor = 0
    for on in dates:
        while cursor < len(rows) and rows[cursor]['date'] <= on:
            b = rows[cursor]
            previous = latest.get(b['account_id'])
            if not previous or valuations.order(b) > valuations.order(previous):
                latest[b['account_id']] = b
            cursor += 1
        if len(latest) < len(ids):
            continue
        snapshot = summary({**data, 'accounts': active, 'balances': list(latest.values()),
                            'transactions': []}, on, on, 'USD')
        if not snapshot['net_worth_partial']:
            points.append(dict(date=on, value=snapshot['net_worth'],
                               observed=max([b['date'] for b in latest.values()] + list(snapshot.get('fx_dates', []))),
                               stale=any(a['stale'] for a in snapshot['accounts'])))
    return points


def summary(data, start, end, currency):
    day(start); day(end); choice(currency, CURRENCIES)
    if start > end:
        raise ValueError("Start date must precede end date.")
    accounts = {a["id"]: a for a in data["accounts"]}
    missing = set()
    missing_balances = set()
    fx_dates = set()

    def convert(amount, source, on, context):
        if source == currency:
            return Decimal(amount)
        rates = [r for r in data["rates"] if r["date"] <= on]
        if not rates:
            missing.add(context)
            return None
        rate = max(rates, key=lambda r: r["date"])
        fx_dates.add(rate["date"])
        val = Decimal(amount)
        return val * Decimal(rate["sar_per_usd"]) if source == "USD" else val / Decimal(rate["sar_per_usd"])

    rows = list(valuations.report_rows(data["accounts"], data["balances"]))
    balances, assets, debts = [], Decimal(0), Decimal(0)
    for a in data["accounts"]:
        # Only empty setup accounts may be archived. Never hide later financial data.
        if a.get('archived') and not any(r['account_id']==a['id'] for r in data['balances']+data['transactions']):
            balances.append({**a, 'balance':None, 'converted':None, 'stale':False})
            continue
        dated = [b for b in rows if b["account_id"] == a["id"] and b["date"] <= end]
        b = max(dated, key=valuations.order) if dated else None
        converted = convert(b["amount"], a["currency"], end, "balance:" + a["id"]) if b else None
        if not b:
            missing.add("balance:" + a["id"])
            missing_balances.add(a['id'])
        if converted is not None:
            if a["type"] == "liability": debts += converted
            else: assets += converted
        balances.append({**a, "archived":False, "balance": b, "converted": fmt(converted),
                         "stale": bool(b and (date.fromisoformat(end)-date.fromisoformat(b["date"])).days > 31)})
    income, spending, unresolved = Decimal(0), Decimal(0), Decimal(0)
    categories = defaultdict(Decimal)
    monthly = defaultdict(lambda: {"income": Decimal(0), "spending": Decimal(0)})
    pending, review = 0, 0
    from .receipts import postings
    for t in postings(data):
        if not start <= t["date"] <= end:
            continue
        if t["status"] == "pending":
            pending += 1
            continue
        if t["kind"] == "unresolved": review += 1
        if t["kind"] not in ("expense", "income", "refund", "unresolved"): continue
        v = convert(t["amount"], accounts[t["account_id"]]["currency"], t["date"], "transaction:" + t["id"])
        if v is None: continue
        if t["kind"] == "income":
            income += v
            monthly[t["date"][:7]]["income"] += v
        elif t["kind"] in ("expense", "refund"):
            spending -= v
            categories[t["category"]] -= v
            monthly[t["date"][:7]]["spending"] -= v
        else: unresolved += abs(v)
    grouped = {}
    for name, amount in categories.items():
        meta = category_info(name)
        g = grouped.setdefault(meta['group'], dict(id=meta['group'], name=meta['group_name'], amount=Decimal(0), children=[]))
        g['amount'] += amount
        g['children'].append(dict(name=name, amount=fmt(amount)))
    category_groups = [{**g, 'amount':fmt(g['amount'])} for g in sorted(grouped.values(), key=lambda x:-x['amount'])]
    return {"currency": currency, "start": start, "end": end, "assets": fmt(assets), "debts": fmt(debts),
            "net_worth": fmt(assets-debts), "income": fmt(income), "spending": fmt(spending),
            "cash_flow": fmt(income-spending), "unresolved": fmt(unresolved), "review_count": review,
            "pending_count": pending, "missing_count": len(missing), "fx_dates": sorted(fx_dates),
            "missing_balance_count":len(missing_balances), "missing_rate_count":len(missing)-len(missing_balances),
            "missing_balance_accounts":[dict(id=a['id'],name=a['name']) for a in data['accounts'] if a['id'] in missing_balances],
            "net_worth_partial": any(m.startswith("balance:") for m in missing),
            "spending_partial": any(m.startswith("transaction:") for m in missing),
            "accounts": balances, "category_groups":category_groups, "categories": [{"name": k, "amount": fmt(v)} for k,v in sorted(categories.items(), key=lambda p: -p[1])],
            "monthly": [{"month": k, **{n: fmt(v) for n,v in values.items()}} for k, values in sorted(monthly.items())]}


def fmt(value):
    return None if value is None else format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")
