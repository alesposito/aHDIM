from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Property, QThread, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ahdim.models.devices import DeviceSnapshot
from ahdim.services.elliptec import ElliptecError, ElliptecService


@dataclass(frozen=True)
class IrisState:
    aperture_fraction: float
    travel_mm: float

    @property
    def aperture_mm(self) -> float:
        return self.aperture_fraction * self.travel_mm


class IrisHardwareAdapter:
    def __init__(
        self,
        port: str | None = None,
        address: str | None = None,
        closed_mm: float | None = None,
        open_mm: float | None = None,
    ) -> None:
        self.service = ElliptecService()
        self.requested_port = port
        self.requested_address = address.upper() if address else None
        self.port = port
        self.address = address.upper() if address else None
        self.closed_mm = closed_mm
        self.open_mm = open_mm
        self.snapshot: DeviceSnapshot | None = None
        self.last_devices: list[DeviceSnapshot] = []
        self._load_config_defaults()

    @property
    def connected(self) -> bool:
        return self.snapshot is not None and self.port is not None and self.address is not None

    @property
    def travel_mm(self) -> float:
        if self.open_mm is not None and self.closed_mm is not None:
            return max(0.001, self.open_mm - self.closed_mm)
        if self.snapshot is not None:
            travel = self.snapshot.details.get("travel")
            if isinstance(travel, (int, float)) and travel > 0:
                return float(travel)
        return 5.0

    def scan(self) -> DeviceSnapshot:
        preferred_ports = [self.port] if self.port else self._configured_ports()
        devices = self.service.scan(preferred_ports=preferred_ports)
        iris_devices = self._filter_iris_devices(devices)
        if not iris_devices and preferred_ports and self.requested_port is None:
            devices = self.service.scan(preferred_ports=[])
            iris_devices = self._filter_iris_devices(devices)
        self.last_devices = devices
        if not iris_devices:
            raise ElliptecError(self._not_found_message(devices))

        self.snapshot = iris_devices[0]
        self.port = str(self.snapshot.details["port"])
        self.address = str(self.snapshot.details["address"]).upper()
        if self.closed_mm is None:
            self.closed_mm = 0.0
        if self.open_mm is None:
            travel = self.snapshot.details.get("travel")
            self.open_mm = float(travel) if isinstance(travel, (int, float)) and travel > 0 else 5.0
        return self.snapshot

    def _filter_iris_devices(self, devices: list[DeviceSnapshot]) -> list[DeviceSnapshot]:
        return [
            device
            for device in devices
            if device.details.get("device_type") == "MotorizedIris15"
            and (self.requested_port is None or device.details.get("port") == self.requested_port)
            and (self.requested_address is None or str(device.details.get("address")).upper() == self.requested_address)
        ]

    def position_fraction(self) -> float:
        if self.snapshot is None:
            self.scan()
        assert self.snapshot is not None
        position = self.snapshot.details.get("position")
        if not isinstance(position, (int, float)):
            return 0.0
        closed = self.closed_mm if self.closed_mm is not None else 0.0
        span = self.travel_mm
        return max(0.0, min(1.0, (float(position) - closed) / span))

    def move_fraction(self, aperture_fraction: float) -> DeviceSnapshot:
        if not self.connected:
            self.scan()
        assert self.port is not None
        assert self.address is not None
        closed = self.closed_mm if self.closed_mm is not None else 0.0
        target = closed + max(0.0, min(1.0, aperture_fraction)) * self.travel_mm
        self.service.move_absolute(self.port, self.address, target)
        return self.scan()

    def _load_config_defaults(self) -> None:
        config_path = ROOT / "config" / "device_roles.json"
        if not config_path.exists():
            return
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        iris = config.get("elliptec_roles", {}).get("IRIS", {})
        self.port = self.port or iris.get("port")
        if self.address is None and iris.get("address") is not None:
            self.address = str(iris["address"]).upper()
        if self.closed_mm is None and "closed_position" in iris:
            self.closed_mm = float(iris["closed_position"])
        if self.open_mm is None and "open_position" in iris:
            self.open_mm = float(iris["open_position"])

    def _configured_ports(self) -> list[str]:
        config_path = ROOT / "config" / "device_roles.json"
        if not config_path.exists():
            return []
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return list(config.get("elliptec_ports", []))

    @staticmethod
    def _not_found_message(devices: list[DeviceSnapshot]) -> str:
        if not devices:
            return "No Elliptec devices responded on the scanned serial ports."
        found = []
        for device in devices:
            details = device.details
            found.append(
                f"{details.get('device_type', 'unknown')} at "
                f"{details.get('port', '?')}:{details.get('address', '?')}"
            )
        return "No ELL15 iris found. Elliptec devices found: " + "; ".join(found)


