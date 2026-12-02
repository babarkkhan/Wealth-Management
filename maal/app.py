"""Single-process, memory-only local demonstration. No identity or bank integration."""
from copy import deepcopy
from threading import RLock
from urllib.parse import urlsplit
from uuid import uuid4
from flask import Flask, jsonify, request
from .categories import GROUPS
from .ledger import classify, preview_csv, summary, edit_account
from .sample import sample


def create_app():
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 1_500_000
    state = sample()
    lock = RLock()

    @app.before_request
    def local_boundary():
        # Network boundary only; this is not a login or a deployment security model.
        if request.host.split(':')[0] not in ('localhost', '127.0.0.1'):
            return jsonify(error='This demo accepts loopback hosts only.'), 403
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
            raise ValueError('The demo changed. Refresh and preview again.')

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
                raise ValueError('Demo limit: 10,000 transactions.')
            state['transactions'].extend(dict(t, id=uuid4().hex) for t in proposal['rows'])
            state['revision'] += 1
            return jsonify(imported=len(proposal['rows']), duplicates=len(proposal['duplicates']))

    @app.post('/api/reset')
    def reset():
        values = body()
        with lock:
            fresh(values)
            replacement = sample()
            replacement['revision'] = state['revision'] + 1
            state.update(deepcopy(replacement))
            return jsonify(reset=True)

    return app
