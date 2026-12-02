"""Transparent, DPI-aware overlay and bounded final-warning animation."""

from math import cos, tau
from time import perf_counter

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from .countdown import Display

MARGIN = 16
TEXT_PAD = 4


def countdown_font(size: int) -> QFont:
    font = QFont("Consolas")
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setBold(True)
    font.setPixelSize(size)
    return font


class Overlay(QWidget):
    clicked = Signal()

    def __init__(self, preview=False, parent=None):
        flags = (
            Qt.WindowType.Widget
            if preview
            else (
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
                | Qt.WindowType.WindowDoesNotAcceptFocus
            )
        )
        super().__init__(parent, flags)
        self.preview = preview
        self.frame = Display("", (62, 255, 81))
        self.path = QPainterPath()
        self._phase_at = perf_counter()
        self._phase = 0.0
        self.animation = QTimer(self, interval=33)
        self.animation.timeout.connect(self.update)
        if not preview:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self.setAccessibleName("GameOVER parental timer")
            self.setToolTip("Parental controls")
            self.screen = None
            QApplication.instance().primaryScreenChanged.connect(self.bind_screen)
            self.bind_screen(QApplication.primaryScreen())

    def bind_screen(self, screen):
        if self.screen is not None:
            self.screen.geometryChanged.disconnect(self.reposition)
        self.screen = screen
        if screen is not None:
            screen.geometryChanged.connect(self.reposition)
            self.reposition()

    def reposition(self, *_):
        if self.screen is not None:
            screen = self.screen.geometry()
            self.move(screen.right() - self.width() - MARGIN + 1, screen.top() + MARGIN)

    def _pulse(self, at: float) -> float:
        return self._phase + tau * self.frame.pulse_hz * (at - self._phase_at)

    def present(self, frame: Display, size: int) -> None:
        at = perf_counter()
        self._phase = self._pulse(at) % tau if self.frame.pulse_hz and frame.pulse_hz else 0
        self._phase_at, self.frame = at, frame
        font = countdown_font(size * frame.scale)
        metrics = QFontMetricsF(font)
        self.path = QPainterPath()
        self.path.addText(QPointF(0, 0), font, frame.text)
        bounds = self.path.boundingRect()
        self.path.translate(TEXT_PAD - bounds.left(), TEXT_PAD - bounds.top())
        width = max(bounds.width(), metrics.horizontalAdvance(frame.text))
        self.setFixedSize(int(width + 2 * TEXT_PAD + 1), int(bounds.height() + 2 * TEXT_PAD + 1))
        if not self.preview:
            self.reposition()
        self._sync_animation()
        self.update()

    def _sync_animation(self):
        if self.frame.pulse_hz and self.isVisible():
            if not self.animation.isActive():
                self.animation.start()
        else:
            self.animation.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_animation()

    def hideEvent(self, event):
        self.animation.stop()
        super().hideEvent(event)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(18, 12, 22, 235), 2))
        painter.drawPath(self.path)
        color = QColor(*self.frame.color)
        if self.frame.pulse_hz:
            color.setAlphaF(0.72 + 0.28 * (1 + cos(self._pulse(perf_counter()))) / 2)
        painter.fillPath(self.path, color)

    def mouseReleaseEvent(self, event):
        if not self.preview and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def closeEvent(self, event):
        if self.preview:
            super().closeEvent(event)
        else:
            event.ignore()