class IrisView(QWidget):
    apertureChanged = Signal(float)

    def __init__(self, travel_mm: float = 5.0, blade_count: int = 12) -> None:
        super().__init__()
        self._aperture_fraction = 0.65
        self.travel_mm = travel_mm
        self.blade_count = blade_count
        self.setMinimumSize(420, 420)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def aperture_fraction(self) -> float:
        return self._aperture_fraction

    def set_aperture_fraction(self, value: float) -> None:
        value = max(0.0, min(1.0, float(value)))
        if math.isclose(value, self._aperture_fraction, abs_tol=0.0001):
            return
        self._aperture_fraction = value
        self.apertureChanged.emit(value)
        self.update()

    aperture = Property(float, aperture_fraction, set_aperture_fraction)

    def state(self) -> IrisState:
        return IrisState(self._aperture_fraction, self.travel_mm)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        width = self.width()
        height = self.height()
        side = min(width, height)
        cx = width / 2
        cy = height / 2
        outer_r = side * 0.42
        ring_r = side * 0.46
        min_aperture_r = side * 0.018
        max_aperture_r = side * 0.255
        aperture_r = min_aperture_r + self._aperture_fraction * (max_aperture_r - min_aperture_r)

        self._draw_background(painter, cx, cy, side)
        self._draw_body(painter, cx, cy, ring_r, outer_r)
        self._draw_blades(painter, cx, cy, outer_r, aperture_r)
        self._draw_aperture(painter, cx, cy, aperture_r)
        self._draw_scale_text(painter, cx, cy, ring_r)

    def _draw_background(self, painter: QPainter, cx: float, cy: float, side: float) -> None:
        gradient = QRadialGradient(cx, cy, side * 0.58)
        gradient.setColorAt(0.0, QColor("#24323a"))
        gradient.setColorAt(0.68, QColor("#11171b"))
        gradient.setColorAt(1.0, QColor("#050709"))
        painter.fillRect(self.rect(), gradient)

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
        open_twist = 0.78 - (self._aperture_fraction * 0.38)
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

    def _draw_scale_text(self, painter: QPainter, cx: float, cy: float, ring_r: float) -> None:
        state = self.state()
        painter.setPen(QPen(QColor("#f2f5f5")))
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        painter.setFont(font)
        text = f"{state.aperture_fraction * 100:0.1f}%  |  {state.aperture_mm:0.3f} mm"
        rect_width = int(ring_r * 1.35)
        painter.drawText(
            int(cx - rect_width / 2),
            int(cy + ring_r * 0.62),
            rect_width,
            28,
            Qt.AlignCenter,
            text,
        )


class IrisHardwareWorker(QThread):
    success = Signal(str, object, float)
    failure = Signal(str, str, bool)

    def __init__(
        self,
        adapter: IrisHardwareAdapter,
        action: str,
        aperture_fraction: float | None = None,
        show_errors: bool = True,
    ) -> None:
        super().__init__()
        self.adapter = adapter
        self.action = action
        self.aperture_fraction = aperture_fraction
        self.show_errors = show_errors

    def run(self) -> None:
        try:
            if self.action == "scan":
                snapshot = self.adapter.scan()
            elif self.action == "move":
                if self.aperture_fraction is None:
                    raise ValueError("No aperture target was supplied for the iris move.")
                snapshot = self.adapter.move_fraction(self.aperture_fraction)
            else:
                raise ValueError(f"Unsupported hardware worker action: {self.action}")
            fraction = self.adapter.position_fraction()
            self.success.emit(self.action, snapshot, fraction)
        except Exception as exc:
            self.failure.emit(self.action, str(exc), self.show_errors)


