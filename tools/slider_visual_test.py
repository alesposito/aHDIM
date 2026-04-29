from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    Property,
    QPropertyAnimation,
    QRunnable,
    QRectF,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ahdim.models.devices import DeviceFamily, DeviceSnapshot, DeviceState  # noqa: E402
from ahdim.services.hardware import HardwareService  # noqa: E402


@dataclass(frozen=True)
class SliderState:
    name: str
    label: str
    description: str
    fraction: float


PASS_THROUGH = SliderState(
    name="pass_through",
    label="Pass Through",
    description="Open optical path selected",
    fraction=0.0,
)

DIAGNOSTIC = SliderState(
    name="diagnostic",
    label="Diagnostic",
    description="Diagnostic branch selected",
    fraction=1.0,
)


class HardwareSliderAdapter:
    def __init__(
        self,
        role: str | None = "DIA1",
        port: str | None = None,
        address: str | None = None,
        config_path: Path | None = None,
    ) -> None:
        default_config = ROOT / "config" / "device_roles.json"
        example_config = ROOT / "config" / "device_roles.example.json"
        resolved_config = config_path or (default_config if default_config.exists() else example_config)
        self.hardware = HardwareService(config_path=resolved_config)
        self.role = role
        self.port = port
        self.address = address.upper() if address else None
        self.device = self._resolve_device()
        self._ell_devices = None
        self._ell_port = None
        self._live_device = None
        self._connect_live_device()

    def label(self) -> str:
        role = f" [{self.device.role}]" if self.device.role else ""
        return f"{self.device.display_name}{role}"

    def inferred_state(self) -> SliderState | None:
        position = self.device.details.get("position")
        travel = self.device.details.get("travel")
        if isinstance(position, (int, float)) and isinstance(travel, (int, float)) and travel > 0:
            return DIAGNOSTIC if position / travel >= 0.5 else PASS_THROUGH
        return None

    def move_to(self, state: SliderState) -> None:
        direction = self._direction_for_state(state)
        if self._live_device is None:
            self._connect_live_device()

        if direction == "forward":
            self._live_device.JogForward()
        elif direction == "backward":
            self._live_device.JogBackward()
        else:
            raise RuntimeError(f"Unsupported slider state mapping '{direction}' for {self.device.role or self.device.unique_id}")

        self._refresh_live_position()

    def refresh(self) -> None:
        self.close()
        self.device = self._resolve_device()
        self._connect_live_device()

    def close(self) -> None:
        if self._ell_port is not None:
            try:
                self._ell_port.Disconnect()
            except Exception:
                pass
        self._ell_devices = None
        self._ell_port = None
        self._live_device = None

    def _resolve_device(self) -> DeviceSnapshot:
        if self.port and self.address:
            role = self._role_for_binding(self.port, self.address)
            return DeviceSnapshot(
                unique_id=f"elliptec:{self.port}:{self.address}",
                display_name=f"ELL6 Slider on {self.port}:{self.address}",
                family=DeviceFamily.ELLIPTEC,
                controller_model="ELLC / ELLB",
                status=DeviceState.ONLINE,
                role=role,
                connection=self.port,
                details={
                    "port": self.port,
                    "address": self.address,
                    "device_type": "Shutter",
                },
                capabilities=["refresh", "pass_through", "diagnostic"],
            )

        devices = self.hardware.scan()
        candidates = [
            device
            for device in devices
            if device.family == DeviceFamily.ELLIPTEC and str(device.details.get("device_type")) == "Shutter"
        ]
        if not candidates:
            raise RuntimeError("No ELL6 slider was discovered.")

        if self.port and self.address:
            unique_id = f"elliptec:{self.port}:{self.address}"
            match = next((device for device in candidates if device.unique_id.upper() == unique_id.upper()), None)
            if match is not None:
                return match
            raise RuntimeError(f"No ELL6 slider found at {self.port}:{self.address}.")

        if self.role:
            match = next((device for device in candidates if (device.role or "").upper() == self.role.upper()), None)
            if match is not None:
                return match

        return sorted(candidates, key=lambda device: device.unique_id)[0]

    def _device_from_last_scan(self) -> DeviceSnapshot | None:
        for device in self.hardware._last_scan:
            if device.unique_id == self.device.unique_id:
                return device
        return None

    def _connect_live_device(self) -> None:
        _, port, address = self.device.unique_id.split(":")
        self.hardware.elliptec._load()
        self._ell_devices = self.hardware.elliptec._ELLDevices()
        self._ell_port = self.hardware.elliptec._ELLDevicePort
        if not self._ell_port.Connect(port):
            raise RuntimeError(f"Could not connect to Elliptec port {port}")

        responses = self._ell_devices.ScanAddresses("0", "F")
        target = next((response for response in responses if response.startswith(address.upper())), None)
        if target is None:
            self._ell_port.Disconnect()
            raise RuntimeError(f"Address {address} not found on port {port}")

        self._ell_devices.Configure(target)
        self._live_device = self._ell_devices.AddressedDevice(address.upper())
        device_info = self._live_device.DeviceInfo
        self.device.display_name = f"{self.hardware.elliptec._friendly_name(str(device_info.DeviceType))} on {port}:{address}"
        self.device.details.update(
            {
                "port": port,
                "address": address,
                "device_type": str(device_info.DeviceType),
                "travel": self.hardware.elliptec._coerce_number(device_info.Travel),
                "units": str(device_info.Units),
            }
        )
        self._refresh_live_position()

    def _refresh_live_position(self) -> None:
        if self._live_device is None:
            return
        try:
            self._live_device.GetPosition()
            position = self.hardware.elliptec._coerce_number(getattr(self._live_device, "Position", None))
        except Exception:
            position = None
        if position is not None:
            self.device.details["position"] = position

    def _direction_for_state(self, state: SliderState) -> str:
        binding = self.hardware.config.get("elliptec_roles", {}).get(self.device.role or "", {})
        direction = binding.get(f"{state.name}_state")
        if direction is None:
            direction = "backward" if state.name == PASS_THROUGH.name else "forward"
        return str(direction).lower()

    def _role_for_binding(self, port: str, address: str) -> str | None:
        address = address.upper()
        for role, binding in self.hardware.config.get("elliptec_roles", {}).items():
            binding_port = str(binding.get("port", "")).upper()
            binding_address = str(binding.get("address", "")).upper()
            if binding_port == port.upper() and binding_address == address:
                return role
        for unique_id, role in self.hardware.config.get("device_roles", {}).items():
            if unique_id.upper() == f"ELLIPTEC:{port}:{address}".upper():
                return str(role)
        return None


