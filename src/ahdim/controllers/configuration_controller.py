from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ahdim.models.configuration import ConfigurationRow, ExpectedDevice
from ahdim.models.devices import DeviceFamily, DeviceSnapshot
from ahdim.services.configuration import SystemConfigurationService
from ahdim.services.hardware import HardwareService


class ConfigurationController(QObject):
    rows_changed = Signal(object)
    devices_changed = Signal(object)
    log_changed = Signal(str)

    def __init__(self, hardware: HardwareService, config_path: str | Path | None = None) -> None:
        super().__init__()
        self.hardware = hardware
        self.config_service = SystemConfigurationService(config_path or hardware.config_path)
        self.devices: list[DeviceSnapshot] = []
        self.assignments: dict[str, str] = self.config_service.saved_assignments()
        self.channel_assignments: dict[str, list[int]] = self.config_service.initial_channel_assignments()
        self._slider_identify_state: dict[str, bool] = {}

    @property
    def expected_devices(self) -> list[ExpectedDevice]:
        return list(self.config_service.expected_devices)

    def refresh(self) -> None:
        self.devices = self.hardware.scan()
        stored_assignments = self.config_service.initial_assignments(self.devices)
        self.assignments = {**stored_assignments, **{k: v for k, v in self.assignments.items() if v}}
        self.devices_changed.emit(self.devices)
        self._emit_rows()
        self.log(f"Discovery refreshed: {len(self.devices)} live device(s) found.")

    def set_assignment(self, expected_key: str, unique_id: str | None) -> None:
        if unique_id:
            self.assignments[expected_key] = unique_id
        else:
            self.assignments.pop(expected_key, None)
        self._emit_rows()

    def set_channels(self, expected_key: str, channels: list[int]) -> None:
        self.channel_assignments[expected_key] = channels
        self._emit_rows()

    def channels_for(self, expected: ExpectedDevice) -> list[int]:
        return list(self.channel_assignments.get(expected.key, expected.channels))

    def candidates_for(self, expected: ExpectedDevice) -> list[DeviceSnapshot]:
        return self.config_service.candidates_for(expected, self.devices)

    def save(self) -> None:
        self.config_service.save_assignments(self.assignments, self.devices, self.channel_assignments)
        self.hardware.reload_config()
        self._emit_rows()
        self.log(f"Configuration saved to {self.config_service.config_path}")

    def identify(self, expected_key: str) -> None:
        expected = next(item for item in self.config_service.expected_devices if item.key == expected_key)
        unique_id = self.assignments.get(expected_key)
        if not unique_id:
            raise ValueError(f"{expected.label} is not assigned to a live device.")
        device = next((item for item in self.devices if item.unique_id == unique_id), None)
        if device is None:
            raise ValueError(f"{expected.label} is assigned to {unique_id}, but that device is not present.")

        if expected.identify_action == "kim_pulse":
            channels = self.channels_for(expected)
            channel = channels[0] if channels else 1
            self.hardware.execute(unique_id, "move_relative", device_family=DeviceFamily.KIM, channel=channel, value=100)
        elif expected.identify_action == "slider_toggle":
            use_diagnostic = not self._slider_identify_state.get(expected_key, False)
            action = "diagnostic" if use_diagnostic else "pass_through"
            self.hardware.execute(unique_id, action, device_family=DeviceFamily.ELLIPTEC)
            self._slider_identify_state[expected_key] = use_diagnostic
        elif expected.identify_action == "iris_toggle":
            self.hardware.execute(unique_id, "open", device_family=DeviceFamily.ELLIPTEC)
        elif expected.identify_action == "kdc_pulse":
            self.hardware.execute(unique_id, "move_relative", device_family=DeviceFamily.KDC, value=0.05)
        else:
            raise ValueError(f"{expected.label} has no motion-based identify action.")

        self.log(f"Identify command sent to {expected.label}.")

    def identify_channel(self, expected_key: str, axis_index: int) -> None:
        expected = next(item for item in self.config_service.expected_devices if item.key == expected_key)
        unique_id = self.assignments.get(expected_key)
        if not unique_id:
            raise ValueError(f"{expected.label} is not assigned to a live device.")
        device = next((item for item in self.devices if item.unique_id == unique_id), None)
        if device is None:
            raise ValueError(f"{expected.label} is assigned to {unique_id}, but that device is not present.")
        if expected.expected_family != DeviceFamily.KIM.value:
            self.identify(expected_key)
            return

        channels = self.channels_for(expected)
        if axis_index >= len(channels):
            raise ValueError(f"{expected.label} does not have axis {axis_index + 1} configured.")

        channel = channels[axis_index]
        self.hardware.execute(unique_id, "move_relative", device_family=DeviceFamily.KIM, channel=channel, value=100)
        self.log(f"Identify command sent to {expected.label} axis {axis_index + 1} on KIM channel {channel}.")

    def rows(self) -> list[ConfigurationRow]:
        return self.config_service.rows(self.devices, self.assignments)

    def log(self, message: str) -> None:
        self.log_changed.emit(message)

    def _emit_rows(self) -> None:
        self.rows_changed.emit(self.rows())
