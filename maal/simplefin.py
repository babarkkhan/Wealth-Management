"""Bounded, read-only SimpleFIN collection, using the application's sole vault writer."""
import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import secrets
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import unquote, urlencode, urlsplit

from . import model as m
from .vault import Conflict, Vault
from .duplicates import Index
from . import classification, duplicates, portfolios

HOSTS = {"bridge.simplefin.org", "beta-bridge.simplefin.org"}
MAX_RESPONSE = 4 * 1024 * 1024
COOLDOWN = 3600
DAY = 86400
SYNC_INTERVAL = 2 * 3600
MAX_DAILY_FETCHES = 20
FETCH_DAYS = 45
RANGE_ADVISORY = "Requested date range exceeds recommended range of 45 days. In the future, this may be capped."


def range_advisory(message):
    return isinstance(message, str) and " ".join(message.split()).rstrip(".") == RANGE_ADVISORY.rstrip(".")


class FeedError(ValueError):
    pass


def endpoint(url, claim=False):
    """Accept only the official Bridge, never arbitrary token URLs or redirects."""
    try:
        if not isinstance(url, str) or len(url) > 4096 or re.search(r"[\x00-\x20\x7f\\]", url):
            raise ValueError()
        p = urlsplit(url)
        if p.scheme != "https" or p.hostname not in HOSTS or p.port not in (None, 443) or p.query or p.fragment:
            raise ValueError()
        if claim:
            if p.username is not None or not re.fullmatch(r"/simplefin/claim/[A-Za-z0-9_-]+", p.path):
                raise ValueError()
        elif p.path.rstrip("/") != "/simplefin" or not p.username or not p.password:
            raise ValueError()
        return p
    except (ValueError, TypeError):
        raise FeedError("Use a fresh Setup Token from the official SimpleFIN Bridge.") from None


class PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        # Pin a public resolved address for the connection; verify TLS against the hostname.
        addresses = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise FeedError("SimpleFIN resolved to an unexpected network address.")
        last = None
        for family, kind, proto, _, address in addresses[:4]:
            sock = socket.socket(family, kind, proto)
            sock.settimeout(self.timeout)
            try:
                sock.connect(address)
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                return
            except OSError as exc:
                last = exc
                sock.close()
        raise last or OSError("Connection failed")


def request_bridge(url, *, claim=False, query=None):
    p = endpoint(url, claim)
    headers = {"Accept": "text/plain" if claim else "application/json", "User-Agent": "Maal/1 SimpleFIN"}
    if not claim:
        credentials = (unquote(p.username) + ":" + unquote(p.password)).encode()
        headers["Authorization"] = "Basic " + base64.b64encode(credentials).decode()
    path = p.path.rstrip("/") + ("" if claim else "/accounts?" + urlencode(query or {}))
    connection = PublicHTTPS(p.hostname, timeout=15, context=ssl.create_default_context())
    try:
        connection.request("POST" if claim else "GET", path, body=b"" if claim else None, headers=headers)
        response = connection.getresponse()
        if response.status == 403:
            raise FeedError("SimpleFIN refused access. Revoke this app token in SimpleFIN and create a fresh Setup Token.")
        if response.status != 200:
            raise FeedError("SimpleFIN is unavailable or returned an unexpected response. Try again later.")
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise FeedError("SimpleFIN returned too much data. Review the connected accounts before retrying.")
        return raw.decode("utf-8")
    except FeedError:
        raise
    except (OSError, http.client.HTTPException, UnicodeError):
        raise FeedError("Could not reach SimpleFIN securely. Try again later; a claimed Setup Token may need replacing.") from None
    finally:
        connection.close()