class CommandSignals(QObject):
    succeeded = Signal(str)
    failed = Signal(str)


class SliderCommandWorker(QRunnable):
    def __init__(self, hardware: HardwareSliderAdapter, state: SliderState) -> None:
        super().__init__()
        self.hardware = hardware
        self.state = state
        self.signals = CommandSignals()

    @Slot()
    def run(self) -> None:
        try:
            self.hardware.move_to(self.state)
        except Exception as exc:
            self.signals.failed.emit(str(exc))
            return
        self.signals.succeeded.emit(self.state.name)


class EllSliderView(QWidget):
    stateChanged = Signal(str)
    shuttleChanged = Signal(float)

    def __init__(self) -> None:
        super().__init__()
        self._shuttle_fraction = PASS_THROUGH.fraction
        self._state = PASS_THROUGH
        self.setMinimumSize(680, 330)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def shuttle_fraction(self) -> float:
        return self._shuttle_fraction

    def set_shuttle_fraction(self, value: float) -> None:
        value = max(0.0, min(1.0, float(value)))
        if abs(value - self._shuttle_fraction) < 0.0001:
            return

        self._shuttle_fraction = value
        self._state = DIAGNOSTIC if value >= 0.5 else PASS_THROUGH
        self.shuttleChanged.emit(value)
        self.stateChanged.emit(self._state.name)
        self.update()

    shuttle = Property(float, shuttle_fraction, set_shuttle_fraction)

    def state(self) -> SliderState:
        return self._state

    def set_state(self, state: SliderState) -> None:
        self.set_shuttle_fraction(state.fraction)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        renderer = QSvgRenderer(self._svg().encode("utf-8"))
        renderer.render(painter, QRectF(self.rect()))

    def _svg(self) -> str:
        width = 900
        height = 420
        tray_travel = -290
        tray_x = 88 + (tray_travel * self._shuttle_fraction)
        pass_active = self._state.name == PASS_THROUGH.name
        diag_active = self._state.name == DIAGNOSTIC.name

        pass_color = "#1f8a70" if pass_active else "#67757b"
        diag_color = "#a8552d" if diag_active else "#67757b"
        status_color = pass_color if pass_active else diag_color
        slot_label = "PASS" if pass_active else "DIAG"
        axis_x = 578
        beam_color = "#5bd5bd" if pass_active else "#f1aa7b"

        return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">
  <defs>
    <filter id="softShadow" x="-20%" y="-20%" width="140%" height="160%">
      <feDropShadow dx="0" dy="8" stdDeviation="5" flood-color="#000000" flood-opacity="0.28"/>
    </filter>
    <filter id="slotGlow" x="-60%" y="-60%" width="220%" height="220%">
      <feDropShadow dx="0" dy="0" stdDeviation="7" flood-color="{status_color}" flood-opacity="0.72"/>
    </filter>
  </defs>

  <rect width="{width}" height="{height}" fill="#f7f7f5"/>

  <g filter="url(#softShadow)">
    <!-- Fixed red body. -->
    <rect x="56" y="44" width="490" height="318" rx="0" fill="#f2332a"/>

    <!-- Optical reference axis, fixed in the instrument frame. -->
    <line x1="{axis_x}" y1="54" x2="{axis_x}" y2="366" stroke="{beam_color}" stroke-width="4" opacity="0.75"/>
    <circle cx="{axis_x}" cy="214" r="7" fill="{beam_color}"/>
    <text x="{axis_x + 16}" y="70" font-family="Segoe UI, Arial" font-size="14" font-weight="700" fill="#263238">optical axis</text>

    <!-- Sliding black tray. -->
    <g transform="translate({tray_x:.2f} 0)">
      <rect x="0" y="144" width="760" height="202" rx="0" fill="#000000"/>
      <ellipse cx="205" cy="245" rx="112" ry="76" fill="#b9b9b9" stroke="{diag_color}" stroke-width="0"/>
      <circle cx="495" cy="245" r="90" fill="#ffffff" stroke="{pass_color}" stroke-width="0"/>
      <rect x="175" y="154" width="60" height="18" fill="#000000" opacity="0.18"/>
      <rect x="465" y="154" width="60" height="18" fill="#000000" opacity="0.18"/>
    </g>

    <!-- State badges. -->
    <g transform="translate(56 376)">
      <circle cx="12" cy="12" r="8" fill="{diag_color}"/>
      <text x="28" y="17" font-family="Segoe UI, Arial" font-size="15" font-weight="800" fill="#17222a">DIAGNOSTIC: mirror/grey insert on axis</text>
    </g>

    <g transform="translate(520 376)">
      <circle cx="12" cy="12" r="8" fill="{pass_color}"/>
      <text x="28" y="17" font-family="Segoe UI, Arial" font-size="15" font-weight="800" fill="#17222a">PASS THROUGH: open hole on axis</text>
    </g>

    <text x="450" y="28" text-anchor="middle" font-family="Segoe UI, Arial" font-size="18" font-weight="800" fill="#17222a">Diagnostic Slider - {slot_label}</text>
  </g>
