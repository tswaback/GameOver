"""Parental controls, PIN prompts, and overlay settings."""

from PySide6.QtCore import QRegularExpression, Qt, Signal
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSlider,
    QVBoxLayout,
)

from .countdown import GREEN, Display
from .main_window import button
from .overlay import Overlay
from .settings import DEFAULT_FONT_SIZE, MAX_FONT_SIZE, MIN_FONT_SIZE, Settings


class ParentalControls(QDialog):
    settings_requested = Signal()

    def __init__(self, paused: bool):
        super().__init__()
        self.setWindowTitle("GameOVER · Parental controls")
        self.setMinimumWidth(340)
        self.action = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 20)
        heading = "Countdown paused" if paused else "Parental controls"
        layout.addWidget(QLabel(heading, objectName="heading"))
        layout.addSpacing(8)
        actions = QHBoxLayout()
        for text in ("PAUSE", "RESUME", "STOP"):
            widget = button(text, primary=text == ("RESUME" if paused else "PAUSE"))
            widget.setEnabled((text != "PAUSE" or not paused) and (text != "RESUME" or paused))
            widget.clicked.connect(lambda _, name=text: self._choose(name.lower()))
            actions.addWidget(widget)
        layout.addLayout(actions)
        settings = button("Settings")
        settings.clicked.connect(self.settings_requested)
        layout.addWidget(settings)

    def _choose(self, action: str):
        self.action = action
        self.accept()


class PinDialog(QDialog):
    submitted = Signal(str)

    def __init__(self, title: str, new=False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GameOVER · Parental PIN")
        self.setFixedWidth(340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(10)
        layout.addWidget(QLabel(title, objectName="heading"))
        if new:
            layout.addWidget(QLabel("Use 4 to 12 digits.", objectName="muted"))
        self.pin = self._field("Parental PIN")
        layout.addWidget(self.pin)
        self.confirmation = self._field("Confirm PIN") if new else None
        if self.confirmation:
            layout.addWidget(self.confirmation)
        self.error = QLabel(objectName="error", wordWrap=True)
        self.error.hide()
        layout.addWidget(self.error)

        row = QHBoxLayout()
        row.addStretch()
        self.cancel = button("Cancel")
        self.submit = button("Save PIN" if new else "Verify", primary=True)
        self.submit.setDefault(True)
        self.submit.clicked.connect(self._submit)
        self.cancel.clicked.connect(self.reject)
        row.addWidget(self.cancel)
        row.addWidget(self.submit)
        layout.addLayout(row)
        self.busy = False

    def _field(self, label):
        field = QLineEdit()
        field.setEchoMode(QLineEdit.EchoMode.Password)
        field.setPlaceholderText(label)
        field.setAccessibleName(label)
        field.setMaxLength(12)
        field.setValidator(QRegularExpressionValidator(QRegularExpression("[0-9]{0,12}"), field))
        return field

    def _submit(self):
        if self.busy:
            return
        pin = self.pin.text()
        if self.confirmation and (len(pin) < 4 or pin != self.confirmation.text()):
            self.feedback("The PINs must match and contain at least 4 digits.")
            return
        if not self.confirmation and not pin:
            self.feedback("Enter the parental PIN.")
            return

        self.feedback("")
        self.busy = True
        self.pin.setEnabled(False)
        self.pin.clear()
        if self.confirmation:
            self.confirmation.setEnabled(False)
            self.confirmation.clear()
        self.submit.setEnabled(False)
        self.cancel.setEnabled(False)
        self.submitted.emit(pin)

    def complete(self, message: str):
        self.busy = False
        self.pin.setEnabled(True)
        if self.confirmation:
            self.confirmation.setEnabled(True)
        self.submit.setEnabled(True)
        self.cancel.setEnabled(True)
        self.feedback(message)
        self.pin.setFocus()

    def feedback(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))
        self.adjustSize()

    def reject(self):
        if not self.busy:
            super().reject()


class SettingsDialog(QDialog):
    change_pin = Signal()
    configure_startup = Signal()

    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GameOVER · Settings")
        self.setMinimumWidth(400)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(11)
        layout.addWidget(QLabel("Settings", objectName="heading"))

        label = QHBoxLayout()
        label.addWidget(QLabel("Countdown font size"))
        label.addStretch()
        self.value_label = QLabel(objectName="muted")
        label.addWidget(self.value_label)
        layout.addLayout(label)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Countdown font size")
        self.slider.setRange(MIN_FONT_SIZE, MAX_FONT_SIZE)
        layout.addWidget(self.slider)

        panel = QFrame()
        panel.setStyleSheet("QFrame { background: #211d25; border-radius: 8px; }")
        panel.setMinimumHeight(110)
        sample = QVBoxLayout(panel)
        self.preview = Overlay(preview=True, parent=panel)
        self.preview.setStyleSheet("background: transparent")
        sample.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(panel)
        self.slider.valueChanged.connect(self._preview)
        self.slider.setValue(settings.font_size)
        self._preview(settings.font_size)

        self.startup = button("Configure automatic startup")
        self.startup.clicked.connect(self.configure_startup)
        layout.addWidget(self.startup)
        self.startup_status = QLabel(objectName="muted", wordWrap=True)
        self.startup_status.hide()
        layout.addWidget(self.startup_status)
        pin = button("Change parental PIN")
        pin.clicked.connect(self.change_pin)
        layout.addWidget(pin)

        row = QHBoxLayout()
        defaults = button("Restore defaults")
        defaults.clicked.connect(lambda: self.slider.setValue(DEFAULT_FONT_SIZE))
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        save = button("Save settings", primary=True)
        save.clicked.connect(self.accept)
        row.addWidget(defaults)
        row.addStretch()
        row.addWidget(cancel)
        row.addWidget(save)
        layout.addLayout(row)

    def _preview(self, size):
        self.value_label.setText(f"{size} px")
        self.preview.present(Display("42:09", GREEN), size)

    def startup_feedback(self, message, busy=False):
        self.startup.setEnabled(not busy)
        self.startup_status.setText(message)
        self.startup_status.setVisible(bool(message))

    def settings(self):
        return Settings(self.slider.value())
