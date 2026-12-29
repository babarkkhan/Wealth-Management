import csv
import gzip
import hmac
import io
import json
import re
import secrets
import threading
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from flask import redirect, Flask, jsonify, request, send_file, session
from werkzeug.exceptions import HTTPException

from . import ai, model as m, portfolios, quotes, worth_backfill, valuations
from .vault import Conflict, Vault
from .simplefin import Connector, map_account, queue_rows, review_queue
from . import hsbc_pdf, file_import, file_accounts, import_batches, classification, categories, grouped_review
from .simplefin import enable_automatic
from . import ownership, features, planning, duplicates, sab_sms, sms_api, catalog_migration, allocation, metals


def create_app(config=None):
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    config = config or {}
    mode = config.get("MODE", "production")
    if mode not in ("local", "production", "test"):
        raise RuntimeError("Invalid launch mode")
    demo = False
    data_dir = Path(config.get("DATA_DIR", ""))
    if not config.get("DATA_DIR"):
        raise RuntimeError("Choose a data directory outside the source checkout.")
    key_file = config.get("KEY_FILE", None)
    key = config.get("KEY")
    if key is None:
        if not key_file:
            raise RuntimeError("Supply a protected 32-byte key file.")
        key = Path(key_file).read_bytes()
    origin = config.get("ORIGIN", "")
    proxy_secret = config.get("PROXY_SECRET", "")
    owner = config.get("OWNER", "").lower()
    parsed = urlsplit(origin)
    if mode == "production" and (
        len(proxy_secret) < 32 or not proxy_secret.isascii() or not re.fullmatch(r"[^@\s]+@[^@\s]+", owner)
        or not parsed.hostname or parsed.username is not None or origin != "https://" + parsed.netloc
    ):
        raise RuntimeError("Proxy mode requires MAAL_WEB_OWNER, an HTTPS MAAL_WEB_ORIGIN without a path, and a strong MAAL_WEB_SECRET.")
    if mode == "local":
        if (not config.get("PASSWORD_HASH") or not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+", origin)):
            raise RuntimeError("Local mode needs a loopback origin and a login password.")
        from . import login
        login.register(app, origin, config["PASSWORD_HASH"])
    release = Path(__file__).resolve().parents[1].name
    build = release[:8] if re.fullmatch(r"[a-f0-9]{40}", release) else "local"
    app_version = f"Community / {build}"
    app.config.update(SECRET_KEY=secrets.token_bytes(32),
                      MAX_CONTENT_LENGTH=3 * 1024 * 1024, SESSION_COOKIE_NAME="__Host-maal_session" if mode == "production" else "maal_session",
                      SESSION_COOKIE_SECURE=mode == "production", SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=3600,
                      TESTING=mode == "test")
    vault = Vault(data_dir / "maal.enc", key, config.get("MINIMUM_FREE", 512 * 1024 * 1024))
    app.extensions["vault"] = vault
    connector = Connector(vault, **config.get("SIMPLEFIN_TEST_OPTIONS", {})) if mode == "test" else Connector(vault)
    app.extensions["simplefin"] = connector
    assistant = ai.Assistant(vault)
    app.extensions["ai"] = assistant
    # Single-owner process. Cache just the latest compressed browser payload.
    # No cookies, headers or per-session tokens are retained in this cache.
    state_cache = None
    previews = {}
    preview_lock = threading.Lock()
    view_epoch = secrets.token_hex(8)  # Invalidate open tabs after a restart or restore.

    @app.before_request
    def guard():
        if request.path == "/healthz":
            return None
        if request.host != urlsplit(origin).netloc:
            return jsonify(error="Unrecognized host."), 400
        # Installation services need these generic branding files without a login.
        # Exact paths only: pages, scripts, APIs and financial data remain protected.
        if request.method in ("GET", "HEAD") and request.path in {
            "/app.webmanifest", "/static/app-icon-192.png",
            "/static/app-icon-512.png", "/static/apple-touch-icon.png",
        }:
            return None
        if mode == "local":
            if request.remote_addr not in ("127.0.0.1", "::1"):
                return jsonify(error="Use loopback."), 403
            if request.endpoint == "login" or request.path == "/static/login.css":
                return None
            if not session.get("authenticated"):
                if request.path == "/" and request.method == "GET":
                    return redirect("/login")
                return jsonify(error="Sign in again."), 401
        else:
            supplied = request.headers.get("X-Maal-Proxy-Key", "")
            if not supplied.isascii() or not hmac.compare_digest(supplied, proxy_secret):
                return jsonify(error="Authentication required."), 401
            if request.path == "/api/sms/receive" and request.method == "POST":
                return None  # Only this route authenticates with the paired phone HMAC.
            email = request.headers.get("X-Auth-Request-Email", "").strip().lower()
            if email != owner:
                return jsonify(error="This account does not have access to Maal."), 403
        # Parallel script/stylesheet requests must never issue a competing
        # session cookie or extend the session independently of the app.
        if request.endpoint == "static":
            return None
        session.permanent = True
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.headers.get("Origin") != origin:
                return jsonify(error="Invalid request origin."), 403
            token = request.headers.get("X-CSRF-Token", "")
            if not token.isascii() or not hmac.compare_digest(token, session["csrf"]):
                return jsonify(error="Session expired. Refresh this page."), 403
            if not request.is_json:
                return jsonify(error="JSON body required."), 415

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if request.endpoint == "state" and response.status_code == 200:
            response.headers["X-Maal-Release"] = app_version
        # Local sign-in uses a form POST. Preserve its same-origin Origin header.
        response.headers["Referrer-Policy"] = "same-origin" if request.endpoint == "login" else "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        return response

    @app.errorhandler(ValueError)
    def invalid(exc):
        return jsonify(error=str(exc)), 409 if isinstance(exc, Conflict) else 400

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return jsonify(error=exc.description), exc.code

    @app.errorhandler(Exception)
    def unexpected(exc):
        # Log only the error class, never request bodies or financial records.
        app.logger.error("Request failed: %s", type(exc).__name__)
        return jsonify(error="The operation could not be completed. No partial edit was saved."), 500

    def body():
        value = request.get_json()
        if not isinstance(value, dict):
            raise ValueError("Expected an object.")
        return value

    def mutate(fn):
        try:
            revision = int(request.headers.get("If-Match", ""))
        except ValueError:
            raise ValueError("Refresh the page before editing.") from None
        result = vault.mutate(revision, fn)
        return jsonify(result=result, revision=revision + 1)

    market = app.extensions['quotes'] = quotes.Quotes(vault)

    @app.post('/api/quotes/settings')
    def quote_settings():
        if demo:
            raise ValueError('Market data is unavailable in demo mode.')
        return jsonify(market.configure(body()))

    @app.post('/api/quotes/latest')
    def quote_latest():
        if demo:
            raise ValueError('Market data is unavailable in demo mode.')
        scope = m.choice(body().get('scope','household'), ownership.SCOPES)
        return jsonify(market.read(portfolios.quote_symbols(vault.report_snapshot(),scope)))

    prices = app.extensions['metals'] = metals.Prices(vault)

    @app.post('/api/metals/settings')
    def metal_settings():
        if demo:
            raise ValueError('Price updates are unavailable in demo mode.')
        values = body()
        return mutate(lambda data: metals.configure(data, values))

    @app.post('/api/metals/refresh')
    def refresh_metals():
        if demo:
            raise ValueError('Price updates are unavailable in demo mode.')
        body()
        revision = int(request.headers.get('If-Match', '-1'))
        success = prices.update(revision)
        return jsonify(result=success, revision=revision + 1)

    sms_api.register(app, vault, mutate, body, demo)
    assistant.register(app, mutate, body, demo)
    from . import receipts
    receipts.register(app, vault, mutate, body, demo, origin)

    @app.post('/api/categories/migration/preview')
    def category_migration_preview():
        return jsonify(catalog_migration.plan(vault.read(), body()))

    @app.post('/api/categories/migration/apply')
    def category_migration_apply():
        values = body()
        return mutate(lambda data: catalog_migration.apply(data, values))

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/app.webmanifest")
    def app_manifest():
        response = app.send_static_file("app.webmanifest")
        response.mimetype = "application/manifest+json"
        return response

    def view_response(payload, *, include_csrf=False):
        # The browser opts in. Keep the per-session token out of compressed data.
        compact = request.headers.get("X-Maal-View") == "1"
        if include_csrf and not compact:
            payload["csrf"] = session["csrf"]
        response = jsonify(payload)
        if include_csrf and compact:
            response.headers["X-CSRF-Token"] = session["csrf"]
        if compact and response.content_length > 4096 and request.accept_encodings["gzip"] > 0:
            response.set_data(gzip.compress(response.get_data(), compresslevel=1))
            response.headers["Content-Encoding"] = "gzip"
        response.vary.update(("Accept-Encoding", "X-Maal-View"))
        return response

    @app.get("/api/state")
    def state():
        nonlocal state_cache
        data = vault.report_snapshot()
        connection = connector.status(data)
        ai_status = assistant.status(data.pop('_ai', {}))
        as_of = m.today()
        quotes_status = market.status()
        version = f"{view_epoch}.{quotes_status['version']}.{as_of}.{ai_status['version']}.{data['revision']}.{int(connection['connected'])}"
        if request.args.get("since") == version:
            return view_response(dict(unchanged=True, revision=data["revision"], version=version),
                                 include_csrf=True)
        compact = request.headers.get("X-Maal-View") == "1" and request.accept_encodings["gzip"] > 0
        cached = state_cache
        if compact and cached and cached[0] == version:
            response = app.response_class(cached[1], mimetype="application/json")
            response.headers["Content-Encoding"] = "gzip"
            response.headers["X-CSRF-Token"] = session["csrf"]
            response.vary.update(("Accept-Encoding", "X-Maal-View"))
            return response
        hidden_ids = {a['id'] for a in data['accounts'] if a.get('hidden')}
        sf = data.get('_simplefin', {})
        connection['visible_queued'] = sum(sf.get('mapping', {}).get(t['source_account'], {}).get('account_id') not in hidden_ids
                                           for t in sf.get('queue', {}).values())
        sms = sab_sms.status(data)
        data['portfolios'] = portfolios.views(data)
        data['quotes'] = quotes_status
        data.pop("_tax2026", None)
        data["statement_alerts"] = reconciliation.alerts(data)
        data.pop("statement_controls", None)
        data.pop("benefits", None)
        data.pop("_simplefin", None)
        data['receipt_review_count']=receipts.review_count(data)
        receipt_data=data.pop('_receipts',{})
        data['receipt_lines']={t['id']:link['rows'] for t in data['transactions']
            if t['account_id'] not in hidden_ids and receipts.active(t,link:=receipt_data.get('links',{}).get(t.get('id')))}
        data.pop("_sms", None)
        metal_status = metals.status(data)
        metal_status['items'] = {r['id']: r for r in allocation.inventory(data, as_of, 'USD', 'household')
                                 if r['kind'] in metals.SYMBOLS}
        data.pop('_metals', None)
        response = view_response(dict(**data, metals=metal_status, review_groups=grouped_review.groups(ownership.visible(data)), version=version, demo=demo, owner=owner,
                       simplefin=connection, sms=sms, ai=ai_status,
                       kinds=m.KINDS, categories=m.CATEGORIES, category_groups=categories.GROUPS, category_aliases=categories.ALIASES, currencies=m.CURRENCIES,
                       workspace=features.state(data)), include_csrf=True)

        if compact and response.headers.get("Content-Encoding") == "gzip":
            state_cache = (version, response.get_data())
        return response

    def bank_revision():
        if demo:
            raise ValueError("Real bank connections are disabled in the example workspace.")
        try:
            return int(request.headers.get("If-Match", ""))
        except ValueError:
            raise ValueError("Refresh before changing a bank connection.") from None

    @app.post("/api/simplefin/connect")
    def connect_simplefin():
        v = body()
        connector.connect(v.get("token"), bank_revision())
        return jsonify(connected=True)

    @app.post("/api/simplefin/sync")
    def sync_simplefin():
        body()
        connector.sync(bank_revision())
        return jsonify(status="fetched")

    @app.post("/api/simplefin/disconnect")
    def disconnect_simplefin():
        body()
        connector.disconnect(bank_revision())
        return jsonify(connected=False)

    @app.post("/api/simplefin/map")
    def map_simplefin():
        bank_revision()
        v = body()
        def change(d):
            if 'hidden' in v and type(v['hidden']) is not bool:
                raise ValueError('Choose whether the account is hidden.')
            if v.get('create_account') is True:
                remote = next((a for a in d.get('_simplefin', {}).get('accounts', []) if a['key']==v.get('key')), None)
                if not remote: raise ValueError('Fetch this bank account first.')
                if len(d['accounts']) >= 100: raise ValueError('Account limit reached.')
                a = dict(id=m.uid(), name=m.text(v.get('name', remote['name'])), institution=remote['institution'],
                         owner='Unassigned', type=m.choice(v.get('type'), ('asset','liability')),
                         currency=m.choice(remote['currency'], ('USD',)))
                d['accounts'].append(a); v['account_id']=a['id']
                m.audit(d, 'account_created', a['id'])
            result = map_account(d, v)
            if 'hidden' in v:
                m.account(d, v['account_id'])['hidden'] = v['hidden']
                m.audit(d, 'account_hidden' if v['hidden'] else 'account_shown', v['account_id'])
            return result
        return mutate(change)

    @app.post('/api/simplefin/automatic')
    def automatic_simplefin():
        bank_revision(); body()
        return mutate(enable_automatic)

    @app.post('/api/rules')
    def add_rule():
        v = body()
        return mutate(lambda d: classification.save_rule(d, v))

    @app.post('/api/rules/<rule_id>/delete')
    def delete_rule(rule_id):
        body()
        def change(d):
            d['rules'] = [r for r in d.get('rules', []) if r['id'] != rule_id]
            m.audit(d, 'classification_rule_removed', rule_id)
        return mutate(change)

    @app.get("/api/simplefin/queue")
    def simplefin_queue():
        data = vault.report_snapshot()
        hidden = {a['id'] for a in data['accounts'] if a.get('hidden')}
        rows = [r for r in queue_rows(data) if r['account_id'] not in hidden]
        return jsonify(rows=rows[:500], total=len(rows), revision=data["revision"])

    @app.post("/api/simplefin/review")
    def review_simplefin():
        bank_revision()
        v = body()
        return mutate(lambda d: review_queue(d, v))

    @app.post("/api/balance-reviews/<token>")
    def review_balance(token):
        body()
        def review(data):
            valuations.acknowledge(data, token, m.today())
            m.audit(data, "balance_difference_reviewed", token)
            return token
        return mutate(review)

    @app.get("/api/summary")
    def get_summary():
        scope = request.args.get('scope','household')
        data = ownership.scoped(vault.report_snapshot(), scope)
        start = request.args.get('start',m.today()[:7]+'-01'); end = request.args.get('end',m.today())
        currency = 'USD'  # Reporting is USD-only; original source currencies remain intact.
        # Hidden accounts need management balances, never a second transaction report.
        hidden = [a for a in data['accounts'] if a.get('hidden')]
        visible = ownership.visible(data)
        result = m.summary(visible,start,end,currency)
        result['balance_differences'] = valuations.differences(visible, end)
        management_accounts = result['accounts']
        if hidden:
            extra = m.summary({**data, 'accounts': hidden, 'transactions': []}, start, end, currency)
            by_id = {a['id']: a for a in management_accounts + extra['accounts']}
            management_accounts = [by_id[a['id']] for a in data['accounts']]
        data = visible
        # The dashboard has an independent range. Keep all observation dates in
        # that window, including the prior day, without expanding spending totals.
        trend_start, limit = start, 120
        if request.args.get('trend') == '2y':
            anchor = date.fromisoformat(end)
            year = max(1, anchor.year - 2)
            day = 28 if (anchor.month, anchor.day) == (2, 29) else anchor.day
            trend_start = anchor.replace(year=year, day=day).isoformat()
            limit = 732
        result['worth_history'] = m.worth_history(data, trend_start, end, result['accounts'], limit=limit)
        result['management_accounts'] = management_accounts
        result['allocation_inventory'] = allocation.inventory(data,end,currency,scope)
        allocation.add_metal_totals(result, data, trend_start, end, scope, limit=limit)
        if request.args.get('trend') == '2y':
            result['worth_comparisons'] = worth_backfill.comparisons(data, result, end)
        result.update(scope=scope, revision=data['revision'], planning=planning.report(data,start,end,currency,scope))
        return view_response(result)

    @app.post("/api/accounts")
    def add_account():
        v = body()
        a = {"id": m.uid(), "name": m.text(v.get("name")), "institution": m.text(v.get("institution")),
             "owner": m.text(v.get("owner", "Primary")), "currency": m.choice(v.get("currency", "USD"), m.CURRENCIES),
             "type": m.choice(v.get("type"), ("asset", "liability"))}
        if v.get('bank_type'):
            a['bank_type'] = m.choice(v['bank_type'], m.BANK_TYPES)
            expected = 'liability' if a['bank_type'] == 'credit' else 'asset'
            if a['type'] != expected:
                raise ValueError('Credit cards need a liability account; other bank types need an asset.')
        def change(data):
            if len(data["accounts"]) >= 100:
                raise ValueError("The first version supports up to 100 accounts/assets.")
            data["accounts"].append(a); m.audit(data, "account_created", a["id"])
            if 'ownership' in v:
                ownership.assign(data,a['id'],v)
            return a["id"]
        return mutate(change)

    @app.patch('/api/accounts/<account_id>/visibility')
    def account_visibility(account_id):
        values = body()
        hidden = values.get('hidden')
        if type(hidden) is not bool:
            raise ValueError('Choose whether the account is hidden.')
        def change(data):
            account = m.account(data, account_id)
            account['hidden'] = hidden
            m.audit(data, 'account_hidden' if hidden else 'account_shown', account_id)
        return mutate(change)

    @app.patch('/api/accounts/<account_id>/archive')
    def archive_setup_account(account_id):
        archived = body().get('archived')
        if type(archived) is not bool:
            raise ValueError('Choose whether to archive this empty setup account.')
        def change(data):
            account = next((a for a in data['accounts'] if a['id']==account_id),None)
            if not account:
                raise ValueError('Account not found.')
            if archived:
                if any(r.get('account_id')==account_id for key in ('transactions','balances','planning_records','zakat_items','holdings','imports') for r in data.get(key,[])):
                    raise ValueError('Only unused accounts without financial records can be archived. Hide active accounts instead.')
                if any(v['account_id']==account_id for v in data.get('_simplefin',{}).get('mapping',{}).values()):
                    raise ValueError('Connected accounts must keep syncing. Hide this account instead.')
                sms=data.get('_sms',{})
                if sms.get('enabled') and account_id in sms.get('mapping',{}).values():
                    raise ValueError('Disconnect the phone integration before archiving its setup account.')
            account['archived']=archived
            m.audit(data,'setup_account_archived' if archived else 'setup_account_restored',account_id)
        return mutate(change)

    @app.post("/api/balances")
    def add_balance():
        v = body()
        b = {"id": m.uid(), "manual": True, "account_id": v.get("account_id"), "date": m.day(v.get("date")),
             "amount": m.money(v.get("amount")), "source": m.text(v.get("source", "Manual statement balance")),
             "recorded_at": datetime.now(timezone.utc).isoformat()}
        if v.get("zakatable") not in (None, ""):
            b["zakatable"] = m.money(v["zakatable"])
            if Decimal(b["zakatable"]) < 0: raise ValueError("Zakatable value cannot be negative.")
        def change(data):
            a = m.account(data, b["account_id"])
            if a["type"] == "liability" and Decimal(b["amount"]) < 0:
                raise ValueError("Enter debt owed as a positive balance.")
            data["balances"].append(b); m.audit(data, "balance_recorded", b["id"])
            return b["id"]
        return mutate(change)

    @app.post("/api/rates")
    def add_rate():
        v = body()
        try: rate = Decimal(str(v.get("sar_per_usd")))
        except Exception: raise ValueError("Enter SAR per 1 USD.") from None
        if not rate.is_finite() or not Decimal("0.01") <= rate <= Decimal("1000") or rate.as_tuple().exponent < -8:
            raise ValueError("Enter a positive rate with at most eight decimal places.")
        r = {"date": m.day(v.get("date")), "sar_per_usd": str(rate), "source": m.text(v.get("source"))}
        def change(data):
            data["rates"] = [x for x in data["rates"] if x["date"] != r["date"]] + [r]
            m.audit(data, "rate_recorded", r["date"])
        return mutate(change)

    @app.post("/api/transactions")
    def add_transaction():
        v = body()
        def change(data):
            tx = m.transaction({**v, "reviewed": True}, data)
            if len(data["transactions"]) >= 50000: raise ValueError("50,000 transaction limit reached.")
            data["transactions"].append(tx); m.audit(data, "transaction_created", tx["id"])
            return tx["id"]
        return mutate(change)

    @app.patch("/api/transactions/<tx_id>")
    def update_transaction(tx_id):
        v = body()
        def change(data):
            old = next((x for x in data["transactions"] if x["id"] == tx_id), None)
            if not old: raise ValueError("Transaction not found.")
            previous = (old['kind'], old['category'])
            if 'note' in v:
                old['note'] = m.transaction_note(v['note'])
            if 'category' in v:
                old['category'] = m.choice(categories.canonical(v['category'],v.get('kind',old['kind'])), m.CATEGORIES)
                m.transaction(dict(old, kind=v.get('kind', old['kind'])), data)
            if v.get("status") == "posted" and old["status"] == "pending" and sab_sms.sms_only(old):
                raise ValueError("Confirm or match this SMS in Bank connections before marking it posted.")
            if any(k in v for k in ('kind', 'status')):
                edited = m.transaction({**old, **{k: v[k] for k in ("kind", "category", "status") if k in v}}, data)
                for field in ("kind", "category", "status"): old[field] = edited[field]
                old["reviewed"] = True
                old.pop("source_changed", None)
                old.pop('classification_issue', None)
                old['classification_source'] = 'Manually classified'
            if previous != (old['kind'], old['category']):
                old['ai_example'] = bool(data.get('_ai',{}).get('enabled') and 'category' in v and old['kind']=='expense')
            if v.get('remember') is True and not data.get('_ai',{}).get('enabled'):
                classification.save_rule(data, dict(account_id=old['account_id'],
                    pattern=v.get('rule_pattern', old['description']), match=v.get('rule_match', 'exact'),
                    direction=classification.sign(old), kind=old['kind'], category=old['category'], apply_existing=True))
            m.audit(data, "transaction_reviewed", tx_id)
        return mutate(change)

    @app.post("/api/import/columns")
    def columns():
        v = body()
        cols, rows = m.load_csv(v.get("content"), v.get("delimiter", ","))
        return jsonify(columns=cols, sample=rows[:3], count=len(rows))

    @app.post('/api/transactions/categorize/preview')
    def preview_categories():
        data = vault.read()
        plan = classification.category_plan(data, body())
        return jsonify(**classification.category_summary(plan), revision=data['revision'])

    @app.post('/api/transactions/categorize')
    def assign_categories():
        values = body()
        return mutate(lambda data: classification.categorize(data, values))

    @app.post("/api/transactions/bulk")
    def bulk_classify():
        v = body()
        ids = v.get("ids")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 500 or any(not isinstance(i, str) for i in ids):
            raise ValueError("Select between 1 and 500 transactions.")
        keep_kinds = v.get("keep_kinds") is True
        kind = None if keep_kinds else m.choice(v.get("kind"), m.KINDS)
        category = m.choice(v.get("category"), m.CATEGORIES)
        def change(data):
            found = [t for t in data["transactions"] if t["id"] in set(ids)]
            if len(found) != len(set(ids)): raise ValueError("A selected transaction no longer exists.")
            for tx in found:
                if 'ai_example' in tx or tx.get('ai_decision'):
                    tx['ai_example'] = False
                if keep_kinds:
                    checked = m.transaction(dict(tx, category=category), data)
                    tx["category"] = checked['category']
                    continue
                checked = m.transaction({**tx, "kind": kind, "category": category}, data)
                tx.update(kind=checked["kind"], category=checked["category"], reviewed=True)
                tx.pop("source_changed", None)
            m.audit(data, "bulk_classified", str(len(found)))
        return mutate(change)

    def cache_preview(item):
        item["session"] = session["csrf"]; item["expires"] = time.monotonic()+3600
        with preview_lock:
            for token in list(previews):
                if previews[token]["expires"] < time.monotonic():
                    del previews[token]
            if len(previews) >= 64 or sum(len(p["rows"]) for p in previews.values()) + len(item["rows"]) > 20000:
                raise ValueError("Open import limit reached. Finish or cancel your earlier batch first.")
            previews[item["id"]] = item
        return jsonify(id=item["id"], account_id=item["account_id"], account_match=item.get("account_match"), rows=item["rows"], revision=item["revision"],
                       statement={k: v for k, v in item.get("statement", {}).items() if k != "account_fingerprint"},
                       balance_conflict=item.get("balance_conflict", False))

    @app.post("/api/import/preview")
    def preview():
        return cache_preview(m.preview_import(vault.read(), body()))

    @app.post("/api/import/pdf/preview")
    def preview_pdf():
        data = vault.read()
        item = hsbc_pdf.preview_import(data, body())
        item["balance_conflict"] = any(b["account_id"] == item["account_id"] and
                b["date"] == item["statement"]["end"] and m.money(b["amount"]) != item["statement"]["closing"]
                for b in data["balances"])
        return cache_preview(item)

    def linked_previews(values):
        ids = values.get('batch_ids', [])
        if not isinstance(ids,list) or len(ids)>48 or any(not isinstance(i,str) for i in ids):
            raise ValueError('Provide valid batch preview IDs.')
        with preview_lock:
            linked_items = [previews.get(i) for i in ids]
            if any(not p or p['session'] != session['csrf'] or p['expires'] < time.monotonic() for p in linked_items):
                raise ValueError('A file preview expired. Read the batch again.')
        return linked_items

    @app.post('/api/import/file/inspect')
    def inspect_file():
        values = body()
        return jsonify(file_import.inspect_account(vault.read(), values, linked_previews(values)))

    @app.post('/api/import/file/preview')
    def preview_file():
        data = vault.read()
        values = body()
        linked_items = linked_previews(values)
        ids = values.get('batch_ids', [])
        try:
            item = file_import.preview(data, values, linked_items)
        except (hsbc_pdf.AccountChoiceRequired, file_accounts.AccountChoiceRequired) as choice:
            return jsonify(choice.details)
        with preview_lock:
            if any(p and p['session']==session['csrf'] and p['account_id']==item['account_id'] and p['digest']==item['digest']
                   for p in (previews.get(i) for i in ids)):
                raise ValueError('This file/sheet is already in your batch. Skip this copy.')
        item['balance_conflict'] = import_batches.balance_conflict(data, item)
        return cache_preview(item)

    def batch_items(values):
        ids = values.get('ids')
        if not isinstance(ids, list) or not 1 <= len(ids) <= 48 or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids):
            raise ValueError('Select between 1 and 48 distinct file previews.')
        items = [previews.get(i) for i in ids]
        if any(not p or p['expires'] < time.monotonic() or p['session'] != session['csrf'] for p in items):
            raise ValueError('A file preview expired. Read the batch again.')
        return items

    @app.post('/api/import/batch/preview')
    def preview_batch():
        v = body()
        with preview_lock:
            data = vault.read()
            items = import_batches.review(data, batch_items(v))
            return jsonify(revision=data['revision'], files=[dict(id=p['id'], filename=p.get('filename','Statement'),
                account_id=p['account_id'],account_match=p.get('account_match'),rows=p['rows'],balance_conflict=p['balance_conflict'],
                statement={k:val for k,val in p.get('statement',{}).items() if k!='account_fingerprint'}) for p in items])

    @app.post('/api/import/batch/commit')
    def commit_batch():
        v = body()
        with preview_lock:
            items = batch_items(v)
            selections = v.get('selections')
            if not isinstance(selections,list) or len(selections)!=len(items) or any(not isinstance(x,dict) for x in selections):
                raise ValueError('Provide selections for each file.')
            def change(data):
                if any(p['revision'] != data['revision'] for p in items):
                    raise Conflict('Records changed. Recheck duplicates before saving the batch.')
                return import_batches.save(data, items, selections, v.get('allow_duplicates') is True, v.get('confirm_excluded') is True)
            result = mutate(change)
            for p in items: del previews[p['id']]
            return result

    @app.post('/api/import/cancel')
    def cancel_previews():
        v = body()
        ids = v.get('ids')
        if not isinstance(ids, list) or len(ids)>48 or any(not isinstance(i,str) for i in ids):
            raise ValueError('Provide file preview IDs to cancel.')
        with preview_lock:
            for token in ids:
                item = previews.get(token)
                if item and item['session'] == session['csrf']: del previews[token]
        return jsonify(cancelled=True)

    @app.post("/api/import/commit")
    def commit_import():
        v = body()
        with preview_lock:
            item = previews.get(v.get("id", ""))
            if not item or item["expires"] < time.monotonic() or item["session"] != session["csrf"]:
                raise ValueError("Import preview expired. Preview the file again.")
            def change(data):
                if data['revision'] != item['revision']:
                    raise Conflict('Records changed. Preview the import again.')
                return import_batches.save(data, [item], [v], v.get('allow_duplicates') is True, v.get('confirm_excluded') is True)
            result = mutate(change)
            del previews[item["id"]]
            return result

    @app.post("/api/import/<batch_id>/undo")
    def undo_import(batch_id):
        body()
        def change(data):
            batch = next((b for b in data["imports"] if b["id"] == batch_id and not b["undone"]), None)
            if not batch: raise ValueError("Import not found or already undone.")
            duplicates.undo_file(data, batch_id)
            data["balances"] = [b for b in data["balances"] if b.get("import_id") != batch_id]
            batch["undone"] = True; m.audit(data, "import_undone", batch_id)
        return mutate(change)

    @app.get("/api/export")
    def export():
        data = ownership.visible(ownership.scoped(vault.report_snapshot(), request.args.get('scope','household')))
        accounts = {a["id"]: a for a in data["accounts"]}
        out = io.StringIO(newline="")
        # Preserve units for older ledgers with mixed records.
        mixed = any(accounts[t["account_id"]]["currency"] != "USD" for t in data["transactions"])
        units = ("currency",) if mixed else ()
        fields = ("date", "account", *units, "description", "amount", "kind", "category", "status", "bank_payee", "bank_memo", "note", "bucket", "subcategory")
        writer = csv.writer(out); writer.writerow(fields)
        def safe(value):
            s = str(value)
            return "'"+s if s.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else s
        for tx in sorted(data["transactions"], key=lambda t: t["date"]):
            a = accounts[tx["account_id"]]
            writer.writerow([tx["date"], safe(a["name"]), *([a["currency"]] if mixed else []), safe(tx["description"]), tx["amount"],
                             tx["kind"], tx["category"], tx["status"], safe(tx.get("bank_payee", "")),
                             safe(tx.get("bank_memo", "")), safe(tx.get("note", "")),
                             categories.info(tx["category"])["group_name"], categories.info(tx["category"])["name"]])
        return send_file(io.BytesIO(out.getvalue().encode("utf-8-sig")), mimetype="text/csv", as_attachment=True, download_name="maal-transactions.csv")

    @app.get("/api/backup")
    def backup():
        return send_file(io.BytesIO(vault.backup()), mimetype="application/octet-stream", as_attachment=True,
                         download_name="maal-backup.enc")

    @app.post("/api/logout")
    def logout():
        body()
        with preview_lock:
            for token in list(previews):
                if previews[token]["session"] == session["csrf"]:
                    del previews[token]
        session.clear()
        return jsonify(url="/oauth2/sign_out" if mode == "production" else "/")

    from . import investment_files
    from . import reconciliation
    reconciliation.register(app, vault, mutate, body)
    from . import tax_plan
    tax_plan.register(app, vault, mutate, body)
    investment_files.register(app, vault, mutate, body)
    features.register(app, vault, mutate, body)
    return app