</svg>
"""


class SliderTestWindow(QMainWindow):
    def __init__(self, initial_state: SliderState, hardware: HardwareSliderAdapter | None = None) -> None:
        super().__init__()
        self.hardware = hardware
        self.setWindowTitle("ELL6 Slider Visual Test" if hardware is None else "ELL6 Slider Hardware Test")
        self.resize(980, 610)
        self.animation = QPropertyAnimation()
        self.thread_pool = QThreadPool.globalInstance()
        self.active_workers: list[SliderCommandWorker] = []
        self.command_pending = False

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        self.slider_view = EllSliderView()
        self.slider_view.set_state(initial_state)
        layout.addWidget(self.slider_view, 1)

        controls = QFrame()
        controls.setObjectName("Controls")
        controls_layout = QGridLayout(controls)
        controls_layout.setContentsMargins(16, 14, 16, 14)
        controls_layout.setHorizontalSpacing(12)
        controls_layout.setVerticalSpacing(10)

        self.pass_button = QPushButton("Pass Through")
        self.diagnostic_button = QPushButton("Diagnostic")
        self.toggle_button = QPushButton("Toggle")
        self.refresh_button = QPushButton("Refresh Hardware")
        self.state_label = QLabel()
        self.state_label.setObjectName("StateLabel")
        self.detail_label = QLabel()
        self.detail_label.setObjectName("DetailLabel")
        self.hardware_label = QLabel()
        self.hardware_label.setObjectName("HardwareLabel")

        button_row = QHBoxLayout()
        button_row.setSpacing(10)
        button_row.addWidget(self.pass_button)
        button_row.addWidget(self.diagnostic_button)
        button_row.addWidget(self.toggle_button)
        button_row.addWidget(self.refresh_button)
        button_row.addStretch(1)

        controls_layout.addLayout(button_row, 0, 0, 1, 2)
        controls_layout.addWidget(QLabel("Selected slot"), 1, 0)
        controls_layout.addWidget(self.state_label, 1, 1)
        controls_layout.addWidget(QLabel("State"), 2, 0)
        controls_layout.addWidget(self.detail_label, 2, 1)
        controls_layout.addWidget(QLabel("Hardware"), 3, 0)
        controls_layout.addWidget(self.hardware_label, 3, 1)
        layout.addWidget(controls)

        self.pass_button.clicked.connect(lambda: self.move_to(PASS_THROUGH))
        self.diagnostic_button.clicked.connect(lambda: self.move_to(DIAGNOSTIC))
        self.toggle_button.clicked.connect(self._toggle_state)
        self.refresh_button.clicked.connect(self._refresh_hardware)
        self.slider_view.stateChanged.connect(lambda _name: self._sync_readout())

        if self.hardware is not None:
            inferred = self.hardware.inferred_state()
            if inferred is not None:
                self.slider_view.set_state(inferred)
        self._sync_readout()
        self._apply_style()

    def move_to(self, state: SliderState) -> None:
        if self.hardware is None:
            self.animate_to(state)
            return
        if self.command_pending:
            self.statusBar().showMessage("Command already running")
            return

        self.animate_to(state)
        self.command_pending = True
        self._set_buttons_enabled(False)
        self.hardware_label.setText(f"Moving {self.hardware.label()} to {state.label}...")
        self.statusBar().showMessage(f"Command running: {state.label}")

        worker = SliderCommandWorker(self.hardware, state)
        worker.setAutoDelete(False)
        self.active_workers.append(worker)
        worker.signals.succeeded.connect(lambda _name, item=worker: self._command_finished(state, item))
        worker.signals.failed.connect(lambda message, item=worker: self._command_failed(message, item))
        self.thread_pool.start(worker)
        QTimer.singleShot(3500, lambda item=worker: self._command_watchdog(item))

    def animate_to(self, state: SliderState) -> None:
        self.animation.stop()
        self.animation = QPropertyAnimation(self.slider_view, b"shuttle", self)
        self.animation.setDuration(460)
        self.animation.setEasingCurve(QEasingCurve.InOutCubic)
        self.animation.setStartValue(self.slider_view.shuttle_fraction())
        self.animation.setEndValue(state.fraction)
        self.animation.start()

    def _command_finished(self, state: SliderState, worker: SliderCommandWorker) -> None:
        self._release_worker(worker)
        self._set_buttons_enabled(True)
        inferred = self.hardware.inferred_state() if self.hardware is not None else None
        if inferred is not None and inferred.name != state.name:
            self.animate_to(inferred)
        self.statusBar().showMessage(f"Command complete: {state.label}")
        self._sync_readout()

    def _command_failed(self, message: str, worker: SliderCommandWorker) -> None:
        self._release_worker(worker)
        self._set_buttons_enabled(True)
        inferred = self.hardware.inferred_state() if self.hardware is not None else None
        if inferred is not None:
            self.animate_to(inferred)
        QMessageBox.critical(self, "Slider Command Failed", message)
        self.statusBar().showMessage("Slider command failed")
        self._sync_readout()

    def _command_watchdog(self, worker: SliderCommandWorker) -> None:
        if worker not in self.active_workers:
            return
        self._release_worker(worker)
        self._set_buttons_enabled(True)
        self.statusBar().showMessage("Command still running in hardware layer; controls re-enabled")
        self._sync_readout()

    def _release_worker(self, worker: SliderCommandWorker) -> None:
        if worker in self.active_workers:
            self.active_workers.remove(worker)
        self.command_pending = bool(self.active_workers)

    def _toggle_state(self) -> None:
        target = DIAGNOSTIC if self.slider_view.state().name == PASS_THROUGH.name else PASS_THROUGH
        self.move_to(target)

    def _refresh_hardware(self) -> None:
        if self.hardware is None:
            self.statusBar().showMessage("Simulation mode: no hardware connected")
            return
        try:
            self.hardware.refresh()
            inferred = self.hardware.inferred_state()
            if inferred is not None:
                self.animate_to(inferred)
            self.statusBar().showMessage("Hardware state refreshed")
        except Exception as exc:
            QMessageBox.critical(self, "Refresh Failed", str(exc))
            self.statusBar().showMessage("Hardware refresh failed")
        self._sync_readout()

    def _sync_readout(self) -> None:
        state = self.slider_view.state()
        self.state_label.setText(state.label)
        self.detail_label.setText(state.description)
        if self.hardware is None:
            self.hardware_label.setText("Simulation only")
        else:
            position = self.hardware.device.details.get("position")
            units = self.hardware.device.details.get("units", "")
            position_text = f", position {position} {units}".strip() if position is not None else ""
            self.hardware_label.setText(f"Connected: {self.hardware.label()}{position_text}")

        is_pass = state.name == PASS_THROUGH.name
        self.pass_button.setProperty("selected", is_pass)
        self.diagnostic_button.setProperty("selected", not is_pass)
        for button in (self.pass_button, self.diagnostic_button):
            button.style().unpolish(button)
            button.style().polish(button)

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.pass_button.setEnabled(enabled)
        self.diagnostic_button.setEnabled(enabled)
        self.toggle_button.setEnabled(enabled)
        self.refresh_button.setEnabled(enabled)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self.hardware is not None:
            self.hardware.close()
        super().closeEvent(event)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #12171b;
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
            QLabel#StateLabel {
                color: #0f5968;
                font-size: 20px;
                font-weight: 800;
            }
            QLabel#DetailLabel {
                color: #4c5960;
                font-size: 15px;
                font-weight: 600;
            }
            QLabel#HardwareLabel {
                color: #263238;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton {
                background: #176b78;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 14px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: #218190;
            }
            QPushButton:pressed {
                background: #0f5968;
            }
            QPushButton[selected="true"] {
                background: #1f8a70;
            }
            QPushButton:disabled {
                background: #aebbc0;
                color: #f8fbfc;
            }
            """
        )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Visual test GUI for an ELL6 diagnostic slider state.")
    parser.add_argument(
        "--state",
        choices=[PASS_THROUGH.name, DIAGNOSTIC.name],
        default=PASS_THROUGH.name,
        help="Initial slider state.",
    )
    parser.add_argument("--hardware", action="store_true", help="Connect to a live ELL6 slider through HardwareService.")
    parser.add_argument("--role", default="DIA1", help="Preferred configured slider role to use in hardware mode.")
    parser.add_argument("--port", help="Specific Elliptec COM port to use in hardware mode, e.g. COM7.")
    parser.add_argument("--address", help="Specific Elliptec address to use in hardware mode, e.g. 1.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    initial_state = DIAGNOSTIC if args.state == DIAGNOSTIC.name else PASS_THROUGH
    app = QApplication(sys.argv[:1])
    hardware = None
    if args.hardware:
        hardware = HardwareSliderAdapter(role=args.role, port=args.port, address=args.address)
        inferred = hardware.inferred_state()
        if inferred is not None:
            initial_state = inferred
    window = SliderTestWindow(initial_state=initial_state, hardware=hardware)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
