from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ahdim.models.configuration import ConfigurationRow, ExpectedDevice
from ahdim.models.devices import DeviceFamily, DeviceSnapshot, DeviceState


EXPECTED_DEVICES: tuple[ExpectedDevice, ...] = (
    ExpectedDevice(
        key="alignment_mirror_1",
        label="Alignment mirror 1",
        expected_family=DeviceFamily.KIM.value,
        description="KIM101 two-axis mirror piezos",
        channels=[1, 2],
        role="MIRROR1",
        identify_action="kim_pulse",
    ),
    ExpectedDevice(
        key="ell_iris",
        label="ELL IRIS",
        expected_family=DeviceFamily.ELLIPTEC.value,
        description="ELL15 motorized iris",
        role="IRIS",
        identify_action="iris_toggle",
    ),
    ExpectedDevice(
        key="alignment_mirror_2",
        label="Alignment mirror 2",
        expected_family=DeviceFamily.KIM.value,
        description="KIM101 two-axis mirror piezos",
        channels=[3, 4],
        role="MIRROR2",
        identify_action="kim_pulse",
    ),
    ExpectedDevice(
        key="diagnostic_slider_1",
        label="ELL diagnostic slider 1",
        expected_family=DeviceFamily.ELLIPTEC.value,
        description="Diagnostic slider before CAM1",
        role="DIA1",
        identify_action="slider_toggle",
    ),
    ExpectedDevice(
        key="cam1",
        label="CAM1",
        expected_family=DeviceFamily.CAMERA.value,
        description="First diagnostic camera",
        role="CAM1",
    ),
    ExpectedDevice(
        key="rotator",
        label="Rotator",
        expected_family=DeviceFamily.KDC.value,
        description="K10CR2 or equivalent rotation stage",
        role="ROTATOR",
        identify_action="kdc_pulse",
    ),
    ExpectedDevice(
        key="diagnostic_slider_2",
        label="ELL diagnostic slider 2",
        expected_family=DeviceFamily.ELLIPTEC.value,
        description="Second diagnostic slider",
        role="DIA2",
        identify_action="slider_toggle",
    ),
    ExpectedDevice(
        key="diagnostic_slider_3",
        label="ELL diagnostic slider 3",
        expected_family=DeviceFamily.ELLIPTEC.value,
        description="Third diagnostic slider",
        role="DIA3",
        identify_action="slider_toggle",
    ),
    ExpectedDevice(
        key="cam2",
        label="CAM2",
        expected_family=DeviceFamily.CAMERA.value,
        description="Second diagnostic camera",
        role="CAM2",
    ),
    ExpectedDevice(
        key="spectral_centering",
        label="Spectral centering",
        expected_family=DeviceFamily.KDC.value,
        description="KDC101 linear platform axis",
        role="SPECTRAL_CENTERING",
        identify_action="kdc_pulse",
    ),
    ExpectedDevice(
        key="focus",
        label="Focus",
        expected_family=DeviceFamily.KDC.value,
        description="KDC101 linear platform axis",
        role="FOCUS",
        identify_action="kdc_pulse",
    ),
    ExpectedDevice(
        key="relative_spectral_centering",
        label="Relative spectral centering (ch2 vs ch1)",
        expected_family=DeviceFamily.KDC.value,
        description="KDC101 linear platform axis",
        role="RELATIVE_SPECTRAL_CENTERING",
        identify_action="kdc_pulse",
    ),
)


