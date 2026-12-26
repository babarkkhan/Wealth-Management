"""Choose one valuation per date while retaining source observations for review."""
from datetime import datetime, timedelta, time
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
CLOSE = "Schwab Portfolio Performance - daily ending value"
POSITIONS = "Schwab positions snapshot"
STATEMENT = "Schwab PDF total account value"
HISTORY = "Schwab Account Value History"
LABELS = {HISTORY: HISTORY, CLOSE: "Schwab Portfolio Performance", POSITIONS: "Schwab positions", STATEMENT: "Schwab statement"}


def source(row):
    if row.get("manual"):
        return None
    if row.get("simplefin_id"):
        return "feed"
    label = row.get("source")
    return label if label in LABELS else None


def _market_time(row):
    stamp = row.get("provider_timestamp")
    if type(stamp) in (int, float) and 0 < stamp < 4102444800:
        return datetime.fromtimestamp(stamp, EASTERN)


def report_rows(accounts, rows):
    """Project overnight investment snapshots onto the preceding calendar close.

    Time is Eastern even if the sync key is a UTC date. Weekend balances stay
    on the calendar series. Never edit the feed identity or stored observation.
    """
    investments = {a["id"] for a in accounts if a.get("bank_type") in ("brokerage", "ira")
                   and a.get("currency") == "USD"}
    for row in rows:
        if row.get("account_id") in investments and source(row) == "feed":
            local = _market_time(row)
            if local:
                day = local.date()
                if local.time() < time(9, 30):
                    day -= timedelta(days=1)
                intraday = local.weekday() < 5 and time(9, 30) <= local.time() < time(16)
                row = dict(row, date=day.isoformat(), intraday=intraday,
                           observed_date=row.get("observed_date", row["date"]))
        yield row


def order(row):
    # Rank only observations of the same valuation day.
    kind = source(row)
    rank = {HISTORY: 6, STATEMENT: 5, CLOSE: 2, POSITIONS: 1}.get(kind, 0)
    if kind == POSITIONS and row["date"] == datetime.now(EASTERN).date().isoformat():
        rank = 4
    if kind == "feed" and "observed_date" in row:
        rank = 1 if row.get("intraday") else 3
    return row["date"], rank, row.get("recorded_at", ""), row.get("id", "")


def independent_of_statement(item, balance):
    return item.get("source_type") == "schwab_pdf" and source(balance) in ("feed", CLOSE, POSITIONS, HISTORY)


def _issue(data, row, ref, observed):
    value = Decimal(ref["amount"])
    delta = Decimal(row["amount"]) - value
    if abs(delta) < max(Decimal("100"), abs(value) / 100):
        return
    token = sha256(repr((row["id"], row["amount"], ref["id"], ref["amount"])).encode()).hexdigest()
    return dict(id=token, account_id=row["account_id"], observed=observed,
                origin=LABELS.get(source(row), "SimpleFIN"), feed=row["amount"],
                reference=ref["amount"], date=ref["date"], source=LABELS[source(ref)],
                difference=format(delta, ".2f"),
                percent=format(abs(delta / value * 100), ".2f") if value else None,
                reviewed=token in data.get("balance_reviews", []),
                reconciled=token in data.get("balance_reconciliations", {}))


def differences(data, end):
    accounts = [a for a in data["accounts"] if not a.get("hidden")
                and not a.get("archived") and a.get("bank_type") in ("brokerage", "ira")
                and a["currency"] == "USD"]
    ids = {a["id"] for a in accounts}
    groups = {}
    for b in report_rows(accounts, data["balances"]):
        if b["account_id"] not in ids or b["date"] > end:
            continue
        kind = source(b)
        if kind == "feed" and (b.get("intraday") or not _market_time(b)):
            continue
        if kind:
            group = groups.setdefault((b["account_id"], b["date"]), {})
            if kind not in group or order(b) > order(group[kind]):
                group[kind] = b
    result = []
    for (_, day), group in groups.items():
        # An estimate can win for display and still require independent review.
        ref = next((group[k] for k in (HISTORY, STATEMENT, CLOSE, POSITIONS) if k in group), None)
        if not ref:
            continue
        for kind in ("feed", CLOSE, STATEMENT):
            row = group.get(kind)
            if not row or row is ref:
                continue
            observed = _market_time(row).strftime("%Y-%m-%d %H:%M %Z") if kind == "feed" else day
            issue = _issue(data, row, ref, observed)
            if issue:
                result.append(issue)
    return sorted(result, key=lambda issue: issue["observed"], reverse=True)


def acknowledge(data, token, end):
    if not any(r["id"] == token and not r["reviewed"] for r in differences(data, end)):
        raise ValueError("That difference changed. Refresh and review the latest balances.")
    data.setdefault("balance_reviews", []).append(token)
    return token


def add_closes(data, readings, recorded_at):
    return _add_series(data, readings, recorded_at, CLOSE)


def add_history(data, readings, recorded_at):
    return _add_series(data, readings, recorded_at, HISTORY)


def _add_series(data, readings, recorded_at, series):
    """Accept exact account/date/cents tuples from a verified source.

    Validate the whole batch before appending. Existing closes are immutable.
    """
    from . import model as m
    existing = {(b["account_id"], b["date"]): Decimal(b["amount"])
                for b in data["balances"] if source(b) == series}
    pending = []
    for account_id, on, cents in readings:
        a = m.account(data, account_id)
        if (a.get("bank_type") not in ("ira", "brokerage") or a.get("currency") != "USD"
                or a["type"] != "asset" or type(cents) is not int or m.day(on) >= recorded_at.astimezone(EASTERN).date().isoformat()):
            raise ValueError("Require a completed day and USD investment value in cents.")
        key = account_id, on
        amount = Decimal(cents) / 100
        if key in existing:
            if existing[key] != amount:
                raise ValueError("Conflicting official daily close. Check the source first.")
            continue
        existing[key] = amount
        pending.append(dict(id=m.uid(), date=on, account_id=account_id, amount=m.money(amount),
                            recorded_at=recorded_at.isoformat(), source=series))
    if pending:
        data["balances"].extend(pending)
        m.audit(data, "schwab_closes_added" if series == CLOSE else "schwab_history_added", str(len(pending)))
    return len(pending)


def reconcile_history(data, token, end):
    """Close only the exact discrepancy independently verified in Account Value History."""
    from . import model as m
    issue = next((r for r in differences(data, end) if r["id"] == token), None)
    if not issue or issue["source"] != HISTORY or issue["origin"] != LABELS[CLOSE]:
        raise ValueError("Expected a performance difference against verified account history.")
    if issue["reconciled"]:
        return
    if not issue["reviewed"]:
        data.setdefault("balance_reviews", []).append(token)
    data.setdefault("balance_reconciliations", {})[token] = dict(
        account_id=issue["account_id"], date=issue["date"], source=HISTORY,
        amount=issue["reference"], performance=issue["feed"])
    m.audit(data, "balance_reconciled", token)
