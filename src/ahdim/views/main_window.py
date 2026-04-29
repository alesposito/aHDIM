from __future__ import annotations

from datetime import datetime
from dataclasses import dataclass
import math

import numpy as np

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ahdim.controllers.app_controller import AppController
from ahdim.models.devices import AppSnapshot, DeviceFamily, DeviceSnapshot, DeviceState, OpticalStageStatus


GRAPHIC_SCALE = 1.0
NOMINAL_PIEZO_STEP_NM = 20.0
# Nominal open-loop KIM count conversion. The Thorlabs piezo inertia actuator
# step is specified as a range; 20 nm is the midpoint used for simulation.
KC1L_PIAK10_DEG_PER_COUNT = 0.4 * NOMINAL_PIEZO_STEP_NM / (25_400_000.0 / 80.0)
KCB1C_MPIA10_DEG_PER_COUNT = math.degrees(0.0076) * NOMINAL_PIEZO_STEP_NM / (25_400_000.0 / 100.0)
M1_COUNTS_PER_DEGREE = 1.0 / KC1L_PIAK10_DEG_PER_COUNT
M2_COUNTS_PER_DEGREE = 1.0 / KCB1C_MPIA10_DEG_PER_COUNT


@dataclass(slots=True)
class MirrorPiezoState:
    pitch_deg: float = 0.0
    yaw_deg: float = 0.0
    pitch_counts: int = 0
    yaw_counts: int = 0


