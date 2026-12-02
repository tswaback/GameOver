from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QApplication

from app.controller import Controller
from app.countdown import Clock
from app.persistence import Store


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def desktop(app, tmp_path):
    system = Mock()
    system.is_locked.return_value = False
    system.now.return_value = Clock(1_800_000_000_000, 1000, "boot")
    store = Store(tmp_path / "state.sqlite3")
    store.save_auth({"credential": {"test": True}, "failures": 0})
    controller = Controller(system, store, "test")
    app.processEvents()
    yield controller, system
    controller.shutting_down = True
    controller.tick_timer.stop()
    controller.main.hide()
    controller.overlay.hide()
    app.aboutToQuit.disconnect(controller.cleanup)
    controller.cleanup()
    store.close()


def advance(system, milliseconds):
    clock = system.now.return_value
    system.now.return_value = Clock(
        clock.wall + milliseconds, clock.ticks + milliseconds, clock.boot
    )


def test_native_lock_is_requested_at_zero_then_unlock_returns_main(desktop):
    controller, system = desktop
    assert controller.main.isVisible()
    controller.start(1)
    assert controller.overlay.isVisible()
    assert not controller.main.isVisible()
    advance(system, 55_000)
    controller.refresh()
    assert controller.overlay.frame.text == "5"
    system.play.assert_called_once()
    system.lock.assert_not_called()
    advance(system, 5000)
    controller.refresh()
    system.lock.assert_called_once()
    assert controller.timer.state.status == "expired_pending"
    assert not controller.overlay.isVisible()
    assert not controller.main.isVisible()
    controller.session_changed(True)
    assert controller.timer.state.status == "expired"
    controller.session_changed(False)
    assert controller.main.isVisible()
    system.lock.assert_called_once()


def test_active_restore_after_unlock_preserves_deadline(desktop):
    controller, system = desktop
    controller.start(120)
    assert controller.overlay.frame.text == "120:00"
    deadline = controller.timer.state.deadline
    controller.session_changed(True)
    assert not controller.overlay.isVisible()
    advance(system, 20_000)
    controller.session_changed(False)
    assert controller.overlay.isVisible()
    assert controller.overlay.frame.text == "119:40"
    assert controller.timer.state.deadline == deadline
    assert controller.overlay.width() > 100
    system.lock.assert_not_called()


def test_deadline_passed_on_wake_without_waiting_for_lock_event(desktop):
    controller, system = desktop
    controller.start(1)
    advance(system, 90_000)
    controller.refresh()
    assert controller.timer.state.status == "expired_pending"
    system.lock.assert_called_once()
    system.play.assert_not_called()


def test_pending_pin_lock_is_persisted_and_preserves_timer(desktop):
    controller, system = desktop
    controller.start(2)
    deadline = controller.timer.state.deadline
    for _ in range(5):
        controller.auth.record_attempt(False)
    assert controller.auth.lock_pending()
    system.lock.assert_called_once()
    assert not controller.overlay.isVisible()
    controller.session_changed(True)
    assert not controller.auth.lock_pending()
    advance(system, 1000)
    controller.session_changed(False)
    assert controller.overlay.isVisible()
    assert controller.timer.state.deadline == deadline
    assert controller.overlay.frame.text == "01:59"
