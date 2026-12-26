from datetime import datetime, timezone, date
import pytest
from maal import valuations as v, simplefin, model, worth_backfill, import_batches
from test_core import base, api


def fixture():
    d = base()
    d["accounts"] = [dict(d["accounts"][0], bank_type="ira")]
    return d


def feed(d, at="2025-01-07T07:30", amount="15000.00"):
    ts = int(datetime.fromisoformat(at).replace(tzinfo=timezone.utc).timestamp())
    simplefin.save_balance(d, dict(key="test", balance=amount, balance_date=at[:10],
                                   balance_timestamp=ts), dict(account_id="usd", balance_sign=1))


NOW = datetime(2025, 1, 11, tzinfo=timezone.utc)
DAY = "2025-01-07"


def test_overnight_feed_does_not_replace_the_next_days_close():
    d = fixture()
    feed(d)
    rows = [("usd", DAY, 1300000)]
    assert v.add_closes(d, rows, NOW) == 1
    assert v.add_closes(d, rows, NOW) == 0
    feed(d, "2025-01-07T08:20", "16000")
    assert len(d["balances"]) == 2 and d["balances"][0]["amount"] == "16000.00"
    for source, amount in [(v.POSITIONS, "11000"), (v.STATEMENT, "12000")]:
        d["balances"].append(dict(account_id="usd", source=source, amount=amount, date=DAY, recorded_at="1"))
        expected = "13000.00" if source == v.POSITIONS else "12000.00"
        s = model.summary(d, DAY, DAY, "USD")
        assert s["net_worth"] == expected
        assert model.worth_history(d, DAY, DAY, s["accounts"])[0]["value"] == expected
        series = worth_backfill._samples(d["accounts"][0], [date.fromisoformat(DAY)], d["balances"], [], [])
        assert series[DAY]["value"] == expected
    feed(d, "2025-01-08T07:30")
    assert model.summary(d, DAY, "2025-01-08", "USD")["net_worth"] == "12000.00"
    feed(d, "2025-01-08T22:00")
    assert model.summary(d, DAY, "2025-01-08", "USD")["net_worth"] == "15000.00"


def test_batch_conflict_is_atomic_and_manual_label_cannot_impersonate_statement():
    d = fixture()
    with pytest.raises(ValueError):
        v.add_closes(d, [("usd", DAY, 1), ("usd", DAY, 2)], NOW)
    assert not d["balances"]
    feed(d)
    item = dict(account_id="usd", source_type="schwab_pdf", statement=dict(end=DAY, closing="11000.00"))
    assert not import_batches.balance_conflict(d, item)
    assert import_batches.balance_conflict(d, dict(item, source_type="schwab_checking_pdf"))
    d["balances"].append(dict(account_id="usd", date=DAY, source=v.STATEMENT, manual=True, amount="9"))
    assert v.source(d["balances"][-1]) is None
    assert import_batches.balance_conflict(d, item)


def test_comparisons_ignore_intraday_mismatches_and_missing_dates():
    d = fixture()
    feed(d)
    v.add_closes(d, [("usd", DAY, 1020000)], NOW)
    assert not v.differences(d, DAY)
    v.add_closes(d, [("usd", "2025-01-06", 1500000)], NOW)
    assert not v.differences(d, DAY)
    feed(d, "2025-01-07T14:30")
    assert not v.differences(d, DAY)
    feed(d, "2025-01-07T21:00")
    assert v.differences(d, DAY)[0]["date"] == DAY
    d["accounts"][0]["hidden"] = True
    assert not v.differences(d, DAY)


@pytest.mark.parametrize("value,delta,alerts", [(10000,100,1),(10000,99,0),(50000,499,0),(0,100,1)])
def test_materiality_and_review_api(api, value, delta, alerts):
    app, _, req, _ = api
    def seed(d):
        d["accounts"] = fixture()["accounts"]
        v.add_closes(d, [("usd", "2025-01-06", value*100)], NOW)
        feed(d, amount=str(value+delta))
    vault = app.extensions["vault"]
    vault.mutate(0,seed)
    url = "/api/summary?start=2025-01-01&end=" + DAY
    issues = req(url).json["balance_differences"]
    assert len(issues) == alerts
    if alerts:
        assert issues[0]["date"] == "2025-01-06"
        path = "/api/balance-reviews/" + issues[0]["id"]
        before = vault.read()["balances"]
        assert req(path, "POST", {}).status_code == 200
        assert vault.read()["balances"] == before
        assert req(url).json["balance_differences"][0]["reviewed"]
        assert req(path, "POST", {}).status_code == 400
        vault.mutate(2, lambda d: feed(d, "2025-01-07T08:00", "30000"))
        assert not req(url).json["balance_differences"][0]["reviewed"]


def test_history_reconciles_performance_without_losing_feed_or_masking_revisions():
    d = fixture()
    v.add_closes(d, [("usd", DAY, 1250000)], NOW)
    feed(d, "2025-01-08T07:30", "12000")
    original = [dict(b) for b in d["balances"]]

    def check(amount):
        s = model.summary(d, DAY, DAY, "USD")
        assert s["net_worth"] == amount
        assert model.worth_history(d, DAY, DAY, s["accounts"])[0]["value"] == amount
        samples = worth_backfill._samples(d["accounts"][0], [date.fromisoformat(DAY)], d["balances"], [], [])
        assert samples[DAY]["value"] == amount

    check("12000.00")
    token = v.differences(d, DAY)[0]["id"]
    with pytest.raises(ValueError):
        v.reconcile_history(d, token, DAY)
    d["balances"].append(dict(id="pdf", account_id="usd", date=DAY, source=v.STATEMENT, amount="12001"))
    check("12001.00")
    readings = [("usd", DAY, 1200000)]
    assert v.add_history(d, readings, NOW) == 1
    assert v.add_history(d, readings, NOW) == 0
    with pytest.raises(ValueError):
        v.add_history(d, [("usd", DAY, 1234000)], NOW)
    check("12000.00")
    assert d["balances"][:2] == original
    issue, = v.differences(d, DAY)
    assert issue["source"] == v.HISTORY and issue["difference"] == "500.00"
    v.reconcile_history(d, issue["id"], DAY)
    v.reconcile_history(d, issue["id"], DAY)
    assert len(d["balance_reviews"]) == 1
    assert v.differences(d, DAY)[0]["reconciled"]
    feed(d, "2025-01-08T08:30", "15000")
    open_issue, = [r for r in v.differences(d, DAY) if not r["reviewed"]]
    assert open_issue["origin"] == "SimpleFIN" and not open_issue["reconciled"]
    check("12000.00")


def test_projection_only_affects_timed_investment_feeds():
    d = fixture()
    feed(d, "2025-01-08T01:00")
    b = d["balances"][0]
    assert next(v.report_rows(d["accounts"], [b]))["date"] == DAY
    assert next(v.report_rows([dict(d["accounts"][0], bank_type="checking")], [b])) == b
    assert b["date"] == "2025-01-08"
    b.pop("provider_timestamp")
    assert next(v.report_rows(d["accounts"], [b])) == b
    assert v.source(dict(manual=True, source=v.HISTORY)) is None
