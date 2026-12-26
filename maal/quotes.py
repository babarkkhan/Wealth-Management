"""Optional IEX prices. No broker, order or account endpoints."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hmac
import http.client
import json
import re
import ssl
import threading
import time
from urllib.parse import urlencode

from .vault import Vault
from .simplefin import PublicHTTPS

UNAVAILABLE = 'IEX quotes unavailable. Your saved holdings are unchanged.'


def fetch(key, secret, symbols):
    conn = PublicHTTPS('data.alpaca.markets', timeout=6, context=ssl.create_default_context())
    query = urlencode(dict(symbols=','.join(symbols), feed='iex'))
    try:
        conn.request('GET', '/v2/stocks/snapshots?' + query, headers={
            'APCA-API-KEY-ID':key, 'APCA-API-SECRET-KEY':secret, 'Accept':'application/json'})
        response = conn.getresponse()
        if response.status in (401,403):
            raise ValueError('Check the Alpaca paper keys and Basic market data access.')
        if response.status != 200:
            raise ValueError(UNAVAILABLE)
        raw = response.read(1024*1024+1)
        if len(raw) > 1024*1024:
            raise ValueError(UNAVAILABLE)
        return json.loads(raw, parse_float=Decimal)
    finally:
        conn.close()


def price(value):
    num = Decimal(str(value))
    if not num.is_finite() or not 0 < num <= 10**9:
        raise ValueError()
    return format(num.quantize(Decimal('0.000001')), 'f').rstrip('0').rstrip('.') if num >= Decimal('.000001') else None


def timestamp(raw):
    dt = datetime.fromisoformat(raw.replace('Z','+00:00'))
    if not dt.tzinfo:
        raise ValueError()
    return dt.astimezone(timezone.utc).isoformat(timespec='seconds')


def normalize(payload, symbols):
    if not isinstance(payload, dict):
        raise ValueError(UNAVAILABLE)
    result = {}
    for symbol in symbols:
        snap = payload.get(symbol)
        if not isinstance(snap,dict):
            continue
        point = {}
        for field, keys in [('latestTrade',{'last':'p'}),('latestQuote',{'bid':'bp','ask':'ap'})]:
            try:
                tick = snap[field]
                stamp = timestamp(tick['t'])
                values = {k:price(tick[v]) for k,v in keys.items()}
                if all(values.values()):
                    point.update(values)
                    point['trade_time' if field=='latestTrade' else 'quote_time'] = stamp
            except (KeyError, ValueError, TypeError, AttributeError, InvalidOperation, OverflowError):
                continue
        if point:
            result[symbol] = point
    return result


class Quotes:
    def __init__(self, vault):
        self.keys = Vault(vault.path.with_name('quotes.enc'),
                          hmac.digest(vault.key,b'maal-quotes-v1','sha256'),vault.minimum_free)
        self.lock = threading.Lock()
        self.cache = {}

    def status(self):
        data = self.keys.report_snapshot()
        return dict(connected=bool(data.get('key')), version=data['revision'])

    def configure(self, body):
        with self.lock:
            creds = {}
            if body.get('disconnect') is not True:
                key = str(body.get('key','')).strip()
                secret = str(body.get('secret','')).strip()
                if not re.fullmatch(r'PK[A-Z0-9]{10,62}',key) or not re.fullmatch(r'[!-~]{16,150}',secret):
                    raise ValueError('Use your Alpaca paper key ID starting with PK and its secret.')
                # Check authentication with a public ticker before replacing a working connection.
                try:
                    payload = fetch(key,secret,['SPY'])
                    if not normalize(payload,['SPY']):
                        raise ValueError(UNAVAILABLE)
                except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
                    raise ValueError(UNAVAILABLE) from None
                creds = dict(key=key,secret=secret)
            def replace(d):
                d.pop('secret', None)
                d.pop('key', None)
                d.update(creds)
            self.keys.mutate(body.get('version'),replace)
            self.cache.clear()
            return self.status()

    def read(self, symbols):
        with self.lock:
            creds = self.keys.report_snapshot()
            if not creds.get('key'):
                return dict(connected=False, prices={})
            if not symbols:
                return dict(connected=True, prices={})
            if len(symbols)>100:
                raise ValueError('Choose a smaller account scope for IEX quotes.')
            now = time.monotonic()
            cache_key = tuple(symbols)
            cached = self.cache.get(cache_key)
            if cached and now - cached[0] < 60:
                if cached[1] is None:
                    raise ValueError(UNAVAILABLE)
                return cached[1]
            if len(self.cache)>12:
                self.cache.clear()
            self.cache[cache_key] = (now,None)
            try:
                payload = fetch(creds['key'],creds['secret'],symbols)
                result = dict(connected=True,prices=normalize(payload,symbols))
            except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
                raise ValueError(UNAVAILABLE) from None
            self.cache[cache_key] = (now,result)
            return result