class SystemConfigurationService:
    def __init__(self, config_path: str | Path) -> None:
        self.config_path = Path(config_path)
        self.expected_devices = list(EXPECTED_DEVICES)

    def load(self) -> dict[str, Any]:
        if not self.config_path.exists():
            return self._empty_config()
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def save_assignments(
        self,
        assignments: dict[str, str],
        devices: list[DeviceSnapshot],
        channel_assignments: dict[str, list[int]] | None = None,
    ) -> None:
        config = self.load()
        config["device_roles"] = {}
        config["device_locations"] = {}
        config.setdefault("elliptec_roles", {})
        config.setdefault("elliptec_ports", [])
        config["expected_devices"] = {}
        config["logical_roles"] = {}

        device_index = {device.unique_id: device for device in devices}
        elliptec_ports = {str(port) for port in config.get("elliptec_ports", [])}

        for expected in self.expected_devices:
            unique_id = assignments.get(expected.key, "")
            if not unique_id:
                continue
            channels = channel_assignments.get(expected.key, expected.channels) if channel_assignments else expected.channels

            config["expected_devices"][expected.key] = {
                "label": expected.label,
                "role": expected.role,
                "unique_id": unique_id,
                "channels": channels,
            }

            role = expected.role or expected.key
            config["logical_roles"][role] = {
                "unique_id": unique_id,
                "family": expected.expected_family,
                "channels": channels,
                "label": expected.label,
            }
            config["device_roles"][unique_id] = self._device_role_label(config["device_roles"].get(unique_id), role)
            config["device_locations"][unique_id] = expected.label

            device = device_index.get(unique_id)
            if device and device.family == DeviceFamily.ELLIPTEC:
                port = str(device.details.get("port") or device.connection or "")
                address = str(device.details.get("address") or "")
                if port and address:
                    elliptec_ports.add(port)
                    existing = dict(config["elliptec_roles"].get(role, {}))
                    existing["port"] = port
                    existing["address"] = address
                    if role == "IRIS":
                        existing.setdefault("closed_position", 0.0)
                        existing.setdefault("open_position", device.details.get("travel") or 5.0)
                    elif role and role.startswith("DIA"):
                        existing.setdefault("pass_through_state", "backward")
                        existing.setdefault("diagnostic_state", "forward")
                    config["elliptec_roles"][role] = existing

        config["elliptec_ports"] = sorted(elliptec_ports)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

    def rows(self, devices: list[DeviceSnapshot], assignments: dict[str, str]) -> list[ConfigurationRow]:
        device_index = {device.unique_id: device for device in devices}
        rows: list[ConfigurationRow] = []
        for expected in self.expected_devices:
            unique_id = assignments.get(expected.key)
            device = device_index.get(unique_id or "")
            if not unique_id:
                rows.append(
                    ConfigurationRow(
                        expected=expected,
                        unique_id=None,
                        connection="Not assigned",
                        status=DeviceState.OFFLINE,
                        status_text="Not found",
                    )
                )
                continue
            if device is None:
                rows.append(
                    ConfigurationRow(
                        expected=expected,
                        unique_id=unique_id,
                        connection=unique_id,
                        status=DeviceState.OFFLINE,
                        status_text="Assigned but not present",
                    )
                )
                continue
            status, text = self._row_status(expected, device)
            rows.append(
                ConfigurationRow(
                    expected=expected,
                    unique_id=unique_id,
                    connection=self.connection_label(device, expected),
                    status=status,
                    status_text=text,
                    warnings=list(device.warnings),
                )
            )
        return rows

    def initial_assignments(self, devices: list[DeviceSnapshot]) -> dict[str, str]:
        assignments = self.saved_assignments()

        role_index = {str(device.role).upper(): device.unique_id for device in devices if device.role}
        for expected in self.expected_devices:
            if expected.key not in assignments and expected.role and expected.role in role_index:
                assignments[expected.key] = role_index[expected.role]

        return assignments

    def saved_assignments(self) -> dict[str, str]:
        config = self.load()
        stored = config.get("expected_devices", {})
        assignments = {
            key: str(value.get("unique_id", ""))
            for key, value in stored.items()
            if isinstance(value, dict) and value.get("unique_id")
        }

        legacy_roles = config.get("device_roles", {})
        if isinstance(legacy_roles, dict):
            for unique_id, role_value in legacy_roles.items():
                roles = [item.strip().upper() for item in str(role_value).split(",") if item.strip()]
                for expected in self.expected_devices:
                    if expected.key not in assignments and expected.role and expected.role.upper() in roles:
                        assignments[expected.key] = str(unique_id)

        return assignments

    def initial_channel_assignments(self) -> dict[str, list[int]]:
        config = self.load()
        stored = config.get("expected_devices", {})
        channels: dict[str, list[int]] = {}
        for expected in self.expected_devices:
            configured = None
            if isinstance(stored.get(expected.key), dict):
                configured = stored[expected.key].get("channels")
            if isinstance(configured, list) and configured:
                channels[expected.key] = [int(channel) for channel in configured]
            elif expected.channels:
                channels[expected.key] = list(expected.channels)
        return channels

    def candidates_for(self, expected: ExpectedDevice, devices: list[DeviceSnapshot]) -> list[DeviceSnapshot]:
        family = DeviceFamily(expected.expected_family)
        candidates = [device for device in devices if device.family == family]
        if expected.role == "IRIS":
            candidates = [device for device in candidates if str(device.details.get("device_type")) == "MotorizedIris15"]
        elif expected.role and expected.role.startswith("DIA"):
            candidates = [device for device in candidates if str(device.details.get("device_type")) == "Shutter"]
        elif expected.role == "ROTATOR":
            rotational = [
                device
                for device in candidates
                if str(device.details.get("travel_mode", "")).lower() == "rotational"
            ]
            candidates = rotational or candidates
        return sorted(candidates, key=lambda device: (device.role or "", device.serial or device.unique_id))

    @staticmethod
    def connection_label(device: DeviceSnapshot, expected: ExpectedDevice | None = None) -> str:
        parts = []
        if device.connection:
            parts.append(device.connection)
        if device.serial:
            parts.append(f"serial {device.serial}")
        port = device.details.get("port")
        address = device.details.get("address")
        if port and address:
            parts.append(f"{port}:{address}")
        if expected and expected.channels:
            parts.append("channels " + ",".join(str(channel) for channel in expected.channels))
        return " | ".join(parts) or device.unique_id

    @staticmethod
    def _row_status(expected: ExpectedDevice, device: DeviceSnapshot) -> tuple[DeviceState, str]:
        if device.status == DeviceState.ERROR or device.warnings:
            return DeviceState.PARTIAL, "Warning"
        if device.status == DeviceState.ONLINE:
            return DeviceState.ONLINE, "Identified"
        return device.status, device.status.value

    @staticmethod
    def _empty_config() -> dict[str, Any]:
        return {"device_roles": {}, "device_locations": {}, "elliptec_ports": [], "elliptec_roles": {}}

    @staticmethod
    def _device_role_label(existing: object, role: str) -> str:
        if not existing:
            return role
        roles = [item.strip() for item in str(existing).split(",") if item.strip()]
        if role not in roles:
            roles.append(role)
        return ", ".join(roles)
