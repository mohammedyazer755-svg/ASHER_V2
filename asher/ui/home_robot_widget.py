"""Dedicated 3D tactical robot centerpiece for the Home / Workspace hero panel.

Renders an original, dark tactical, elegant 3D robotic AI guardian with
armored graphite/obsidian plating, glowing cyan-blue optics, a chest arc reactor,
holographic energy pedestal, and state-reactive lighting.
"""

from __future__ import annotations

import math
import os
import time
from typing import Any

from asher.core.state import AssistantState

try:
    from PySide6.QtCore import QPointF, QRectF, QTimer, Qt
    from PySide6.QtGui import (
        QBrush,
        QColor,
        QConicalGradient,
        QFont,
        QFontDatabase,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPen,
        QPolygonF,
        QRadialGradient,
    )
    from PySide6.QtWidgets import QSizePolicy, QWidget

    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False


if QT_AVAILABLE:

    class HomeRobotWidget(QWidget):
        """High-end 3D tactical robot guardian centerpiece for the Home workspace.

        Local-first, hardware-accelerated vector 3D rendering with zero external
        dependencies, zero network calls, and instant startup.
        """

        def __init__(self, parent: QWidget | None = None) -> None:
            super().__init__(parent)
            self.setMinimumSize(250, 250)
            self.setMaximumSize(680, 680)
            self.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Expanding,
            )
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

            self._state = AssistantState.STANDBY
            self._phase = 0.0
            self._audio_level = 0.0
            self._display_activity = 0.0
            self._last_frame_time = time.monotonic()
            self._reduced_motion = False
            self._animation_intensity = 1.0
            self._cinematic_mode = True
            self._transparent_canvas = True

            # Particle drift state (local coordinates)
            self._particles: list[dict[str, float]] = []
            for i in range(28):
                self._particles.append({
                    "x": ((i * 37 + 13) % 100) / 100.0,
                    "y": ((i * 59 + 29) % 100) / 100.0,
                    "speed": 0.035 + (i % 5) * 0.02,
                    "size": 0.8 + (i % 4) * 0.6,
                    "alpha": 0.15 + (i % 6) * 0.12,
                    "phase": float(i),
                })

            self._timer = QTimer(self)
            self._timer.setInterval(16)  # ~60 FPS
            self._timer.timeout.connect(self._advance)
            self._timer.start()

        @property
        def state(self) -> AssistantState:
            return self._state

        def set_state(self, state: AssistantState | str) -> None:
            if not isinstance(state, AssistantState):
                try:
                    state = AssistantState(str(state))
                except ValueError:
                    return
            if state == self._state:
                return
            self._state = state
            self.update()

        def set_audio_level(self, level: float) -> None:
            try:
                clamped = max(0.0, min(1.0, float(level)))
            except (TypeError, ValueError, OverflowError):
                clamped = 0.0
            self._audio_level = clamped
            if not self._reduced_motion:
                self.update()

        def set_cinematic_mode(self, enabled: bool) -> None:
            self._cinematic_mode = bool(enabled)
            self.update()

        def set_transparent_canvas(self, enabled: bool) -> None:
            self._transparent_canvas = bool(enabled)
            self.update()

        def set_reduced_motion(self, enabled: bool) -> None:
            self._reduced_motion = bool(enabled)
            self.update()

        def set_animation_intensity(self, intensity: float) -> None:
            self._animation_intensity = max(0.0, min(1.0, float(intensity)))
            self.update()

        def showEvent(self, event: Any) -> None:  # noqa: N802
            super().showEvent(event)
            self._last_frame_time = time.monotonic()
            if not self._timer.isActive():
                self._timer.start()

        def hideEvent(self, event: Any) -> None:  # noqa: N802
            self._timer.stop()
            super().hideEvent(event)

        def _advance(self) -> None:
            now = time.monotonic()
            dt = max(0.001, min(0.1, now - self._last_frame_time))
            self._last_frame_time = now

            if self._reduced_motion or self._animation_intensity <= 0.0:
                return

            speed = 1.0
            if self._state is AssistantState.LISTENING:
                speed = 1.35
            elif self._state in {AssistantState.THINKING, AssistantState.EXECUTING}:
                speed = 2.0
            elif self._state is AssistantState.SPEAKING:
                speed = 1.5 + self._audio_level * 1.6
            elif self._state is AssistantState.TRANSCRIBING:
                speed = 1.65

            self._phase += dt * speed * self._animation_intensity

            target = self._target_activity()
            self._display_activity += (target - self._display_activity) * min(1.0, dt * 6.0)

            self.update()

        def _target_activity(self) -> float:
            if self._state is AssistantState.SPEAKING:
                return 0.65 + 0.35 * self._audio_level
            if self._state is AssistantState.LISTENING:
                return 0.50 + 0.50 * self._audio_level
            if self._state in {AssistantState.THINKING, AssistantState.EXECUTING}:
                return 0.85
            if self._state is AssistantState.TRANSCRIBING:
                return 0.60
            if self._state in {AssistantState.ERROR, AssistantState.STOPPED}:
                return 0.40
            return 0.15

        # ------------------------------------------------------------------
        # Main Painting Pipeline
        # ------------------------------------------------------------------

        def paintEvent(self, _event: Any) -> None:  # noqa: N802
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

            width = float(self.width())
            height = float(self.height())
            if width <= 10 or height <= 10:
                return

            center_x = width / 2.0
            center_y = height * 0.48
            scale = min(width / 390.0, height / 390.0)

            colors = self._resolve_palette()

            # Atmospheric depth and energy pedestal
            self._draw_ambient_atmosphere(painter, center_x, center_y, width, height, colors)
            self._draw_particles(painter, width, height, colors)
            self._draw_energy_pedestal(painter, center_x, height * 0.87, scale, colors)

            # Idle micro-movement / breathing
            breath_y = 0.0
            if not self._reduced_motion:
                breath_y = math.sin(self._phase * 1.5) * 3.2 * self._animation_intensity

            painter.save()
            painter.translate(center_x, center_y + breath_y)
            painter.scale(scale, scale)

            # Draw the 3D tactical robot centerpiece
            self._draw_robot_chassis(painter, colors)

            painter.restore()

        # ------------------------------------------------------------------
        # Palette & Theming
        # ------------------------------------------------------------------

        def _resolve_palette(self) -> dict[str, QColor]:
            is_error = self._state in {AssistantState.ERROR, AssistantState.STOPPED}
            is_active = self._state in {AssistantState.LISTENING, AssistantState.SPEAKING}
            is_processing = self._state in {AssistantState.TRANSCRIBING, AssistantState.THINKING, AssistantState.EXECUTING}

            if is_error:
                primary = QColor("#FF3D00")
                glow = QColor("#FF5722")
                accent = QColor("#FF9100")
                rim = QColor("#FF1744")
                core = QColor("#FFD600")
            elif is_active:
                primary = QColor("#00E5FF")
                glow = QColor("#00B0FF")
                accent = QColor("#D946EF")
                rim = QColor("#7852FF")
                core = QColor("#E0F7FF")
            elif is_processing:
                primary = QColor("#00E5FF")
                glow = QColor("#7852FF")
                accent = QColor("#E040FB")
                rim = QColor("#0077FE")
                core = QColor("#C3B5FF")
            else:
                primary = QColor("#00D4FF")
                glow = QColor("#0066FE")
                accent = QColor("#9C27B0")
                rim = QColor("#7852FF")
                core = QColor("#B3E5FC")

            return {
                "primary": primary,
                "glow": glow,
                "accent": accent,
                "rim": rim,
                "core": core,
                "metal_dark": QColor("#070B14"),
                "metal_body": QColor("#0F1726"),
                "metal_plate": QColor("#18243A"),
                "metal_highlight": QColor("#2C3E5F"),
                "metal_bevel": QColor("#4B648E"),
                "specular": QColor("#9AB3DC"),
            }

        # ------------------------------------------------------------------
        # Background, Atmosphere & Pedestal
        # ------------------------------------------------------------------

        def _draw_ambient_atmosphere(
            self,
            painter: QPainter,
            cx: float,
            cy: float,
            w: float,
            h: float,
            c: dict[str, QColor],
        ) -> None:
            bg_glow = QRadialGradient(QPointF(cx, cy * 0.95), min(w, h) * 0.58)
            rim_color = QColor(c["rim"])
            rim_color.setAlpha(30)
            glow_color = QColor(c["glow"])
            glow_color.setAlpha(18)
            bg_glow.setColorAt(0.0, rim_color)
            bg_glow.setColorAt(0.50, glow_color)
            bg_glow.setColorAt(1.0, QColor(0, 0, 0, 0))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(bg_glow))
            painter.drawRect(QRectF(0, 0, w, h))

        def _draw_particles(
            self,
            painter: QPainter,
            w: float,
            h: float,
            c: dict[str, QColor],
        ) -> None:
            if self._reduced_motion:
                return

            painter.save()
            for p in self._particles:
                y = (p["y"] - (self._phase * p["speed"] * 0.08)) % 1.0
                x = p["x"] + math.sin(self._phase * 0.8 + p["phase"]) * 0.03
                px = x * w
                py = y * h

                is_cyan = (int(p["phase"]) % 2 == 0)
                base = c["primary"] if is_cyan else c["accent"]
                alpha = int(p["alpha"] * 255 * (0.4 + 0.6 * math.sin(self._phase + p["phase"])))
                alpha = max(0, min(255, alpha))

                color = QColor(base)
                color.setAlpha(alpha)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawEllipse(QPointF(px, py), p["size"], p["size"])
            painter.restore()

        def _draw_energy_pedestal(
            self,
            painter: QPainter,
            cx: float,
            base_y: float,
            scale: float,
            c: dict[str, QColor],
        ) -> None:
            painter.save()

            # Soft base ground glow
            ground_glow = QRadialGradient(QPointF(cx, base_y), 180.0 * scale)
            g_color = QColor(c["primary"])
            g_color.setAlpha(46)
            ground_glow.setColorAt(0.0, g_color)
            accent_glow = QColor(c["accent"])
            accent_glow.setAlpha(24)
            ground_glow.setColorAt(0.48, accent_glow)
            ground_glow.setColorAt(1.0, QColor(0, 0, 0, 0))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(ground_glow))
            painter.drawEllipse(QPointF(cx, base_y), 180.0 * scale, 36.0 * scale)

            # Concentric perspective energy rings
            for i in range(3):
                ring_w = (145.0 - i * 28.0) * scale
                ring_h = (27.0 - i * 5.5) * scale
                offset_y = base_y + i * 4.0 * scale

                ring_grad = QLinearGradient(cx - ring_w, offset_y, cx + ring_w, offset_y)
                r_prim = QColor(c["primary"])
                r_rim = QColor(c["rim"])
                r_prim.setAlpha(max(10, int(85 - i * 22)))
                r_rim.setAlpha(max(10, int(115 - i * 25)))

                ring_grad.setColorAt(0.0, QColor(r_rim.red(), r_rim.green(), r_rim.blue(), 0))
                ring_grad.setColorAt(0.25, r_rim)
                ring_grad.setColorAt(0.50, r_prim)
                ring_grad.setColorAt(0.75, r_rim)
                ring_grad.setColorAt(1.0, QColor(r_rim.red(), r_rim.green(), r_rim.blue(), 0))

                pen_width = max(0.8, (1.6 - i * 0.3) * scale)
                painter.setPen(QPen(QBrush(ring_grad), pen_width))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QPointF(cx, offset_y), ring_w, ring_h)

            # Rotating holographic telemetry ticks
            rot = self._phase * 0.35 if not self._reduced_motion else 0.0
            num_ticks = 14
            for t in range(num_ticks):
                angle = rot + t * (2.0 * math.pi / num_ticks)
                tx = cx + math.cos(angle) * (146.0 * scale)
                ty = base_y + math.sin(angle) * (27.0 * scale)

                depth_factor = 0.45 + 0.55 * math.sin(angle)
                tick_color = QColor(c["primary"])
                tick_color.setAlpha(int(150 * depth_factor))
                painter.setPen(QPen(tick_color, 1.2 * scale))
                painter.drawLine(QPointF(tx, ty - 2.5 * scale), QPointF(tx, ty + 2.5 * scale))

            painter.restore()

        # ------------------------------------------------------------------
        # 3D Tactical Robot Geometry & Shading
        # ------------------------------------------------------------------

        def _draw_robot_chassis(self, painter: QPainter, c: dict[str, QColor]) -> None:
            self._draw_back_chassis(painter, c)
            self._draw_shoulders(painter, c)
            self._draw_neck(painter, c)
            self._draw_chest_chassis(painter, c)
            self._draw_energy_core(painter, c)
            self._draw_head(painter, c)
            self._draw_eyes_and_visor(painter, c)

        def _draw_back_chassis(self, painter: QPainter, c: dict[str, QColor]) -> None:
            back = QPainterPath()
            back.moveTo(-118, 75)
            back.lineTo(-78, -6)
            back.lineTo(-40, -32)
            back.lineTo(40, -32)
            back.lineTo(78, -6)
            back.lineTo(118, 75)
            back.lineTo(76, 112)
            back.lineTo(46, 136)
            back.lineTo(-46, 136)
            back.lineTo(-76, 112)
            back.closeSubpath()

            grad = QLinearGradient(0, -35, 0, 136)
            grad.setColorAt(0.0, c["metal_dark"])
            grad.setColorAt(0.50, c["metal_body"])
            grad.setColorAt(1.0, c["metal_dark"])

            painter.setPen(QPen(c["metal_bevel"], 1.1))
            painter.setBrush(QBrush(grad))
            painter.drawPath(back)

        def _draw_shoulders(self, painter: QPainter, c: dict[str, QColor]) -> None:
            for side in (-1, 1):
                # Primary shoulder pauldron
                p1 = QPainterPath()
                p1.moveTo(side * 64, -10)
                p1.lineTo(side * 124, 14)
                p1.lineTo(side * 130, 56)
                p1.lineTo(side * 78, 64)
                p1.lineTo(side * 52, 28)
                p1.closeSubpath()

                grad1 = QLinearGradient(side * 60, -10, side * 132, 64)
                rim_light = c["rim"] if side < 0 else c["glow"]
                grad1.setColorAt(0.0, c["metal_highlight"])
                grad1.setColorAt(0.40, c["metal_plate"])
                grad1.setColorAt(0.85, c["metal_body"])
                grad1.setColorAt(1.0, rim_light)

                painter.setPen(QPen(c["metal_bevel"], 1.1))
                painter.setBrush(QBrush(grad1))
                painter.drawPath(p1)

                # Chamfered specular highlight line
                p1_chamfer = QPainterPath()
                p1_chamfer.moveTo(side * 66, -8)
                p1_chamfer.lineTo(side * 122, 16)
                painter.setPen(QPen(c["specular"], 1.1))
                painter.drawPath(p1_chamfer)

                # Secondary beveled shoulder tier
                p2 = QPainterPath()
                p2.moveTo(side * 72, 10)
                p2.lineTo(side * 117, 26)
                p2.lineTo(side * 120, 50)
                p2.lineTo(side * 76, 44)
                p2.closeSubpath()

                grad2 = QLinearGradient(side * 72, 10, side * 120, 50)
                grad2.setColorAt(0.0, c["metal_plate"])
                grad2.setColorAt(1.0, c["metal_dark"])

                painter.setPen(QPen(c["metal_highlight"], 0.8))
                painter.setBrush(QBrush(grad2))
                painter.drawPath(p2)

                # Glowing micro-seams along pauldron edge
                conduit = QPainterPath()
                conduit.moveTo(side * 76, 54)
                conduit.lineTo(side * 114, 46)

                conduit_pen = QPen(c["primary"], 1.5)
                painter.setPen(conduit_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(conduit)

        def _draw_neck(self, painter: QPainter, c: dict[str, QColor]) -> None:
            neck = QPainterPath()
            neck.moveTo(-22, -32)
            neck.lineTo(-18, -68)
            neck.lineTo(18, -68)
            neck.lineTo(22, -32)
            neck.closeSubpath()

            grad = QLinearGradient(0, -68, 0, -32)
            grad.setColorAt(0.0, c["metal_dark"])
            grad.setColorAt(0.50, c["metal_body"])
            grad.setColorAt(1.0, c["metal_plate"])

            painter.setPen(QPen(c["metal_bevel"], 1.0))
            painter.setBrush(QBrush(grad))
            painter.drawPath(neck)

            # Hydraulic piston ribs
            for y_off in (-58, -48, -38):
                rib = QPainterPath()
                rib.moveTo(-16, y_off)
                rib.lineTo(16, y_off)
                painter.setPen(QPen(c["metal_bevel"], 1.5))
                painter.drawPath(rib)

            # Collar armor plating
            for side in (-1, 1):
                collar = QPainterPath()
                collar.moveTo(side * 8, -32)
                collar.lineTo(side * 44, -26)
                collar.lineTo(side * 38, -10)
                collar.lineTo(side * 6, -16)
                collar.closeSubpath()

                c_grad = QLinearGradient(0, -32, side * 42, -10)
                c_grad.setColorAt(0.0, c["metal_highlight"])
                c_grad.setColorAt(1.0, c["metal_plate"])

                painter.setPen(QPen(c["metal_bevel"], 1.0))
                painter.setBrush(QBrush(c_grad))
                painter.drawPath(collar)

                # Clavicle illuminated energy seam
                seam = QPainterPath()
                seam.moveTo(side * 10, -20)
                seam.lineTo(side * 40, -14)
                painter.setPen(QPen(c["primary"], 1.5))
                painter.drawPath(seam)

        def _draw_chest_chassis(self, painter: QPainter, c: dict[str, QColor]) -> None:
            for side in (-1, 1):
                pec = QPainterPath()
                pec.moveTo(side * 6, -12)
                pec.lineTo(side * 54, -6)
                pec.lineTo(side * 64, 38)
                pec.lineTo(side * 28, 68)
                pec.lineTo(side * 6, 54)
                pec.lineTo(side * 6, 26)
                pec.arcTo(QRectF(-26, 3, 52, 52), 90 if side < 0 else 90, -90 if side < 0 else 90)
                pec.closeSubpath()

                pec_grad = QLinearGradient(0, -12, side * 64, 68)
                pec_grad.setColorAt(0.0, c["metal_highlight"])
                pec_grad.setColorAt(0.35, c["metal_plate"])
                pec_grad.setColorAt(0.80, c["metal_body"])
                rim_reflection = c["rim"] if side < 0 else c["glow"]
                pec_grad.setColorAt(1.0, rim_reflection)

                painter.setPen(QPen(c["metal_bevel"], 1.2))
                painter.setBrush(QBrush(pec_grad))
                painter.drawPath(pec)

                # Specular chamfer line along top ridge
                top_ridge = QPainterPath()
                top_ridge.moveTo(side * 8, -10)
                top_ridge.lineTo(side * 52, -4)
                painter.setPen(QPen(c["specular"], 1.1))
                painter.drawPath(top_ridge)

                # Segmented abdominal plating (Upper tier)
                ab1 = QPainterPath()
                ab1.moveTo(side * 5, 58)
                ab1.lineTo(side * 24, 68)
                ab1.lineTo(side * 20, 84)
                ab1.lineTo(side * 5, 76)
                ab1.closeSubpath()

                ab1_grad = QLinearGradient(0, 58, side * 24, 84)
                ab1_grad.setColorAt(0.0, c["metal_highlight"])
                ab1_grad.setColorAt(1.0, c["metal_plate"])
                painter.setPen(QPen(c["metal_bevel"], 0.9))
                painter.setBrush(QBrush(ab1_grad))
                painter.drawPath(ab1)

                # Segmented abdominal plating (Lower tier)
                ab2 = QPainterPath()
                ab2.moveTo(side * 5, 80)
                ab2.lineTo(side * 19, 88)
                ab2.lineTo(side * 15, 106)
                ab2.lineTo(side * 5, 98)
                ab2.closeSubpath()

                ab2_grad = QLinearGradient(0, 80, side * 19, 106)
                ab2_grad.setColorAt(0.0, c["metal_plate"])
                ab2_grad.setColorAt(1.0, c["metal_dark"])
                painter.setPen(QPen(c["metal_bevel"], 0.9))
                painter.setBrush(QBrush(ab2_grad))
                painter.drawPath(ab2)

                # Oblique flank armor
                oblique = QPainterPath()
                oblique.moveTo(side * 28, 72)
                oblique.lineTo(side * 56, 76)
                oblique.lineTo(side * 42, 108)
                oblique.lineTo(side * 24, 94)
                oblique.closeSubpath()

                ob_grad = QLinearGradient(side * 24, 72, side * 56, 108)
                ob_grad.setColorAt(0.0, c["metal_plate"])
                ob_grad.setColorAt(1.0, c["metal_dark"])
                painter.setPen(QPen(c["metal_bevel"], 1.0))
                painter.setBrush(QBrush(ob_grad))
                painter.drawPath(oblique)

                # Glowing abdominal conduit
                ab_seam = QPainterPath()
                ab_seam.moveTo(side * 5, 78)
                ab_seam.lineTo(side * 18, 86)
                painter.setPen(QPen(c["primary"], 1.2))
                painter.drawPath(ab_seam)


        def _draw_energy_core(self, painter: QPainter, c: dict[str, QColor]) -> None:
            core_center = QPointF(0, 29)
            core_r = 18.5

            # Outer metallic casing with beveled ring
            outer_ring = QRadialGradient(core_center, core_r + 4.5)
            outer_ring.setColorAt(0.70, c["metal_dark"])
            outer_ring.setColorAt(0.85, c["metal_bevel"])
            outer_ring.setColorAt(1.0, c["metal_dark"])

            painter.setPen(QPen(c["primary"], 1.1))
            painter.setBrush(QBrush(outer_ring))
            painter.drawEllipse(core_center, core_r + 3.2, core_r + 3.2)

            # Ambient reactor glow aura
            pulse = 1.0
            if not self._reduced_motion:
                pulse = 1.0 + math.sin(self._phase * 3.2) * 0.12 + self._display_activity * 0.24

            aura = QRadialGradient(core_center, (core_r + 15.0) * pulse)
            glow_c = QColor(c["primary"])
            glow_c.setAlpha(int(115 * min(1.0, pulse)))
            aura.setColorAt(0.0, glow_c)
            aura.setColorAt(0.55, QColor(c["glow"].red(), c["glow"].green(), c["glow"].blue(), 45))
            aura.setColorAt(1.0, QColor(0, 0, 0, 0))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(aura))
            painter.drawEllipse(core_center, (core_r + 15.0) * pulse, (core_r + 15.0) * pulse)

            # Rotating reactor iris blades
            rot = self._phase * 1.8 if not self._reduced_motion else 0.0
            blade_count = 6
            for b in range(blade_count):
                b_ang = rot + b * (2.0 * math.pi / blade_count)
                bx = core_center.x() + math.cos(b_ang) * 11.5
                by = core_center.y() + math.sin(b_ang) * 11.5
                painter.setPen(QPen(c["metal_bevel"], 1.6))
                painter.drawLine(core_center, QPointF(bx, by))

            # Central plasma sphere
            inner_core = QRadialGradient(core_center, core_r * 0.70)
            inner_core.setColorAt(0.0, QColor("#FFFFFF"))
            inner_core.setColorAt(0.35, c["core"])
            inner_core.setColorAt(0.75, c["primary"])
            inner_core.setColorAt(1.0, c["glow"])

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(inner_core))
            painter.drawEllipse(core_center, core_r * 0.65, core_r * 0.65)

            # Sharp concentric energy ring
            painter.setPen(QPen(QColor("#FFFFFF"), 0.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(core_center, core_r * 0.35, core_r * 0.35)

        def _draw_head(self, painter: QPainter, c: dict[str, QColor]) -> None:
            dome = QPainterPath()
            dome.moveTo(-36, -78)
            dome.cubicTo(-38, -128, 38, -128, 36, -78)
            dome.lineTo(34, -58)
            dome.lineTo(-34, -58)
            dome.closeSubpath()

            dome_grad = QLinearGradient(0, -128, 0, -58)
            dome_grad.setColorAt(0.0, c["metal_highlight"])
            dome_grad.setColorAt(0.40, c["metal_plate"])
            dome_grad.setColorAt(0.85, c["metal_body"])
            dome_grad.setColorAt(1.0, c["metal_dark"])

            painter.setPen(QPen(c["metal_bevel"], 1.2))
            painter.setBrush(QBrush(dome_grad))
            painter.drawPath(dome)

            # Central Cranial Crest
            crest = QPainterPath()
            crest.moveTo(0, -126)
            crest.lineTo(-7, -84)
            crest.lineTo(0, -78)
            crest.lineTo(7, -84)
            crest.closeSubpath()

            crest_grad = QLinearGradient(0, -126, 0, -78)
            crest_grad.setColorAt(0.0, c["specular"])
            crest_grad.setColorAt(1.0, c["metal_highlight"])

            painter.setPen(QPen(c["metal_bevel"], 0.9))
            painter.setBrush(QBrush(crest_grad))
            painter.drawPath(crest)

            # Temple Guards & Ear Sensor Nodes
            for side in (-1, 1):
                temple = QPainterPath()
                temple.moveTo(side * 34, -86)
                temple.lineTo(side * 43, -72)
                temple.lineTo(side * 39, -52)
                temple.lineTo(side * 30, -58)
                temple.closeSubpath()

                t_grad = QLinearGradient(side * 30, -86, side * 43, -52)
                t_grad.setColorAt(0.0, c["rim"] if side < 0 else c["glow"])
                t_grad.setColorAt(0.50, c["metal_plate"])
                t_grad.setColorAt(1.0, c["metal_dark"])

                painter.setPen(QPen(c["metal_bevel"], 1.0))
                painter.setBrush(QBrush(t_grad))
                painter.drawPath(temple)

                s_node = QPainterPath()
                s_node.moveTo(side * 40, -68)
                s_node.lineTo(side * 37, -56)
                painter.setPen(QPen(c["primary"], 1.2))
                painter.drawPath(s_node)

            # Faceted Faceplate (Cheeks and Jaw)
            face = QPainterPath()
            face.moveTo(-28, -74)
            face.lineTo(28, -74)
            face.lineTo(26, -52)
            face.lineTo(14, -36)
            face.lineTo(0, -32)
            face.lineTo(-14, -36)
            face.lineTo(-26, -52)
            face.closeSubpath()

            face_grad = QLinearGradient(0, -74, 0, -32)
            face_grad.setColorAt(0.0, QColor("#090E1A"))
            face_grad.setColorAt(0.60, QColor("#111A2E"))
            face_grad.setColorAt(1.0, QColor("#080D18"))

            painter.setPen(QPen(c["metal_bevel"], 1.1))
            painter.setBrush(QBrush(face_grad))
            painter.drawPath(face)

            # Sculpted Chin Plate
            chin = QPainterPath()
            chin.moveTo(-9, -40)
            chin.lineTo(9, -40)
            chin.lineTo(6, -33)
            chin.lineTo(-6, -33)
            chin.closeSubpath()

            painter.setPen(QPen(c["primary"], 0.8))
            painter.setBrush(QBrush(c["metal_highlight"]))
            painter.drawPath(chin)

        def _draw_eyes_and_visor(self, painter: QPainter, c: dict[str, QColor]) -> None:
            socket = QPainterPath()
            socket.moveTo(-24, -72)
            socket.lineTo(24, -72)
            socket.lineTo(22, -60)
            socket.lineTo(0, -57)
            socket.lineTo(-22, -60)
            socket.closeSubpath()

            painter.setPen(QPen(c["metal_dark"], 1.0))
            painter.setBrush(QColor("#03060C"))
            painter.drawPath(socket)

            eye_intensity = 1.0
            if self._state is AssistantState.LISTENING:
                eye_intensity = 1.45 + 0.35 * math.sin(self._phase * 5.0)
            elif self._state is AssistantState.SPEAKING:
                eye_intensity = 1.25 + 0.60 * self._audio_level
            elif self._state in {AssistantState.THINKING, AssistantState.EXECUTING}:
                eye_intensity = 1.15 + 0.30 * math.sin(self._phase * 4.0)

            for side in (-1, 1):
                eye = QPainterPath()
                eye.moveTo(side * 5, -64.5)
                eye.lineTo(side * 19, -67.5)
                eye.lineTo(side * 18, -63.5)
                eye.lineTo(side * 6, -62.5)
                eye.closeSubpath()

                bloom = QRadialGradient(QPointF(side * 12, -65), 14.0 * eye_intensity)
                b_color = QColor(c["primary"])
                b_color.setAlpha(min(220, int(150 * eye_intensity)))
                bloom.setColorAt(0.0, b_color)
                bloom.setColorAt(0.45, QColor(c["glow"].red(), c["glow"].green(), c["glow"].blue(), 45))
                bloom.setColorAt(1.0, QColor(0, 0, 0, 0))

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(bloom))
                painter.drawEllipse(QPointF(side * 12, -65), 14.0 * eye_intensity, 7.0 * eye_intensity)

                eye_fill = QLinearGradient(side * 5, -64, side * 19, -66)
                eye_fill.setColorAt(0.0, QColor("#FFFFFF"))
                eye_fill.setColorAt(0.50, c["core"])
                eye_fill.setColorAt(1.0, c["primary"])

                painter.setPen(QPen(c["primary"], 0.7))
                painter.setBrush(QBrush(eye_fill))
                painter.drawPath(eye)

                pupil = QPainterPath()
                pupil.moveTo(side * 8, -64)
                pupil.lineTo(side * 16, -65.5)
                painter.setPen(QPen(QColor("#FFFFFF"), 0.9))
                painter.drawPath(pupil)

            if self._state is AssistantState.TRANSCRIBING:
                scan_y = -72.0 + (math.sin(self._phase * 4.0) * 0.5 + 0.5) * 13.0
                scan_line = QPainterPath()
                scan_line.moveTo(-22, scan_y)
                scan_line.lineTo(22, scan_y)

                scan_pen = QPen(QColor("#00F0FF"), 1.8)
                painter.setPen(scan_pen)
                painter.drawPath(scan_line)

                scan_glow = QLinearGradient(-22, scan_y, 22, scan_y)
                scan_glow.setColorAt(0.0, QColor(0, 240, 255, 0))
                scan_glow.setColorAt(0.50, QColor(255, 255, 255, 180))
                scan_glow.setColorAt(1.0, QColor(0, 240, 255, 0))
                painter.setPen(QPen(QBrush(scan_glow), 2.8))
                painter.drawPath(scan_line)

            brow = QPainterPath()
            brow.moveTo(-10, -74)
            brow.lineTo(10, -74)
            painter.setPen(QPen(c["primary"], 1.1))
            painter.drawPath(brow)
