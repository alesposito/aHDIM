from __future__ import annotations

import argparse
import sys
from typing import Any

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ahdim.services.camera_control import CameraPollingSession, CameraRuntimeSettings


class CameraProjectionView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(760, 560)
        self._image: np.ndarray | None = None
        self._display: np.ndarray | None = None
        self._bit_depth = 16
        self._frame_count: int | None = None
        self._auto_levels = True
        self._fixed_min = 0.0
        self._fixed_max = 1023.0

    def set_auto_levels(self, enabled: bool) -> None:
        self._auto_levels = enabled
        self._rebuild_display()
        self.update()

    def set_fixed_levels(self, low: float, high: float) -> None:
        self._fixed_min = low
        self._fixed_max = max(low + 1.0, high)
        if not self._auto_levels:
            self._rebuild_display()
            self.update()

    def set_frame(self, image: np.ndarray, bit_depth: int, frame_count: int | None) -> None:
        self._image = image
        self._bit_depth = bit_depth
        self._frame_count = frame_count
        self._rebuild_display()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f7fafc"))
        painter.setRenderHint(QPainter.Antialiasing, True)

        margin = 18
        top_h = 120
        right_w = 140
        gap = 10
        image_rect = QRect(margin, margin + top_h + gap, self.width() - right_w - gap - margin * 2, self.height() - top_h - gap - margin * 2)
        x_rect = QRect(image_rect.left(), margin, image_rect.width(), top_h)
        y_rect = QRect(image_rect.right() + gap, image_rect.top(), right_w, image_rect.height())

        if self._display is None or self._image is None:
            self._draw_empty(painter, image_rect, x_rect, y_rect)
            return

        qimage = self._qimage_from_display()
        painter.drawImage(QRectF(image_rect), qimage, QRectF(qimage.rect()))
        painter.setPen(QPen(QColor("#1f2b37"), 1))
        painter.drawRect(image_rect)
        self._draw_x_projection(painter, x_rect)
        self._draw_y_projection(painter, y_rect)
        self._draw_overlay(painter, image_rect)

    def _rebuild_display(self) -> None:
        if self._image is None:
            self._display = None
            return
        image = self._image.astype(np.float32, copy=False)
        if self._auto_levels:
            low = float(np.percentile(image, 1.0))
            high = float(np.percentile(image, 99.8))
            if high <= low:
                high = low + 1.0
        else:
            low, high = self._fixed_min, self._fixed_max
        scaled = np.clip((image - low) * (255.0 / (high - low)), 0, 255)
        self._display = scaled.astype(np.uint8)

    def _qimage_from_display(self) -> QImage:
        assert self._display is not None
        contiguous = np.ascontiguousarray(self._display)
        qimage = QImage(
            contiguous.data,
            contiguous.shape[1],
            contiguous.shape[0],
            contiguous.strides[0],
            QImage.Format_Grayscale8,
        )
        return qimage.copy()

    def _draw_empty(self, painter: QPainter, image_rect: QRect, x_rect: QRect, y_rect: QRect) -> None:
        for rect in (image_rect, x_rect, y_rect):
            painter.fillRect(rect, QColor("#ffffff"))
            painter.setPen(QPen(QColor("#c6d1dc"), 1))
            painter.drawRect(rect)
        painter.setPen(QColor("#637083"))
        painter.drawText(image_rect, Qt.AlignCenter, "Start camera acquisition")

    def _draw_x_projection(self, painter: QPainter, rect: QRect) -> None:
        assert self._image is not None
        projection = self._image.astype(np.float64, copy=False).sum(axis=0)
        self._draw_projection(painter, rect, projection, horizontal=True, label="relative X projection")

    def _draw_y_projection(self, painter: QPainter, rect: QRect) -> None:
        assert self._image is not None
        projection = self._image.astype(np.float64, copy=False).sum(axis=1)
        self._draw_projection(painter, rect, projection, horizontal=False, label="relative Y projection")

    def _draw_projection(self, painter: QPainter, rect: QRect, values: np.ndarray, horizontal: bool, label: str) -> None:
        painter.fillRect(rect, QColor("#ffffff"))
        painter.setPen(QPen(QColor("#c6d1dc"), 1))
        painter.drawRect(rect)
        if values.size < 2:
            return
        values = values - float(values.min())
        peak = float(values.max())
        if peak <= 0:
            peak = 1.0
        values = values / peak
        painter.setPen(QPen(QColor("#176b78"), 2))
        last: QPointF | None = None
        count = rect.width() if horizontal else rect.height()
        for pixel in range(max(2, count)):
            idx = min(values.size - 1, int(pixel * values.size / max(1, count - 1)))
            value = float(values[idx])
            if horizontal:
                point = QPointF(rect.left() + pixel, rect.bottom() - value * (rect.height() - 12) - 6)
            else:
                point = QPointF(rect.left() + value * (rect.width() - 12) + 6, rect.top() + pixel)
            if last is not None:
                painter.drawLine(last, point)
            last = point
        painter.setPen(QColor("#516070"))
        painter.drawText(rect.adjusted(8, 6, -8, -6), Qt.AlignLeft | Qt.AlignTop, label)

    def _draw_overlay(self, painter: QPainter, image_rect: QRect) -> None:
        assert self._image is not None
        h, w = self._image.shape[:2]
        painter.fillRect(image_rect.adjusted(8, 8, -image_rect.width() + 245, -image_rect.height() + 58), QColor(255, 255, 255, 205))
        painter.setPen(QColor("#1f2b37"))
        frame_text = f"frame {self._frame_count}" if self._frame_count is not None else "frame"
        painter.drawText(image_rect.adjusted(16, 12, -16, -16), Qt.AlignLeft | Qt.AlignTop, f"{frame_text} | {w} x {h} | {self._bit_depth}-bit")


