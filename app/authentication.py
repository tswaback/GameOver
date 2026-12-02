"""Parental PIN verification and persisted failed attempts."""

import hashlib
import hmac
import re
import secrets

ITERATIONS = 600_000
FAILURE_LIMIT = 5


def valid_pin(pin: str) -> bool:
    return re.fullmatch(r"[0-9]{4,12}", pin) is not None


def _derive(pin: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, rounds)


def credential_for(pin: str) -> dict:
    if not valid_pin(pin):
        raise ValueError("Use 4 to 12 digits for the parental PIN.")
    salt = secrets.token_bytes(16)
    return {"salt": salt.hex(), "rounds": ITERATIONS, "hash": _derive(pin, salt, ITERATIONS).hex()}


def verify(pin: str, credential: dict) -> bool:
    candidate = _derive(pin, bytes.fromhex(credential["salt"]), credential["rounds"])
    return hmac.compare_digest(candidate, bytes.fromhex(credential["hash"]))


class Auth:
    def __init__(self, store, lock):
        self.store = store
        self.lock = lock

    def credential(self) -> dict | None:
        return self.store.load_auth()["credential"]

    def change(self, credential: dict) -> None:
        self.store.save_auth({"credential": credential, "failures": 0, "lock_pending": False})

    def lock_pending(self) -> bool:
        return self.store.load_auth().get("lock_pending", False)

    def confirm_lock(self) -> None:
        record = self.store.load_auth()
        record["lock_pending"] = False
        self.store.save_auth(record)

    def record_attempt(self, matched: bool) -> bool:
        record = self.store.load_auth()
        record["failures"] = 0 if matched else record["failures"] + 1
        record["lock_pending"] = record["failures"] >= FAILURE_LIMIT
        self.store.save_auth(record)
        if record["lock_pending"]:
            self.lock()
        return matched
