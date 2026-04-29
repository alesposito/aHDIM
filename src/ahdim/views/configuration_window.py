from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ahdim.controllers.configuration_controller import ConfigurationController
from ahdim.models.configuration import ConfigurationRow, ExpectedDevice
from ahdim.models.devices import DeviceSnapshot, DeviceState


class Led(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(16, 16)
        self.setObjectName("Led")

    def set_state(self, state: DeviceState) -> None:
        led_state = "green" if state == DeviceState.ONLINE else "yellow" if state in {DeviceState.PARTIAL, DeviceState.ERROR} else "red"
        self.setProperty("state", led_state)
        self.style().unpolish(self)
        self.style().polish(self)


class DeviceConfigRow(QWidget):
    def __init__(self, expected: ExpectedDevice, controller: ConfigurationController) -> None:
        super().__init__()
        self.expected = expected
        self.controller = controller
        self._candidates: list[DeviceSnapshot] = []

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setHorizontalSpacing(14)
        layout.setVerticalSpacing(4)
        layout.setColumnStretch(0, 3)
        layout.setColumnStretch(1, 3)
        layout.setColumnStretch(2, 1)
        layout.setColumnStretch(3, 1)

        self.device_label = QLabel(expected.label)
        self.device_label.setObjectName("RowTitle")
        self.description = QLabel(expected.description)
        self.description.setObjectName("RowSubtle")

        self.assignment = QComboBox()
        self.assignment.currentIndexChanged.connect(self._assignment_changed)
        self.status_led = Led()
        self.status_text = QLabel("Not found")
        self.status_text.setObjectName("RowSubtle")
        self.identify_button = QPushButton("Identify")
        self.identify_button.clicked.connect(self._identify)
        self.channel_1 = self._channel_spinbox(0)
        self.channel_2 = self._channel_spinbox(1)
        self.identify_channel_1 = self._channel_identify_button(0)
        self.identify_channel_2 = self._channel_identify_button(1)

        status_box = QHBoxLayout()
        status_box.setContentsMargins(0, 0, 0, 0)
        status_box.setSpacing(8)
        status_box.addWidget(self.status_led)
        status_box.addWidget(self.status_text, 1)
        status_box.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.addWidget(self.device_label)
        title_box.addWidget(self.description)

        layout.addLayout(title_box, 0, 0, Qt.AlignLeft | Qt.AlignTop)
        layout.addWidget(self.assignment, 0, 1, Qt.AlignLeft)
        layout.addLayout(status_box, 0, 2, Qt.AlignLeft | Qt.AlignVCenter)
        layout.addWidget(self.identify_button, 0, 3, Qt.AlignLeft)
        layout.addWidget(self.channel_1, 1, 1, Qt.AlignLeft)
        layout.addWidget(self.channel_2, 2, 1, Qt.AlignLeft)
        layout.addWidget(self.identify_channel_1, 1, 3, Qt.AlignLeft)
        layout.addWidget(self.identify_channel_2, 2, 3, Qt.AlignLeft)

    def update_row(self, row: ConfigurationRow, candidates: list[DeviceSnapshot], armed: bool) -> None:
        self._candidates = candidates
        current = row.unique_id or ""
        self.assignment.blockSignals(True)
        self.assignment.clear()
        self.assignment.setMinimumWidth(360)
        self.assignment.addItem("Not assigned", "")
        for device in candidates:
            label = self.controller.config_service.connection_label(device, self.expected)
            role = f" ({device.role})" if device.role else ""
            self.assignment.addItem(f"{label}{role}", device.unique_id)
        if current and current not in [self.assignment.itemData(index) for index in range(self.assignment.count())]:
            self.assignment.addItem(current, current)
        index = self.assignment.findData(current)
        self.assignment.setCurrentIndex(max(index, 0))
        self.assignment.blockSignals(False)

        self.status_led.set_state(row.status)
        detail = row.connection if row.connection else row.status_text
        warning = f" - {row.warnings[0]}" if row.warnings else ""
        self.status_text.setText(f"{row.status_text}: {detail}{warning}")
        can_identify = armed and bool(row.unique_id) and row.status == DeviceState.ONLINE and self.expected.identify_action is not None
        has_channels = bool(self.expected.channels)
        self.identify_button.setEnabled(can_identify and not has_channels)
        self.identify_button.setVisible(not has_channels)
        channels = self.controller.channels_for(self.expected)
        self._set_channel_value(self.channel_1, channels[0] if channels else 1)
        self._set_channel_value(self.channel_2, channels[1] if len(channels) > 1 else 2)
        show_channels = has_channels
        self.channel_1.setVisible(show_channels)
        self.channel_2.setVisible(show_channels and len(self.expected.channels) > 1)
        self.identify_channel_1.setVisible(show_channels)
        self.identify_channel_2.setVisible(show_channels and len(self.expected.channels) > 1)
        self.identify_channel_1.setEnabled(can_identify)
        self.identify_channel_2.setEnabled(can_identify)

    def _assignment_changed(self) -> None:
        self.controller.set_assignment(self.expected.key, self.assignment.currentData() or None)

    def _identify(self) -> None:
        try:
            self.controller.identify(self.expected.key)
        except Exception as exc:
            QMessageBox.critical(self, "Identify Failed", str(exc))

    def _channel_spinbox(self, axis_index: int) -> QSpinBox:
        spinbox = QSpinBox()
        spinbox.setRange(1, 4)
        spinbox.setPrefix(f"Axis {axis_index + 1}: ch ")
        spinbox.setMinimumWidth(140)
        spinbox.valueChanged.connect(self._channels_changed)
        return spinbox

    def _channel_identify_button(self, axis_index: int) -> QPushButton:
        button = QPushButton(f"Identify axis {axis_index + 1}")
        button.setMinimumWidth(120)
        button.clicked.connect(lambda: self._identify_channel(axis_index))
        return button

    def _identify_channel(self, axis_index: int) -> None:
        try:
            self.controller.identify_channel(self.expected.key, axis_index)
        except Exception as exc:
            QMessageBox.critical(self, "Identify Failed", str(exc))

    def _channels_changed(self) -> None:
        if not self.expected.channels:
            return
        channels = [int(self.channel_1.value())]
        if len(self.expected.channels) > 1:
            channels.append(int(self.channel_2.value()))
        self.controller.set_channels(self.expected.key, channels)

    @staticmethod
    def _set_channel_value(spinbox: QSpinBox, value: int) -> None:
        spinbox.blockSignals(True)
        spinbox.setValue(value)
        spinbox.blockSignals(False)


class ConfigurationWindow(QMainWindow):
    def __init__(self, controller: ConfigurationController) -> None:
        super().__init__()
        self.controller = controller
        self.setWindowTitle("HDIM System Configuration")
        self.resize(1220, 780)
        self._rows: dict[str, DeviceConfigRow] = {}

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(14)

        header = QFrame()
        header.setObjectName("Header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 16, 18, 16)
        title_box = QVBoxLayout()
        title = QLabel("HDIM System Configuration")
        title.setObjectName("Title")
        subtitle = QLabel("Map each expected optical-train component to its COM port, serial, and channel assignment.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header_layout.addLayout(title_box, 1)

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self._refresh)
        self.save_button = QPushButton("Save Configuration")
        self.save_button.clicked.connect(self._save)
        header_layout.addWidget(self.refresh_button)
        header_layout.addWidget(self.save_button)
        outer.addWidget(header)

        self.arm_identify = QCheckBox("Enable identify motion")
        self.arm_identify.toggled.connect(lambda: self._update_rows(self.controller.rows()))
        outer.addWidget(self.arm_identify)

        table = QFrame()
        table.setObjectName("Panel")
        table_layout = QVBoxLayout(table)
        table_layout.setContentsMargins(14, 14, 14, 14)
        table_layout.setSpacing(0)

        labels = QGridLayout()
        labels.setColumnStretch(0, 3)
        labels.setColumnStretch(1, 3)
        labels.setColumnStretch(2, 1)
        labels.setColumnStretch(3, 1)
        labels.setHorizontalSpacing(14)
        for column, text in enumerate(("Expected device", "COM / serial", "Status", "Identify")):
            label = QLabel(text)
            label.setObjectName("ColumnHeader")
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            labels.addWidget(label, 0, column, Qt.AlignLeft)
        table_layout.addLayout(labels)

        for expected in self.controller.expected_devices:
            row_widget = DeviceConfigRow(expected, self.controller)
            self._rows[expected.key] = row_widget
            table_layout.addWidget(row_widget)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(table)
        outer.addWidget(scroll, 1)

        log_box = QFrame()
        log_box.setObjectName("Panel")
        log_layout = QVBoxLayout(log_box)
        log_layout.setContentsMargins(14, 14, 14, 14)
        log_title = QLabel("Configuration Log")
        log_title.setObjectName("ColumnHeader")
        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumHeight(120)
        log_layout.addWidget(log_title)
        log_layout.addWidget(self.log_output)
        outer.addWidget(log_box)

        self.controller.rows_changed.connect(self._update_rows)
        self.controller.log_changed.connect(self._append_log)
        self._apply_style()
        self._update_rows(self.controller.rows())
        QTimer.singleShot(0, self._refresh)

    def _refresh(self) -> None:
        try:
            self.controller.refresh()
        except Exception as exc:
            QMessageBox.critical(self, "Discovery Failed", str(exc))

    def _save(self) -> None:
        try:
            self.controller.save()
            QMessageBox.information(self, "Configuration Saved", "The system configuration file has been saved.")
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", str(exc))

    def _update_rows(self, rows: list[ConfigurationRow]) -> None:
        armed = self.arm_identify.isChecked()
        for row in rows:
            widget = self._rows[row.expected.key]
            widget.update_row(row, self.controller.candidates_for(row.expected), armed)

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_output.appendPlainText(f"[{timestamp}] {message}")

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #f4f6f8;
                color: #1f2933;
            }
            QFrame#Header, QFrame#Panel {
                background: white;
                border: 1px solid #d8dee6;
                border-radius: 8px;
            }
            QLabel#Title {
                font-size: 24px;
                font-weight: 700;
                color: #12222c;
            }
            QLabel#Subtitle, QLabel#RowSubtle {
                color: #5b6875;
            }
            QLabel#ColumnHeader {
                color: #344453;
                font-weight: 700;
            }
            QLabel#RowTitle {
                color: #12222c;
                font-size: 15px;
                font-weight: 700;
            }
            QPushButton {
                background: #176b78;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 12px;
                font-weight: 600;
            }
            QPushButton:disabled {
                background: #bac6ce;
            }
            QComboBox, QPlainTextEdit, QSpinBox {
                background: white;
                border: 1px solid #cad3dc;
                border-radius: 6px;
                padding: 6px;
                color: #12222c;
            }
            QCheckBox {
                color: #12222c;
                font-weight: 600;
            }
            QFrame#Led {
                border-radius: 8px;
                border: 1px solid rgba(0, 0, 0, 40);
            }
            QFrame#Led[state="green"] {
                background: #1f9d66;
            }
            QFrame#Led[state="yellow"] {
                background: #d59028;
            }
            QFrame#Led[state="red"] {
                background: #c0362c;
            }
            """
        )
