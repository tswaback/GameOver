"""Coordinate the desktop UI, timing, persistence, and Windows session events."""

import ctypes
import logging
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget

from . import windows_integration as win
from .authentication import Auth, credential_for, verify
from .countdown import ACTIVE, Timer, display
from .main_window import MainWindow
from .overlay import Overlay
from .parental_controls import ParentalControls, PinDialog, SettingsDialog

LOG = logging.getLogger(__name__)
ASSETS = Path(__file__).resolve().parents[1] / "assets"


class SessionEvents(QWidget):
    locked = Signal(bool)
    clock_changed = Signal()

    def nativeEvent(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            event = win.W.MSG.from_address(int(message))
            if event.message == win.WM_WTSSESSION_CHANGE:
                if event.wParam in {win.WTS_SESSION_LOCK, win.WTS_SESSION_UNLOCK}:
                    self.locked.emit(event.wParam == win.WTS_SESSION_LOCK)
            if event.message == win.WM_TIMECHANGE or (
                event.message == win.WM_POWERBROADCAST
                and event.wParam in {win.PBT_APMRESUMEAUTOMATIC, win.PBT_APMRESUMESUSPEND}
            ):
                self.clock_changed.emit()
        return False, 0


class Worker(QRunnable):
    def __init__(self, number, signal, operation):
        super().__init__()
        self.number, self.signal, self.operation = number, signal, operation

    def run(self):
        try:
            result = self.operation()
        except Exception as error:
            self.signal.emit(self.number, None, error)
        else:
            self.signal.emit(self.number, result, None)


class Controller(QObject):
    work_done = Signal(int, object, object)

    def __init__(self, system, store, sid: str):
        super().__init__()
        self.system, self.store, self.sid = system, store, sid
        self.timer = Timer(store)
        self.auth = Auth(store, self.lock_for_pin)
        self.settings = store.load_settings()
        self.locked = system.is_locked() is True
        self.pin_lock_due = self.auth.lock_pending()
        self.initializing = False
        self.shutting_down = False
        self.lock_retry_at = 0
        self.frame = None
        self.dialogs = []
        self.tasks = {}
        self.task_number = 0
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.work_done.connect(self.finish_work, Qt.ConnectionType.QueuedConnection)

        self.main = MainWindow()
        self.main.started.connect(self.start)
        self.main.settings_requested.connect(self.show_settings)
        self.main.exit_requested.connect(self.exit_idle)
        self.overlay = Overlay()
        self.overlay.clicked.connect(self.controls)

        self.tick_timer = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self.tick_timer.timeout.connect(self.refresh)
        self.sessions = SessionEvents()
        self.sessions.locked.connect(self.session_changed, Qt.ConnectionType.QueuedConnection)
        self.sessions.clock_changed.connect(self.refresh, Qt.ConnectionType.QueuedConnection)
        self.hwnd = int(self.sessions.winId())
        self.subscribed = False
        self.subscription_timer = QTimer(self, interval=5000)
        self.subscription_timer.timeout.connect(self.subscribe)
        self.subscribe()
        QApplication.instance().aboutToQuit.connect(self.cleanup)
        QTimer.singleShot(0, self.refresh)

    def subscribe(self):
        self.subscribed = bool(self.system.register(self.hwnd, 0))
        if self.subscribed:
            self.subscription_timer.stop()
        else:
            LOG.warning("WTS session notifications unavailable (%s)", ctypes.get_last_error())
            self.subscription_timer.start()
        observed = self.system.is_locked()
        if observed is not None and observed != self.locked:
            self.session_changed(observed)

    def cleanup(self):
        if self.subscribed:
            self.system.unregister(self.hwnd)
        self.pool.waitForDone()
        self.system.close()

    def run_work(self, operation, callback):
        self.task_number += 1
        self.tasks[self.task_number] = callback
        self.pool.start(Worker(self.task_number, self.work_done, operation))

    @Slot(int, object, object)
    def finish_work(self, number, result, error):
        self.tasks.pop(number)(result, error)

    def run_dialog(self, dialog):
        self.dialogs.append(dialog)
        try:
            return dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            self.dialogs.remove(dialog)

    def close_dialogs(self):
        for dialog in reversed(self.dialogs):
            dialog.done(QDialog.DialogCode.Rejected)

    def session_changed(self, locked: bool):
        self.locked = locked
        if locked:
            self.close_dialogs()
        self.lock_retry_at = 0
        self.refresh()

    def lock_for_pin(self):
        self.pin_lock_due = True
        self.lock_retry_at = 0
        self.refresh()

    def refresh(self):
        if self.shutting_down:
            return
        self.tick_timer.stop()
        now = self.system.now()
        try:
            left, cue = self.timer.tick(now)
            state = self.timer.state
            if cue:
                self.system.play(ASSETS / "GameOver.mp3")
            if state.status == "expired_pending" or self.pin_lock_due:
                self.close_dialogs()
                if self.locked or self.system.is_locked() is True:
                    self.locked = True
                    self.timer.confirm_lock()
                    if self.pin_lock_due:
                        self.auth.confirm_lock()
                        self.pin_lock_due = False
                else:
                    if now.ticks >= self.lock_retry_at:
                        self.system.lock()
                        self.lock_retry_at = now.ticks + 2000
                    self.tick_timer.start(250)
            if state.status == "running" and not self.tick_timer.isActive():
                # Align with the next displayed second, the cue threshold, and zero.
                self.tick_timer.start((left - 1) % 1000 + 1)
            if state.status == "expired_pending" or self.pin_lock_due:
                self.overlay.hide()
                self.main.hide()
            elif state.status in ACTIVE:
                self.main.hide()
                frame = display(left, state.duration, state.status == "paused")
                view = (frame, self.settings.font_size)
                if view != self.frame:
                    self.overlay.present(*view)
                    self.frame = view
                self.overlay.setVisible(not self.locked)
            else:
                self.overlay.hide()
                if self.locked:
                    self.main.hide()
                else:
                    self.main.show_centered(QApplication.primaryScreen())
                    if not self.initializing and self.auth.credential() is None:
                        self.initializing = True
                        QTimer.singleShot(0, self.initial_setup)
        except Exception:
            self.persistence_error()

    def persistence_error(self):
        LOG.exception("GameOVER could not read or save its state.")
        self.shutting_down = True
        self.tick_timer.stop()
        self.close_dialogs()
        self.main.hide()
        self.overlay.hide()
        if self.timer.state.status in ACTIVE | {"expired_pending"}:
            self.system.lock()
        else:
            QMessageBox.critical(None, "GameOVER", "GameOVER could not read or save its data.")
        QApplication.exit(1)

    def start(self, minutes: int):
        if self.locked or self.auth.credential() is None:
            return
        try:
            self.timer.start(minutes, self.system.now())
        except Exception:
            self.persistence_error()
            return
        self.main.minutes.clear()
        self.main.set_notice("")
        self.refresh()

    def exit_idle(self):
        if (
            self.timer.state.status not in ACTIVE | {"expired_pending"}
            and not self.initializing
            and not self.pin_lock_due
        ):
            QApplication.quit()

    def initial_setup(self):
        try:
            if self.locked or self.shutting_down:
                return
            if not self.new_pin(self.main, "Create a parental PIN"):
                if not self.locked and not self.shutting_down:
                    QApplication.quit()
                return
            self.configure_startup()
        finally:
            self.initializing = False

    def new_pin(self, parent, title: str):
        dialog = PinDialog(title, new=True, parent=parent)

        def completed(credential, error):
            if error is not None:
                LOG.error("PIN hashing failed: %s", type(error).__name__)
                dialog.complete("Could not save the PIN. Try again.")
            elif dialog.isVisible() and not self.locked:
                try:
                    self.auth.change(credential)
                    dialog.accept()
                except Exception:
                    self.persistence_error()

        dialog.submitted.connect(lambda pin: self.run_work(lambda: credential_for(pin), completed))
        return self.run_dialog(dialog)

    def authenticate(self, parent=None):
        credential = self.auth.credential()
        if credential is None:
            return False
        dialog = PinDialog("Enter the parental PIN", parent=parent)

        def completed(matched, error):
            if error is not None:
                LOG.error("PIN verification failed: %s", type(error).__name__)
                dialog.complete("Could not verify the PIN. Try again.")
                return
            try:
                if self.auth.record_attempt(matched):
                    dialog.accept()
                elif dialog.isVisible():
                    dialog.complete("Incorrect PIN.")
            except Exception:
                self.persistence_error()

        dialog.submitted.connect(
            lambda pin: self.run_work(lambda: verify(pin, credential), completed)
        )
        return self.run_dialog(dialog)

    def active_session(self, timer_id):
        state = self.timer.state
        return not self.locked and state.status in ACTIVE and state.id == timer_id

    def controls(self):
        if self.dialogs or self.locked or self.timer.state.status not in ACTIVE:
            return
        state = self.timer.state
        dialog = ParentalControls(state.status == "paused")
        dialog.settings_requested.connect(lambda: self.show_settings(dialog))
        if not self.run_dialog(dialog) or not self.authenticate():
            return
        self.refresh()
        if not self.active_session(state.id):
            return
        try:
            now = self.system.now()
            if dialog.action == "pause":
                self.timer.pause(now)
                self.system.stop_audio()
            elif dialog.action == "resume":
                self.timer.resume(now)
            elif dialog.action == "stop":
                self.timer.stop(now)
                self.system.stop_audio()
        except Exception:
            self.persistence_error()
            return
        self.refresh()

    def show_settings(self, parent=None):
        if self.auth.credential() is None or self.locked:
            return
        state = self.timer.state
        protected = state.status in ACTIVE
        if protected:
            if not self.authenticate(parent):
                return
            self.refresh()
            if not self.active_session(state.id):
                return
        dialog = SettingsDialog(self.settings, parent)
        dialog.configure_startup.connect(lambda: self.configure_startup(dialog))
        dialog.change_pin.connect(lambda: self.change_pin(dialog))
        if self.run_dialog(dialog) and (not protected or self.active_session(state.id)):
            try:
                self.store.save_settings(dialog.settings())
                self.settings = dialog.settings()
            except Exception:
                self.persistence_error()
                return
            self.refresh()

    def change_pin(self, parent):
        if self.authenticate(parent) and parent.isVisible() and not self.locked:
            self.new_pin(parent, "Choose a new PIN")

    def configure_startup(self, dialog=None):
        if dialog:
            dialog.startup_feedback("Configuring automatic startup…", busy=True)

        def completed(_, error):
            if error is not None:
                LOG.warning("Task Scheduler setup failed: %s", error)
            if dialog and dialog.isVisible():
                dialog.startup_feedback(
                    "Automatic startup is configured."
                    if error is None
                    else "Windows could not register the startup task. See the GameOVER log."
                )
            if error is not None:
                self.main.set_notice("Automatic startup needs attention. Open Settings to retry.")
            else:
                self.main.set_notice("")

        self.run_work(lambda: win.install_startup(self.sid), completed)