class MirrorDiagram(QSvgWidget):
    def __init__(
        self,
        label: str,
        pitch_deg: float = -4.0,
        yaw_deg: float = 6.0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumSize(64, 64)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.label = label
        self.pitch_deg = pitch_deg
        self.yaw_deg = yaw_deg
        self.update_angles(pitch_deg, yaw_deg)

    def update_angles(self, pitch_deg: float, yaw_deg: float) -> None:
        self.pitch_deg = pitch_deg
        self.yaw_deg = yaw_deg
        self.load(self._render_svg(pitch_deg, yaw_deg).encode("utf-8"))

    def _render_svg(self, pitch_deg: float, yaw_deg: float) -> str:
        pitch = max(-12.0, min(12.0, pitch_deg))
        yaw = max(-12.0, min(12.0, yaw_deg))
        visual_pitch = pitch * 7.5
        visual_yaw = yaw * 7.5
        face_rx = 108.0 * max(0.44, math.cos(math.radians(visual_yaw)))
        face_ry = 108.0 * max(0.44, math.cos(math.radians(visual_pitch)))
        face_cx = 210.0
        face_cy = 220.0
        rim_rx = face_rx + 16.0
        rim_ry = face_ry + 16.0
        ring_rx = face_rx + 28.0
        ring_ry = face_ry + 28.0
        highlight_x = face_cx - face_rx * 0.26 + yaw * 7.2
        highlight_y = face_cy - face_ry * 0.34 - pitch * 7.2
        cross_x = face_cx + yaw * 14.0
        cross_y = face_cy - pitch * 14.0
        normal_x = face_cx + yaw * 18.0
        normal_y = face_cy - pitch * 18.0
        pointer_angle = max(-18.0, min(18.0, yaw * 2.4))
        pointer_shear = max(-18.0, min(18.0, -pitch * 2.4))
        pitch_label = f"{pitch_deg:.1f}"
        yaw_label = f"{yaw_deg:.1f}"

        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="420" viewBox="0 0 420 420">
  <defs>
    <radialGradient id="mirrorFace" cx="0.44" cy="0.28" r="0.78">
      <stop offset="0" stop-color="#ffffff"/>
      <stop offset="0.36" stop-color="#d9d9d9"/>
      <stop offset="0.78" stop-color="#b8b8b8"/>
      <stop offset="1" stop-color="#9f9f9f"/>
    </radialGradient>
    <radialGradient id="shine" cx="0.36" cy="0.24" r="0.34">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.9"/>
      <stop offset="0.52" stop-color="#ffffff" stop-opacity="0.22"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="420" height="420" fill="#ffffff"/>
  <g transform="translate(210 210) scale({GRAPHIC_SCALE:.2f}) translate(-210 -210)">
  <text x="24" y="78" font-family="Segoe UI, Arial, sans-serif" font-size="62" fill="#000000">{self.label}</text>

  <g stroke="#1d1719" stroke-width="28" stroke-linecap="round">
    <line x1="104" y1="104" x2="160" y2="160"/>
    <line x1="316" y1="104" x2="260" y2="160"/>
    <line x1="104" y1="336" x2="160" y2="280"/>
    <line x1="316" y1="336" x2="260" y2="280"/>
  </g>

  <circle cx="{face_cx:.1f}" cy="{face_cy:.1f}" r="136" fill="none" stroke="#9fb0bf" stroke-width="3" stroke-dasharray="8 8"/>
  <ellipse cx="{face_cx:.1f}" cy="{face_cy:.1f}" rx="{ring_rx:.1f}" ry="{ring_ry:.1f}"
           fill="none" stroke="#1d1719" stroke-width="4"/>
  <ellipse cx="{face_cx:.1f}" cy="{face_cy:.1f}" rx="{rim_rx:.1f}" ry="{rim_ry:.1f}"
           fill="#d9d9d9" stroke="#1f326f" stroke-width="3"/>
  <ellipse cx="{face_cx:.1f}" cy="{face_cy:.1f}" rx="{face_rx:.1f}" ry="{face_ry:.1f}"
           fill="url(#mirrorFace)" stroke="#1d1719" stroke-width="4"/>
  <ellipse cx="{highlight_x:.1f}" cy="{highlight_y:.1f}" rx="{max(18.0, face_rx * 0.28):.1f}" ry="{max(12.0, face_ry * 0.18):.1f}"
           fill="url(#shine)" opacity="0.9"/>

  <g transform="rotate({pointer_angle:.2f} {face_cx:.1f} {face_cy:.1f}) skewY({pointer_shear:.2f})">
    <line x1="{face_cx - face_rx:.1f}" y1="{cross_y:.1f}" x2="{face_cx + face_rx:.1f}" y2="{cross_y:.1f}"
          stroke="#ffffff" stroke-width="3" opacity="0.55"/>
    <line x1="{cross_x:.1f}" y1="{face_cy - face_ry:.1f}" x2="{cross_x:.1f}" y2="{face_cy + face_ry:.1f}"
          stroke="#ffffff" stroke-width="3" opacity="0.55"/>
  </g>
  <line x1="{face_cx:.1f}" y1="{face_cy:.1f}" x2="{normal_x:.1f}" y2="{normal_y:.1f}"
        stroke="#3275ff" stroke-width="5" stroke-linecap="round"/>
  <circle cx="{normal_x:.1f}" cy="{normal_y:.1f}" r="9" fill="#3275ff"/>
  <text x="{face_cx - 5:.1f}" y="{face_cy + 6:.1f}" font-family="Segoe UI, Arial, sans-serif" font-size="18" fill="#3275ff">x</text>

  <text x="52" y="396" font-family="Segoe UI, Arial, sans-serif" font-size="60" fill="#000000">{pitch_label}</text>
  <text x="292" y="396" font-family="Segoe UI, Arial, sans-serif" font-size="60" fill="#000000">{yaw_label}</text>
  </g>
</svg>"""


class DeviceLed(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("DeviceLed")
        self.setFixedSize(14, 14)
        self.set_state(DeviceState.OFFLINE)

    def set_state(self, state: DeviceState) -> None:
        led_state = "green" if state == DeviceState.ONLINE else "amber" if state in {DeviceState.PARTIAL, DeviceState.ERROR} else "red"
        self.setProperty("state", led_state)
        self.style().unpolish(self)
        self.style().polish(self)


class PortOverlay(QWidget):
    def __init__(self, ports: tuple[tuple[str, str, float], ...], parent: QWidget) -> None:
        super().__init__(parent)
        self.ports = ports
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        for edge, state, offset in self.ports:
            self._draw_port(painter, edge, state, offset)

    def set_ports(self, ports: tuple[tuple[str, str, float], ...]) -> None:
        self.ports = ports
        self.update()

    def _draw_port(self, painter: QPainter, edge: str, state: str, offset: float) -> None:
        size = max(7.0, min(self.width(), self.height()) * 0.06)
        x = self.width() * offset
        y = self.height() * offset
        if state == "open":
            painter.setBrush(QColor("#75c84f"))
            painter.setPen(QPen(QColor("#193121"), 1.4))
            if edge == "left":
                points = [QPointF(0, y - size), QPointF(0, y + size), QPointF(size * 1.45, y)]
            elif edge == "right":
                points = [
                    QPointF(self.width() - size * 1.45, y),
                    QPointF(self.width(), y - size),
                    QPointF(self.width(), y + size),
                ]
            elif edge == "top":
                points = [QPointF(x - size, 0), QPointF(x + size, 0), QPointF(x, size * 1.45)]
            else:
                points = [
                    QPointF(x, self.height() - size * 1.45),
                    QPointF(x - size, self.height()),
                    QPointF(x + size, self.height()),
                ]
            painter.drawPolygon(QPolygonF(points))
            return

        painter.setBrush(QColor("#ef3d2f"))
        painter.setPen(QPen(QColor("#5f211d"), 1.2))
        square = size * 1.55
        if edge == "left":
            rect = QRectF(0, y - square / 2, square, square)
        elif edge == "right":
            rect = QRectF(self.width() - square, y - square / 2, square, square)
        elif edge == "top":
            rect = QRectF(x - square / 2, 0, square, square)
        else:
            rect = QRectF(x - square / 2, self.height() - square, square, square)
        painter.drawRect(rect)


class IrisApertureView(QWidget):
    def __init__(self, aperture_fraction: float = 0.65, blade_count: int = 12) -> None:
        super().__init__()
        self.aperture_fraction = max(0.0, min(1.0, aperture_fraction))
        self.blade_count = blade_count
        self.setMinimumSize(120, 120)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def set_aperture_fraction(self, value: float) -> None:
        self.aperture_fraction = max(0.0, min(1.0, float(value)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        side = min(self.width(), self.height())
        cx = self.width() / 2
        cy = self.height() / 2
        scaled_side = side * GRAPHIC_SCALE
        ring_r = scaled_side * 0.46
        outer_r = scaled_side * 0.42
        min_aperture_r = scaled_side * 0.018
        max_aperture_r = scaled_side * 0.255
        aperture_r = min_aperture_r + self.aperture_fraction * (max_aperture_r - min_aperture_r)

        self._draw_body(painter, cx, cy, ring_r, outer_r)
        self._draw_blades(painter, cx, cy, outer_r, aperture_r)
        self._draw_aperture(painter, cx, cy, aperture_r)

    def _draw_body(self, painter: QPainter, cx: float, cy: float, ring_r: float, outer_r: float) -> None:
        painter.setPen(QPen(QColor("#8b969b"), 2))
        metal = QConicalGradient(cx, cy, -90)
        metal.setColorAt(0.00, QColor("#d9dee0"))
        metal.setColorAt(0.18, QColor("#707c82"))
        metal.setColorAt(0.34, QColor("#f4f6f5"))
        metal.setColorAt(0.52, QColor("#687178"))
        metal.setColorAt(0.76, QColor("#c5ced1"))
        metal.setColorAt(1.00, QColor("#d9dee0"))
        painter.setBrush(metal)
        painter.drawEllipse(int(cx - ring_r), int(cy - ring_r), int(ring_r * 2), int(ring_r * 2))

        inner_shadow = QRadialGradient(cx, cy, outer_r)
        inner_shadow.setColorAt(0.0, QColor("#1e272d"))
        inner_shadow.setColorAt(0.72, QColor("#26333a"))
        inner_shadow.setColorAt(1.0, QColor("#050607"))
        painter.setPen(QPen(QColor("#1d2529"), 3))
        painter.setBrush(inner_shadow)
        painter.drawEllipse(int(cx - outer_r), int(cy - outer_r), int(outer_r * 2), int(outer_r * 2))

        painter.setPen(QPen(QColor("#cdd4d6"), 1))
        painter.setBrush(Qt.NoBrush)
        for marker in range(24):
            angle = math.tau * marker / 24
            length = 0.045 if marker % 3 == 0 else 0.025
            r0 = ring_r * (1.0 - length)
            r1 = ring_r * 0.985
            painter.drawLine(
                int(cx + math.cos(angle) * r0),
                int(cy + math.sin(angle) * r0),
                int(cx + math.cos(angle) * r1),
                int(cy + math.sin(angle) * r1),
            )

    def _draw_blades(self, painter: QPainter, cx: float, cy: float, outer_r: float, aperture_r: float) -> None:
        blade_outer = outer_r * 0.99
        blade_inner = max(aperture_r, outer_r * 0.05)
        open_twist = 0.78 - (self.aperture_fraction * 0.38)
        blade_span = math.tau / self.blade_count * 1.28

        for index in range(self.blade_count):
            base = math.tau * index / self.blade_count - math.pi / 2
            inner_a = base + open_twist
            inner_b = inner_a + blade_span
            outer_a = base - blade_span * 0.42
            outer_b = base + blade_span * 0.88

            path = QPainterPath()
            path.moveTo(cx + math.cos(inner_a) * blade_inner, cy + math.sin(inner_a) * blade_inner)
            path.lineTo(cx + math.cos(outer_a) * blade_outer, cy + math.sin(outer_a) * blade_outer)
            path.quadTo(
                cx + math.cos(base + blade_span * 0.12) * blade_outer * 1.03,
                cy + math.sin(base + blade_span * 0.12) * blade_outer * 1.03,
                cx + math.cos(outer_b) * blade_outer,
                cy + math.sin(outer_b) * blade_outer,
            )
            path.lineTo(cx + math.cos(inner_b) * blade_inner, cy + math.sin(inner_b) * blade_inner)
            path.quadTo(
                cx + math.cos(base + blade_span * 0.65) * blade_inner * 0.98,
                cy + math.sin(base + blade_span * 0.65) * blade_inner * 0.98,
                cx + math.cos(inner_a) * blade_inner,
                cy + math.sin(inner_a) * blade_inner,
            )
            path.closeSubpath()

            shade = 42 + int(index % 3) * 9
            blade_gradient = QLinearGradient(
                cx + math.cos(base) * blade_inner,
                cy + math.sin(base) * blade_inner,
                cx + math.cos(base) * blade_outer,
                cy + math.sin(base) * blade_outer,
            )
            blade_gradient.setColorAt(0.0, QColor(shade + 26, shade + 31, shade + 35))
            blade_gradient.setColorAt(0.55, QColor(shade, shade + 4, shade + 8))
            blade_gradient.setColorAt(1.0, QColor(14, 17, 19))

            painter.setPen(QPen(QColor("#101315"), 1.2))
            painter.setBrush(blade_gradient)
            painter.drawPath(path)

        painter.setPen(QPen(QColor(0, 0, 0, 115), 4))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(int(cx - aperture_r), int(cy - aperture_r), int(aperture_r * 2), int(aperture_r * 2))

    def _draw_aperture(self, painter: QPainter, cx: float, cy: float, aperture_r: float) -> None:
        glass = QRadialGradient(cx - aperture_r * 0.2, cy - aperture_r * 0.25, aperture_r * 1.15)
        glass.setColorAt(0.0, QColor("#172632"))
        glass.setColorAt(0.45, QColor("#061019"))
        glass.setColorAt(1.0, QColor("#000000"))
        painter.setPen(QPen(QColor("#030405"), 2))
        painter.setBrush(glass)
        painter.drawEllipse(int(cx - aperture_r), int(cy - aperture_r), int(aperture_r * 2), int(aperture_r * 2))

        highlight_r = max(2.0, aperture_r * 0.22)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 26))
        painter.drawEllipse(
            int(cx - aperture_r * 0.45),
            int(cy - aperture_r * 0.48),
            int(highlight_r * 1.5),
            int(highlight_r),
        )


class IrisDiagram(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        title = QLabel("IRIS")
        title.setObjectName("CellTitle")
        title.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.aperture_label = QLabel()
        self.aperture_label.setObjectName("CellSubtitle")
        self.aperture_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.aperture_view = IrisApertureView(aperture_fraction=0.65)
        self.aperture_view.setParent(self)
        self.set_aperture_fraction(0.65)

        label_layout = QVBoxLayout()
        label_layout.setContentsMargins(0, 0, 0, 0)
        label_layout.setSpacing(0)
        label_layout.addWidget(title)
        label_layout.addWidget(self.aperture_label)
        label_layout.addStretch(1)
        layout.addLayout(label_layout)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        side = int(min(self.width(), self.height()) * 0.92)
        side = max(120, side)
        x = int((self.width() - side) / 2)
        y = int((self.height() - side) / 2 + self.height() * 0.04)
        self.aperture_view.setGeometry(x, y, side, side)
        self.aperture_view.lower()

    def set_aperture_fraction(self, value: float) -> None:
        self.aperture_view.set_aperture_fraction(value)
        self.aperture_label.setText(f"{value * 100:0.1f}%")


class SliderDiagram(QSvgWidget):
    def __init__(self, label: str, diagnostic: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.label = label
        self.diagnostic = diagnostic
        self.setMinimumSize(72, 72)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.update_state(diagnostic)

    def update_state(self, diagnostic: bool) -> None:
        self.diagnostic = diagnostic
        self.load(self._render_svg().encode("utf-8"))

    def _render_svg(self) -> str:
        width = 420
        height = 420
        tray_travel = -132
        shuttle_fraction = 1.0 if self.diagnostic else 0.0
        tray_x = 42 + tray_travel * shuttle_fraction
        pass_active = not self.diagnostic
        pass_color = "#1f8a70" if pass_active else "#67757b"
        diag_color = "#a8552d" if self.diagnostic else "#67757b"
        status_color = diag_color if self.diagnostic else pass_color
        slot_label = "DIAG" if self.diagnostic else "PASS"
        beam_color = "#5bd5bd" if pass_active else "#f1aa7b"
        axis_x = 270

        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <filter id="softShadow" x="-20%" y="-20%" width="140%" height="160%">
      <feDropShadow dx="0" dy="7" stdDeviation="5" flood-color="#000000" flood-opacity="0.24"/>
    </filter>
  </defs>
  <rect width="{width}" height="{height}" fill="#ffffff"/>
  <g transform="translate(210 210) scale({GRAPHIC_SCALE:.2f}) translate(-210 -210)">
  <text x="24" y="72" font-family="Segoe UI, Arial, sans-serif" font-size="58" fill="#000000">{self.label}</text>
  <text x="28" y="400" font-family="Segoe UI, Arial, sans-serif" font-size="30" font-weight="800" fill="{status_color}">{slot_label}</text>

  <g filter="url(#softShadow)">
    <rect x="54" y="112" width="230" height="170" fill="#f2332a"/>
    <line x1="{axis_x}" y1="104" x2="{axis_x}" y2="296" stroke="{beam_color}" stroke-width="5" opacity="0.78"/>
    <circle cx="{axis_x}" cy="204" r="8" fill="{beam_color}"/>

    <g transform="translate({tray_x:.2f} 0)">
      <rect x="0" y="166" width="360" height="104" fill="#000000"/>
      <ellipse cx="96" cy="218" rx="56" ry="40" fill="#b9b9b9" stroke="{diag_color}" stroke-width="5"/>
      <circle cx="228" cy="218" r="45" fill="#ffffff" stroke="{pass_color}" stroke-width="5"/>
      <rect x="69" y="174" width="54" height="10" fill="#000000" opacity="0.2"/>
      <rect x="201" y="174" width="54" height="10" fill="#000000" opacity="0.2"/>
    </g>
  </g>
  </g>
</svg>"""


class OpticalGridCell(QFrame):
    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        key: str | None = None,
        ports: tuple[tuple[str, str, float], ...] = (),
        show_status: bool = True,
    ) -> None:
        super().__init__()
        self.key = key
        self.ports = ports
        self.show_status = show_status
        self.setObjectName("OpticalCell")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.port_overlay = PortOverlay(ports, self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignTop | Qt.AlignHCenter)

        self.led = DeviceLed()
        if show_status:
            status_row = QHBoxLayout()
            status_row.setContentsMargins(0, 0, 0, 0)
            status_row.addStretch(1)
            status_row.addWidget(self.led)
            layout.addLayout(status_row)
        else:
            self.led.hide()

        if title:
            title_label = QLabel(title)
            title_label.setObjectName("CellTitle")
            title_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(title_label)
        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setObjectName("CellSubtitle")
            subtitle_label.setAlignment(Qt.AlignCenter)
            subtitle_label.setWordWrap(True)
            layout.addWidget(subtitle_label)

    def set_status(self, state: DeviceState) -> None:
        self.led.set_state(state)

    def set_ports(self, ports: tuple[tuple[str, str, float], ...]) -> None:
        self.ports = ports
        self.port_overlay.set_ports(ports)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.port_overlay.setGeometry(self.rect())
        self.port_overlay.raise_()


