from unittest.mock import Mock

import pytest

from app.authentication import Auth, credential_for, valid_pin, verify
from app.persistence import Store
from app.settings import Settings


def test_pin_hash_and_reload(tmp_path):
    pin = "048102"
    path = tmp_path / "state.sqlite3"
    store = Store(path)
    auth = Auth(store, Mock())
    credential = credential_for(pin)
    auth.change(credential)
    store.close()
    assert pin.encode() not in path.read_bytes()
    store = Store(path)
    assert verify(pin, Auth(store, Mock()).credential())
    assert not verify("123456", credential)
    assert credential_for(pin)["salt"] != credential["salt"]
    store.close()


@pytest.mark.parametrize("pin", ["", "123", "1234567890123", "12a4", "１２３４"])
def test_pin_rejects_invalid_values(pin):
    assert not valid_pin(pin)


def test_fifth_attempt_locks_after_restart_then_success_resets(tmp_path):
    path = tmp_path / "state.sqlite3"
    lock = Mock()
    store = Store(path)
    auth = Auth(store, lock)
    auth.change(credential_for("123456"))
    for _ in range(4):
        assert not auth.record_attempt(False)
    lock.assert_not_called()
    store.close()

    store = Store(path)
    auth = Auth(store, lock)
    assert not auth.record_attempt(False)
    lock.assert_called_once()
    assert store.load_auth()["failures"] == 5
    assert auth.record_attempt(True)
    assert store.load_auth()["failures"] == 0
    auth.change(credential_for("987654"))
    assert verify("987654", auth.credential())
    store.close()


def test_settings_transaction_and_restart(tmp_path):
    path = tmp_path / "state.sqlite3"
    store = Store(path)
    assert store.load_settings() == Settings(36)
    store.save_settings(Settings(100))
    with pytest.raises(ValueError):
        store.save_settings(Settings(101))
    store.close()
    store = Store(path)
    assert store.load_settings() == Settings(100)
    store.save_settings(Settings())
    assert store.load_settings() == Settings(36)
    store.close()
