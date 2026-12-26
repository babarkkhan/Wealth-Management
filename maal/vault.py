"""Single-process encrypted storage. The service must run exactly one worker process."""
import copy
import json
import os
import shutil
import tempfile
import threading
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"MAAL1\x00"
MAX_BYTES = 16 * 1024 * 1024


class Conflict(ValueError):
    pass


def empty():
    return {"schema": 1, "revision": 0, "accounts": [], "transactions": [],
            "balances": [], "rates": [], "imports": [], "audit": []}


def decode(blob, key):
    if len(blob) > MAX_BYTES + 64 or not blob.startswith(MAGIC):
        raise ValueError("Invalid or oversized vault")
    raw = AESGCM(key).decrypt(blob[6:18], blob[18:], MAGIC)
    data = json.loads(raw)
    if data.get("schema") != 1:
        raise ValueError("Unsupported vault schema")
    return data


class Vault:
    def __init__(self, path, key, minimum_free=512 * 1024 * 1024):
        self.path = Path(path)
        self.key = key
        if len(key) != 32:
            raise ValueError("Vault key must contain exactly 32 bytes")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.minimum_free = minimum_free
        self.data = decode(self.path.read_bytes(), key) if self.path.exists() else empty()

    def read(self):
        with self.lock:
            return copy.deepcopy(self.data)

    def report_snapshot(self):
        """For pure reports only. Nested records must never be edited.

        mutate() deep-copies before editing and atomically replaces self.data,
        so a reader can finish on one revision without blocking a writer.
        A private top-level dict lets endpoints remove internal fields safely.
        """
        with self.lock:
            return self.data.copy()

    def _write(self, data):
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        if len(raw) > MAX_BYTES:
            raise ValueError("Vault size limit reached. Export and review storage before adding records.")
        if shutil.disk_usage(self.path.parent).free < self.minimum_free + len(raw) * 3:
            raise ValueError("Insufficient free disk space. No changes were saved.")
        nonce = os.urandom(12)
        blob = MAGIC + nonce + AESGCM(self.key).encrypt(nonce, raw, MAGIC)
        fd, name = tempfile.mkstemp(prefix=".maal-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            # Only encrypted data ever touches disk. A bounded previous revision assists recovery.
            if self.path.exists():
                shutil.copyfile(self.path, self.path.with_suffix(".previous.enc"))
                os.chmod(self.path.with_suffix(".previous.enc"), 0o600)
            os.replace(name, self.path)
            os.chmod(self.path, 0o600)
            if os.name != "nt":
                directory_fd = os.open(self.path.parent, os.O_DIRECTORY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def mutate(self, revision, change):
        with self.lock:
            if revision != self.data["revision"]:
                raise Conflict("This page is out of date. Refresh before saving.")
            candidate = copy.deepcopy(self.data)
            result = change(candidate)
            from . import sab_sms
            sab_sms.reconcile(candidate)
            from .transfers import reconcile
            if candidate.get('transfer_pairs') or candidate.get('matching', {}).get('automatic_transfers'):
                reconcile(candidate)
            candidate["revision"] += 1
            self._write(candidate)
            self.data = candidate
            return result

    def backup(self):
        with self.lock:
            if not self.path.exists():
                self._write(self.data)
            return self.path.read_bytes()
