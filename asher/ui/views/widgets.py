"""ASHER widgets presentation and UI wiring."""
from __future__ import annotations
import math
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QSizePolicy, QWidget
from typing import Any
from asher.ui.theme_tokens import PALETTE, TYPE_SIZES, RADII


def _draw_line_icon(
    painter: QPainter,
    icon_key: str,
    rect: QRectF,
    color: QColor,
    width: float = 1.55,
) -> None:
    """Draw small font-independent interface icons with restrained linework."""

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    def point(x_value: float, y_value: float) -> QPointF:
        return QPointF(
            rect.left() + rect.width() * x_value,
            rect.top() + rect.height() * y_value,
        )

    def box(
        left: float,
        top: float,
        box_width: float,
        box_height: float,
    ) -> QRectF:
        return QRectF(
            rect.left() + rect.width() * left,
            rect.top() + rect.height() * top,
            rect.width() * box_width,
            rect.height() * box_height,
        )

    path = QPainterPath()
    if icon_key == "home":
        path.moveTo(point(0.12, 0.48))
        path.lineTo(point(0.50, 0.16))
        path.lineTo(point(0.88, 0.48))
        path.moveTo(point(0.22, 0.43))
        path.lineTo(point(0.22, 0.84))
        path.lineTo(point(0.78, 0.84))
        path.lineTo(point(0.78, 0.43))
        path.moveTo(point(0.43, 0.84))
        path.lineTo(point(0.43, 0.62))
        path.lineTo(point(0.57, 0.62))
        path.lineTo(point(0.57, 0.84))
        painter.drawPath(path)
    elif icon_key == "conversation":
        painter.drawRoundedRect(box(0.10, 0.16, 0.80, 0.58), 3.0, 3.0)
        path.moveTo(point(0.30, 0.74))
        path.lineTo(point(0.22, 0.90))
        path.lineTo(point(0.50, 0.74))
        painter.drawPath(path)
        painter.drawLine(point(0.28, 0.39), point(0.72, 0.39))
        painter.drawLine(point(0.28, 0.53), point(0.59, 0.53))
    elif icon_key == "confirmation":
        path.moveTo(point(0.50, 0.10))
        path.lineTo(point(0.82, 0.24))
        path.lineTo(point(0.77, 0.64))
        path.cubicTo(point(0.73, 0.78), point(0.60, 0.87), point(0.50, 0.92))
        path.cubicTo(point(0.40, 0.87), point(0.27, 0.78), point(0.23, 0.64))
        path.lineTo(point(0.18, 0.24))
        path.closeSubpath()
        painter.drawPath(path)
        path = QPainterPath(point(0.34, 0.50))
        path.lineTo(point(0.46, 0.62))
        path.lineTo(point(0.68, 0.37))
        painter.drawPath(path)
    elif icon_key == "memory":
        painter.drawEllipse(box(0.17, 0.12, 0.66, 0.25))
        painter.drawArc(box(0.17, 0.30, 0.66, 0.25), 180 * 16, 180 * 16)
        painter.drawArc(box(0.17, 0.50, 0.66, 0.25), 180 * 16, 180 * 16)
        painter.drawArc(box(0.17, 0.67, 0.66, 0.20), 180 * 16, 180 * 16)
        painter.drawLine(point(0.17, 0.24), point(0.17, 0.77))
        painter.drawLine(point(0.83, 0.24), point(0.83, 0.77))
    elif icon_key == "voiceguard":
        painter.drawEllipse(box(0.36, 0.16, 0.28, 0.28))
        painter.drawArc(box(0.25, 0.40, 0.50, 0.44), 20 * 16, 140 * 16)
        painter.drawArc(box(0.10, 0.18, 0.28, 0.56), 270 * 16, 180 * 16)
        painter.drawArc(box(0.62, 0.18, 0.28, 0.56), 90 * 16, 180 * 16)
    elif icon_key == "permissions":
        painter.drawRoundedRect(box(0.17, 0.42, 0.66, 0.46), 3.0, 3.0)
        painter.drawArc(box(0.29, 0.10, 0.42, 0.56), 0, 180 * 16)
        painter.drawEllipse(box(0.44, 0.58, 0.12, 0.12))
        painter.drawLine(point(0.50, 0.70), point(0.50, 0.78))
    elif icon_key == "activity":
        path.moveTo(point(0.09, 0.58))
        path.lineTo(point(0.27, 0.58))
        path.lineTo(point(0.38, 0.30))
        path.lineTo(point(0.54, 0.76))
        path.lineTo(point(0.68, 0.43))
        path.lineTo(point(0.91, 0.43))
        painter.drawPath(path)
    elif icon_key == "settings":
        center = point(0.50, 0.50)
        painter.drawEllipse(center, rect.width() * 0.17, rect.height() * 0.17)
        painter.drawEllipse(center, rect.width() * 0.34, rect.height() * 0.34)
        for index in range(8):
            angle = index * math.tau / 8.0
            painter.drawLine(
                point(0.50 + math.cos(angle) * 0.34, 0.50 + math.sin(angle) * 0.34),
                point(0.50 + math.cos(angle) * 0.45, 0.50 + math.sin(angle) * 0.45),
            )
    elif icon_key == "diagnostics":
        painter.drawEllipse(box(0.10, 0.10, 0.80, 0.80))
        path.moveTo(point(0.23, 0.53))
        path.lineTo(point(0.38, 0.53))
        path.lineTo(point(0.46, 0.34))
        path.lineTo(point(0.57, 0.68))
        path.lineTo(point(0.66, 0.47))
        path.lineTo(point(0.79, 0.47))
        painter.drawPath(path)
    elif icon_key == "microphone":
        painter.drawRoundedRect(box(0.35, 0.10, 0.30, 0.51), 5.0, 5.0)
        painter.drawArc(box(0.22, 0.31, 0.56, 0.48), 180 * 16, 180 * 16)
        painter.drawLine(point(0.50, 0.72), point(0.50, 0.88))
        painter.drawLine(point(0.35, 0.88), point(0.65, 0.88))
    elif icon_key == "spark":
        path.moveTo(point(0.50, 0.08))
        path.cubicTo(point(0.48, 0.35), point(0.39, 0.47), point(0.10, 0.50))
        path.cubicTo(point(0.39, 0.53), point(0.48, 0.65), point(0.50, 0.92))
        path.cubicTo(point(0.52, 0.65), point(0.61, 0.53), point(0.90, 0.50))
        path.cubicTo(point(0.61, 0.47), point(0.52, 0.35), point(0.50, 0.08))
        painter.drawPath(path)
    else:
        painter.drawEllipse(box(0.16, 0.16, 0.68, 0.68))
    painter.restore()


