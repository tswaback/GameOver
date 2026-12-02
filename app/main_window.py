"""Time entry and application styling."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .countdown import MAX_MINUTES

STYLE = """
QWidget { background: #17151a; color: #f6f2f7; font: 14px 'Segoe UI'; }
QLabel { background: transparent; }
QLabel#brand { font-size: 23px; font-weight: 800; color: #ff996d; }
QLabel#heading { font-size: 25px; font-weight: 700; }
QLabel#muted { color: #c3bac7; }
QLabel#error { color: #ff997e; }
QLineEdit {
    background: #232028; border: 1px solid #504653; border-radius: 8px;
    padding: 9px 12px; selection-background-color: #b44b32;
}
QLineEdit:focus, QPushButton:focus { border-color: #ff996d; }
QLineEdit#minutes { font-size: 25px; font-weight: 600; }
QPushButton {
    background: #29252d; border: 1px solid #504653; border-radius: 8px;
    padding: 9px 13px; font-weight: 600;
}
QPushButton:hover { background: #3a323d; }
QPushButton:disabled { background: #211e24; color: #968d99; border-color: #38323a; }
QPushButton#primary { background: #ff996d; color: #20130e; border-color: #ff996d; }
QPushButton#primary:hover { background: #ffb28e; }
QPushButton#primary:focus { border-color: #fff2ec; }
QPushButton#primary:disabled { background: #714f43; color: #c4afa7; border-color: #8b6050; }
QSlider::groove:horizontal { background: #514653; height: 5px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #ff996d; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #fff1e9; border: 1px solid #ff996d; width: 14px;
    margin: -5px 0; border-radius: 7px;
}
"""


def button(text, *, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("primary")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


class MainWindow(QWidget):
    started = Signal(int)
    settings_requested = Signal()
    exit_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("GameOVER")
        self.setFixedWidth(396)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 24)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("GameOVER", objectName="brand")
        settings = button("⚙")
        settings.setAccessibleName("Settings")
        settings.setToolTip("Settings")
        settings.setFixedSize(37, 34)
        settings.clicked.connect(self.settings_requested)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(settings)
        layout.addLayout(header)
        layout.addSpacing(11)

        prompt = QLabel("How many minutes?", objectName="heading")
        self.minutes = QLineEdit(objectName="minutes")
        self.minutes.setAccessibleName("How many minutes?")
        self.minutes.setPlaceholderText("60")
        self.minutes.setMaxLength(len(str(MAX_MINUTES)))
        self.minutes.setValidator(QIntValidator(1, MAX_MINUTES, self))
        self.start = button("START", primary=True)
        self.start.setMinimumHeight(43)
        self.start.setEnabled(False)
        self.minutes.textChanged.connect(
            lambda: self.start.setEnabled(self.minutes.hasAcceptableInput())
        )
        self.minutes.returnPressed.connect(self._submit)
        self.start.clicked.connect(self._submit)

        layout.addWidget(prompt)
        layout.addWidget(self.minutes)
        layout.addSpacing(3)
        layout.addWidget(self.start)
        self.notice = QLabel(objectName="muted", wordWrap=True)
        self.notice.hide()
        layout.addWidget(self.notice)
        self.adjustSize()

    def _submit(self):
        if self.minutes.hasAcceptableInput():
            self.started.emit(self.minutes.validator().locale().toInt(self.minutes.text())[0])

    def show_centered(self, screen):
        was_visible = self.isVisible()
        if not was_visible:
            self.adjustSize()
            self.move(screen.availableGeometry().center() - self.rect().center())
        self.show()
        if not was_visible:
            self.minutes.setFocus()
            self.minutes.selectAll()

    def set_notice(self, message):
        self.notice.setText(message)
        self.notice.setVisible(bool(message))
        self.adjustSize()

    def closeEvent(self, event):
        event.ignore()
        self.exit_requested.emit()
