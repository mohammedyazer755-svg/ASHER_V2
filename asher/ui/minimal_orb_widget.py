"""Bounded 2D vector companion: three rings, no particles, WebGL, or camera."""
from __future__ import annotations
import math
from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import QWidget
from asher.core.state import AssistantState
from .companion_state import orb_phase
from .theme_tokens import PALETTE

class MinimalOrbWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = AssistantState.STANDBY
        self._phase = 'idle'
        self._angle = 0
        self._level = 0.
        self._active = False
        self._reduced_motion = False
        self._timer = QTimer(self); self._timer.setInterval(50)
        self._timer.timeout.connect(self._advance)
        self.setAccessibleName('Asher minimal companion orb')
        self.setAccessibleDescription('Idle. Lightweight 2D state visualization.')
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    def set_state(self, state):
        self._state = state; self._phase = orb_phase(state)
        if self._phase != 'listening':
            self._level = 0.
        self.setAccessibleDescription(f'{state.value.replace("_", " ")}. Lightweight 2D state visualization.')
        self._sync(); self.update()
    def set_audio_level(self, level):
        self._level = level if self._phase == 'listening' else 0.; self.update()
    def set_reduced_motion(self, enabled):
        self._reduced_motion = bool(enabled); self._sync(); self.update()
    def set_active(self, enabled):
        self._active = bool(enabled); self._sync()
    def _sync(self):
        if self._active and self.isVisible() and not self.window().isMinimized() and not self._reduced_motion and self._phase != 'idle':
            self._timer.start()
        else:
            self._timer.stop()
    def _advance(self):
        self._angle = (self._angle + (5 if self._phase == 'thinking' else 2)) % 360
        self.update()
    def showEvent(self, event):
        super().showEvent(event); self._sync()
    def hideEvent(self, event):
        self._timer.stop(); super().hideEvent(event)
    def paintEvent(self, event):
        painter = QPainter(self); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(PALETTE['canvas']))
        radius = min(self.width(), self.height()) * .28
        radius *= 1 + min(1., max(0., self._level)) * .12
        if self._phase == 'speaking' and not self._reduced_motion:
            radius *= 1 + .04 * math.sin(math.radians(self._angle))
        cx, cy = self.width()/2, self.height()/2
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for scale, color, width in ((1.12,'secondary',1),(1.,'accent',3),(.86,'primary',1)):
            painter.setPen(QPen(QColor(PALETTE[color]), width))
            rect = QRectF(cx-radius*scale,cy-radius*scale,radius*scale*2,radius*scale*2)
            if self._phase == 'thinking' and scale == 1.:
                painter.drawArc(rect, int(self._angle*16), 250*16)
            else:
                painter.drawEllipse(rect)