class AmbientWorkspace(QWidget):
    """Presentation-only ambient light and wire curves behind the product shell."""

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)


class BrandMark(QWidget):
    """ASHER's compact luminous ring mark, independent of platform glyph fonts."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(42, 42)
        self.setAccessibleName("ASHER brand mark")

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)

        glow = QRadialGradient(center, 20.0)
        glow.setColorAt(0.30, QColor(0, 229, 255, 75))
        glow.setColorAt(0.70, QColor(255, 149, 0, 35))
        glow.setColorAt(1.00, QColor(0, 229, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(center, 20.0, 20.0)

        inner = QRadialGradient(QPointF(17.0, 15.0), 16.0)
        inner.setColorAt(0.00, QColor(6, 26, 52, 250))
        inner.setColorAt(0.60, QColor(3, 12, 26, 252))
        inner.setColorAt(1.00, QColor(2, 5, 11, 255))
        painter.setBrush(QBrush(inner))
        painter.setPen(QPen(QColor(0, 229, 255, 180), 1.0))
        painter.drawEllipse(center, 14.5, 14.5)

        ring = QConicalGradient(center, -35.0)
        ring.setColorAt(0.00, QColor("#00e5ff"))
        ring.setColorAt(0.28, QColor("#0088cc"))
        ring.setColorAt(0.55, QColor("#ff9500"))
        ring.setColorAt(0.78, QColor("#ffb800"))
        ring.setColorAt(1.00, QColor("#00e5ff"))
        ring_pen = QPen(QBrush(ring), 3.2)
        ring_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(ring_pen)
        painter.drawEllipse(center, 12.0, 12.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(240, 252, 255, 235))
        painter.drawEllipse(QPointF(17.4, 15.8), 1.8, 1.8)


class GradientTitle(QWidget):
    """Large ASHER identity with a controlled reference-inspired color sweep."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self.setMinimumHeight(66)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(text)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(370, 68)

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        font = QFont("Segoe UI Variable Display")
        font.setWeight(QFont.Weight.Black)
        point_size = 38.0
        font.setPointSizeF(point_size)
        metrics = QFontMetrics(font)
        available = max(1, self.width() - 4)
        advance = max(1, metrics.horizontalAdvance(self._text))
        if advance > available:
            point_size *= available / advance
            font.setPointSizeF(max(26.0, point_size))
            metrics = QFontMetrics(font)

        gradient = QLinearGradient(0.0, 0.0, float(self.width()), 0.0)
        gradient.setColorAt(0.00, QColor("#edf2f0"))
        gradient.setColorAt(0.34, QColor("#edf2f0"))
        gradient.setColorAt(0.67, QColor("#edf2f0"))
        gradient.setColorAt(1.00, QColor("#edf2f0"))
        painter.setFont(font)
        painter.setPen(QPen(QBrush(gradient), 1.0))
        baseline = (self.height() + metrics.ascent() - metrics.descent()) / 2.0
        painter.drawText(QPointF(1.0, baseline), self._text)


