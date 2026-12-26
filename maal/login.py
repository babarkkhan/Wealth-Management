"""Local authentication for the loopback launcher only."""
from collections import deque
from threading import Lock
import time

from flask import jsonify, redirect, render_template_string, request, session
from werkzeug.security import check_password_hash

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in to Maal</title><link rel="stylesheet" href="/static/login.css"></head>
<body><main><img width="48" height="48" src="/static/app-icon-192.png" alt="">
<h1>Sign in to Maal</h1><p>Open your local workspace.</p>
<form method="post" action="/login"><label for="password">Password</label>
<input id="password" name="password" type="password" required maxlength="256" autocomplete="current-password" autofocus>
{% if error %}<p role="alert">{{error}}</p>{% endif %}<button>Sign in</button></form></main></body></html>"""


def register(app, origin, password_hash):
    attempts = deque()
    lock = Lock()

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'GET':
            return render_template_string(PAGE)
        if request.headers.get('Origin') != origin:
            return jsonify(error='Invalid request origin.'), 403
        password = request.form.get('password', '')
        with lock:
            now = time.monotonic()
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= 5:
                return render_template_string(PAGE, error='Try again in a minute.'), 429
            attempts.append(now)
            if not 12 <= len(password) <= 256 or not check_password_hash(password_hash, password):
                return render_template_string(PAGE, error='Check your password.'), 401
            attempts.clear()
        session.clear()
        session['authenticated'] = True
        session.permanent = True
        return redirect('/', code=303)