class MirrorGridCell(OpticalGridCell):
    def __init__(
        self,
        title: str,
        pitch_deg: float,
        yaw_deg: float,
        key: str,
        ports: tuple[tuple[str, str, float], ...] = (),
        pitch_channel: int = 1,
        yaw_channel: int = 2,
        counts_per_degree: float = 1000.0,
        pitch_middle_counts: int = 0,
        yaw_middle_counts: int = 0,
    ) -> None:
        super().__init__(key=key, ports=ports)
        self.pitch_channel = pitch_channel
        self.yaw_channel = yaw_channel
        self.counts_per_degree = counts_per_degree
        self.pitch_middle_counts = pitch_middle_counts
        self.yaw_middle_counts = yaw_middle_counts
        self.state = MirrorPiezoState(pitch_deg=pitch_deg, yaw_deg=yaw_deg)
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            self.diagram = MirrorDiagram(label=title, pitch_deg=pitch_deg, yaw_deg=yaw_deg)
            layout.addWidget(self.diagram, 1, Qt.AlignCenter)

    def update_angles(self, pitch_deg: float, yaw_deg: float) -> None:
        self.state.pitch_deg = self._clamp_angle(pitch_deg)
        self.state.yaw_deg = self._clamp_angle(yaw_deg)
        self.state.pitch_counts = int(round(self.state.pitch_deg * self.counts_per_degree)) + self.pitch_middle_counts
        self.state.yaw_counts = int(round(self.state.yaw_deg * self.counts_per_degree)) + self.yaw_middle_counts
        self.diagram.update_angles(self.state.pitch_deg, self.state.yaw_deg)

    def update_counts(self, pitch_counts: int | None = None, yaw_counts: int | None = None) -> None:
        if pitch_counts is not None:
            self.state.pitch_counts = int(pitch_counts)
            self.state.pitch_deg = self._clamp_angle(
                (self.state.pitch_counts - self.pitch_middle_counts) / self.counts_per_degree
            )
        if yaw_counts is not None:
            self.state.yaw_counts = int(yaw_counts)
            self.state.yaw_deg = self._clamp_angle(
                (self.state.yaw_counts - self.yaw_middle_counts) / self.counts_per_degree
            )
        self.diagram.update_angles(self.state.pitch_deg, self.state.yaw_deg)

    def jog_simulated(self, axis: str, counts: int) -> None:
        if axis == "pitch":
            self.update_counts(pitch_counts=self.state.pitch_counts + counts)
        elif axis == "yaw":
            self.update_counts(yaw_counts=self.state.yaw_counts + counts)
        else:
            raise ValueError(f"Unsupported mirror axis: {axis}")

    def reset_simulated(self) -> None:
        self.update_counts(pitch_counts=self.pitch_middle_counts, yaw_counts=self.yaw_middle_counts)

    @staticmethod
    def _clamp_angle(value: float) -> float:
        return max(-12.0, min(12.0, float(value)))


class IrisGridCell(OpticalGridCell):
    def __init__(self, ports: tuple[tuple[str, str, float], ...] = ()) -> None:
        super().__init__(key="iris", ports=ports)
        self.aperture_fraction = 0.65
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            self.diagram = IrisDiagram()
            layout.addWidget(self.diagram, 1)

    def update_aperture(self, aperture_fraction: float) -> None:
        self.aperture_fraction = max(0.0, min(1.0, float(aperture_fraction)))
        self.diagram.set_aperture_fraction(self.aperture_fraction)


class SliderGridCell(OpticalGridCell):
    def __init__(
        self,
        title: str,
        key: str,
        ports: tuple[tuple[str, str, float], ...] = (),
        diagnostic: bool = False,
    ) -> None:
        super().__init__(key=key, ports=ports)
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            self.diagram = SliderDiagram(title, diagnostic=diagnostic)
            layout.addWidget(self.diagram, 1, Qt.AlignCenter)

    def update_state(self, diagnostic: bool) -> None:
        self.diagram.update_state(diagnostic)


