from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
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
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ahdim.services.kinesis import KinesisError, KinesisService


@dataclass(slots=True)
class MirrorState:
    pitch_deg: float = 0.0
    yaw_deg: float = 0.0
    pitch_counts: int = 0
    yaw_counts: int = 0


class MirrorSvgWidget(QSvgWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(560, 420)
        self.update_state(MirrorState())

    def update_state(self, state: MirrorState) -> None:
        self.load(self._render_svg(state).encode("utf-8"))

    def _render_svg(self, state: MirrorState) -> str:
        pitch = max(-12.0, min(12.0, state.pitch_deg))
        yaw = max(-12.0, min(12.0, state.yaw_deg))
        face_rx = 145.0 * max(0.58, math.cos(math.radians(yaw * 4.0)))
        face_ry = 145.0 * max(0.58, math.cos(math.radians(pitch * 4.0)))
        zero_cx = 380.0
        zero_cy = 250.0
        face_cx = zero_cx
        face_cy = zero_cy
        rim_rx = face_rx + 18.0
        rim_ry = face_ry + 18.0
        highlight_x = face_cx - face_rx * 0.35 + yaw * 3.2
        highlight_y = face_cy - face_ry * 0.35 - pitch * 3.2
        cross_x = face_cx + yaw * 7.0
        cross_y = face_cy - pitch * 7.0
        normal_x2 = zero_cx + yaw * 7.5
        normal_y2 = zero_cy - pitch * 7.5
        pitch_marker_y = 250.0 - pitch * 8.5
        yaw_marker_x = 380.0 + yaw * 8.5
        pitch_label = f"{state.pitch_deg:+.3f} deg"
        yaw_label = f"{state.yaw_deg:+.3f} deg"

        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="760" height="520" viewBox="0 0 760 520">
  <defs>
    <linearGradient id="mirror" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#f9fdff"/>
      <stop offset="0.38" stop-color="#b8d5ee"/>
      <stop offset="0.74" stop-color="#5f83a8"/>
      <stop offset="1" stop-color="#eff8ff"/>
    </linearGradient>
    <radialGradient id="shine" cx="0.42" cy="0.32" r="0.62">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.86"/>
      <stop offset="0.48" stop-color="#ffffff" stop-opacity="0.16"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <rect width="760" height="520" fill="#f6f8fb"/>
  <rect x="78" y="56" width="604" height="388" rx="8" fill="#ffffff" stroke="#d7dfe9" stroke-width="2"/>
  <line x1="110" y1="{zero_cy:.1f}" x2="650" y2="{zero_cy:.1f}" stroke="#c7d0dc" stroke-width="2" stroke-dasharray="8 7"/>
  <line x1="{zero_cx:.1f}" y1="84" x2="{zero_cx:.1f}" y2="416" stroke="#c7d0dc" stroke-width="2" stroke-dasharray="8 7"/>
  <text x="520" y="236" font-family="Segoe UI, Arial, sans-serif" font-size="15" fill="#657282">zero plane</text>
  <circle cx="{zero_cx:.1f}" cy="{zero_cy:.1f}" r="5" fill="#263442"/>

  <ellipse cx="{zero_cx:.1f}" cy="{zero_cy:.1f}" rx="163" ry="163" fill="none" stroke="#9eaaba" stroke-width="2" stroke-dasharray="7 7"/>
  <ellipse cx="{face_cx:.1f}" cy="{face_cy:.1f}" rx="{rim_rx:.1f}" ry="{rim_ry:.1f}"
           fill="#dfe5ec" stroke="#7b8794" stroke-width="5"/>
  <ellipse cx="{face_cx:.1f}" cy="{face_cy:.1f}" rx="{face_rx:.1f}" ry="{face_ry:.1f}"
           fill="url(#mirror)" stroke="#23364a" stroke-width="4"/>
  <ellipse cx="{highlight_x:.1f}" cy="{highlight_y:.1f}" rx="{max(18.0, face_rx * 0.26):.1f}" ry="{max(14.0, face_ry * 0.20):.1f}"
           fill="url(#shine)" opacity="0.95"/>
  <circle cx="{highlight_x:.1f}" cy="{highlight_y:.1f}" r="7" fill="#ffffff" opacity="0.78"/>

  <line x1="{face_cx - face_rx:.1f}" y1="{cross_y:.1f}" x2="{face_cx + face_rx:.1f}" y2="{cross_y:.1f}"
        stroke="#ffffff" stroke-width="2" opacity="0.45"/>
  <line x1="{cross_x:.1f}" y1="{face_cy - face_ry:.1f}" x2="{cross_x:.1f}" y2="{face_cy + face_ry:.1f}"
        stroke="#ffffff" stroke-width="2" opacity="0.45"/>
  <line x1="{zero_cx:.1f}" y1="{zero_cy:.1f}" x2="{normal_x2:.1f}" y2="{normal_y2:.1f}"
        stroke="#263442" stroke-width="4" stroke-linecap="round"/>
  <circle cx="{normal_x2:.1f}" cy="{normal_y2:.1f}" r="7" fill="#263442"/>

  <g>
    <line x1="94" y1="{pitch_marker_y:.1f}" x2="154" y2="{pitch_marker_y:.1f}" stroke="#2e88d1" stroke-width="6" stroke-linecap="round"/>
    <text x="84" y="464" font-family="Segoe UI, Arial, sans-serif" font-size="16" fill="#536170">Pitch compresses vertical view</text>
    <line x1="{yaw_marker_x:.1f}" y1="442" x2="{yaw_marker_x:.1f}" y2="482" stroke="#d1842e" stroke-width="6" stroke-linecap="round"/>
    <text x="462" y="464" font-family="Segoe UI, Arial, sans-serif" font-size="16" fill="#536170">Yaw compresses horizontal view</text>
  </g>

  <g font-family="Segoe UI, Arial, sans-serif" font-size="18" fill="#263442">
    <text x="92" y="48" font-size="24" font-weight="600">Mirror front view</text>
    <text x="92" y="90">Pitch: {pitch_label}</text>
    <text x="92" y="118">Yaw: {yaw_label}</text>
    <text x="92" y="146" fill="#657282">At zero angle the mirror is circular. Tilt makes the apparent face elliptical.</text>
  </g>
</svg>"""


class MirrorPiezoTestWindow(QMainWindow):
    def __init__(
        self,
        serial: str | None = None,
        pitch_channel: int = 1,
        yaw_channel: int = 2,
        counts_per_degree: float = 1000.0,
        pitch_middle_counts: int = 0,
        yaw_middle_counts: int = 0,
    ) -> None:
        super().__init__()
        self.setWindowTitle("KIM101 Mirror Piezo Test")
        self.state = MirrorState()
        serial = self._normalise_serial(serial)
        self.serial = serial
        self.pitch_channel = pitch_channel
        self.yaw_channel = yaw_channel
        self.counts_per_degree = counts_per_degree
        self.pitch_middle_counts = pitch_middle_counts
        self.yaw_middle_counts = yaw_middle_counts
        self.kinesis: KinesisService | None = None
        self._updating_controls = False

        if serial:
            try:
                self.kinesis = KinesisService()
            except KinesisError as exc:
                self.kinesis = None
                self.serial = None
                self._startup_error = str(exc)
            else:
                self._startup_error = None
        else:
            self._startup_error = None

        self._build_ui()
        self._apply_style()
        self._sync_controls()
        self._refresh_svg()
        if self._startup_error:
            self._set_status(f"Hardware unavailable, running simulation: {self._startup_error}")
        elif self.serial:
            self._set_status(f"Hardware mode: KIM {self.serial}, pitch CH{pitch_channel}, yaw CH{yaw_channel}")
        else:
            self._set_status("Simulation mode. Add --serial to send moves to a KIM101.")

    @staticmethod
    def _normalise_serial(serial: str | None) -> str | None:
        if serial is None:
            return None
        serial = serial.strip()
        serial_upper = serial.upper()
        if not serial or serial_upper in {"YOUR_KIM_SERIAL", "KIM_SERIAL", "SERIAL"} or "X" in serial_upper:
            return None
        return serial

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(16)

        self.svg = MirrorSvgWidget()
        layout.addWidget(self.svg, 1)

        panel = QFrame()
        panel.setObjectName("ControlPanel")
        panel.setFixedWidth(330)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(14)
        layout.addWidget(panel)

        title = QLabel("Mirror Controls")
        title.setObjectName("PanelTitle")
        panel_layout.addWidget(title)

        self.hardware_enabled = QCheckBox("Send moves to KIM101")
        self.hardware_enabled.setChecked(self.serial is not None)
        self.hardware_enabled.setEnabled(self.serial is not None and self.kinesis is not None)
        panel_layout.addWidget(self.hardware_enabled)

        self.pitch_spin = self._angle_spin()
        self.yaw_spin = self._angle_spin()
        self.pitch_spin.valueChanged.connect(lambda value: self._set_angle("pitch", value))
        self.yaw_spin.valueChanged.connect(lambda value: self._set_angle("yaw", value))

        state_box = QGroupBox("State")
        state_grid = QGridLayout(state_box)
        state_grid.addWidget(QLabel("Pitch angle"), 0, 0)
        state_grid.addWidget(self.pitch_spin, 0, 1)
        state_grid.addWidget(QLabel("Yaw angle"), 1, 0)
        state_grid.addWidget(self.yaw_spin, 1, 1)
        panel_layout.addWidget(state_box)

        self.step_deg = QDoubleSpinBox()
        self.step_deg.setRange(0.001, 5.0)
        self.step_deg.setDecimals(3)
        self.step_deg.setSingleStep(0.01)
        self.step_deg.setValue(0.05)
        self.count_step = QSpinBox()
        self.count_step.setRange(1, 100000)
        self.count_step.setValue(int(round(self.step_deg.value() * self.counts_per_degree)))
        self.step_deg.valueChanged.connect(self._update_count_step_from_degrees)

        step_box = QGroupBox("Step")
        step_grid = QGridLayout(step_box)
        step_grid.addWidget(QLabel("Angle step"), 0, 0)
        step_grid.addWidget(self.step_deg, 0, 1)
        step_grid.addWidget(QLabel("Piezo counts"), 1, 0)
        step_grid.addWidget(self.count_step, 1, 1)
        panel_layout.addWidget(step_box)

        move_box = QGroupBox("Relative Moves")
        move_grid = QGridLayout(move_box)
        self.pitch_minus = QPushButton("Pitch -")
        self.pitch_plus = QPushButton("Pitch +")
        self.yaw_minus = QPushButton("Yaw -")
        self.yaw_plus = QPushButton("Yaw +")
        self.pitch_minus.clicked.connect(lambda: self._jog("pitch", -1))
        self.pitch_plus.clicked.connect(lambda: self._jog("pitch", 1))
        self.yaw_minus.clicked.connect(lambda: self._jog("yaw", -1))
        self.yaw_plus.clicked.connect(lambda: self._jog("yaw", 1))
        move_grid.addWidget(self.pitch_minus, 0, 0)
        move_grid.addWidget(self.pitch_plus, 0, 1)
        move_grid.addWidget(self.yaw_minus, 1, 0)
        move_grid.addWidget(self.yaw_plus, 1, 1)
        panel_layout.addWidget(move_box)

        command_box = QGroupBox("Commands")
        command_grid = QGridLayout(command_box)
        self.zero_button = QPushButton("Zero Display")
        self.center_button = QPushButton("Center View")
        self.pitch_middle_button = QPushButton("Pitch To Middle")
        self.yaw_middle_button = QPushButton("Yaw To Middle")
        self.stop_pitch_button = QPushButton("Stop Pitch")
        self.stop_yaw_button = QPushButton("Stop Yaw")
        self.zero_button.clicked.connect(self._zero_display)
        self.center_button.clicked.connect(self._center_view)
        self.pitch_middle_button.clicked.connect(lambda: self._move_axis_to_middle("pitch"))
        self.yaw_middle_button.clicked.connect(lambda: self._move_axis_to_middle("yaw"))
        self.stop_pitch_button.clicked.connect(lambda: self._stop_axis("pitch"))
        self.stop_yaw_button.clicked.connect(lambda: self._stop_axis("yaw"))
        command_grid.addWidget(self.zero_button, 0, 0, 1, 2)
        command_grid.addWidget(self.center_button, 1, 0, 1, 2)
        command_grid.addWidget(self.pitch_middle_button, 2, 0)
        command_grid.addWidget(self.yaw_middle_button, 2, 1)
        command_grid.addWidget(self.stop_pitch_button, 3, 0)
        command_grid.addWidget(self.stop_yaw_button, 3, 1)
        panel_layout.addWidget(command_box)

        readout_box = QGroupBox("Readout")
        readout_layout = QVBoxLayout(readout_box)
        self.pitch_readout = QLabel()
        self.yaw_readout = QLabel()
        readout_layout.addWidget(self.pitch_readout)
        readout_layout.addWidget(self.yaw_readout)
        panel_layout.addWidget(readout_box)

        panel_layout.addStretch(1)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("StatusLabel")
        panel_layout.addWidget(self.status_label)

    def _angle_spin(self) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(-12.0, 12.0)
        spin.setDecimals(3)
        spin.setSingleStep(0.01)
        spin.setSuffix(" deg")
        return spin

    def _update_count_step_from_degrees(self, value: float) -> None:
        self.count_step.setValue(max(1, int(round(value * self.counts_per_degree))))

    def _set_angle(self, axis: str, value: float) -> None:
        if self._updating_controls:
            return
        if axis == "pitch":
            self.state.pitch_deg = value
            self.state.pitch_counts = int(round(value * self.counts_per_degree))
        else:
            self.state.yaw_deg = value
            self.state.yaw_counts = int(round(value * self.counts_per_degree))
        self._refresh_svg()

    def _jog(self, axis: str, sign: int) -> None:
        counts = int(self.count_step.value()) * sign
        degrees = counts / self.counts_per_degree
        channel = self.pitch_channel if axis == "pitch" else self.yaw_channel

        if self.hardware_enabled.isChecked() and self.serial and self.kinesis:
            try:
                self.kinesis.move_relative_kim(self.serial, channel, counts)
            except Exception as exc:
                self._set_status(f"Move failed on {axis} channel {channel}: {exc}")
                return

        if axis == "pitch":
            self.state.pitch_deg = self._clamp_angle(self.state.pitch_deg + degrees)
            self.state.pitch_counts += counts
        else:
            self.state.yaw_deg = self._clamp_angle(self.state.yaw_deg + degrees)
            self.state.yaw_counts += counts
        self._sync_controls()
        self._refresh_svg()
        mode = "hardware" if self.hardware_enabled.isChecked() and self.serial else "simulation"
        self._set_status(f"{mode}: moved {axis} CH{channel} by {counts:+d} counts")

    def _zero_display(self) -> None:
        self.state.pitch_deg = 0.0
        self.state.yaw_deg = 0.0
        self.state.pitch_counts = 0
        self.state.yaw_counts = 0
        self._sync_controls()
        self._refresh_svg()
        self._set_status("Display zeroed. This does not call KIM_ZeroPosition.")

    def _center_view(self) -> None:
        self.state.pitch_deg = 0.0
        self.state.yaw_deg = 0.0
        self._sync_controls()
        self._refresh_svg()
        self._set_status("Mirror view centered.")

    def _move_axis_to_middle(self, axis: str) -> None:
        channel = self.pitch_channel if axis == "pitch" else self.yaw_channel
        middle_counts = self.pitch_middle_counts if axis == "pitch" else self.yaw_middle_counts

        if self.hardware_enabled.isChecked() and self.serial and self.kinesis:
            try:
                self.kinesis.move_absolute_kim(self.serial, channel, middle_counts)
            except Exception as exc:
                self._set_status(f"Move-to-middle failed on {axis} channel {channel}: {exc}")
                return

        if axis == "pitch":
            self.state.pitch_counts = middle_counts
            self.state.pitch_deg = 0.0
        else:
            self.state.yaw_counts = middle_counts
            self.state.yaw_deg = 0.0
        self._sync_controls()
        self._refresh_svg()
        mode = "hardware" if self.hardware_enabled.isChecked() and self.serial else "simulation"
        self._set_status(f"{mode}: moved {axis} CH{channel} to middle at {middle_counts:+d} counts")

    def _stop_axis(self, axis: str) -> None:
        channel = self.pitch_channel if axis == "pitch" else self.yaw_channel
        self._set_status(
            f"Stop requested for {axis} CH{channel}. KIM_MoveStop is not wrapped in KinesisService yet."
        )

    def _sync_controls(self) -> None:
        self._updating_controls = True
        self.pitch_spin.setValue(self.state.pitch_deg)
        self.yaw_spin.setValue(self.state.yaw_deg)
        self._updating_controls = False

    def _refresh_svg(self) -> None:
        self.svg.update_state(self.state)
        self.pitch_readout.setText(
            f"Pitch CH{self.pitch_channel}: {self.state.pitch_deg:+.3f} deg, {self.state.pitch_counts:+d} counts"
        )
        self.yaw_readout.setText(
            f"Yaw CH{self.yaw_channel}: {self.state.yaw_deg:+.3f} deg, {self.state.yaw_counts:+d} counts"
        )

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.statusBar().showMessage(text)

    def _clamp_angle(self, value: float) -> float:
        return max(-12.0, min(12.0, value))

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KIM101 two-piezo mirror SVG test GUI")
    parser.add_argument("--serial", default=None, help="Optional KIM101 serial number for hardware moves")
    parser.add_argument("--pitch-channel", type=int, default=1, choices=[1, 2, 3, 4])
    parser.add_argument("--yaw-channel", type=int, default=2, choices=[1, 2, 3, 4])
    parser.add_argument(
        "--counts-per-degree",
        type=float,
        default=1000.0,
        help="Display conversion used by the test GUI for simulated angle readout",
    )
    parser.add_argument(
        "--pitch-middle-counts",
        type=int,
        default=0,
        help="Absolute KIM count used as the pitch piezo midpoint/zero-offset reference",
    )
    parser.add_argument(
        "--yaw-middle-counts",
        type=int,
        default=0,
        help="Absolute KIM count used as the yaw piezo midpoint/zero-offset reference",
    )
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    window = MirrorPiezoTestWindow(
        serial=args.serial,
        pitch_channel=args.pitch_channel,
        yaw_channel=args.yaw_channel,
        counts_per_degree=args.counts_per_degree,
        pitch_middle_counts=args.pitch_middle_counts,
        yaw_middle_counts=args.yaw_middle_counts,
    )
    window.resize(980, 620)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
