"""Single-process, memory-only local workspace. No identity or bank integration."""
from copy import deepcopy
from datetime import date
from threading import RLock
from urllib.parse import urlsplit
from uuid import uuid4
from flask import Flask, jsonify, request
from .categories import GROUPS
from .ledger import ACCOUNT_TYPES, cents, classify, preview_csv, summary, edit_account
from .valuations import project


def empty():
    return dict(revision=0, accounts=[], transactions=[], observations=[], history=[],
                alerts=[], lots=[], inventory=[])


def create_app(initial=empty):
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 1_500_000
    state = {**empty(), **initial()}
    lock = RLock()

    @app.before_request
    def local_boundary():
        # Network boundary only; this is not a login or a deployment security model.
        if request.host.split(':')[0] not in ('localhost', '127.0.0.1'):
            return jsonify(error='The workspace accepts loopback hosts only.'), 403
        if request.method == 'POST':
            origin = request.headers.get('Origin')
            if origin and urlsplit(origin).netloc != request.host:
                return jsonify(error='Cross-origin writes are not accepted.'), 403
            if not request.is_json:
                return jsonify(error='Send JSON.'), 415

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        return response

    @app.errorhandler(ValueError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @app.get('/')
    def index():
        return app.send_static_file('index.html')

    @app.get('/api/state')
    def read():
        with lock:
            return jsonify(**state, groups=GROUPS, summary=summary(state))

    def body():
        value = request.get_json()
        if not isinstance(value, dict):
            raise ValueError('Expected an object.')
        return value

    def fresh(values):
        if values.get('revision') != state['revision']:
            raise ValueError('The workspace changed. Refresh and preview again.')

    @app.post('/api/categorize')
    def categorize():
        values = body()
        with lock:
            fresh(values)
            ids = values.get('ids')
            if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids):
                raise ValueError('Select transactions.')
            if set(ids) - {t['id'] for t in state['transactions']}:
                raise ValueError('A selected transaction no longer exists.')
            # Validate the whole batch before replacing any row.
            updated = [classify(t, values.get('category')) if t['id'] in ids else t for t in state['transactions']]
            state['transactions'] = updated
            state['revision'] += 1
            return jsonify(updated=len(set(ids)))

    @app.post('/api/observations')
    def observe():
        values = body()
        with lock:
            fresh(values)
            candidate = deepcopy(state)
            if len(candidate['observations']) >= 10000:
                raise ValueError('Observation limit reached.')
            key = values.get('account_id')
            if key == 'new':
                name, kind = values.get('name'), values.get('type')
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100 or kind not in ACCOUNT_TYPES:
                    raise ValueError('Choose an account name and type.')
                key = uuid4().hex
                candidate['accounts'].append(dict(id=key, name=name.strip(), type=kind))
            if not any(a['id'] == key and not a.get('hidden') for a in candidate['accounts']):
                raise ValueError('Select a visible account.')
            day = date.fromisoformat(str(values.get('date'))).isoformat()
            source = values.get('source')
            if not isinstance(source, str):
                raise ValueError('Choose a source.')
            amount = cents(values.get('amount'))
            selected = next(a for a in candidate['accounts'] if a['id'] == key)
            if selected['type'] == 'credit' and amount > 0:
                raise ValueError('Use a negative amount for debt owed.')
            candidate['observations'].append(dict(account_id=key, date=day,
                                                   source=source, amount=amount))
            project(candidate)
            candidate['revision'] += 1
            state.update(candidate)
            return jsonify(account_id=key)

    @app.post('/api/accounts/edit')
    def account_edit():
        values = body()
        with lock:
            fresh(values)
            edit_account(state, values)
            state['revision'] += 1
            return jsonify(updated=True)

    @app.post('/api/import/preview')
    def preview():
        values = body()
        with lock:
            return jsonify(preview_csv(state, values.get('files'), values.get('account_id')))

    @app.post('/api/import/commit')
    def commit():
        values = body()
        with lock:
            fresh(values)
            proposal = preview_csv(state, values.get('files'), values.get('account_id'))
            if proposal['issues']:
                raise ValueError('Fix invalid rows before importing this batch.')
            if len(state['transactions']) + len(proposal['rows']) > 10_000:
                raise ValueError('The workspace holds up to 10,000 transactions.')
            state['transactions'].extend(dict(t, id=uuid4().hex) for t in proposal['rows'])
            state['revision'] += 1
            return jsonify(imported=len(proposal['rows']), duplicates=len(proposal['duplicates']))

    @app.post('/api/reset')
    def reset():
        values = body()
        with lock:
            fresh(values)
            replacement = {**empty(), **initial()}
            replacement['revision'] = state['revision'] + 1
            state.update(deepcopy(replacement))
            return jsonify(reset=True)

    return app
