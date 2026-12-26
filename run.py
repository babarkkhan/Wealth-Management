"""Single-writer launcher for a local or proxied Maal workspace."""
import argparse
from contextlib import contextmanager
import getpass
import os
from pathlib import Path
import secrets
import sys

from waitress import serve
from werkzeug.security import generate_password_hash
from maal.app import create_app


@contextmanager
def exclusive(home):
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (home / 'writer.lock').open('a+b') as handle:
        try:
            if sys.platform == 'win32':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit('Another process owns this workspace. Stop it before starting Maal.') from None
        yield


def private_file(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), 'wb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def settings(home, port, proxy=False, reset=False):
    key = home / 'master.key'
    login = home / 'login.hash'
    initialized = any(home.glob('*.enc'))
    if not key.exists():
        if initialized:
            raise SystemExit('Missing master key. Restore it from a matching backup.')
        private_file(key, secrets.token_bytes(32))
    config = dict(DATA_DIR=home, KEY_FILE=key)
    if proxy:
        return dict(config, MODE='production', OWNER=os.getenv('MAAL_WEB_OWNER', '').strip(),
                    PROXY_SECRET=os.getenv('MAAL_WEB_SECRET', ''),
                    ORIGIN=os.getenv('MAAL_WEB_ORIGIN', ''))
    if not login.exists() or reset:
        if not login.exists() and initialized and not reset:
            raise SystemExit('No local login. Use --reset-password from a trusted terminal to configure it.')
        if not sys.stdin.isatty():
            raise SystemExit('Start from an interactive terminal to set a password.')
        password = getpass.getpass('Choose a Maal password (12+ characters): ')
        if not 12 <= len(password) <= 256 or password != getpass.getpass('Repeat password: '):
            raise SystemExit('Use 12 to 256 characters and enter the same password twice. Retry with --reset-password.')
        temp = home / ('login-' + secrets.token_hex(8) + '.hash')
        private_file(temp, generate_password_hash(password, method='scrypt').encode())
        os.replace(temp, login)
    return dict(config, MODE='local', OWNER='Local owner', PASSWORD_HASH=login.read_text().strip(),
                ORIGIN=f'http://127.0.0.1:{port}', PROXY_SECRET='')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8767)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--proxy', action='store_true', help='Require a trusted HTTPS authentication proxy')
    mode.add_argument('--reset-password', action='store_true', help='Change the local sign-in password')
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('Choose a port between 1024 and 65535.')
    home = Path(os.environ.get('MAAL_HOME') or Path.home() / '.maal').expanduser().resolve()
    if home.is_relative_to(Path(__file__).resolve().parent):
        parser.error('Store MAAL_HOME outside the Git checkout.')
    os.umask(0o077)
    with exclusive(home):
        config = settings(home, args.port, args.proxy, args.reset_password)
        app = create_app(config)
        for name in ('simplefin', 'ai', 'metals'):
            app.extensions[name].start()
        print('Open ' + config['ORIGIN'] + ' in your browser. Keep this process running for sync.', flush=True)
        serve(app, host='127.0.0.1', port=args.port, threads=4, max_request_body_size=3*1024*1024,
              ident='Maal', clear_untrusted_proxy_headers=True)


if __name__ == '__main__':
    main()