class StatusChipLabel(QLabel):
    """Truthful status pill with a painted tone indicator instead of an emoji."""

    def __init__(
        self,
        text: str,
        tone: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._tone = QColor(tone)
        self.setObjectName("statusChip")
        self.setWordWrap(False)

    def set_tone(self, tone: str) -> None:
        self._tone = QColor(tone)
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(11.0, self.height() / 2.0)
        glow = QColor(self._tone)
        glow.setAlpha(40)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, 5.0, 5.0)
        painter.setBrush(self._tone)
        painter.drawEllipse(center, 2.25, 2.25)


class VectorNavButton(QPushButton):
    """Navigation control with crisp vector line icons at every DPI."""

    def __init__(
        self,
        label: str,
        icon_key: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(label, parent)
        self._icon_key = icon_key
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"{label} navigation")

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.isChecked():
            accent = QLinearGradient(0.0, 7.0, 0.0, float(self.height() - 7))
            accent.setColorAt(0.0, QColor(PALETTE['accent']))
            accent.setColorAt(0.52, QColor(PALETTE['accent']))
            accent.setColorAt(1.0, QColor(PALETTE['accent']))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(accent))
            painter.drawRoundedRect(QRectF(4.0, 9.0, 2.5, self.height() - 18.0), 1.25, 1.25)
        icon_color = QColor(PALETTE['accent'] if self.isChecked() else PALETTE['secondary'])
        _draw_line_icon(
            painter,
            self._icon_key,
            QRectF(15.0, self.height() / 2.0 - 8.5, 17.0, 17.0),
            icon_color,
            1.4,
        )


class CapabilityCard(QPushButton):
    """Clickable real capability destination with painted glass depth."""

    def __init__(
        self,
        title: str,
        description: str,
        icon_key: str,
        accent: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, parent)
        self._title = title
        self._description = description
        self._icon_key = icon_key
        self._accent = QColor(accent)
        self.setObjectName("capabilityCard")
        self.setMinimumHeight(108)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(235, 108)

    def enterEvent(self, event: Any) -> None:  # noqa: N802
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event: Any) -> None:  # noqa: N802
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        shift = 1.0 if self.isDown() else 0.0
        rect = QRectF(self.rect()).adjusted(0.75, 0.75 + shift, -0.75, -0.75 + shift)
        hovered = self.underMouse()

        surface = QLinearGradient(rect.topLeft(), rect.bottomRight())
        tint = QColor(self._accent)
        tint.setAlpha(58 if hovered else 32)
        surface.setColorAt(0.0, QColor(PALETTE['elevated'] if hovered else PALETTE['surface']))
        surface.setColorAt(1.0, QColor(PALETTE['surface']))
        painter.setBrush(QBrush(surface))
        border = QColor(self._accent)
        border.setAlpha(142 if hovered or self.hasFocus() else 57)
        painter.setPen(QPen(border, 1.05))
        painter.drawRoundedRect(rect, RADII['card'], RADII['card'])

        highlight = QLinearGradient(rect.left() + 14.0, 0.0, rect.right() - 14.0, 0.0)
        start = QColor(self._accent)
        start.setAlpha(100 if hovered else 55)
        end = QColor(self._accent)
        end.setAlpha(0)
        highlight.setColorAt(0.0, start)
        highlight.setColorAt(1.0, end)
        painter.setPen(QPen(QBrush(highlight), 1.0))
        painter.drawLine(
            QPointF(rect.left() + 15.0, rect.top() + 1.0),
            QPointF(rect.right() - 15.0, rect.top() + 1.0),
        )

        icon_rect = QRectF(rect.left() + 15.0, rect.top() + 15.0, 38.0, 38.0)
        icon_glow = QRadialGradient(icon_rect.center(), 27.0)
        glow_color = QColor(self._accent)
        glow_color.setAlpha(110 if hovered else 78)
        icon_glow.setColorAt(0.0, glow_color)
        icon_edge = QColor(self._accent)
        icon_edge.setAlpha(16)
        icon_glow.setColorAt(1.0, icon_edge)
        painter.setPen(
            QPen(
                QColor(
                    self._accent.red(),
                    self._accent.green(),
                    self._accent.blue(),
                    64,
                ),
                1.0,
            )
        )
        painter.setBrush(QBrush(icon_glow))
        painter.drawRoundedRect(icon_rect, 11.0, 11.0)
        _draw_line_icon(
            painter,
            self._icon_key,
            icon_rect.adjusted(9.0, 9.0, -9.0, -9.0),
            QColor("#F2EAFF"),
            1.55,
        )

        title_font = QFont("Segoe UI Variable Text", 10)
        title_font.setPixelSize(TYPE_SIZES['body'])
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(PALETTE['primary']))
        title_rect = QRectF(
            icon_rect.right() + 12.0,
            rect.top() + 14.0,
            rect.width() - 93.0,
            40.0,
        )
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title,
        )

        description_font = QFont("Segoe UI Variable Text", 8)
        description_font.setPixelSize(TYPE_SIZES['metadata'])
        painter.setFont(description_font)
        painter.setPen(QColor(PALETTE['secondary']))
        description_rect = QRectF(
            rect.left() + 15.0,
            rect.top() + 66.0,
            rect.width() - 42.0,
            31.0,
        )
        painter.drawText(
            description_rect,
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
            | Qt.TextFlag.TextWordWrap,
            self._description,
        )

        arrow_color = QColor(self._accent)
        arrow_color.setAlpha(230 if hovered else 150)
        arrow_pen = QPen(arrow_color, 1.5)
        arrow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arrow_pen)
        arrow_x = rect.right() - 18.0
        arrow_y = rect.bottom() - 17.0
        painter.drawLine(QPointF(arrow_x - 7.0, arrow_y), QPointF(arrow_x, arrow_y))
        painter.drawLine(QPointF(arrow_x - 3.5, arrow_y - 3.5), QPointF(arrow_x, arrow_y))
        painter.drawLine(QPointF(arrow_x - 3.5, arrow_y + 3.5), QPointF(arrow_x, arrow_y))


