from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from serial.tools import list_ports

from ahdim.models.devices import DeviceFamily, DeviceSnapshot, DeviceState


class ElliptecError(RuntimeError):
    """Raised when the Elliptec layer cannot complete an action."""


class ElliptecService:
    def __init__(self, install_dir: str | Path | None = None) -> None:
        self.install_dir = Path(install_dir or r"C:\Program Files\Thorlabs\Elliptec")
        self._loaded = False
        self._ELLDevices = None
        self._ELLDevicePort = None
        self._scan_response_cache: dict[tuple[str, str], str] = {}

    def scan(self, preferred_ports: list[str] | None = None) -> list[DeviceSnapshot]:
        candidates = self._candidate_ports(preferred_ports)
        if not candidates:
            return []

        self._load()
        devices: list[DeviceSnapshot] = []
        for port in candidates:
            try:
                devices.extend(self._scan_port(port))
            except Exception as exc:  # pragma: no cover - depends on live hardware
                devices.append(
                    DeviceSnapshot(
                        unique_id=f"elliptec-port:{port}",
                        display_name=f"Elliptec bus probe on {port}",
                        family=DeviceFamily.ELLIPTEC,
                        controller_model="ELLC / ELLB",
                        status=DeviceState.ERROR,
                        connection=port,
                        details={"port": port},
                        warnings=[str(exc)],
                    )
                )
        return devices

    def home(self, port: str, address: str) -> None:
        device = self._load_device(port, address)
        try:
            device.Home()
        finally:
            self._ELLDevicePort.Disconnect()

    def jog(self, port: str, address: str, positive: bool) -> None:
        device = self._load_device(port, address)
        try:
            if positive:
                device.JogForward()
            else:
                device.JogBackward()
        finally:
            self._ELLDevicePort.Disconnect()

    def forward(self, port: str, address: str) -> None:
        self.jog(port, address, positive=True)

    def backward(self, port: str, address: str) -> None:
        self.jog(port, address, positive=False)

    def move_relative(self, port: str, address: str, delta: float) -> None:
        device = self._load_device(port, address)
        try:
            device.MoveRelative(self._dotnet_decimal(delta))
        finally:
            self._ELLDevicePort.Disconnect()

    def move_absolute(self, port: str, address: str, position: float) -> None:
        device = self._load_device(port, address)
        try:
            device.MoveAbsolute(self._dotnet_decimal(position))
        finally:
            self._ELLDevicePort.Disconnect()

    def _candidate_ports(self, preferred_ports: list[str] | None) -> list[str]:
        explicit = {port.upper() for port in (preferred_ports or [])}
        results: list[str] = []
        for port in list_ports.comports():
            device = port.device.upper()
            description = (port.description or "").lower()
            if device in explicit or any(token in description for token in ("usb", "ftdi", "thorlabs")):
                results.append(port.device)
        for port in preferred_ports or []:
            if port not in results:
                results.append(port)
        return results

    def _load(self) -> None:
        if self._loaded:
            return
        import sys

        import clr

        assembly = self.install_dir / "Thorlabs.Elliptec.ELLO_DLL.dll"
        if not assembly.exists():
            raise ElliptecError(
                "Elliptec DLL not found at "
                f"{assembly}. Install the official ELLO bundle from "
                "https://www.thorlabs.com/software-pages/ELL"
            )

        sys.path.append(str(self.install_dir))
        clr.AddReference(str(assembly))
        from Thorlabs.Elliptec.ELLO_DLL import ELLDevicePort, ELLDevices

        self._ELLDevices = ELLDevices
        self._ELLDevicePort = ELLDevicePort
        self._loaded = True

    def _scan_port(self, port: str) -> list[DeviceSnapshot]:
        devices: list[DeviceSnapshot] = []
        ell_devices = self._ELLDevices()
        if not self._ELLDevicePort.Connect(port):
            return devices
        try:
            responses = ell_devices.ScanAddresses("0", "F")
            for response in responses:
                ell_devices.Configure(response)
                address = response[0]
                self._scan_response_cache[(port.upper(), address.upper())] = response
                device = ell_devices.AddressedDevice(address)
                device_info = device.DeviceInfo
                position = None
                if hasattr(device, "GetPosition"):
                    try:
                        device.GetPosition()
                        position = self._coerce_number(getattr(device, "Position", None))
                    except Exception:
                        position = None

                devices.append(
                    DeviceSnapshot(
                        unique_id=f"elliptec:{port}:{address}",
                        display_name=f"{self._friendly_name(str(device_info.DeviceType))} on {port}:{address}",
                        family=DeviceFamily.ELLIPTEC,
                        controller_model="ELLC / ELLB",
                        status=DeviceState.ONLINE,
                        connection=port,
                        details={
                            "port": port,
                            "address": address,
                            "device_type": str(device_info.DeviceType),
                            "travel": self._coerce_number(device_info.Travel),
                            "units": str(device_info.Units),
                            "position": position,
                        },
                        capabilities=self._capabilities_for_type(str(device_info.DeviceType)),
                    )
                )
        finally:
            self._ELLDevicePort.Disconnect()
        return devices

    def _load_device(self, port: str, address: str):
        self._load()
        ell_devices = self._ELLDevices()
        if not self._ELLDevicePort.Connect(port):
            raise ElliptecError(f"Could not connect to Elliptec port {port}")
        target = self._scan_response_cache.get((port.upper(), address.upper()))
        if target is None:
            responses = ell_devices.ScanAddresses(address.upper(), address.upper())
            target = next((response for response in responses if response.startswith(address.upper())), None)
        if target is None:
            self._ELLDevicePort.Disconnect()
            raise ElliptecError(f"Address {address} not found on port {port}")
        self._scan_response_cache[(port.upper(), address.upper())] = target
        ell_devices.Configure(target)
        return ell_devices.AddressedDevice(address.upper())

    @staticmethod
    def _coerce_number(value: Any) -> float | int | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return value
        if isinstance(value, Decimal):
            return float(value)
        try:
            return float(str(value))
        except ValueError:
            return None

    @staticmethod
    def _dotnet_decimal(value: float):
        import System
        from System.Globalization import CultureInfo

        return System.Decimal.Parse(str(value), CultureInfo.InvariantCulture)

    @staticmethod
    def _friendly_name(device_type: str) -> str:
        return {
            "MotorizedIris15": "ELL15 Motorized Iris",
            "Shutter": "ELL6 Slider",
            "Shutter4": "ELL9 Slider",
            "Shutter6": "ELL12 Slider",
        }.get(device_type, f"Elliptec {device_type}")

    @staticmethod
    def _capabilities_for_type(device_type: str) -> list[str]:
        if device_type == "MotorizedIris15":
            return ["refresh", "home", "open", "close", "move_absolute"]
        if device_type == "Shutter":
            return ["refresh", "pass_through", "diagnostic"]
        if device_type in {"Shutter4", "Shutter6"}:
            return ["refresh", "home", "move_absolute"]
        return ["refresh", "home", "jog_negative", "jog_positive", "move_relative"]