class CameraTestWindow(QMainWindow):
    def __init__(self, serial: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Thorlabs Camera Test")
        self.resize(1220, 820)
        self.capture: CameraPollingSession | None = None
        self._last_properties: dict[str, Any] = {}
        self._initial_serial = serial or ""
        self._build_ui()
        self._apply_style()
        self._prepare_camera()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._stop_capture()
        if self.capture is not None:
            self.capture.close()
        super().closeEvent(event)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(16)

        self.view = CameraProjectionView()
        layout.addWidget(self.view, 1)

        panel = QFrame()
        panel.setObjectName("ControlPanel")
        panel.setFixedWidth(360)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(12)
        layout.addWidget(panel)

        title = QLabel("Camera Control")
        title.setObjectName("PanelTitle")
        panel_layout.addWidget(title)

        camera_box = QGroupBox("Camera")
        camera_grid = QGridLayout(camera_box)
        self.camera_combo = QComboBox()
        self.refresh_button = QPushButton("Refresh")
        self.start_button = QPushButton("Run")
        self.stop_button = QPushButton("Stop")
        self.refresh_button.clicked.connect(self._refresh_cameras)
        self.start_button.clicked.connect(self._start_capture)
        self.stop_button.clicked.connect(self._stop_capture)
        camera_grid.addWidget(QLabel("Serial"), 0, 0)
        camera_grid.addWidget(self.camera_combo, 0, 1, 1, 2)
        camera_grid.addWidget(self.refresh_button, 1, 0)
        camera_grid.addWidget(self.start_button, 1, 1)
        camera_grid.addWidget(self.stop_button, 1, 2)
        panel_layout.addWidget(camera_box)

        settings_box = QGroupBox("Acquisition")
        settings_grid = QGridLayout(settings_box)
        self.exposure_ms = QDoubleSpinBox()
        self.exposure_ms.setRange(0.001, 30000.0)
        self.exposure_ms.setDecimals(3)
        self.exposure_ms.setSingleStep(1.0)
        self.exposure_ms.setValue(11.0)
        self.gain = QSpinBox()
        self.gain.setRange(0, 10000)
        self.black_level = QSpinBox()
        self.black_level.setRange(0, 10000)
        self.enable_frame_rate = QCheckBox("Limit frame rate")
        self.frame_rate = QDoubleSpinBox()
        self.frame_rate.setRange(0.1, 1000.0)
        self.frame_rate.setDecimals(3)
        self.frame_rate.setValue(10.0)
        self.poll_timeout = QSpinBox()
        self.poll_timeout.setRange(1, 10000)
        self.poll_timeout.setValue(20)
        self.frames_buffer = QSpinBox()
        self.frames_buffer.setRange(1, 100)
        self.frames_buffer.setValue(3)
        rows = [
            ("Exposure (ms)", self.exposure_ms),
            ("Gain index", self.gain),
            ("Black level", self.black_level),
            ("Target fps", self.frame_rate),
            ("Poll timeout (ms)", self.poll_timeout),
            ("Frame buffer", self.frames_buffer),
        ]
        for row, (label, widget) in enumerate(rows):
            settings_grid.addWidget(QLabel(label), row, 0)
            settings_grid.addWidget(widget, row, 1)
        settings_grid.addWidget(self.enable_frame_rate, len(rows), 0, 1, 2)
        panel_layout.addWidget(settings_box)

        levels_box = QGroupBox("Display")
        levels_grid = QGridLayout(levels_box)
        self.auto_levels = QCheckBox("Auto levels")
        self.auto_levels.setChecked(True)
        self.level_min = QDoubleSpinBox()
        self.level_min.setRange(0, 65535)
        self.level_min.setValue(0)
        self.level_max = QDoubleSpinBox()
        self.level_max.setRange(1, 65535)
        self.level_max.setValue(1023)
        self.auto_levels.toggled.connect(self.view.set_auto_levels)
        self.level_min.valueChanged.connect(lambda: self.view.set_fixed_levels(self.level_min.value(), self.level_max.value()))
        self.level_max.valueChanged.connect(lambda: self.view.set_fixed_levels(self.level_min.value(), self.level_max.value()))
        levels_grid.addWidget(self.auto_levels, 0, 0, 1, 2)
        levels_grid.addWidget(QLabel("Min"), 1, 0)
        levels_grid.addWidget(self.level_min, 1, 1)
        levels_grid.addWidget(QLabel("Max"), 2, 0)
        levels_grid.addWidget(self.level_max, 2, 1)
        panel_layout.addWidget(levels_box)

        for widget in (self.exposure_ms, self.gain, self.black_level, self.frame_rate, self.poll_timeout, self.frames_buffer):
            widget.valueChanged.connect(self._push_settings)
        self.enable_frame_rate.toggled.connect(self._push_settings)

        info_box = QGroupBox("Properties")
        info_layout = QVBoxLayout(info_box)
        self.properties_label = QLabel("No camera opened yet.")
        self.properties_label.setWordWrap(True)
        info_layout.addWidget(self.properties_label)
        panel_layout.addWidget(info_box)

        panel_layout.addStretch(1)
        self.status_label = QLabel("Idle")
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("StatusLabel")
        panel_layout.addWidget(self.status_label)
        self.stop_button.setEnabled(False)

    def _refresh_cameras(self, select_serial: str | None = None) -> None:
        if self.capture is not None:
            self._set_status("Camera is already opened for this test window.")
            return
        if select_serial:
            self._initial_serial = select_serial
        self._prepare_camera()

    def _prepare_camera(self) -> None:
        serial = self.camera_combo.currentText().strip() or self._initial_serial
        self.capture = CameraPollingSession(serial, self._settings_from_ui())
        self.capture.frame_ready.connect(self._on_frame)
        self.capture.properties_ready.connect(self._on_properties)
        self.capture.status_changed.connect(self._set_status)
        self.capture.error.connect(self._on_capture_error)
        self.capture.finished.connect(self._on_capture_finished)
        try:
            self.capture.open()
        except Exception as exc:
            self.capture = None
            self._set_status(f"Camera open failed: {exc}")
            QMessageBox.critical(self, "Camera Open Failed", str(exc))
            return
        self.camera_combo.clear()
        self.camera_combo.addItem(self.capture.serial)
        self.camera_combo.setCurrentText(self.capture.serial)
        self.camera_combo.setEnabled(False)

    def _start_capture(self) -> None:
        if self.capture is None:
            self._prepare_camera()
        if self.capture is None:
            return
        self.capture.update_settings(self._settings_from_ui())
        self.capture.start()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self._set_status(f"Starting camera {self.camera_combo.currentText()}...")

    def _stop_capture(self) -> None:
        if self.capture is None:
            return
        self.capture.stop()
        self._set_status("Stopping camera...")

    def _push_settings(self) -> None:
        if self.capture is not None:
            self.capture.update_settings(self._settings_from_ui())

    def _settings_from_ui(self) -> CameraRuntimeSettings:
        return CameraRuntimeSettings(
            exposure_time_us=max(1, int(round(self.exposure_ms.value() * 1000.0))),
            gain=int(self.gain.value()),
            black_level=int(self.black_level.value()),
            frame_rate_control_enabled=self.enable_frame_rate.isChecked(),
            frame_rate_fps=float(self.frame_rate.value()),
            image_poll_timeout_ms=int(self.poll_timeout.value()),
            frames_to_buffer=int(self.frames_buffer.value()),
        )

    def _on_frame(self, payload: object) -> None:
        data = payload if isinstance(payload, dict) else {}
        image = data.get("image")
        if isinstance(image, np.ndarray):
            self.view.set_frame(image, int(data.get("bit_depth") or 16), data.get("frame_count"))

    def _on_properties(self, properties: object) -> None:
        if not isinstance(properties, dict):
            return
        self._last_properties = properties
        self._apply_property_ranges(properties)
        lines = []
        for key in ("model", "serial_number", "firmware_version", "sensor_width_pixels", "sensor_height_pixels", "bit_depth"):
            value = properties.get(key)
            if value is not None:
                lines.append(f"{key}: {value}")
        self.properties_label.setText("\n".join(lines) if lines else "Properties unavailable.")

    def _apply_property_ranges(self, properties: dict[str, Any]) -> None:
        self._set_range_from_sdk(self.exposure_ms, properties.get("exposure_time_range_us"), scale=0.001)
        self._set_range_from_sdk(self.gain, properties.get("gain_range"))
        self._set_range_from_sdk(self.black_level, properties.get("black_level_range"))
        self._set_range_from_sdk(self.frame_rate, properties.get("frame_rate_control_value_range"))
        exposure = properties.get("exposure_time_us")
        if isinstance(exposure, int):
            self.exposure_ms.blockSignals(True)
            self.exposure_ms.setValue(exposure / 1000.0)
            self.exposure_ms.blockSignals(False)
        for widget, key in ((self.gain, "gain"), (self.black_level, "black_level")):
            value = properties.get(key)
            if isinstance(value, int):
                widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(False)
        fps = properties.get("frame_rate_control_value")
        if isinstance(fps, float):
            self.frame_rate.blockSignals(True)
            self.frame_rate.setValue(fps)
            self.frame_rate.blockSignals(False)

    @staticmethod
    def _set_range_from_sdk(widget: QSpinBox | QDoubleSpinBox, range_value: Any, scale: float = 1.0) -> None:
        if not hasattr(range_value, "min") or not hasattr(range_value, "max"):
            return
        minimum = getattr(range_value, "min")
        maximum = getattr(range_value, "max")
        if maximum is None or maximum <= minimum:
            return
        if isinstance(widget, QSpinBox):
            widget.setRange(int(minimum * scale), int(maximum * scale))
        else:
            widget.setRange(float(minimum * scale), float(maximum * scale))

    def _on_capture_error(self, message: str) -> None:
        self._set_status(f"Camera error: {message}")
        QMessageBox.critical(self, "Camera Error", message)

    def _on_capture_finished(self) -> None:
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.camera_combo.setEnabled(False)

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.statusBar().showMessage(text)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow { background: #eef2f6; }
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
            QLabel { color: #2f3d4c; }
            QPushButton {
                min-height: 30px;
                border: 1px solid #b8c4d1;
                border-radius: 5px;
                background: #f8fafc;
                color: #1f2b37;
            }
            QPushButton:hover { background: #edf4fb; }
            QPushButton:pressed { background: #dfeaf5; }
            #StatusLabel { color: #566575; }
            """
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Thorlabs camera live-view test GUI")
    parser.add_argument("--serial", default=None, help="Optional camera serial to select")
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    window = CameraTestWindow(serial=args.serial)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
