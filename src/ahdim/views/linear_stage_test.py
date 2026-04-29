from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ahdim.models.devices import DeviceFamily, DeviceSnapshot
from ahdim.services.kinesis import KinesisError, KinesisService


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "config" / "device_roles.json"


@dataclass(slots=True)
class StageAxis:
    role: str
    label: str
    serial: str | None = None
    position_mm: float = 0.0
    travel_mm: float = 25.0
    online: bool = False

    @property
    def unique_id(self) -> str | None:
        return f"kinesis:{self.serial}" if self.serial else None


class LinearStageSvgWidget(QSvgWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(720, 440)
        self.update_axes([])

    def update_axes(self, axes: list[StageAxis]) -> None:
        self.load(self._render_svg(axes).encode("utf-8"))

    def _render_svg(self, axes: list[StageAxis]) -> str:
        rows = []
        for index, axis in enumerate(axes[:3]):
            y = 132 + index * 112
            travel = max(axis.travel_mm, 0.001)
            position = max(0.0, min(axis.position_mm, travel))
            slide_x = 168 + (position / travel) * 390
            status_fill = "#16a34a" if axis.online else "#94a3b8"
            label = self._xml(axis.label)
            serial = self._xml(axis.serial or "simulation")
            rows.append(
                f"""
  <g>
    <text x="70" y="{y - 34}" font-family="Segoe UI, Arial, sans-serif" font-size="21" font-weight="600" fill="#172033">{label}</text>
    <text x="70" y="{y - 10}" font-family="Segoe UI, Arial, sans-serif" font-size="14" fill="#64748b">KDC101 / Z825B - {serial}</text>
    <rect x="150" y="{y}" width="430" height="22" rx="4" fill="#dbe3ec" stroke="#94a3b8" stroke-width="2"/>
    <line x1="168" y1="{y + 11}" x2="558" y2="{y + 11}" stroke="#475569" stroke-width="3" stroke-linecap="round"/>
    <g transform="translate({slide_x:.1f} {y + 11})">
      <rect x="-38" y="-25" width="76" height="50" rx="6" fill="#f8fafc" stroke="#1e293b" stroke-width="3"/>
      <rect x="-26" y="-14" width="52" height="28" rx="3" fill="#bfdbfe" stroke="#3b82f6" stroke-width="2"/>
      <circle cx="-20" cy="25" r="6" fill="#475569"/>
      <circle cx="20" cy="25" r="6" fill="#475569"/>
    </g>
    <text x="600" y="{y + 7}" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="700" fill="#0f172a">{axis.position_mm:05.2f}</text>
    <text x="674" y="{y + 7}" font-family="Segoe UI, Arial, sans-serif" font-size="15" fill="#64748b">mm</text>
    <text x="154" y="{y + 52}" font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="#64748b">0</text>
    <text x="532" y="{y + 52}" font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="#64748b">{axis.travel_mm:.0f} mm</text>
    <circle cx="604" cy="{y + 36}" r="6" fill="{status_fill}"/>
    <text x="618" y="{y + 41}" font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="#64748b">{"online" if axis.online else "offline"}</text>
  </g>"""
            )

        if not rows:
            rows.append(
                """
  <text x="70" y="220" font-family="Segoe UI, Arial, sans-serif" font-size="22" fill="#64748b">No KDC101 linear stages configured.</text>"""
            )

        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="820" height="500" viewBox="0 0 820 500">
  <defs>
    <linearGradient id="panel" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffffff"/>
      <stop offset="1" stop-color="#f1f5f9"/>
    </linearGradient>
  </defs>
  <rect width="820" height="500" fill="#eef2f6"/>
  <rect x="42" y="42" width="736" height="416" rx="8" fill="url(#panel)" stroke="#cbd5e1" stroke-width="2"/>
  <text x="70" y="82" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="700" fill="#0f172a">Linear stage stack</text>
  <text x="70" y="108" font-family="Segoe UI, Arial, sans-serif" font-size="15" fill="#64748b">Bushed Z825B actuators driven by KDC101 controllers</text>
  {''.join(rows)}
</svg>"""

    @staticmethod
    def _xml(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class LinearStageTestWindow(QMainWindow):
    def __init__(
        self,
        serials: list[str] | None = None,
        config_path: Path = DEFAULT_CONFIG,
        travel_mm: float = 25.0,
    ) -> None:
        super().__init__()
        self.setWindowTitle("KDC101 Linear Stage Test")
        self.config_path = config_path
        self.travel_mm = travel_mm
        self.kinesis: KinesisService | None = None
        self.axes = self._load_axes(serials)
        self.axis_controls: list[dict[str, object]] = []

        try:
            self.kinesis = KinesisService()
        except KinesisError as exc:
            self._startup_error = str(exc)
        else:
            self._startup_error = None
            self._refresh_from_hardware(show_status=False)

        self._build_ui()
        self._apply_style()
        self._sync_all_controls()
        if self._startup_error:
            self._set_status(f"Hardware unavailable, running simulation: {self._startup_error}")
        elif any(axis.online for axis in self.axes):
            self._set_status("Hardware mode ready. Arm live moves to command the KDC101 stages.")
        else:
            self._set_status("Simulation mode. No configured KDC101 stages were found online.")

    def _load_axes(self, serials: list[str] | None) -> list[StageAxis]:
        config = self._read_config()
        role_labels = {
            "FOCUS": "Focus",
            "SPECTRAL_CENTERING": "Spectral centering",
            "RELATIVE_SPECTRAL_CENTERING": "Relative spectral centering",
        }
        axes: list[StageAxis] = []

        if serials:
            for index, serial in enumerate(serials[:3], start=1):
                role = f"STAGE{index}"
                axes.append(StageAxis(role=role, label=role_labels.get(role, f"Linear stage {index}"), serial=serial, travel_mm=self.travel_mm))
            return axes

        logical_roles = config.get("logical_roles", {})
        for role in ("SPECTRAL_CENTERING", "FOCUS", "RELATIVE_SPECTRAL_CENTERING"):
            binding = logical_roles.get(role, {})
            if str(binding.get("family", "")).lower() == "kdc":
                unique_id = binding.get("unique_id")
                serial = self._serial_from_unique_id(unique_id)
                label = binding.get("label") or role_labels.get(role, role.replace("_", " ").title())
                axes.append(StageAxis(role=role, label=str(label), serial=serial, travel_mm=self.travel_mm))

        if axes:
            return axes

        device_roles = config.get("device_roles", {})
        device_locations = config.get("device_locations", {})
        for unique_id, role in device_roles.items():
            serial = self._serial_from_unique_id(unique_id)
            if serial is None:
                continue
            role_text = str(role)
            if role_text.upper() in {"MIRROR1", "MIRROR2"} or "MIRROR" in role_text.upper():
                continue
            label = str(device_locations.get(unique_id) or role_text.replace("_", " ").title())
            axes.append(StageAxis(role=role_text, label=label, serial=serial, travel_mm=self.travel_mm))
            if len(axes) == 3:
                break

        if axes:
            return axes

        return [
            StageAxis(role="SPECTRAL_CENTERING", label="Spectral centering", travel_mm=self.travel_mm),
            StageAxis(role="FOCUS", label="Focus", travel_mm=self.travel_mm),
            StageAxis(role="RELATIVE_SPECTRAL_CENTERING", label="Relative spectral centering", travel_mm=self.travel_mm),
        ]

    def _read_config(self) -> dict[str, object]:
        if not self.config_path.exists():
            return {}
        try:
            return json.loads(self.config_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    @staticmethod
    def _serial_from_unique_id(unique_id: object) -> str | None:
        if not isinstance(unique_id, str) or not unique_id.startswith("kinesis:"):
            return None
        return unique_id.split(":", 1)[1]

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(16)

        self.svg = LinearStageSvgWidget()
        layout.addWidget(self.svg, 1)

        panel = QFrame()
        panel.setObjectName("ControlPanel")
        panel.setFixedWidth(390)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(12)
        layout.addWidget(panel)

        title = QLabel("Stage Controls")
        title.setObjectName("PanelTitle")
        panel_layout.addWidget(title)

        self.hardware_enabled = QCheckBox("Send moves to KDC101 controllers")
        self.hardware_enabled.setEnabled(self.kinesis is not None and any(axis.serial for axis in self.axes))
        panel_layout.addWidget(self.hardware_enabled)

        self.refresh_button = QPushButton("Refresh Positions")
        self.refresh_button.clicked.connect(lambda: self._refresh_from_hardware(show_status=True))
        panel_layout.addWidget(self.refresh_button)

        for index, axis in enumerate(self.axes):
            panel_layout.addWidget(self._axis_box(index, axis))

        panel_layout.addStretch(1)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("StatusLabel")
        panel_layout.addWidget(self.status_label)

    def _axis_box(self, index: int, axis: StageAxis) -> QGroupBox:
        box = QGroupBox(axis.label)
        grid = QGridLayout(box)

        position = QDoubleSpinBox()
        position.setRange(0.0, axis.travel_mm)
        position.setDecimals(3)
        position.setSingleStep(0.01)
        position.setSuffix(" mm")

        step = QDoubleSpinBox()
        step.setRange(0.001, 5.0)
        step.setDecimals(3)
        step.setSingleStep(0.01)
        step.setValue(0.05)
        step.setSuffix(" mm")

        home = QPushButton("Home")
        minus = QPushButton("- Step")
        plus = QPushButton("+ Step")
        target = QPushButton("Move To")
        stop = QPushButton("Stop")

        home.clicked.connect(lambda checked=False, i=index: self._home_axis(i))
        minus.clicked.connect(lambda checked=False, i=index: self._move_relative(i, -1.0))
        plus.clicked.connect(lambda checked=False, i=index: self._move_relative(i, 1.0))
        target.clicked.connect(lambda checked=False, i=index: self._move_absolute(i))
        stop.clicked.connect(lambda checked=False, i=index: self._stop_axis(i))

        grid.addWidget(QLabel("Position"), 0, 0)
        grid.addWidget(position, 0, 1, 1, 2)
        grid.addWidget(QLabel("Step"), 1, 0)
        grid.addWidget(step, 1, 1, 1, 2)
        grid.addWidget(home, 2, 0)
        grid.addWidget(minus, 2, 1)
        grid.addWidget(plus, 2, 2)
        grid.addWidget(target, 3, 0)
        grid.addWidget(stop, 3, 1, 1, 2)

        self.axis_controls.append({"position": position, "step": step})
        return box

    def _refresh_from_hardware(self, show_status: bool) -> None:
        if self.kinesis is None:
            if show_status:
                self._set_status("Kinesis is not available; still in simulation mode.")
            return
        try:
            snapshots = self.kinesis.scan()
        except Exception as exc:
            if show_status:
                self._set_status(f"Refresh failed: {exc}")
            return

        by_serial: dict[str, DeviceSnapshot] = {
            item.serial: item for item in snapshots if item.family == DeviceFamily.KDC and item.serial
        }
        for axis in self.axes:
            if axis.serial is None and by_serial:
                axis.serial = next(iter(by_serial))
            snapshot = by_serial.get(axis.serial or "")
            axis.online = snapshot is not None
            if snapshot is not None:
                position = snapshot.details.get("position_display")
                if isinstance(position, (int, float)):
                    axis.position_mm = max(0.0, min(float(position), axis.travel_mm))
        if hasattr(self, "svg"):
            self._sync_all_controls()
        if show_status:
            online = sum(1 for axis in self.axes if axis.online)
            self._set_status(f"Refreshed {online} online KDC101 stage(s).")

    def _home_axis(self, index: int) -> None:
        axis = self.axes[index]
        if self._live_motion_requested(axis):
            try:
                self.kinesis.home_kdc(axis.serial or "")
            except Exception as exc:
                self._set_status(f"Home failed for {axis.label}: {exc}")
                return
            self._refresh_from_hardware(show_status=False)
            self._set_status(f"hardware: homed {axis.label}.")
            return
        axis.position_mm = 0.0
        self._sync_all_controls()
        self._set_status(f"{self._mode_label(axis)}: homed {axis.label}.")

    def _move_relative(self, index: int, sign: float) -> None:
        axis = self.axes[index]
        step = self.axis_controls[index]["step"].value()
        distance = float(step) * sign
        if self._live_motion_requested(axis):
            try:
                self.kinesis.move_relative_kdc(axis.serial or "", distance)
            except Exception as exc:
                self._set_status(f"Move failed for {axis.label}: {exc}")
                return
            self._refresh_from_hardware(show_status=False)
            self._set_status(f"hardware: moved {axis.label} by {distance:+.3f} mm.")
            return
        axis.position_mm = max(0.0, min(axis.position_mm + distance, axis.travel_mm))
        self._sync_all_controls()
        self._set_status(f"{self._mode_label(axis)}: moved {axis.label} by {distance:+.3f} mm.")

    def _move_absolute(self, index: int) -> None:
        axis = self.axes[index]
        target = float(self.axis_controls[index]["position"].value())
        if self._live_motion_requested(axis):
            try:
                self.kinesis.move_absolute_kdc(axis.serial or "", target)
            except Exception as exc:
                self._set_status(f"Move-to-position failed for {axis.label}: {exc}")
                return
            self._refresh_from_hardware(show_status=False)
            self._set_status(f"hardware: moved {axis.label} to {target:.3f} mm.")
            return
        axis.position_mm = max(0.0, min(target, axis.travel_mm))
        self._sync_all_controls()
        self._set_status(f"{self._mode_label(axis)}: moved {axis.label} to {target:.3f} mm.")

    def _stop_axis(self, index: int) -> None:
        axis = self.axes[index]
        if self._live_motion_requested(axis):
            try:
                self.kinesis.stop_kdc(axis.serial or "")
            except Exception as exc:
                self._set_status(f"Stop failed for {axis.label}: {exc}")
                return
            self._set_status(f"Hardware: stopped {axis.label}.")
            return
        self._set_status(f"Simulation: stop requested for {axis.label}.")

    def _live_motion_requested(self, axis: StageAxis) -> bool:
        return self.hardware_enabled.isChecked() and self.kinesis is not None and bool(axis.serial)

    def _mode_label(self, axis: StageAxis) -> str:
        return "hardware" if self._live_motion_requested(axis) else "simulation"

    def _sync_all_controls(self) -> None:
        for axis, controls in zip(self.axes, self.axis_controls, strict=False):
            position = controls["position"]
            position.blockSignals(True)
            position.setValue(axis.position_mm)
            position.blockSignals(False)
        self.svg.update_axes(self.axes)

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.statusBar().showMessage(text)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #eef2f6;
            }
            #ControlPanel {
                background: #ffffff;
                border: 1px solid #cfd7e2;
                border-radius: 8px;
            }
            #PanelTitle {
                font-size: 22px;
                font-weight: 600;
                color: #1f2b37;
            }
            QGroupBox {
                border: 1px solid #d4dce6;
                border-radius: 6px;
                margin-top: 10px;
                padding: 10px 8px 8px 8px;
                font-weight: 600;
                color: #253241;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 8px;
                padding: 0 4px;
            }
            QLabel {
                color: #2f3d4c;
            }
            QPushButton {
                min-height: 30px;
                border: 1px solid #b8c4d1;
                border-radius: 5px;
                background: #f8fafc;
                color: #1f2b37;
            }
            QPushButton:hover {
                background: #edf4fb;
            }
            QPushButton:pressed {
                background: #dfeaf5;
            }
            #StatusLabel {
                color: #566575;
            }
            """
        )


def _serials_arg(value: str | None) -> list[str] | None:
    if value is None:
        return None
    serials = [item.strip() for item in value.split(",") if item.strip()]
    return serials or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KDC101 / Z825B linear stage SVG test GUI")
    parser.add_argument("--serials", default=None, help="Comma-separated KDC101 serials, otherwise config/device_roles.json is used")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Path to device_roles.json")
    parser.add_argument("--travel-mm", type=float, default=25.0, help="Displayed Z825B travel range")
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    window = LinearStageTestWindow(
        serials=_serials_arg(args.serials),
        config_path=args.config,
        travel_mm=args.travel_mm,
    )
    window.resize(1160, 620)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
