"""Daily USD spot history. Only public metal symbols leave the server."""
import json
import logging
import threading
import time
from bisect import bisect_right
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from urllib.request import HTTPRedirectHandler, build_opener

from . import model as m
from .vault import Conflict

SYMBOLS = {'gold': 'XAU', 'silver': 'XAG'}
INTERVALS = (6, 24, 168)
OUNCE = Decimal('31.1034768')  # grams per troy ounce


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError('Unexpected price redirect.')


def fetch(symbol, now):
    with build_opener(NoRedirect).open('https://api.gold-api.com/price/' + symbol, timeout=5) as r:
        raw = r.read(8193)
        if r.status != 200 or len(raw) > 8192:
            raise ValueError('Invalid price response.')
    obj = json.loads(raw, parse_float=Decimal)
    if (not isinstance(obj, dict) or obj.get('symbol') != symbol or obj.get('currency') != 'USD'
            or not isinstance(obj.get('updatedAt'), str)):
        raise ValueError('Unexpected quote.')
    price = Decimal(str(obj.get('price')))
    stamp = datetime.fromisoformat(obj['updatedAt'].replace('Z', '+00:00'))
    if (not price.is_finite() or not Decimal('0.01') <= price <= 1000000 or
            not stamp.tzinfo or not -300 <= now - stamp.timestamp() <= 5 * 86400):
        raise ValueError('Invalid or outdated quote.')
    utc = stamp.astimezone(timezone.utc)
    return dict(date=utc.date().isoformat(), at=utc.isoformat(), usd_oz=str(price))


def quote(data, kind, on):
    history = data.get('_metals', {}).get(kind, [])
    index = bisect_right(history, on, key=lambda row: row['date'])
    return history[index-1] if index else None


def fraction(item):
    if item.get('fineness'):
        return Decimal(item['fineness']) / 1000
    if item['kind'] == 'gold' and item.get('purity'):
        return Decimal(item['purity']) / 24
    return Decimal(0)


def weight_value(data, item, on):
    """Manual prices already reflect purity. Only pure spot needs adjusting."""
    if item['as_of'] > on:
        raise ValueError('Valuation is after the assessment date.')
    grams = Decimal(item['quantity']) * (10 if item['unit'] == 'tola10' else 1)
    pure = fraction(item)
    current = quote(data, item['kind'], on) if pure and item['currency'] == 'USD' else None
    if current:
        value = grams * pure * Decimal(current['usd_oz']) / OUNCE
        return Decimal(m.fmt(value)), current['date'], current
    if item.get('price_per_gram') in (None, ''):
        raise ValueError('No spot quote for this date. Enter a fallback price per gram.')
    return grams * Decimal(item['price_per_gram']), item['as_of'], None


def due(prices):
    if not prices.get('enabled'):
        return None
    delay = 3600 if prices.get('error') else prices['hours'] * 3600
    return prices['attempt'] + delay if prices.get('attempt') else 0


def status(data):
    prices = data.get('_metals', {})
    latest = {}
    for kind in SYMBOLS:
        if prices.get(kind):
            q = prices[kind][-1]
            latest[kind] = dict(**q, usd_g=format(Decimal(q['usd_oz']) / OUNCE, '.4f'))
    return dict(enabled=prices.get('enabled', False), hours=prices.get('hours', 24),
                next=due(prices), last=prices.get('success'), error=prices.get('error'), latest=latest)


def configure(data, values):
    enabled, hours = values.get('enabled'), values.get('hours')
    if type(enabled) is not bool or type(hours) is not int or hours not in INTERVALS:
        raise ValueError('Choose a supported price schedule.')
    data.setdefault('_metals', {}).update(enabled=enabled, hours=hours)
    m.audit(data, 'metal_schedule_saved', 'metals')


class Prices:
    def __init__(self, vault):
        self.vault = vault
        self.lock = threading.Lock()

    def update(self, revision=None, now=None):
        # Never wait on a remote service inside the vault lock.
        now = int(time.time()) if now is None else now
        with self.lock:
            data = self.vault.report_snapshot()
            prices = data.get('_metals', {})
            if revision is None:
                when = due(prices)
                if when is None or when > now:
                    return
            elif revision != data['revision']:
                raise Conflict('Refresh before updating prices.')
            if now - prices.get('attempt', 0) < 60:
                raise ValueError('Wait one minute between price checks.')
            try:
                batch = {kind: fetch(symbol, now) for kind, symbol in SYMBOLS.items()}
                for kind, row in batch.items():
                    if prices.get(kind) and (datetime.fromisoformat(row['at']) <
                                             datetime.fromisoformat(prices[kind][-1]['at'])):
                        raise ValueError('Older quote.')
            except (OSError, HTTPException, ValueError, InvalidOperation, OverflowError, RecursionError):
                batch = None

            def save(d):
                store = d.setdefault('_metals', {})
                store['attempt'] = now
                if not batch:
                    store['error'] = 'Price check failed. Previous valuations are unchanged.'
                    return False
                for kind, row in batch.items():
                    history = store.setdefault(kind, [])
                    if history and row['date'] == history[-1]['date']:
                        history[-1] = row
                    else:
                        history.append(row)
                store.update(success=now, error=None)
                return True

            return self.vault.mutate(data['revision'], save)

    def start(self):
        def worker():
            while True:
                try:
                    self.update()
                except Conflict:
                    pass  # Recheck the schedule against the newer revision.
                except Exception:
                    logging.exception('Metal price scheduler failed')
                time.sleep(60)
        threading.Thread(target=worker, name='metal-prices', daemon=True).start()