class IrisTestWindow(QMainWindow):
    def __init__(self, adapter: IrisHardwareAdapter, travel_mm: float) -> None:
        super().__init__()
        self.setWindowTitle("ELL15 Iris Visual Test")
        self.resize(760, 720)

        self.adapter = adapter
        self.animation = QPropertyAnimation()
        self._hardware_busy = False
        self._slider_is_dragging = False
        self._worker: IrisHardwareWorker | None = None

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        self.iris_view = IrisView(travel_mm=travel_mm)
        layout.addWidget(self.iris_view, 1)

        controls = QFrame()
        controls.setObjectName("Controls")
        controls_layout = QGridLayout(controls)
        controls_layout.setContentsMargins(16, 14, 16, 14)
        controls_layout.setHorizontalSpacing(12)
        controls_layout.setVerticalSpacing(10)

        self.closed_button = QPushButton("Fully Closed")
        self.open_button = QPushButton("Fully Open")
        self.connect_button = QPushButton("Connect / Refresh")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(50)
        self.slider.setValue(int(self.iris_view.aperture_fraction() * 1000))

        self.position_spin = QDoubleSpinBox()
        self.position_spin.setRange(0.0, travel_mm)
        self.position_spin.setDecimals(4)
        self.position_spin.setSingleStep(0.01)
        self.position_spin.setSuffix(" mm")

        self.percent_label = QLabel()
        self.percent_label.setObjectName("Readout")
        self.hardware_label = QLabel("Not connected")
        self.hardware_label.setObjectName("HardwareStatus")

        controls_layout.addWidget(self.closed_button, 0, 0)
        controls_layout.addWidget(self.open_button, 0, 1)
        controls_layout.addWidget(self.connect_button, 0, 2)
        controls_layout.addWidget(QLabel("Aperture"), 1, 0)
        controls_layout.addWidget(self.slider, 1, 1, 1, 2)
        controls_layout.addWidget(QLabel("Position"), 2, 0)
        controls_layout.addWidget(self.position_spin, 2, 1)
        controls_layout.addWidget(self.percent_label, 2, 2)
        controls_layout.addWidget(self.hardware_label, 3, 0, 1, 3)
        layout.addWidget(controls)

        self.closed_button.clicked.connect(lambda: self.move_hardware_to(0.0))
        self.open_button.clicked.connect(lambda: self.move_hardware_to(1.0))
        self.connect_button.clicked.connect(lambda: self.refresh_hardware(show_errors=True))
        self.slider.sliderPressed.connect(self._slider_pressed)
        self.slider.sliderReleased.connect(self._slider_released)
        self.slider.valueChanged.connect(self._slider_changed)
        self.position_spin.valueChanged.connect(self._spin_changed)
        self.position_spin.editingFinished.connect(self._spin_finished)
        self.iris_view.apertureChanged.connect(self._view_changed)
        self._view_changed(self.iris_view.aperture_fraction())
        self._apply_style()
        self.hardware_label.setText("Ready. Press Connect / Refresh to scan for the ELL15 iris.")

    def animate_to(self, aperture_fraction: float) -> None:
        self.animation.stop()
        self.animation = QPropertyAnimation(self.iris_view, b"aperture", self)
        self.animation.setDuration(420)
        self.animation.setEasingCurve(QEasingCurve.InOutCubic)
        self.animation.setStartValue(self.iris_view.aperture_fraction())
        self.animation.setEndValue(aperture_fraction)
        self.animation.start()

    def refresh_hardware(self, show_errors: bool = True) -> None:
        self._start_worker("scan", show_errors=show_errors)

    def move_hardware_to(self, aperture_fraction: float) -> None:
        self.animate_to(aperture_fraction)
        self._start_worker("move", aperture_fraction=aperture_fraction, show_errors=True)

    def _start_worker(
        self,
        action: str,
        aperture_fraction: float | None = None,
        show_errors: bool = True,
    ) -> None:
        if self._hardware_busy:
            return
        self._set_busy(True)
        label = "Scanning for ELL15 iris..." if action == "scan" else "Moving ELL15 iris..."
        self.hardware_label.setText(label)
        self._worker = IrisHardwareWorker(
            adapter=self.adapter,
            action=action,
            aperture_fraction=aperture_fraction,
            show_errors=show_errors,
        )
        self._worker.success.connect(self._hardware_success)
        self._worker.failure.connect(self._hardware_failure)
        self._worker.finished.connect(self._hardware_finished)
        self._worker.start()

    def _hardware_success(self, action: str, snapshot: object, aperture_fraction: float) -> None:
        del action
        if not isinstance(snapshot, DeviceSnapshot):
            self.hardware_label.setText("Iris command returned an unexpected response.")
            return
        self.iris_view.travel_mm = self.adapter.travel_mm
        self.animate_to(aperture_fraction)
        self._set_hardware_label(snapshot)

    def _hardware_failure(self, action: str, message: str, show_errors: bool) -> None:
        title = "Iris Connection Failed" if action == "scan" else "Iris Move Failed"
        self.hardware_label.setText(f"{title}: {message}")
        if show_errors:
            QMessageBox.critical(self, title, message)

    def _hardware_finished(self) -> None:
        self._set_busy(False)
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None

    def _slider_pressed(self) -> None:
        self._slider_is_dragging = True

    def _slider_released(self) -> None:
        self._slider_is_dragging = False
        self.move_hardware_to(self.slider.value() / 1000.0)

    def _slider_changed(self, value: int) -> None:
        self.iris_view.set_aperture_fraction(value / 1000.0)

    def _spin_changed(self, value: float) -> None:
        travel = self.iris_view.travel_mm
        fraction = 0.0 if travel <= 0 else value / travel
        self.iris_view.set_aperture_fraction(fraction)

    def _spin_finished(self) -> None:
        self.move_hardware_to(self.iris_view.aperture_fraction())

    def _view_changed(self, aperture_fraction: float) -> None:
        state = self.iris_view.state()
        slider_value = int(round(aperture_fraction * 1000))

        self.slider.blockSignals(True)
        self.slider.setValue(slider_value)
        self.slider.blockSignals(False)

        self.position_spin.blockSignals(True)
        self.position_spin.setValue(state.aperture_mm)
        self.position_spin.blockSignals(False)

        self.percent_label.setText(f"{aperture_fraction * 100:0.1f}% open")

    def _set_busy(self, busy: bool) -> None:
        self._hardware_busy = busy
        for widget in (self.closed_button, self.open_button, self.connect_button, self.slider, self.position_spin):
            widget.setEnabled(not busy)
        if busy:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()

    def _set_hardware_label(self, snapshot: DeviceSnapshot) -> None:
        position = snapshot.details.get("position")
        units = snapshot.details.get("units") or "mm"
        pos_text = f"{position:0.4f} {units}" if isinstance(position, (int, float)) else "unknown position"
        self.hardware_label.setText(
            f"Connected to ELL15 on {snapshot.details.get('port')}:{snapshot.details.get('address')} | "
            f"{pos_text} | open={self.adapter.open_mm:0.4f} mm closed={self.adapter.closed_mm:0.4f} mm"
        )

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #15191d;
            }
            QFrame#Controls {
                background: #eef2f3;
                border: 1px solid #b7c2c6;
                border-radius: 8px;
            }
            QLabel {
                color: #17222a;
                font-weight: 600;
            }
            QLabel#Readout {
                color: #0f5968;
                font-size: 16px;
                font-weight: 700;
            }
            QLabel#HardwareStatus {
                color: #30454d;
                font-weight: 600;
            }
            QPushButton {
                background: #176b78;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 9px 13px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: #218190;
            }
            QPushButton:pressed {
                background: #0f5968;
            }
            QDoubleSpinBox {
                background: white;
                border: 1px solid #b7c2c6;
                border-radius: 6px;
                padding: 5px;
                color: #17222a;
            }
            QSlider::groove:horizontal {
                height: 8px;
                background: #bdc8cc;
                border-radius: 4px;
            }
            QSlider::sub-page:horizontal {
                background: #176b78;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #f7fbfc;
                border: 2px solid #176b78;
                width: 20px;
                margin: -7px 0;
                border-radius: 10px;
            }
            """
        )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live visual test GUI for an ELL15 iris aperture state.")
    parser.add_argument("--port", help="Elliptec COM port, for example COM7. Defaults to config/autodiscovery.")
    parser.add_argument("--address", help="Elliptec device address, for example 0. Defaults to config/autodiscovery.")
    parser.add_argument("--closed-mm", type=float, help="Physical closed position in iris units.")
    parser.add_argument("--open-mm", type=float, help="Physical fully-open position in iris units.")
    parser.add_argument("--travel-mm", type=float, default=5.0, help="Fallback visual travel before hardware connects.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    app = QApplication(sys.argv[:1])
    adapter = IrisHardwareAdapter(
        port=args.port,
        address=args.address,
        closed_mm=args.closed_mm,
        open_mm=args.open_mm,
    )
    initial_travel = max(0.001, (adapter.open_mm - adapter.closed_mm) if adapter.open_mm is not None and adapter.closed_mm is not None else args.travel_mm)
    window = IrisTestWindow(adapter=adapter, travel_mm=initial_travel)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