class CameraStreamView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(90, 90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._image = self._simulated_frame()
        self._display = self._normalise(self._image)
        self._bit_depth = 16
        self._frame_count: int | None = 0
        self._source_label = "simulation"
        self._acquiring = False

    def set_frame(self, image: np.ndarray, bit_depth: int = 16, frame_count: int | None = None) -> None:
        self._image = image.astype(np.float64, copy=False)
        self._bit_depth = bit_depth
        self._frame_count = frame_count
        self._source_label = "live"
        self._acquiring = True
        self._display = self._normalise(self._image)
        self.update()

    def set_camera_metadata(self, width: int | None, height: int | None, frame_count: int | None = None) -> None:
        if width and height and (width != self._image.shape[1] or height != self._image.shape[0]):
            self._image = self._simulated_frame(width=max(16, int(width)), height=max(16, int(height)))
            self._display = self._normalise(self._image)
        self._frame_count = frame_count
        self._source_label = "running" if self._acquiring else "ready"
        self.update()

    def set_acquiring(self, acquiring: bool) -> None:
        self._acquiring = acquiring
        if not acquiring:
            self._source_label = "stopped"
        elif self._source_label in {"simulation", "ready", "stopped"}:
            self._source_label = "running"
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f7fafc"))
        painter.setRenderHint(QPainter.Antialiasing, True)

        margin = max(2, int(7 / GRAPHIC_SCALE))
        top_h = max(24, int(self.height() * 0.22 * GRAPHIC_SCALE))
        right_w = max(28, int(self.width() * 0.22 * GRAPHIC_SCALE))
        gap = max(2, int(5 / GRAPHIC_SCALE))
        image_rect = QRect(
            margin,
            margin + top_h + gap,
            max(1, self.width() - right_w - gap - margin * 2),
            max(1, self.height() - top_h - gap - margin * 2),
        )
        x_rect = QRect(image_rect.left(), margin, image_rect.width(), top_h)
        y_rect = QRect(image_rect.right() + gap, image_rect.top(), right_w, image_rect.height())

        qimage = self._qimage_from_display()
        painter.drawImage(QRectF(image_rect), qimage, QRectF(qimage.rect()))
        painter.setPen(QPen(QColor("#1f2b37"), 1))
        painter.drawRect(image_rect)
        self._draw_projection(painter, x_rect, self._image.sum(axis=0), horizontal=True, label="X projection")
        self._draw_projection(painter, y_rect, self._image.sum(axis=1), horizontal=False, label="Y")
        self._draw_hairpin(painter, image_rect)
        self._draw_overlay(painter, image_rect)

    def _simulated_frame(self, width: int = 128, height: int = 96) -> np.ndarray:
        y, x = np.mgrid[-1.0:1.0:complex(0, height), -1.0:1.0:complex(0, width)]
        beam = np.exp(-(((x - 0.08) / 0.30) ** 2 + ((y + 0.05) / 0.24) ** 2) * 2.0)
        shoulder = 0.28 * np.exp(-(((x + 0.32) / 0.20) ** 2 + ((y - 0.28) / 0.18) ** 2) * 2.3)
        ripple = 0.025 * (np.sin(x * 18.0) + np.cos(y * 13.0))
        return np.clip((beam + shoulder + ripple) * 4095.0, 0.0, 4095.0)

    def _normalise(self, image: np.ndarray) -> np.ndarray:
        low = float(np.percentile(image, 1.0))
        high = float(np.percentile(image, 99.8))
        if high <= low:
            high = low + 1.0
        return np.clip((image - low) * (255.0 / (high - low)), 0, 255).astype(np.uint8)

    def _qimage_from_display(self) -> QImage:
        contiguous = np.ascontiguousarray(self._display)
        qimage = QImage(
            contiguous.data,
            contiguous.shape[1],
            contiguous.shape[0],
            contiguous.strides[0],
            QImage.Format_Grayscale8,
        )
        return qimage.copy()

    def _draw_projection(self, painter: QPainter, rect: QRect, values: np.ndarray, horizontal: bool, label: str) -> None:
        painter.fillRect(rect, QColor("#ffffff"))
        painter.setPen(QPen(QColor("#c6d1dc"), 1))
        painter.drawRect(rect)
        values = values.astype(np.float64, copy=False)
        values -= float(values.min())
        peak = float(values.max()) or 1.0
        values /= peak
        painter.setPen(QPen(QColor("#176b78"), 1.5))
        last: QPointF | None = None
        count = rect.width() if horizontal else rect.height()
        for pixel in range(max(2, count)):
            idx = min(values.size - 1, int(pixel * values.size / max(1, count - 1)))
            value = float(values[idx])
            if horizontal:
                point = QPointF(rect.left() + pixel, rect.bottom() - value * (rect.height() - 6) - 3)
            else:
                point = QPointF(rect.left() + value * (rect.width() - 6) + 3, rect.top() + pixel)
            if last is not None:
                painter.drawLine(last, point)
            last = point
        painter.setPen(QColor("#516070"))
        painter.drawText(rect.adjusted(4, 2, -4, -2), Qt.AlignLeft | Qt.AlignTop, label)

    def _draw_hairpin(self, painter: QPainter, image_rect: QRect) -> None:
        cx = image_rect.center().x()
        cy = image_rect.center().y()
        radius = max(8, min(image_rect.width(), image_rect.height()) // 9)
        painter.setPen(QPen(QColor("#35a4ff"), 1.6))
        painter.drawLine(cx - radius, cy, cx - 3, cy)
        painter.drawLine(cx + 3, cy, cx + radius, cy)
        painter.drawLine(cx, cy - radius, cx, cy - 3)
        painter.drawLine(cx, cy + 3, cx, cy + radius)
        painter.drawArc(QRectF(cx - radius, cy - radius, radius * 2, radius * 2), 35 * 16, 110 * 16)
        painter.drawArc(QRectF(cx - radius, cy - radius, radius * 2, radius * 2), 215 * 16, 110 * 16)

    def _draw_overlay(self, painter: QPainter, image_rect: QRect) -> None:
        h, w = self._image.shape[:2]
        painter.fillRect(image_rect.adjusted(4, 4, -max(4, image_rect.width() - 96), -max(4, image_rect.height() - 24)), QColor(255, 255, 255, 205))
        painter.setPen(QColor("#1f2b37"))
        frame_text = f"frame {self._frame_count}" if self._frame_count is not None else self._source_label
        painter.drawText(image_rect.adjusted(7, 5, -4, -4), Qt.AlignLeft | Qt.AlignTop, f"{frame_text} | {w}x{h}")


class CameraGridCell(OpticalGridCell):
    def __init__(self, title: str, key: str, ports: tuple[tuple[str, str, float], ...] = ()) -> None:
        super().__init__(key=key, ports=ports)
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            title_label = QLabel(title)
            title_label.setObjectName("CellTitle")
            title_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            layout.addWidget(title_label)
            self.view = CameraStreamView()
            layout.addWidget(self.view, 1)

    def update_from_device(self, device: DeviceSnapshot) -> None:
        image = device.details.get("frame")
        if image is None:
            image = device.details.get("image")
        if image is None:
            image = device.details.get("image_buffer")
        frame_count = self._optional_int(device.details.get("frame_count"))
        bit_depth = self._optional_int(device.details.get("bit_depth")) or 16
        if isinstance(image, np.ndarray) and image.ndim >= 2:
            self.view.set_frame(image, bit_depth=bit_depth, frame_count=frame_count)
            return

        width = self._optional_int(device.details.get("image_width_pixels")) or self._optional_int(
            device.details.get("sensor_width_pixels")
        )
        height = self._optional_int(device.details.get("image_height_pixels")) or self._optional_int(
            device.details.get("sensor_height_pixels")
        )
        self.view.set_camera_metadata(width, height, frame_count=frame_count)

    def set_acquiring(self, acquiring: bool) -> None:
        self.view.set_acquiring(acquiring)

    @staticmethod
    def _optional_int(value: object) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return int(value)
        try:
            return int(str(value))
        except (TypeError, ValueError):
            return None


class LinearStageDiagram(QSvgWidget):
    def __init__(self, label: str, position_mm: float = 0.0, travel_mm: float = 25.0) -> None:
        super().__init__()
        self.label = label
        self.position_mm = position_mm
        self.travel_mm = travel_mm
        self.setMinimumSize(72, 72)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.update_position(position_mm)

    def update_position(self, position_mm: float) -> None:
        self.position_mm = max(0.0, min(float(position_mm), self.travel_mm))
        self.load(self._render_svg().encode("utf-8"))

    def _render_svg(self) -> str:
        travel = max(self.travel_mm, 0.001)
        slide_x = 78 + (self.position_mm / travel) * 224
        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="420" viewBox="0 0 420 420">
  <defs>
    <linearGradient id="panel" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffffff"/>
      <stop offset="1" stop-color="#f1f5f9"/>
    </linearGradient>
  </defs>
  <rect width="420" height="420" fill="#ffffff"/>
  <g transform="translate(210 210) scale({GRAPHIC_SCALE:.2f}) translate(-210 -210)">
  <text x="24" y="70" font-family="Segoe UI, Arial, sans-serif" font-size="36" font-weight="800" fill="#0f172a">{self.label}</text>
  <rect x="42" y="126" width="336" height="128" rx="8" fill="url(#panel)" stroke="#cbd5e1" stroke-width="3"/>
  <rect x="70" y="180" width="252" height="24" rx="4" fill="#dbe3ec" stroke="#94a3b8" stroke-width="3"/>
  <line x1="82" y1="192" x2="310" y2="192" stroke="#475569" stroke-width="5" stroke-linecap="round"/>
  <g transform="translate({slide_x:.1f} 192)">
    <rect x="-42" y="-30" width="84" height="60" rx="7" fill="#f8fafc" stroke="#1e293b" stroke-width="4"/>
    <rect x="-28" y="-16" width="56" height="32" rx="3" fill="#bfdbfe" stroke="#3b82f6" stroke-width="3"/>
    <circle cx="-22" cy="30" r="7" fill="#475569"/>
    <circle cx="22" cy="30" r="7" fill="#475569"/>
  </g>
  <text x="58" y="304" font-family="Segoe UI, Arial, sans-serif" font-size="18" fill="#64748b">0</text>
  <text x="282" y="304" font-family="Segoe UI, Arial, sans-serif" font-size="18" fill="#64748b">{self.travel_mm:.0f} mm</text>
  <text x="54" y="364" font-family="Segoe UI, Arial, sans-serif" font-size="44" font-weight="800" fill="#0f172a">{self.position_mm:05.2f}</text>
  <text x="208" y="363" font-family="Segoe UI, Arial, sans-serif" font-size="22" fill="#64748b">mm</text>
  </g>
</svg>"""


class LinearStageGridCell(OpticalGridCell):
    def __init__(self, title: str, key: str, position_mm: float, ports: tuple[tuple[str, str, float], ...] = ()) -> None:
        super().__init__(key=key, ports=ports)
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            self.diagram = LinearStageDiagram(title, position_mm=position_mm)
            layout.addWidget(self.diagram, 1, Qt.AlignCenter)

    def update_position(self, position_mm: float) -> None:
        self.diagram.update_position(position_mm)


class PolarizationRotatorDiagram(QSvgWidget):
    def __init__(self, angle_deg: float = 0.0) -> None:
        super().__init__()
        self.angle_deg = angle_deg
        self.setMinimumSize(72, 72)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.update_angle(angle_deg)

    def update_angle(self, angle_deg: float) -> None:
        self.angle_deg = float(angle_deg) % 180.0
        self.load(self._render_svg().encode("utf-8"))

    def _render_svg(self) -> str:
        angle = self.angle_deg
        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="420" viewBox="0 0 420 420">
  <defs>
    <radialGradient id="glass" cx="40%" cy="32%" r="70%">
      <stop offset="0" stop-color="#ffffff"/>
      <stop offset="0.48" stop-color="#dbeafe"/>
      <stop offset="1" stop-color="#7aa6c7"/>
    </radialGradient>
    <marker id="arrow" markerWidth="9" markerHeight="9" refX="7" refY="4.5" orient="auto">
      <path d="M 0 0 L 9 4.5 L 0 9 z" fill="#176b78"/>
    </marker>
  </defs>
  <rect width="420" height="420" fill="#ffffff"/>
  <g transform="translate(210 210) scale({GRAPHIC_SCALE:.2f}) translate(-210 -210)">
    <text x="24" y="70" font-family="Segoe UI, Arial, sans-serif" font-size="42" font-weight="800" fill="#0f172a">POL ROT</text>
    <line x1="30" y1="210" x2="116" y2="210" stroke="#176b78" stroke-width="8" marker-end="url(#arrow)"/>
    <line x1="304" y1="210" x2="390" y2="210" stroke="#176b78" stroke-width="8" marker-end="url(#arrow)"/>
    <g transform="translate(210 210)">
      <circle r="116" fill="#f8fafc" stroke="#1e293b" stroke-width="8"/>
      <circle r="94" fill="url(#glass)" stroke="#176b78" stroke-width="5"/>
      <circle r="126" fill="none" stroke="#94a3b8" stroke-width="4" stroke-dasharray="13 11"/>
      <g transform="rotate({angle:.2f})">
        <rect x="-10" y="-78" width="20" height="156" rx="10" fill="#0f172a" opacity="0.82"/>
        <line x1="0" y1="-100" x2="0" y2="100" stroke="#35a4ff" stroke-width="4" stroke-linecap="round"/>
      </g>
      <g transform="rotate(0)">
        <line x1="-68" y1="0" x2="68" y2="0" stroke="#64748b" stroke-width="4" stroke-linecap="round"/>
      </g>
      <circle r="8" fill="#35a4ff"/>
    </g>
    <text x="54" y="370" font-family="Segoe UI, Arial, sans-serif" font-size="38" font-weight="800" fill="#0f172a">{angle:05.1f}</text>
    <text x="174" y="368" font-family="Segoe UI, Arial, sans-serif" font-size="20" fill="#64748b">deg</text>
  </g>
</svg>"""


class PolarizationRotatorGridCell(OpticalGridCell):
    def __init__(self, key: str, ports: tuple[tuple[str, str, float], ...] = ()) -> None:
        super().__init__(key=key, ports=ports)
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            self.diagram = PolarizationRotatorDiagram()
            layout.addWidget(self.diagram, 1, Qt.AlignCenter)

    def update_angle(self, angle_deg: float) -> None:
        self.diagram.update_angle(angle_deg)


class ExternalControlPad(QFrame):
    def __init__(
        self,
        buttons: tuple[tuple[str, str, object], ...],
        parent: QWidget | None = None,
        columns: int = 2,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ExternalControlPad")
        layout = QGridLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(3)
        columns = max(1, columns)
        for index, (label, tooltip, callback) in enumerate(buttons):
            button = QPushButton(label)
            button.setObjectName("MiniControlButton")
            button.setFixedSize(34 if len(label) > 3 else 24, 22)
            button.setToolTip(tooltip)
            button.clicked.connect(callback)
            layout.addWidget(button, index // columns, index % columns)
        self.adjustSize()


class OpticalTrainGrid(QFrame):
    columns = 6
    rows = 4
    minimum_cell_size = 156
    column_units = (1.0, 1.0, 1.0, 1.0, 1.0, 1.0)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("OpticalGrid")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.cells: list[OpticalGridCell] = []
        self.cells_by_key: dict[str, OpticalGridCell] = {}
        self.external_controls: dict[str, ExternalControlPad] = {}
        layout = QGridLayout(self)
        layout.setContentsMargins(74, 10, 10, 10)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignCenter)

        occupied = (
            (0, 1, 1, 1, "mirror_2", "Mirror 2", (("bottom", "open", 0.50),), True, False),
            (0, 2, 1, 1, "iris", "IRIS", (("bottom", "open", 0.50),), True, False),
            (0, 3, 1, 1, "mirror_1", "Mirror 1", (("left", "open", 0.50),), True, False),
            (1, 1, 1, 1, "slider_1", "DIA1", (("left", "open", 0.50),), True, False),
            (1, 2, 1, 1, "camera_1", "CAM1", (("top", "closed", 0.50),), True, False),
            (2, 1, 1, 1, "dispersive_optics", "POL ROT", (("left", "open", 0.50),), True, False),
            (3, 0, 1, 1, "slider_2", "DIA2", (("left", "open", 0.75),), True, False),
            (3, 1, 1, 1, "slider_3", "DIA3", (("left", "open", 0.25),), True, False),
            (4, 0, 1, 1, "detector_21", "detector", (("left", "open", 0.50),), False, True),
            (4, 1, 1, 1, "camera_2", "CAM2", (("left", "closed", 0.34), ("left", "closed", 0.72)), True, False),
            (4, 2, 1, 1, "detector_0", "detector", (("left", "open", 0.50),), False, True),
            (5, 0, 1, 1, "lambda_21", "lamda21", (), True, False),
            (5, 1, 1, 1, "lambda_0", "lamda0", (), True, False),
            (5, 3, 1, 1, "focus", "focus", (), True, False),
        )
        for column in range(self.columns):
            layout.setColumnStretch(column, 1)
            layout.setColumnMinimumWidth(column, self.minimum_cell_size)
        for row in range(self.rows):
            layout.setRowStretch(row, 1)
            layout.setRowMinimumHeight(row, self.minimum_cell_size)

        for column, row, column_span, row_span, key, title, ports, show_status, decorative in occupied:
            if key == "mirror_1":
                cell = MirrorGridCell(
                    "M1",
                    pitch_deg=0.0,
                    yaw_deg=0.0,
                    key=key,
                    ports=ports,
                    pitch_channel=1,
                    yaw_channel=2,
                    counts_per_degree=M1_COUNTS_PER_DEGREE,
                )
                cell.setProperty("stage", "active")
            elif key == "mirror_2":
                cell = MirrorGridCell(
                    "M2",
                    pitch_deg=0.0,
                    yaw_deg=0.0,
                    key=key,
                    ports=ports,
                    pitch_channel=3,
                    yaw_channel=4,
                    counts_per_degree=M2_COUNTS_PER_DEGREE,
                )
                cell.setProperty("stage", "active")
            elif key == "iris":
                cell = IrisGridCell(ports=ports)
                cell.setProperty("stage", "named")
            elif key.startswith("slider_"):
                cell = SliderGridCell(title, key=key, ports=ports, diagnostic=key == "slider_3")
                cell.setProperty("stage", "active")
            elif key in {"camera_1", "camera_2"}:
                cell = CameraGridCell(title, key=key, ports=ports)
                cell.setProperty("stage", "active")
            elif key in {"lambda_21", "lambda_0", "focus"}:
                positions = {"lambda_21": 7.5, "lambda_0": 12.0, "focus": 4.25}
                cell = LinearStageGridCell(title, key=key, position_mm=positions[key], ports=ports)
                cell.setProperty("stage", "active")
            elif key == "dispersive_optics":
                cell = PolarizationRotatorGridCell(key=key, ports=ports)
                cell.setProperty("stage", "active")
            elif title:
                cell = OpticalGridCell(title, key=key, ports=ports, show_status=show_status)
                cell.setProperty("stage", "active" if key == "dispersive_optics" else "named")
            else:
                cell = OpticalGridCell(key=key, ports=ports, show_status=show_status)
            if decorative:
                cell.setProperty("stage", "decorative")
            cell.setFixedSize(self.minimum_cell_size * column_span, self.minimum_cell_size * row_span)
            cell.setProperty("grid_column", column)
            cell.setProperty("column_span", column_span)
            cell.setProperty("row_span", row_span)
            if key in {"detector_21", "detector_0"}:
                cell.setProperty("width_factor", 1.2)
                cell.setProperty("height_factor", 0.33)
            self.cells.append(cell)
            if cell.key:
                self.cells_by_key[cell.key] = cell
            layout.addWidget(cell, row, column, row_span, column_span)
        self._build_external_controls()
        self.apply_simulation()

    def _build_external_controls(self) -> None:
        self.external_controls = {
            "mirror_2": ExternalControlPad(
                (
                    ("P+", "Increase M2 pitch by 0.1 deg", lambda _=False: self.step_mirror("mirror_2", "pitch", 0.1)),
                    ("P-", "Decrease M2 pitch by 0.1 deg", lambda _=False: self.step_mirror("mirror_2", "pitch", -0.1)),
                    ("Y+", "Increase M2 yaw by 0.1 deg", lambda _=False: self.step_mirror("mirror_2", "yaw", 0.1)),
                    ("Y-", "Decrease M2 yaw by 0.1 deg", lambda _=False: self.step_mirror("mirror_2", "yaw", -0.1)),
                ),
                self,
            ),
            "iris": ExternalControlPad(
                (
                    ("O+", "Open IRIS by one fifth of travel", lambda _=False: self.step_iris(0.2)),
                    ("C-", "Close IRIS by one fifth of travel", lambda _=False: self.step_iris(-0.2)),
                ),
                self,
            ),
            "mirror_1": ExternalControlPad(
                (
                    ("P+", "Increase M1 pitch by 0.1 deg", lambda _=False: self.step_mirror("mirror_1", "pitch", 0.1)),
                    ("P-", "Decrease M1 pitch by 0.1 deg", lambda _=False: self.step_mirror("mirror_1", "pitch", -0.1)),
                    ("Y+", "Increase M1 yaw by 0.1 deg", lambda _=False: self.step_mirror("mirror_1", "yaw", 0.1)),
                    ("Y-", "Decrease M1 yaw by 0.1 deg", lambda _=False: self.step_mirror("mirror_1", "yaw", -0.1)),
                ),
                self,
            ),
            "slider_1": ExternalControlPad(
                (("T", "Toggle DIA1 PASS/DIAG position", lambda _=False: self.toggle_slider("slider_1")),),
                self,
            ),
            "slider_2": ExternalControlPad(
                (("T", "Toggle DIA2 PASS/DIAG position", lambda _=False: self.toggle_slider("slider_2")),),
                self,
            ),
            "slider_3": ExternalControlPad(
                (("T", "Toggle DIA3 PASS/DIAG position", lambda _=False: self.toggle_slider("slider_3")),),
                self,
            ),
            "dispersive_optics": ExternalControlPad(
                (
                    ("+5", "Increase POL ROT angle by 5 deg", lambda _=False: self.step_pol_rot(5.0)),
                    ("+.5", "Increase POL ROT angle by 0.5 deg", lambda _=False: self.step_pol_rot(0.5)),
                    ("-.5", "Decrease POL ROT angle by 0.5 deg", lambda _=False: self.step_pol_rot(-0.5)),
                    ("-5", "Decrease POL ROT angle by 5 deg", lambda _=False: self.step_pol_rot(-5.0)),
                ),
                self,
            ),
            "camera_1": ExternalControlPad(
                (
                    ("PLAY", "Start CAM1 image acquisition", lambda _=False: self.set_camera_acquisition("camera_1", True)),
                    ("STOP", "Stop CAM1 image acquisition", lambda _=False: self.set_camera_acquisition("camera_1", False)),
                ),
                self,
                columns=1,
            ),
            "camera_2": ExternalControlPad(
                (
                    ("PLAY", "Start CAM2 image acquisition", lambda _=False: self.set_camera_acquisition("camera_2", True)),
                    ("STOP", "Stop CAM2 image acquisition", lambda _=False: self.set_camera_acquisition("camera_2", False)),
                ),
                self,
                columns=1,
            ),
            "lambda_21": ExternalControlPad(
                (
                    ("+1", "Increase lambda21 by 1 mm", lambda _=False: self.step_linear_stage("lambda_21", 1.0)),
                    ("+.1", "Increase lambda21 by 0.1 mm", lambda _=False: self.step_linear_stage("lambda_21", 0.1)),
                    ("-.1", "Decrease lambda21 by 0.1 mm", lambda _=False: self.step_linear_stage("lambda_21", -0.1)),
                    ("-1", "Decrease lambda21 by 1 mm", lambda _=False: self.step_linear_stage("lambda_21", -1.0)),
                ),
                self,
            ),
            "lambda_0": ExternalControlPad(
                (
                    ("+1", "Increase lambda0 by 1 mm", lambda _=False: self.step_linear_stage("lambda_0", 1.0)),
                    ("+.1", "Increase lambda0 by 0.1 mm", lambda _=False: self.step_linear_stage("lambda_0", 0.1)),
                    ("-.1", "Decrease lambda0 by 0.1 mm", lambda _=False: self.step_linear_stage("lambda_0", -0.1)),
                    ("-1", "Decrease lambda0 by 1 mm", lambda _=False: self.step_linear_stage("lambda_0", -1.0)),
                ),
                self,
            ),
            "focus": ExternalControlPad(
                (
                    ("+1", "Increase focus by 1 mm", lambda _=False: self.step_linear_stage("focus", 1.0)),
                    ("+.1", "Increase focus by 0.1 mm", lambda _=False: self.step_linear_stage("focus", 0.1)),
                    ("-.1", "Decrease focus by 0.1 mm", lambda _=False: self.step_linear_stage("focus", -0.1)),
                    ("-1", "Decrease focus by 1 mm", lambda _=False: self.step_linear_stage("focus", -1.0)),
                ),
                self,
            ),
        }
        for pad in self.external_controls.values():
            pad.raise_()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        layout = self.layout()
        if not isinstance(layout, QGridLayout):
            return
        margins = layout.contentsMargins()
        available_width = max(0, self.width() - margins.left() - margins.right())
        available_height = max(0, self.height() - margins.top() - margins.bottom())
        cell_size = max(
            self.minimum_cell_size,
            min(int(available_width / sum(self.column_units)), int(available_height / (self.rows + 3.0))),
        )
        for column, unit in enumerate(self.column_units):
            layout.setColumnMinimumWidth(column, max(1, int(cell_size * unit)))
        for row in range(self.rows):
            layout.setRowMinimumHeight(row, cell_size)
        layout.invalidate()
        layout.activate()
        for cell in self.cells:
            column_span = int(cell.property("column_span") or 1)
            row_span = int(cell.property("row_span") or 1)
            column = int(cell.property("grid_column") or 0)
            width = sum(int(cell_size * unit) for unit in self.column_units[column : column + column_span])
            width_factor = float(cell.property("width_factor") or 1.0)
            height_factor = float(cell.property("height_factor") or 1.0)
            cell.setFixedSize(int(width * width_factor), int(cell_size * row_span * height_factor))
        QTimer.singleShot(0, self._offset_right_group)

    def _offset_right_group(self) -> None:
        dispersive = self.cells_by_key.get("dispersive_optics")
        if dispersive is None:
            return
        east_gap = max(16, dispersive.width() // 8)
        south_offset = dispersive.height() // 2
        for key in (
            "slider_2",
            "slider_3",
            "detector_21",
            "camera_2",
            "detector_0",
            "lambda_21",
            "lambda_0",
            "focus",
        ):
            cell = self.cells_by_key.get(key)
            if cell is not None:
                cell.move(cell.x() + east_gap, cell.y() + south_offset)
        dia1 = self.cells_by_key.get("slider_1")
        cam2 = self.cells_by_key.get("camera_2")
        if dia1 is not None and cam2 is not None:
            cam2.move(cam2.x(), dia1.y())
        dia2 = self.cells_by_key.get("slider_2")
        top_detector = self.cells_by_key.get("detector_21")
        if dia2 is not None and top_detector is not None:
            top_detector.move(top_detector.x(), dia2.y())
        dia3 = self.cells_by_key.get("slider_3")
        lower_detector = self.cells_by_key.get("detector_0")
        if dia3 is not None and lower_detector is not None:
            lower_detector.move(lower_detector.x(), dia3.y() + dia3.height() - lower_detector.height())
        self._pin_stage_column()
        self._pin_left_stack()
        self._pin_dia_stack()
        self._position_external_controls()

    def _pin_left_stack(self) -> None:
        mirror_2 = self.cells_by_key.get("mirror_2")
        iris = self.cells_by_key.get("iris")
        mirror_1 = self.cells_by_key.get("mirror_1")
        dia1 = self.cells_by_key.get("slider_1")
        cam1 = self.cells_by_key.get("camera_1")
        if not all((mirror_2, iris, mirror_1, dia1, cam1)):
            return
        top = mirror_2.y()
        iris_y = top + mirror_2.height()
        mirror_1_y = iris_y + iris.height()
        iris.move(iris.x(), iris_y)
        mirror_1.move(mirror_1.x(), mirror_1_y)
        dia1.move(dia1.x(), top)
        cam1.move(cam1.x(), iris_y)

    def _pin_dia_stack(self) -> None:
        dia2 = self.cells_by_key.get("slider_2")
        dia3 = self.cells_by_key.get("slider_3")
        dispersive = self.cells_by_key.get("dispersive_optics")
        lower_detector = self.cells_by_key.get("detector_0")
        if dia2 is None or dia3 is None or dispersive is None:
            return
        shared_line_y = dispersive.y() + dispersive.height() // 2
        dia2.move(dia2.x(), shared_line_y - dia2.height())
        dia3.move(dia3.x(), shared_line_y)
        top_detector = self.cells_by_key.get("detector_21")
        if top_detector is not None:
            top_detector.move(top_detector.x(), dia2.y())
        if lower_detector is not None:
            lower_detector.move(lower_detector.x(), dia3.y() + dia3.height() - lower_detector.height())
        self._pin_stage_column()
        self._position_external_controls()

    def _position_external_controls(self) -> None:
        for key, pad in self.external_controls.items():
            cell = self.cells_by_key.get(key)
            if cell is None:
                pad.hide()
                continue
            pad.adjustSize()
            if key in {"slider_1", "slider_2"}:
                x = cell.x() + max(0, (cell.width() - pad.width()) // 2)
                y = max(6, cell.y() - pad.height() - 8)
            elif key == "dispersive_optics":
                x = cell.x() + max(0, (cell.width() - pad.width()) // 2)
                y = max(6, cell.y() - pad.height() - 8)
            elif key == "slider_3":
                x = cell.x() + max(0, (cell.width() - pad.width()) // 2)
                y = min(self.height() - pad.height() - 6, cell.y() + cell.height() + 8)
            elif key in {"lambda_21", "lambda_0", "focus"}:
                x = min(self.width() - pad.width() - 6, cell.x() + cell.width() + 8)
                y = cell.y() + max(0, (cell.height() - pad.height()) // 2)
            elif key in {"camera_1", "camera_2"}:
                x = min(self.width() - pad.width() - 6, cell.x() + cell.width() + 8)
                y = cell.y() + max(0, (cell.height() - pad.height()) // 2)
            else:
                x = max(6, cell.x() - pad.width() - 8)
                y = cell.y() + max(0, (cell.height() - pad.height()) // 2)
            pad.move(x, y)
            pad.show()
            pad.raise_()

    def step_mirror(self, key: str, axis: str, delta_deg: float) -> None:
        cell = self.cells_by_key.get(key)
        if not isinstance(cell, MirrorGridCell):
            return
        if axis == "pitch":
            cell.update_angles(cell.state.pitch_deg + delta_deg, cell.state.yaw_deg)
        elif axis == "yaw":
            cell.update_angles(cell.state.pitch_deg, cell.state.yaw_deg + delta_deg)

    def step_iris(self, delta_fraction: float) -> None:
        cell = self.cells_by_key.get("iris")
        if isinstance(cell, IrisGridCell):
            cell.update_aperture(cell.aperture_fraction + delta_fraction)

    def toggle_slider(self, key: str) -> None:
        cell = self.cells_by_key.get(key)
        if isinstance(cell, SliderGridCell):
            cell.update_state(not cell.diagram.diagnostic)
            self._update_slider_dependent_ports(key, cell.diagram.diagnostic)

    def step_linear_stage(self, key: str, delta_mm: float) -> None:
        cell = self.cells_by_key.get(key)
        if isinstance(cell, LinearStageGridCell):
            cell.update_position(cell.diagram.position_mm + delta_mm)

    def set_camera_acquisition(self, key: str, acquiring: bool) -> None:
        cell = self.cells_by_key.get(key)
        if isinstance(cell, CameraGridCell):
            cell.set_acquiring(acquiring)

    def step_pol_rot(self, delta_deg: float) -> None:
        cell = self.cells_by_key.get("dispersive_optics")
        if isinstance(cell, PolarizationRotatorGridCell):
            cell.update_angle(cell.diagram.angle_deg + delta_deg)

    def _update_slider_dependent_ports(self, key: str, diagnostic: bool) -> None:
        if key == "slider_1":
            pol_rot = self.cells_by_key.get("dispersive_optics")
            cam1 = self.cells_by_key.get("camera_1")
            if pol_rot is not None:
                pol_rot.set_ports((("left", "closed" if diagnostic else "open", 0.50),))
            if cam1 is not None:
                cam1.set_ports((("top", "open" if diagnostic else "closed", 0.50),))
        elif key == "slider_2":
            top_detector = self.cells_by_key.get("detector_21")
            cam2 = self.cells_by_key.get("camera_2")
            if top_detector is not None:
                top_detector.set_ports((("left", "closed" if diagnostic else "open", 0.50),))
            if cam2 is not None:
                bottom_state = "open" if self._slider_diagnostic("slider_3") else "closed"
                cam2.set_ports((("left", "open" if diagnostic else "closed", 0.34), ("left", bottom_state, 0.72)))
        elif key == "slider_3":
            bottom_detector = self.cells_by_key.get("detector_0")
            cam2 = self.cells_by_key.get("camera_2")
            if bottom_detector is not None:
                bottom_detector.set_ports((("left", "closed" if diagnostic else "open", 0.50),))
            if cam2 is not None:
                top_state = "open" if self._slider_diagnostic("slider_2") else "closed"
                cam2.set_ports((("left", top_state, 0.34), ("left", "open" if diagnostic else "closed", 0.72)))

    def _slider_diagnostic(self, key: str) -> bool:
        cell = self.cells_by_key.get(key)
        return isinstance(cell, SliderGridCell) and cell.diagram.diagnostic

    def _pin_stage_column(self) -> None:
        top_detector = self.cells_by_key.get("detector_21")
        lambda_21 = self.cells_by_key.get("lambda_21")
        lambda_0 = self.cells_by_key.get("lambda_0")
        focus = self.cells_by_key.get("focus")
        if not all((top_detector, lambda_21, lambda_0, focus)):
            return
        x = top_detector.x() + top_detector.width()
        lambda_21.move(x, top_detector.y())
        lambda_0.move(x, lambda_21.y() + lambda_21.height())
        focus.move(x, lambda_0.y() + lambda_0.height())

    def update_statuses(self, snapshot: AppSnapshot) -> None:
        for cell in self.cells:
            cell.set_status(DeviceState.OFFLINE)

        role_status = {device.role.upper(): device.status for device in snapshot.devices if device.role}
        kim_online = any(device.family == DeviceFamily.KIM and device.status == DeviceState.ONLINE for device in snapshot.devices)

        self._set_cell_status("mirror_1", role_status.get("MIRROR1", DeviceState.ONLINE if kim_online else DeviceState.OFFLINE))
        self._set_cell_status("mirror_2", role_status.get("MIRROR2", DeviceState.ONLINE if kim_online else DeviceState.OFFLINE))
        self._set_cell_status("iris", role_status.get("IRIS", DeviceState.OFFLINE))
        self._set_cell_status("slider_1", role_status.get("DIA1", DeviceState.OFFLINE))
        self._set_cell_status("slider_2", role_status.get("DIA2", DeviceState.OFFLINE))
        self._set_cell_status("slider_3", role_status.get("DIA3", DeviceState.OFFLINE))
        self._set_cell_status("camera_1", role_status.get("CAM1", DeviceState.OFFLINE))
        self._set_cell_status("camera_2", role_status.get("CAM2", DeviceState.OFFLINE))
        self._set_cell_status("dispersive_optics", role_status.get("ROTATOR", DeviceState.OFFLINE))
        self._set_cell_status("lambda_21", role_status.get("SPECTRAL_CENTERING", DeviceState.OFFLINE))
        self._set_cell_status("lambda_0", role_status.get("RELATIVE_SPECTRAL_CENTERING", DeviceState.OFFLINE))
        self._set_cell_status("focus", role_status.get("FOCUS", DeviceState.OFFLINE))
        self.update_mirrors_from_snapshot(snapshot)
        self.update_iris_from_snapshot(snapshot)
        self.update_sliders_from_snapshot(snapshot)
        self.update_cameras_from_snapshot(snapshot)
        self.update_linear_stages_from_snapshot(snapshot)

    def update_mirrors_from_snapshot(self, snapshot: AppSnapshot) -> None:
        kim_devices = [device for device in snapshot.devices if device.family == DeviceFamily.KIM]
        if not kim_devices:
            return

        role_index = {device.role.upper(): device for device in kim_devices if device.role}
        mirror_1_device = role_index.get("MIRROR1") or kim_devices[0]
        mirror_2_device = role_index.get("MIRROR2") or (kim_devices[0] if len(kim_devices) == 1 else kim_devices[1])
        self._update_mirror_from_device("mirror_1", mirror_1_device)
        self._update_mirror_from_device("mirror_2", mirror_2_device)

    def _update_mirror_from_device(self, key: str, device: DeviceSnapshot) -> None:
        cell = self.cells_by_key.get(key)
        if not isinstance(cell, MirrorGridCell):
            return
        channels = device.details.get("channels")
        if not isinstance(channels, dict):
            return
        pitch_counts = self._channel_counts(channels, cell.pitch_channel)
        yaw_counts = self._channel_counts(channels, cell.yaw_channel)
        cell.update_counts(pitch_counts=pitch_counts, yaw_counts=yaw_counts)

    def update_iris_from_snapshot(self, snapshot: AppSnapshot) -> None:
        device = self._device_by_role(snapshot, "IRIS")
        cell = self.cells_by_key.get("iris")
        if device is None or not isinstance(cell, IrisGridCell):
            return
        position = self._optional_float(device.details.get("position"))
        travel = self._optional_float(device.details.get("travel"))
        if position is None or travel is None or travel <= 0:
            return
        cell.update_aperture(position / travel)

    def update_sliders_from_snapshot(self, snapshot: AppSnapshot) -> None:
        for key, role in (("slider_1", "DIA1"), ("slider_2", "DIA2"), ("slider_3", "DIA3")):
            device = self._device_by_role(snapshot, role)
            cell = self.cells_by_key.get(key)
            if device is None or not isinstance(cell, SliderGridCell):
                continue
            diagnostic = self._slider_in_diagnostic_state(device, cell.diagram.diagnostic)
            cell.update_state(diagnostic)
            self._update_slider_dependent_ports(key, diagnostic)

    def update_cameras_from_snapshot(self, snapshot: AppSnapshot) -> None:
        for key, role in (("camera_1", "CAM1"), ("camera_2", "CAM2")):
            device = self._device_by_role(snapshot, role)
            cell = self.cells_by_key.get(key)
            if device is not None and isinstance(cell, CameraGridCell):
                cell.update_from_device(device)

    def update_linear_stages_from_snapshot(self, snapshot: AppSnapshot) -> None:
        for key, role in (
            ("lambda_21", "SPECTRAL_CENTERING"),
            ("lambda_0", "RELATIVE_SPECTRAL_CENTERING"),
            ("focus", "FOCUS"),
        ):
            device = self._device_by_role(snapshot, role)
            cell = self.cells_by_key.get(key)
            if device is None or not isinstance(cell, LinearStageGridCell):
                continue
            position = self._optional_float(device.details.get("position_display"))
            units = str(device.details.get("position_units") or "").lower()
            if position is None or units not in {"", "mm"}:
                continue
            cell.update_position(position)

    @staticmethod
    def _device_by_role(snapshot: AppSnapshot, role: str) -> DeviceSnapshot | None:
        role = role.upper()
        return next((device for device in snapshot.devices if device.role and device.role.upper() == role), None)

    @staticmethod
    def _slider_in_diagnostic_state(device: DeviceSnapshot, fallback: bool) -> bool:
        state = str(
            device.details.get("state")
            or device.details.get("slider_state")
            or device.details.get("position_name")
            or ""
        ).lower()
        if state in {"diagnostic", "diag", "forward"}:
            return True
        if state in {"pass", "pass_through", "through", "backward"}:
            return False

        position = OpticalTrainGrid._optional_float(device.details.get("position"))
        if position is None:
            return fallback
        return position > 0.0

    @staticmethod
    def _optional_float(value: object) -> float | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        try:
            return float(str(value))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _channel_counts(channels: dict[str, object], channel: int) -> int | None:
        detail = channels.get(f"channel_{channel}")
        if not isinstance(detail, dict):
            return None
        counts = detail.get("position_counts")
        if isinstance(counts, (int, float)):
            return int(counts)
        return None

    def set_mirror_angles(self, key: str, pitch_deg: float, yaw_deg: float) -> None:
        cell = self.cells_by_key.get(key)
        if isinstance(cell, MirrorGridCell):
            cell.update_angles(pitch_deg, yaw_deg)

    def jog_mirror_simulated(self, key: str, axis: str, counts: int) -> None:
        cell = self.cells_by_key.get(key)
        if isinstance(cell, MirrorGridCell):
            cell.jog_simulated(axis, counts)

    def _set_cell_status(self, key: str, state: DeviceState) -> None:
        cell = self.cells_by_key.get(key)
        if cell is not None:
            cell.set_status(state)

    def apply_simulation(self) -> None:
        simulated_states = {
            "mirror_1": DeviceState.ONLINE,
            "mirror_2": DeviceState.ONLINE,
            "iris": DeviceState.ONLINE,
            "slider_1": DeviceState.ONLINE,
            "camera_1": DeviceState.PARTIAL,
            "slider_2": DeviceState.ONLINE,
            "slider_3": DeviceState.ONLINE,
            "dispersive_optics": DeviceState.ONLINE,
            "camera_2": DeviceState.PARTIAL,
            "detector_21": DeviceState.ONLINE,
            "detector_0": DeviceState.ONLINE,
            "lambda_21": DeviceState.ONLINE,
            "lambda_0": DeviceState.ONLINE,
            "focus": DeviceState.ONLINE,
        }
        for cell in self.cells:
            cell.set_status(simulated_states.get(cell.key or "", DeviceState.PARTIAL))
        self.set_mirror_angles("mirror_1", pitch_deg=0.0, yaw_deg=0.0)
        self.set_mirror_angles("mirror_2", pitch_deg=0.0, yaw_deg=0.0)
        iris = self.cells_by_key.get("iris")
        if isinstance(iris, IrisGridCell):
            iris.update_aperture(0.65)
        for key, diagnostic in (("slider_1", False), ("slider_2", False), ("slider_3", True)):
            cell = self.cells_by_key.get(key)
            if isinstance(cell, SliderGridCell):
                cell.update_state(diagnostic)
                self._update_slider_dependent_ports(key, diagnostic)
        for key, position in (("lambda_21", 7.5), ("lambda_0", 12.0), ("focus", 4.25)):
            cell = self.cells_by_key.get(key)
            if isinstance(cell, LinearStageGridCell):
                cell.update_position(position)


class StageCard(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("StageCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        self.title = QLabel()
        self.title.setObjectName("StageTitle")
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.summary = QLabel()
        self.summary.setObjectName("StageSummary")
        self.summary.setWordWrap(True)

        layout.addWidget(self.title)
        layout.addWidget(self.description)
        layout.addWidget(self.summary)

    def update_stage(self, stage: OpticalStageStatus) -> None:
        self.title.setText(stage.label)
        self.description.setText(stage.description)
        self.summary.setText(stage.summary)
        self.setProperty("state", stage.status.value)
        self.style().unpolish(self)
        self.style().polish(self)


class MainWindow(QMainWindow):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self.controller = controller
        self.setWindowTitle("HDIM Alignment Console")
        self.resize(1040, 880)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(0)
        self.stage_cards: list[StageCard] = []
        self.optical_grid = OpticalTrainGrid()
        outer.addWidget(self.optical_grid, 1)
        self.camera_cards: list[StageCard] = []

        self._selected_device: DeviceSnapshot | None = None
        self._refreshing = False
        self._connect_controller()
        self._apply_style()
        self.optical_grid.apply_simulation()

    def _connect_controller(self) -> None:
        self.controller.snapshot_changed.connect(self._update_snapshot)
        self.controller.refresh_started.connect(lambda: self._set_refreshing(True))
        self.controller.refresh_finished.connect(lambda: self._set_refreshing(False))

    def _update_snapshot(self, snapshot: AppSnapshot) -> None:
        self.optical_grid.update_statuses(snapshot)

    def _update_selection(self, device: DeviceSnapshot | None) -> None:
        self._selected_device = device
        if device is None:
            self.device_name.setText("No device selected")
            self.device_meta.setText("Choose a device from the list to inspect its live state.")
            self.detail_blob.setPlainText("")
            self._update_control_state()
            return

        self.device_name.setText(device.display_name)
        meta_bits = [
            f"Model: {device.controller_model}",
            f"State: {device.status.value}",
        ]
        if device.serial:
            meta_bits.append(f"Serial: {device.serial}")
        if device.role:
            meta_bits.append(f"Role: {device.role}")
        if device.connection:
            meta_bits.append(f"Link: {device.connection}")
        self.device_meta.setText(" | ".join(meta_bits))
        self.detail_blob.setPlainText(self._format_details(device))
        travel = device.details.get("travel")
        if isinstance(travel, (int, float)) and travel > 0:
            self.absolute_mm.setRange(0.0, float(travel))
            self.absolute_mm.setValue(min(float(travel), max(0.0, self.absolute_mm.value())))
        self._update_control_state()

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_output.appendPlainText(f"[{timestamp}] {message}")

    def _on_device_selected(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        if current is None:
            self.controller.select_device(None)
            return
        self.controller.select_device(current.data(Qt.UserRole))

    def _execute(self, action: str) -> None:
        try:
            channel = int(self.channel_combo.currentText()) if self._selected_device and self._selected_device.family == DeviceFamily.KIM else None
            self.controller.execute_action(action, channel=channel)
        except Exception as exc:
            QMessageBox.critical(self, "Command Failed", str(exc))

    def _execute_move(self) -> None:
        if self._selected_device is None:
            return
        try:
            if self._selected_device.family == DeviceFamily.KDC:
                self.controller.execute_action("move_relative", value=float(self.relative_mm.value()))
            elif self._selected_device.family == DeviceFamily.KIM:
                self.controller.execute_action(
                    "move_relative",
                    value=int(self.relative_counts.value()),
                    channel=int(self.channel_combo.currentText()),
                )
            else:
                raise ValueError("Relative motion is not implemented for this device family.")
        except Exception as exc:
            QMessageBox.critical(self, "Move Failed", str(exc))

    def _execute_absolute(self) -> None:
        if self._selected_device is None:
            return
        try:
            self.controller.execute_action("move_absolute", value=float(self.absolute_mm.value()))
        except Exception as exc:
            QMessageBox.critical(self, "Absolute Move Failed", str(exc))

    def _update_control_state(self) -> None:
        device = self._selected_device
        armed = self.arm_motion.isChecked()
        has_device = device is not None
        can_move = has_device and armed and device.status == DeviceState.ONLINE and not self._refreshing
        capabilities = set(device.capabilities if device is not None else [])

        self.home_button.setEnabled(can_move and "home" in capabilities)
        self.jog_negative_button.setEnabled(can_move and "jog_negative" in capabilities)
        self.jog_positive_button.setEnabled(can_move and "jog_positive" in capabilities)
        self.pass_through_button.setEnabled(can_move and "pass_through" in capabilities)
        self.diagnostic_button.setEnabled(can_move and "diagnostic" in capabilities)
        self.open_button.setEnabled(can_move and "open" in capabilities)
        self.close_button.setEnabled(can_move and "close" in capabilities)
        self.move_button.setEnabled(can_move and "move_relative" in capabilities)
        self.set_absolute_button.setEnabled(can_move and "move_absolute" in capabilities)
        self.refresh_state_button.setEnabled(not self._refreshing)

        is_kim = has_device and device.family == DeviceFamily.KIM
        is_kdc = has_device and device.family == DeviceFamily.KDC
        is_ell_iris = has_device and device.family == DeviceFamily.ELLIPTEC and "move_absolute" in capabilities
        is_ell_slider = has_device and device.family == DeviceFamily.ELLIPTEC and "diagnostic" in capabilities
        is_motion_device = is_kim or is_kdc or is_ell_iris or is_ell_slider

        self.arm_motion.setVisible(is_motion_device)
        self.channel_label.setVisible(is_kim)
        self.channel_combo.setVisible(is_kim)
        self.relative_mm_label.setVisible(is_kdc)
        self.relative_mm.setVisible(is_kdc)
        self.absolute_mm_label.setVisible(is_ell_iris)
        self.absolute_mm.setVisible(is_ell_iris)
        self.relative_counts_label.setVisible(is_kim)
        self.relative_counts.setVisible(is_kim)
        self.pass_through_button.setVisible(is_ell_slider)
        self.diagnostic_button.setVisible(is_ell_slider)
        self.open_button.setVisible(is_ell_iris)
        self.close_button.setVisible(is_ell_iris)
        self.move_button.setVisible(is_kdc or is_kim)
        self.set_absolute_button.setVisible(is_ell_iris)

    def _set_refreshing(self, refreshing: bool) -> None:
        self._refreshing = refreshing

    def _update_camera_slots(self, snapshot: AppSnapshot) -> None:
        cameras = [device for device in snapshot.devices if device.family == DeviceFamily.CAMERA]
        cameras.sort(key=lambda item: (item.status != DeviceState.ONLINE, item.role or "", item.serial or item.unique_id))

        for index, card in enumerate(self.camera_cards, start=1):
            device = cameras[index - 1] if index <= len(cameras) else None
            if device is None:
                stage = OpticalStageStatus(
                    key=f"cam{index}",
                    label=f"CAM{index}",
                    description="Thorlabs Zelux diagnostic camera slot.",
                    status=DeviceState.OFFLINE,
                    summary="No camera detected in this slot.",
                )
            else:
                serial = f" [{device.serial}]" if device.serial else ""
                warning = f" Warning: {device.warnings[0]}" if device.warnings else ""
                role = device.role or f"CAM{index}"
                stage = OpticalStageStatus(
                    key=f"cam{index}",
                    label=role,
                    description=device.display_name,
                    status=device.status,
                    summary=f"{device.connection or 'Camera link'}{serial}.{warning}",
                )
            card.update_stage(stage)

    def _device_label(self, device: DeviceSnapshot) -> str:
        prefix = {
            DeviceState.ONLINE: "ONLINE",
            DeviceState.PARTIAL: "PART",
            DeviceState.OFFLINE: "OFF",
            DeviceState.ERROR: "ERR",
        }[device.status]
        suffix = f" [{device.serial}]" if device.serial else ""
        return f"{prefix}  {device.display_name}{suffix}"

    def _format_details(self, device: DeviceSnapshot) -> str:
        lines = []
        for key, value in device.details.items():
            if isinstance(value, dict):
                lines.append(f"{key}:")
                for inner_key, inner_value in value.items():
                    lines.append(f"  {inner_key}: {inner_value}")
            else:
                lines.append(f"{key}: {value}")
        if device.warnings:
            lines.append("")
            lines.append("warnings:")
            for warning in device.warnings:
                lines.append(f"  - {warning}")
        return "\n".join(lines)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #f5efe6;
                color: #1f2933;
            }
            QLabel {
                color: #17313b;
            }
            QFrame#Hero {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #103c47,
                    stop:0.55 #155e63,
                    stop:1 #bf5a36);
                border-radius: 18px;
            }
            QLabel#HeroTitle {
                color: #f9f5ef;
                font-size: 28px;
                font-weight: 700;
            }
            QLabel#HeroSubtitle {
                color: #e8e1d7;
                font-size: 14px;
            }
            QFrame#Panel, QFrame#StageCard {
                background: #fffaf4;
                border: 1px solid #dcccbc;
                border-radius: 8px;
            }
            QFrame#OpticalGrid {
                background: #edf3f6;
                border: 1px solid #c9d6dd;
                border-radius: 8px;
            }
            QFrame#OpticalCell {
                background: #fbfdff;
                border: 2px solid #162632;
                border-radius: 0;
            }
            QFrame#OpticalCell[stage="active"] {
                background: #ffffff;
                border: 3px solid #176b78;
            }
            QFrame#OpticalCell[stage="named"] {
                background: #f8fbfd;
            }
            QFrame#OpticalCell[stage="decorative"] {
                background: #fbfdff;
            }
            QFrame#ExternalControlPad {
                background: rgba(255, 255, 255, 220);
                border: 1px solid #b8c8d1;
                border-radius: 4px;
            }
            QFrame#DeviceLed {
                border-radius: 7px;
                border: 1px solid rgba(15, 35, 48, 90);
            }
            QFrame#DeviceLed[state="green"] {
                background: #21a66f;
            }
            QFrame#DeviceLed[state="amber"] {
                background: #d58a24;
            }
            QFrame#DeviceLed[state="red"] {
                background: #c43d35;
            }
            QLabel#CellTitle {
                font-size: 12px;
                font-weight: 800;
                color: #17313b;
            }
            QLabel#CellSubtitle {
                font-size: 11px;
                color: #60717c;
            }
            QLabel#PanelTitle {
                font-size: 18px;
                font-weight: 700;
                color: #17313b;
            }
            QLabel#StageTitle {
                font-size: 16px;
                font-weight: 700;
                color: #17313b;
            }
            QLabel#StageSummary {
                font-weight: 600;
            }
            QLabel#DeviceName {
                font-size: 20px;
                font-weight: 700;
                color: #17313b;
            }
            QPushButton {
                background: #176b78;
                color: white;
                border: none;
                border-radius: 10px;
                padding: 10px 14px;
                font-weight: 600;
            }
            QPushButton:disabled {
                background: #b9c7cb;
                color: #f7fbfc;
            }
            QPushButton#MiniControlButton {
                background: #17313b;
                color: #ffffff;
                border: 1px solid #0f2530;
                border-radius: 3px;
                padding: 0;
                font-size: 9px;
                font-weight: 800;
            }
            QPushButton#MiniControlButton:hover {
                background: #176b78;
            }
            QListWidget, QPlainTextEdit, QComboBox, QDoubleSpinBox, QSpinBox {
                background: white;
                border: 1px solid #d7c8b7;
                border-radius: 10px;
                padding: 6px;
                color: #17313b;
                selection-color: #17313b;
            }
            QListWidget::item {
                color: #17313b;
                padding: 4px;
            }
            QListWidget::item:selected {
                background: #d8ece8;
                color: #17313b;
            }
            QPlainTextEdit {
                color: #17313b;
            }
            QAbstractItemView {
                color: #17313b;
                background: white;
            }
            QCheckBox {
                font-weight: 600;
                color: #17313b;
            }
            QFrame#StageCard[state="online"] {
                border: 2px solid #177b63;
                background: #eef8f1;
            }
            QFrame#StageCard[state="partial"] {
                border: 2px solid #bf7c2a;
                background: #fff6ea;
            }
            QFrame#StageCard[state="offline"] {
                border: 2px solid #bcae9f;
                background: #faf5ee;
            }
            QFrame#StageCard[state="error"] {
                border: 2px solid #a83333;
                background: #fff0f0;
            }
            """
        )