class MicActionButton(QPushButton):
    """Reference-inspired microphone action without fabricated activity."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Start listening", parent)
        self.setObjectName("micAction")
        self.setFixedSize(60, 60)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Start listening")

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.setAccessibleName(text)
        self.update()

    def enterEvent(self, event: Any) -> None:  # noqa: N802
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event: Any) -> None:  # noqa: N802
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        active = self.text().casefold().startswith("stop")

        glow = QRadialGradient(center, 29.0)
        glow.setColorAt(
            0.35,
            QColor(0, 229, 255, 90 if self.underMouse() else 55),
        )
        glow.setColorAt(0.72, QColor(255, 149, 0, 40))
        glow.setColorAt(1.0, QColor(0, 229, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(center, 29.0, 29.0)

        face = QLinearGradient(9.0, 8.0, 51.0, 52.0)
        if not active:
            face.setColorAt(0.0, QColor("#00e5ff"))
            face.setColorAt(0.50, QColor("#0088cc"))
            face.setColorAt(1.0, QColor("#004488"))
        else:
            face.setColorAt(0.0, QColor("#ff9500"))
            face.setColorAt(0.50, QColor("#ff6600"))
            face.setColorAt(1.0, QColor("#cc3300"))
        painter.setBrush(QBrush(face))
        painter.setPen(QPen(QColor(0, 229, 255 if not active else 255, 240, 255), 1.2))
        painter.drawEllipse(center, 22.5, 22.5)
        _draw_line_icon(
            painter,
            "microphone",
            QRectF(center.x() - 10.0, center.y() - 10.0, 20.0, 20.0),
            QColor("#FFFFFF"),
            1.6,
        )


class ComposerGlyph(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self.setAccessibleName("ASHER command input")

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        glow = QRadialGradient(QPointF(15.0, 15.0), 15.0)
        glow.setColorAt(0.0, QColor(0, 229, 255, 80))
        glow.setColorAt(1.0, QColor(0, 229, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(QPointF(15.0, 15.0), 15.0, 15.0)
        _draw_line_icon(
            painter,
            "spark",
            QRectF(8.0, 8.0, 14.0, 14.0),
            QColor("#00e5ff"),
            1.3,
        )


class OrbStage(QFrame):
    """Atmospheric stage around the approved Home orb renderer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("orbPresentation")

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