def identity(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def stamp(value):
    if type(value) not in (int, float) or not 0 < value < 4102444800:
        raise FeedError("SimpleFIN returned an invalid date; nothing from this fetch was imported.")
    return datetime.fromtimestamp(value, timezone.utc).date().isoformat()


def bank_times(transaction):
    """Store source timestamps in UTC; never infer occurrence from posting."""
    def iso(value):
        stamp(value)  # Same bounded numeric validation as required posting dates.
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    result = {'posted_at': iso(transaction['posted'])}
    try:
        result['occurred_at'] = iso(transaction.get('transacted_at'))
    except FeedError:
        pass  # Missing/invalid optional metadata must not block financial records.
    return result


def clean_message(value):
    # Display provider errors as plain text, without reflecting URLs or credentials.
    value = re.sub(r"https?://\S+", "[provider link omitted]", str(value))
    return re.sub(r"[\x00-\x1f\x7f]", " ", value)[:300]


def bank_details(transaction):
    """Retain optional provider text without changing descriptions or matching rules."""
    extra = transaction.get("extra")
    extra = extra if isinstance(extra, dict) else {}
    details = {}
    for name in ("payee", "memo"):
        value = transaction[name] if name in transaction else extra.get(name)
        if isinstance(value, str):
            details["bank_" + name] = re.sub(r"[\x00-\x1f\x7f]", " ", value).strip()[:2000]
    return details


def normalize(raw, warnings=None):
    """Validate the whole response before changing any ledger or queue records."""
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError()
        errors = []
        for field in ("errlist", "errors"):
            entries = data.get(field, [])
            if not isinstance(entries, list):
                raise ValueError()
            for entry in entries:
                message = entry.get("msg", "Bank connection error") if isinstance(entry, dict) else entry
                code = entry.get("code", "") if isinstance(entry, dict) else ""
                # Only this observed advisory is non-fatal. Keep bank/auth/partial-data
                # errors fatal, including when both old and new error fields exist.
                if range_advisory(message) and not str(code).startswith(("act.", "con.")) and code != "gen.auth":
                    if warnings is not None and RANGE_ADVISORY not in warnings:
                        warnings.append(RANGE_ADVISORY)
                else:
                    errors.append(entry)
        if errors:
            messages = [clean_message(e.get("msg", "Bank connection error") if isinstance(e, dict) else e) for e in errors[:5]]
            raise FeedError("SimpleFIN reported: " + "; ".join(messages) + ". Previous data retained; check SimpleFIN.")
        sources = data.get("accounts")
        if not isinstance(sources, list) or len(sources) > 100:
            raise ValueError()
        connections = {c["conn_id"]: c for c in data.get("connections", [])}
        result, seen, count = [], set(), 0
        for a in sources:
            aid = m.text(a["id"], 500)
            cid = m.text(a.get("conn_id") or a.get("org", {}).get("id") or "v1", 500)
            key = identity(cid, aid)
            if key in seen:
                raise ValueError()
            seen.add(key)
            connection = connections.get(cid, {})
            item = {"key": key, "name": m.text(a["name"]), "currency": m.text(a["currency"], 200),
                    "institution": m.text(connection.get("name") or a.get("org", {}).get("name") or "SimpleFIN"),
                    "balance": m.money(a["balance"]), "balance_date": stamp(a["balance-date"]),
                    "balance_timestamp": a["balance-date"], "transactions": []}
            if 'holdings' in a:
                item['holdings'] = portfolios.normalize(a['holdings'])
            txids = set()
            for t in a.get("transactions", []):
                count += 1
                if count > 10000:
                    raise FeedError("More than 10,000 transactions returned. Reduce connected accounts or use CSV batches.")
                if t.get("pending") is True:
                    continue  # Only posted transactions enter this first connector's review queue.
                tid = identity(key, m.text(t["id"], 500))
                if tid in txids:
                    raise ValueError()
                txids.add(tid)
                item["transactions"].append({"source_id": tid, "source_account": key,
                    "date": stamp(t["posted"]), "amount": m.money(t["amount"]),
                    "description": m.text(t["description"], 500), **bank_details(t), **bank_times(t)})
            result.append(item)
        return result
    except FeedError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        raise FeedError("SimpleFIN returned unsupported or incomplete data. Previous data retained.") from None


def metadata(data):
    return data.setdefault("_simplefin", {"accounts": [], "mapping": {}, "queue": {}, "ignored": {}})


def signature(tx):
    return identity(tx["date"], tx["amount"], tx["description"])


def save_balance(data, remote, mapping):
    account = m.account(data, mapping["account_id"])
    amount = m.money(Decimal(remote["balance"]) * mapping["balance_sign"])
    if account["type"] == "liability" and Decimal(amount) < 0:
        raise FeedError("A linked debt balance became negative. Check the balance sign in Bank connections before syncing.")
    source_id = identity(remote["key"], remote["balance_date"])
    old = next((b for b in data["balances"] if b.get("simplefin_id") == source_id), None)
    if old and (old.get("provider_timestamp", 0) > remote["balance_timestamp"] or
                (old.get("provider_timestamp", 0) == remote["balance_timestamp"] and old["amount"] == amount)):
        return
    row = {"id": old["id"] if old else m.uid(), "account_id": account["id"], "date": remote["balance_date"],
           "amount": amount, "source": "SimpleFIN balance", "recorded_at": datetime.now(timezone.utc).isoformat(),
           "simplefin_id": source_id, "provider_timestamp": remote["balance_timestamp"]}
    if old:
        old.update(row)
    else:
        data["balances"].append(row)


def ingest(data, accounts, now):
    sf = metadata(data)
    existing = {sid: t for t in data['transactions'] for sid in duplicates.bank_ids(t)}
    for remote in accounts:
        mapping = sf["mapping"].get(remote["key"])
        if mapping:
            local = m.account(data, mapping["account_id"])
            if local["currency"] != remote["currency"]:
                raise FeedError("A connected account changed currency. Check its mapping before syncing.")
            save_balance(data, remote, mapping)
            portfolios.save(sf, local, remote, now)
        for tx in remote["transactions"]:
            tid = tx["source_id"]
            old = existing.get(tid)
            if old:
                entries = duplicates.sources(old)
                origin = next(s for s in entries if s['kind']=='bank' and s['id']==tid)
                previous = origin.get('latest', origin.get('snapshot', old))
                # Provider corrections to money/date require another classification review.
                financial_change = m.money(previous['amount']) != m.money(tx['amount']) or previous['date'] != tx['date']
                if financial_change:
                    if old.get('post_date'):
                        old['post_date'] = tx['date']
                    old["previous_classification"] = {k: old[k] for k in ("kind", "category")}
                    old.update(kind="unresolved", reviewed=False, source_changed=True)
                # A linked statement may use a different posting date. An unchanged
                # bank alias must not rewrite that deliberate canonical choice.
                if financial_change or len(entries)==1:
                    old.update({k: tx[k] for k in ("date", "amount", "description")})
                    old.update({k: tx[k] for k in ("bank_payee", "bank_memo") if k in tx})
                latest = duplicates.snapshot(tx)
                # Some responses omit optional times; keep previously supplied evidence.
                for field in ('occurred_at', 'posted_at'):
                    if field not in latest and field in previous:
                        latest[field] = previous[field]
                origin['latest'] = latest
                duplicates.set_sources(old, entries)
                continue
            if sf["ignored"].get(tid) == signature(tx):
                continue
            if tid in sf['ignored']:
                tx = dict(tx, source_issue='Previously skipped bank record changed')
            sf["queue"][tid] = tx
    if len(sf["queue"]) > 10000:
        raise FeedError("Review the queued bank transactions before fetching more; the 10,000-row queue limit was reached.")
    sf["accounts"] = [{k: v for k, v in a.items() if k not in ("transactions", "holdings")} for a in accounts]
    if sf.get('automatic', False):
        process_queue(data)
    sf.update(last_success=now, last_error="")
    m.audit(data, "simplefin_fetched", str(sum(len(a["transactions"]) for a in accounts)))


class Connector:
    def __init__(self, vault, transport=request_bridge, clock=time.time):
        self.vault, self.transport, self.clock = vault, transport, clock
        # Separate encrypted file: credential never appears in state or ordinary vault downloads.
        self.secrets = Vault(vault.path.with_name("simplefin.enc"),
                             hmac.digest(vault.key, b"maal-simplefin-v1", "sha256"), vault.minimum_free)
        self.lock = threading.Lock()

    def access_url(self):
        return self.secrets.read().get("access_url", "")

    def status(self, data=None):
        sf = (data or self.vault.read()).get("_simplefin", {})
        return {"connected": bool(self.access_url()), "last_attempt": sf.get("last_attempt"),
                "last_success": sf.get("last_success"), "last_error": sf.get("last_error", ""),
                "last_warning": sf.get("last_warning", ""),
                "automatic": sf.get("automatic", False),
                "unmapped": sum(t["source_account"] not in sf.get("mapping", {}) for t in sf.get("queue", {}).values()),
                "accounts": sf.get("accounts", []), "mapping": sf.get("mapping", {}),
                "queued": len(sf.get("queue", {})), "ignored": len(sf.get("ignored", {})),
                "history_gap": bool(sf.get("history_gap")), "sync_interval_seconds": SYNC_INTERVAL,
                "next_auto_fetch": sf.get("next_auto_fetch", sf.get("last_attempt", 0) + SYNC_INTERVAL)}

    def connect(self, token, revision):
        if not isinstance(token, str) or not 1 <= len(token.strip()) <= 6000:
            raise FeedError("Paste the Setup Token generated by SimpleFIN.")
        try:
            url = base64.b64decode(token.strip(), validate=True).decode("utf-8")
        except (ValueError, UnicodeError):
            raise FeedError("The Setup Token is not valid. Copy it again from SimpleFIN.") from None
        endpoint(url, claim=True)
        if not self.lock.acquire(blocking=False):
            raise FeedError("A bank connection operation is already running. Try again shortly.")
        try:
            with self.vault.lock:
                if self.vault.report_snapshot()["revision"] != revision:
                    raise Conflict("Records changed. Refresh before connecting.")
                if self.access_url():
                    raise FeedError("Disconnect the current app token before replacing it.")
                # Check disk/write access before consuming the one-use token.
                self.secrets.backup()
                access = self.transport(url, claim=True).strip()
                endpoint(access)
                self.secrets.mutate(self.secrets.read()["revision"], lambda d: d.update(access_url=access))
                try:
                    self.vault.mutate(revision, lambda d: metadata(d).update(last_attempt=0, last_error=""))
                except (ValueError, OSError):
                    raise FeedError("The connection credential was saved, but its status could not be saved. Refresh and check storage before fetching.") from None
        finally:
            self.lock.release()

    def disconnect(self, revision):
        if not self.lock.acquire(blocking=False):
            raise FeedError("A bank connection operation is already running. Try again shortly.")
        try:
            with self.vault.lock:
                if self.vault.report_snapshot()["revision"] != revision:
                    raise Conflict("Records changed. Refresh before disconnecting.")
                self.secrets.mutate(self.secrets.read()["revision"], lambda d: d.pop("access_url", None))
                self.vault.mutate(revision, lambda d: m.audit(d, "simplefin_disconnected", "app"))
        finally:
            self.lock.release()

    def sync(self, revision=None):
        if not self.lock.acquire(blocking=False):
            raise FeedError("A bank connection operation is already running. Try again shortly.")
        try:
            with self.vault.lock:
                data = self.vault.report_snapshot()
                if revision is not None and revision != data["revision"]:
                    raise Conflict("Records changed. Refresh before fetching.")
                access = self.access_url()
                if not access:
                    raise FeedError("Connect SimpleFIN first.")
                now = int(self.clock())
                sf = data.get("_simplefin", {})
                legacy_retry = (sf.get("last_request_days", 89) > FETCH_DAYS and
                                sf.get("last_error") == "SimpleFIN reported: " + RANGE_ADVISORY +
                                ". Previous data retained; check SimpleFIN.")
                attempts = [stamp for stamp in sf.get("fetch_attempts", []) if stamp > now - DAY]
                if len(attempts) >= MAX_DAILY_FETCHES:
                    raise FeedError("The daily fetch allowance is used. Automatic fetching will resume when capacity is available.")
                due = sf.get("next_auto_fetch", sf.get("last_attempt", 0) + SYNC_INTERVAL)
                if not legacy_retry and ((revision is not None and now - sf.get("last_attempt", 0) < COOLDOWN) or
                                         (revision is None and now < due)):
                    raise FeedError("Please wait before fetching again. Manual fetches are limited to once every hour.")
                def attempt(d):
                    state = metadata(d)
                    state["history_gap"] = state.get("history_gap", False) or bool(state.get("last_success") and now-state["last_success"] > FETCH_DAYS*DAY)
                    state["last_attempt"] = now
                    state["last_request_days"] = FETCH_DAYS
                    # Count failures as requests too; persist before sending and survive restarts.
                    state["fetch_attempts"] = attempts + [now]
                    state["next_auto_fetch"] = now + SYNC_INTERVAL + secrets.randbelow(540) + 60
                self.vault.mutate(data["revision"], attempt)
            try:
                payload = self.transport(access, query={"version": 2, "start-date": now-FETCH_DAYS*DAY, "end-date": now})
                warnings = []
                accounts = normalize(payload, warnings)
                with self.vault.lock:
                    def save(d):
                        ingest(d, accounts, now)
                        metadata(d)["last_warning"] = "; ".join(warnings)
                    self.vault.mutate(self.vault.report_snapshot()["revision"], save)
            except (ValueError, OSError) as exc:
                message = str(exc) if isinstance(exc, FeedError) else "The fetched data could not be saved. Check storage and try again."
                with self.vault.lock:
                    self.vault.mutate(self.vault.report_snapshot()["revision"], lambda d: metadata(d).update(last_error=message))
                raise FeedError(message) from None
        finally:
            self.lock.release()

    def start(self):
        stop = threading.Event()
        def run():
            while not stop.wait(60):
                try:
                    sf = self.vault.report_snapshot().get("_simplefin", {})
                    if self.access_url() and self.clock() >= sf.get("next_auto_fetch", sf.get("last_attempt", 0) + SYNC_INTERVAL):
                        self.sync()
                except Exception:
                    # Specific fetch errors are stored for the owner. Never log remote bodies/secrets.
                    pass
        threading.Thread(target=run, name="simplefin-sync", daemon=True).start()
        return stop


def map_account(data, values):
    sf = metadata(data)
    remote = next((a for a in sf["accounts"] if a["key"] == values.get("key")), None)
    if not remote:
        raise ValueError("Fetch accounts before mapping them.")
    local = m.account(data, values.get("account_id"))
    if local["currency"] != remote["currency"]:
        raise ValueError("The feed and destination must have the same native currency.")
    old = sf["mapping"].get(remote["key"])
    if old and old["account_id"] != local["id"]:
        raise ValueError("This feed is already mapped. Remapping requires an administrator's reconciliation.")
    if any(k != remote["key"] and v["account_id"] == local["id"] for k, v in sf["mapping"].items()):
        raise ValueError("Another feed is already mapped to that account.")
    sign = values.get("balance_sign")
    if type(sign) is not int or sign not in (1, -1):
        raise ValueError("Choose how to interpret the balance sign.")
    if local["type"] == "asset" and sign != 1:
        raise ValueError("Asset balances must retain the provider's sign.")
    if 'bank_type' in values:
        bank_type = m.choice(values['bank_type'], ('checking', 'savings', 'debit', 'credit', 'brokerage', 'ira'))
        expected = 'liability' if bank_type == 'credit' else 'asset'
        if local['type'] != expected:
            raise ValueError('This bank type does not match the destination: credit cards need a liability; other bank types need an asset.')
        local['bank_type'] = bank_type
    sf["mapping"][remote["key"]] = {"account_id": local["id"], "balance_sign": sign}
    save_balance(data, remote, sf["mapping"][remote["key"]])
    if sf.get('automatic', False):
        process_queue(data)
    m.audit(data, "simplefin_account_mapped", local["id"])


def queue_rows(data):
    sf = metadata(data)
    existing = Index(data['transactions'], bank_postings=True)
    rows = []
    reserved = {}
    for tx in sorted(sf["queue"].values(), key=lambda t: (t["date"], t["source_id"]), reverse=True):
        mapping = sf["mapping"].get(tx["source_account"])
        if not mapping:
            continue
        aid = mapping["account_id"]
        row = {**tx, 'account_id': aid}
        # Reserve only one overlap per ledger posting within the same provider account.
        used = reserved.setdefault(tx['source_account'], set())
        matches = existing.matches(row, reserved=used)
        if matches and matches[0]['id'] and not row.get('source_issue'):
            used.add(matches[0]['id'])
        duplicate = bool(matches)
        rows.append({**row, 'possible_duplicate': duplicate, 'duplicate_candidates': matches,
                     'issue': row.get('source_issue') or ('Possible duplicate: matching amount, merchant and posting or purchase date' if duplicate else 'Awaiting automatic processing')})
        existing.add(row)
    return rows


def review_queue(data, values):
    ids = values.get("ids")
    if not isinstance(ids, list) or not 1 <= len(ids) <= 500 or any(not isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Select between 1 and 500 different transactions.")
    action = m.choice(values.get("action"), ("import", "dismiss", "link"))
    sf = metadata(data)
    rows = {t["source_id"]: t for t in queue_rows(data)}
    if any(i not in rows for i in ids):
        raise Conflict("The review queue changed. Open it again.")
    if action == "import" and len(data["transactions"]) + len(ids) > 50000:
        raise ValueError("50,000 transaction limit reached.")
    if action == "dismiss" and len(sf["ignored"]) + len(ids) > 50000:
        raise ValueError("Dismissed-row limit reached. Review retention before continuing.")
    for tid in ids:
        row = rows[tid]
        if action == "import":
            if row['possible_duplicate'] and values.get('allow_duplicates') is not True:
                raise ValueError('Confirm that selected possible duplicates are separate transactions before importing them.')
            tx = classification.apply(data, m.transaction(row, data))
            duplicates.set_sources(tx, [dict(kind='bank', id=tid, account=row['source_account'], snapshot=duplicates.snapshot(row))])
            tx.update({k: row[k] for k in ("bank_payee", "bank_memo") if k in row})
            data["transactions"].append(tx)
        elif action == 'link':
            links = values.get('links', {})
            if not isinstance(links, dict):
                raise ValueError('Choose a matching ledger entry for each linked source.')
            duplicates.link(data,row,links.get(tid),dict(kind='bank',id=tid,account=row['source_account']))
        else:
            sf["ignored"][tid] = signature(row)
        sf["queue"].pop(tid)
    m.audit(data, "simplefin_" + action, str(len(ids)))
    return len(ids)


def process_queue(data):
    """Auto-save mapped new rows, holding ambiguous overlaps outside the ledger."""
    sf = metadata(data)
    count = 0
    for candidate in queue_rows(data):
        if candidate.get('source_issue') or candidate['possible_duplicate']:
            continue
        tid = candidate['source_id']
        source = sf['queue'][tid]
        row = dict(source, account_id=candidate['account_id'])
        if len(data['transactions']) >= 50000:
            raise FeedError('Transaction limit reached; automatic bank updates could not be saved.')
        tx = classification.apply(data, m.transaction(row, data))
        duplicates.set_sources(tx, [dict(kind='bank', id=tid, account=source['source_account'], snapshot=duplicates.snapshot(source))])
        tx['automatic_import'] = True
        tx.update({k: source[k] for k in ('bank_payee', 'bank_memo') if k in source})
        data['transactions'].append(tx)
        del sf['queue'][tid]
        count += 1
    if count:
        m.audit(data, 'simplefin_auto_imported', str(count))
    return count


def enable_automatic(data):
    metadata(data)['automatic'] = True
    count = process_queue(data)
    m.audit(data, 'simplefin_automatic_enabled', str(count))
    return count
