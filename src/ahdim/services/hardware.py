from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ahdim.models.devices import DeviceFamily, DeviceSnapshot
from ahdim.services.camera import CameraService
from ahdim.services.elliptec import ElliptecService
from ahdim.services.kinesis import KinesisService


class HardwareService:
    def __init__(self, config_path: str | Path | None = None) -> None:
        self.config_path = Path(config_path or Path.cwd() / "config" / "device_roles.json")
        self.kinesis = KinesisService()
        self.elliptec = ElliptecService()
        self.camera = CameraService()
        self.config = self._load_config()
        self._last_scan: list[DeviceSnapshot] = []

    def scan(self) -> list[DeviceSnapshot]:
        devices = self.kinesis.scan()
        elliptec_ports = self.config.get("elliptec_ports", [])
        devices.extend(self.elliptec.scan(preferred_ports=elliptec_ports))
        devices.extend(self.camera.scan())
        self._last_scan = self._apply_roles(devices)
        return list(self._last_scan)

    def reload_config(self) -> None:
        self.config = self._load_config()

    def execute(self, unique_id: str, action: str, **kwargs: Any) -> None:
        device_family = kwargs.pop("device_family", None)
        if unique_id.startswith("kinesis:"):
            serial = unique_id.split(":", 1)[1]
            family = device_family or self._device_family_for_serial(serial)
            if family == DeviceFamily.KDC:
                if action == "home":
                    self.kinesis.home_kdc(serial)
                elif action == "jog_negative":
                    self.kinesis.jog_kdc(serial, self.kinesis._JOG_BACKWARD)
                elif action == "jog_positive":
                    self.kinesis.jog_kdc(serial, self.kinesis._JOG_FORWARD)
                elif action == "move_relative":
                    self.kinesis.move_relative_kdc(serial, float(kwargs["value"]))
                elif action == "move_absolute":
                    self.kinesis.move_absolute_kdc(serial, float(kwargs["value"]))
                elif action == "stop":
                    self.kinesis.stop_kdc(serial)
                else:
                    raise ValueError(f"Unsupported KDC action: {action}")
                return
            if family == DeviceFamily.KIM:
                channel = int(kwargs.get("channel", 1))
                if action == "home":
                    self.kinesis.home_kim(serial, channel)
                elif action == "jog_negative":
                    self.kinesis.jog_kim(serial, channel, self.kinesis._JOG_BACKWARD)
                elif action == "jog_positive":
                    self.kinesis.jog_kim(serial, channel, self.kinesis._JOG_FORWARD)
                elif action == "move_relative":
                    self.kinesis.move_relative_kim(serial, channel, int(kwargs["value"]))
                else:
                    raise ValueError(f"Unsupported KIM action: {action}")
                return
            raise ValueError(f"Unknown Kinesis family for {unique_id}")

        if unique_id.startswith("elliptec:"):
            _, port, address = unique_id.split(":")
            snapshot = self._device_snapshot(unique_id)
            if action == "home":
                self.elliptec.home(port, address)
            elif action == "open":
                self.elliptec.move_absolute(port, address, self._ell_iris_position(snapshot, opened=True))
            elif action == "close":
                self.elliptec.move_absolute(port, address, self._ell_iris_position(snapshot, opened=False))
            elif action == "move_absolute":
                self.elliptec.move_absolute(port, address, float(kwargs["value"]))
            elif action == "pass_through":
                self._execute_slider_state(snapshot, port, address, "pass_through")
            elif action == "diagnostic":
                self._execute_slider_state(snapshot, port, address, "diagnostic")
            elif action == "jog_negative":
                self.elliptec.jog(port, address, positive=False)
            elif action == "jog_positive":
                self.elliptec.jog(port, address, positive=True)
            elif action == "move_relative":
                self.elliptec.move_relative(port, address, float(kwargs["value"]))
            else:
                raise ValueError(f"Unsupported Elliptec action: {action}")
            return

        raise ValueError(f"Unsupported device id: {unique_id}")

    def _device_family_for_serial(self, serial: str) -> DeviceFamily:
        for device in self._last_scan:
            if device.serial == serial:
                return device.family
        for device in self.scan():
            if device.serial == serial:
                return device.family
        raise ValueError(f"Could not resolve device family for {serial}")

    def _device_snapshot(self, unique_id: str) -> DeviceSnapshot:
        for device in self._last_scan:
            if device.unique_id == unique_id:
                return device
        for device in self.scan():
            if device.unique_id == unique_id:
                return device
        raise ValueError(f"Could not find device {unique_id}")

    def _apply_roles(self, devices: list[DeviceSnapshot]) -> list[DeviceSnapshot]:
        explicit_roles = self.config.get("device_roles", {})
        explicit_locations = self.config.get("device_locations", {})
        ell_roles = self.config.get("elliptec_roles", {})

        bound_roles: dict[str, str] = {}
        for role_name, binding in ell_roles.items():
            port = binding.get("port")
            address = binding.get("address")
            if port and address:
                bound_roles[f"elliptec:{port}:{str(address).upper()}"] = role_name

        discovered_iris = []
        discovered_sliders = []
        for device in devices:
            if device.family == DeviceFamily.ELLIPTEC:
                device_type = str(device.details.get("device_type"))
                if device_type == "MotorizedIris15":
                    discovered_iris.append(device)
                elif device_type == "Shutter":
                    discovered_sliders.append(device)

        discovered_sliders.sort(key=lambda item: item.unique_id)
        auto_roles: dict[str, str] = {}
        if discovered_iris:
            auto_roles[discovered_iris[0].unique_id] = "IRIS"
        for index, device in enumerate(discovered_sliders[:3], start=1):
            auto_roles[device.unique_id] = f"DIA{index}"

        discovered_cameras = sorted(
            (device for device in devices if device.family == DeviceFamily.CAMERA and device.serial),
            key=lambda item: item.serial or item.unique_id,
        )
        for index, device in enumerate(discovered_cameras[:2], start=1):
            auto_roles[device.unique_id] = f"CAM{index}"

        auto_locations = {
            "IRIS": "Between M1 and M2",
            "DIA1": "Pre-retarder diagnostic branch",
            "DIA2": "Detector path A diagnostic branch",
            "DIA3": "Detector path B diagnostic branch",
            "CAM1": "Diagnostic camera channel 1",
            "CAM2": "Diagnostic camera channel 2",
        }

        for device in devices:
            role = explicit_roles.get(device.unique_id)
            if role is None and device.unique_id in bound_roles:
                role = bound_roles[device.unique_id]
            if role is None:
                role = auto_roles.get(device.unique_id)

            location = explicit_locations.get(device.unique_id)
            if location is None and role in auto_locations:
                location = auto_locations[role]

            device.role = role
            device.location = location
        return devices

    def _load_config(self) -> dict[str, Any]:
        if not self.config_path.exists():
            return {"device_roles": {}, "device_locations": {}, "elliptec_ports": [], "elliptec_roles": {}}
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def _execute_slider_state(self, snapshot: DeviceSnapshot, port: str, address: str, state: str) -> None:
        binding = self.config.get("elliptec_roles", {}).get(snapshot.role or "", {})
        direction = binding.get(f"{state}_state")
        if direction is None:
            direction = "backward" if state == "pass_through" else "forward"
        direction = str(direction).lower()
        if direction == "forward":
            self.elliptec.forward(port, address)
            return
        if direction == "backward":
            self.elliptec.backward(port, address)
            return
        raise ValueError(f"Unsupported slider state mapping '{direction}' for {snapshot.role or address}")

    def _ell_iris_position(self, snapshot: DeviceSnapshot, opened: bool) -> float:
        binding = self.config.get("elliptec_roles", {}).get(snapshot.role or "", {})
        if opened:
            if "open_position" in binding:
                return float(binding["open_position"])
            travel = snapshot.details.get("travel")
            if isinstance(travel, (int, float)):
                return float(travel)
            raise ValueError("No open position configured for the iris and travel could not be read.")
        if "closed_position" in binding:
            return float(binding["closed_position"])
        return 0.0
