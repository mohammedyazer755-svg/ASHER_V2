"""Central native keyboard, accessible metadata, and focus presentation policy."""
from __future__ import annotations
import re
from shiboken6 import isValid
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QWidget, QAbstractButton, QLineEdit, QAbstractSpinBox,
    QComboBox, QAbstractItemView, QTabBar, QSlider, QScrollBar, QTextEdit, QPlainTextEdit, QFormLayout,
    QApplication, QHeaderView)
from .theme_tokens import PALETTE, accessible_text_color

INTERACTIVE = (QAbstractButton, QLineEdit, QAbstractSpinBox, QComboBox, QAbstractItemView,
               QTabBar, QSlider, QScrollBar, QTextEdit, QPlainTextEdit)


class FocusRing(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for width, alpha in ((8, 30), (5, 70), (2, 255)):
            color = QColor(PALETTE['accent']); color.setAlpha(alpha)
            painter.setPen(QPen(color, width))
            painter.drawRoundedRect(self.rect().adjusted(4,4,-4,-4), 8, 8)


class AccessibilityPolicy(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._rings = {}
        QApplication.instance().installEventFilter(self)
        self.refresh()

    def refresh(self):
        labels = {}
        for form in self.window.findChildren(QFormLayout):
            for row in range(form.rowCount()):
                field = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
                label = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if field and label and field.widget() and label.widget():
                    widget = label.widget()
                    if hasattr(widget, 'text'):
                        labels[field.widget()] = widget.text()
                        if hasattr(widget, 'setBuddy'):
                            widget.setBuddy(field.widget())
        for widget in self.window.findChildren(QWidget):
            self._prepare(widget, labels.get(widget, ''))

    def _prepare(self, widget, label=''):
        # Parent and label styles also contain legacy text colors.
        style = widget.styleSheet()
        if style:
            repaired = re.sub(
                r'(?<![-\w])color\s*:\s*(#[0-9a-fA-F]{6})',
                lambda m: 'color: ' + (PALETTE['canvas'] if m.group(1).lower() == PALETTE['canvas']
                                       else accessible_text_color(m.group(1), PALETTE['elevated'])),
                style,
            )
            if repaired != style:
                widget.setStyleSheet(repaired)
        if not isinstance(widget, INTERACTIVE) or isinstance(widget, QHeaderView):
            return
        name = widget.accessibleName() or label
        if not name and isinstance(widget, QAbstractButton):
            name = widget.text().replace('&', '')
        if not name and isinstance(widget, QLineEdit):
            name = widget.placeholderText()
            parent = widget.parentWidget()
            while not name and parent is not None and parent is not self.window:
                if isinstance(parent, QAbstractItemView):
                    name = 'Edit selected memory value' if parent.objectName() == 'memoryTable' else 'Edit selected value'
                elif parent.accessibleName():
                    name = parent.accessibleName()
                parent = parent.parentWidget()
        if not name and isinstance(widget, QScrollBar):
            name = 'Vertical scrolling' if widget.orientation() == Qt.Orientation.Vertical else 'Horizontal scrolling'
        if not name and isinstance(widget, QAbstractItemView):
            name = ' '.join(widget.horizontalHeaderItem(i).text() for i in range(widget.columnCount()) if widget.horizontalHeaderItem(i)) if hasattr(widget, 'horizontalHeaderItem') else 'Items'
        name = name or widget.objectName() or ('Settings sections' if isinstance(widget,QTabBar) else 'Value')
        widget.setAccessibleName(name)
        if not widget.accessibleDescription():
            widget.setAccessibleDescription(widget.toolTip() or f'{name}. Use Tab and Shift+Tab to move focus; Return activates buttons.')
        widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if not widget.property('asherAccessible'):
            widget.setProperty('asherAccessible', True)
            widget.installEventFilter(self)

    def _owned(self, widget):
        return isValid(self.window) and isinstance(widget, QWidget) and isValid(widget) and (widget is self.window or self.window.isAncestorOf(widget))

    def detach(self):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        # Closed windows can remain alive until Python/Qt garbage collection.
        # Remove filters on their children as well, before deferred destruction.
        if isValid(self.window):
            for widget in self.window.findChildren(QWidget):
                if isValid(widget) and widget.property('asherAccessible'):
                    widget.removeEventFilter(self)
                    widget.setProperty('asherAccessible', False)
        for ring in self._rings.values():
            if isValid(ring):
                ring.hide()
                ring.deleteLater()
        self._rings.clear()

    def eventFilter(self, widget, event):
        kind = event.type()
        if kind not in (QEvent.Type.Show, QEvent.Type.ShortcutOverride, QEvent.Type.FocusIn,
                        QEvent.Type.FocusOut, QEvent.Type.Resize, QEvent.Type.Hide,
                        QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            return False
        if not self._owned(widget):
            return False
        if kind == QEvent.Type.FocusOut and getattr(self.window, "_ptt_key_held", False):
            self.window._ptt_key_held = False
            self.window.end_push_to_talk()
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and event.key() == Qt.Key.Key_Space:
            handle_space = getattr(self.window, "_handle_global_ptt_key", None)
            if callable(handle_space) and handle_space(widget, event):
                return True
        if kind == QEvent.Type.Show:
            self._prepare(widget)
            for child in widget.findChildren(QWidget):
                self._prepare(child)
        if kind == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            # A delegate must get Escape to discard its edit before the window's
            # global cancellation shortcut. This does not approve any action.
            if isinstance(widget, QLineEdit):
                parent = widget.parentWidget()
                while parent is not None and parent is not self.window:
                    if isinstance(parent, QAbstractItemView):
                        event.accept()
                        return True
                    parent = parent.parentWidget()
        if kind == QEvent.Type.FocusIn:
            if not isinstance(widget, INTERACTIVE) or isinstance(widget, QHeaderView):
                return False
            self._prepare(widget)
            ring = self._rings.get(widget)
            if ring is None:
                ring = FocusRing(widget)
                self._rings[widget] = ring
                widget.destroyed.connect(lambda _=None, owner=widget: self._rings.pop(owner, None))
            ring.setGeometry(widget.rect()); ring.show(); ring.raise_()
        elif kind == QEvent.Type.Resize and widget in self._rings:
            self._rings[widget].setGeometry(widget.rect())
        elif kind in (QEvent.Type.FocusOut, QEvent.Type.Hide):
            if widget in self._rings:
                self._rings[widget].hide()
            if isinstance(widget, QAbstractButton) and widget.property('pushToTalk') and widget.isDown():
                widget.setDown(False); widget.released.emit()
        elif kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and isinstance(widget, QAbstractButton):
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and widget.property('pushToTalk'):
                if not event.isAutoRepeat():
                    pressed = kind == QEvent.Type.KeyPress
                    widget.setDown(pressed)
                    (widget.pressed if pressed else widget.released).emit()
                return True
            if kind == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
                widget.click(); return True
        return super().eventFilter(widget, event)
