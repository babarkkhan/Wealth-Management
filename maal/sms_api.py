"""One signed, write-only phone endpoint; setup remains behind owner OAuth."""
import hmac
import re
import time

from flask import jsonify, request

from . import sab_sms


def register(app, vault, mutate, body, demo):
    requests = []

    @app.post('/api/sms/receive')
    def sms_receive():
        if demo:
            return jsonify(error='SMS ingestion is disabled in demo mode.'), 403
        if request.content_length is None or request.content_length > 16384:
            return jsonify(error='Use a JSON message of at most 16 KB with Content-Length.'), 413
        if not request.is_json:
            return jsonify(error='JSON required.'), 415
        raw = request.get_data()
        signature = request.headers.get('X-Signature', '')
        # Pair/revoke and ingestion are serialized with the same encrypted vault.
        with vault.lock:
            # Read only the credential under the lock; reject bad signatures before
            # copying the financial vault or consuming the paired phone's quota.
            sms = vault.data.get('_sms', {})
            secret = sms.get('secret', '')
            expected = hmac.digest(secret.encode(), raw, 'sha256').hex()
            if not sms.get('enabled') or not secret or not re.fullmatch(r'[0-9a-f]{64}', signature) or not hmac.compare_digest(signature, expected):
                return jsonify(error='Invalid device signature.'), 401
            now = time.monotonic()
            requests[:] = [t for t in requests if now-t < 60]
            if len(requests) >= 120:
                return jsonify(error='Try again later.'), 429, {'Retry-After': '60'}
            requests.append(now)
            payload = body()
            if payload.get('from') != 'SAB':
                return jsonify(status='ignored')
            result = vault.mutate(vault.data['revision'], lambda d: sab_sms.receive(d, payload))
        # No ledger, account or credential information is returned to the phone.
        return jsonify(result)

    @app.post('/api/sms/pair')
    def sms_pair():
        if demo:
            raise ValueError('SMS pairing is disabled in demo mode.')
        body()
        return mutate(sab_sms.pair)

    @app.post('/api/sms/revoke')
    def sms_revoke():
        body()
        return mutate(sab_sms.disable)

    @app.post('/api/sms/map')
    def sms_map():
        values = body()
        return mutate(lambda d: sab_sms.map_reference(d, values))

    @app.post('/api/sms/resolve')
    def sms_resolve():
        values = body()
        return mutate(lambda d: sab_sms.resolve(d, values))
