from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ahdim.models.devices import DeviceFamily, DeviceSnapshot, DeviceState


class CameraError(RuntimeError):
    """Raised when the Thorlabs camera layer cannot complete discovery."""


class CameraService:
    def __init__(self, install_dir: str | Path | None = None) -> None:
        self.install_dir = Path(install_dir or r"C:\Program Files\Thorlabs\Scientific Imaging\ThorCam")
        self._dll_dir_handle: Any | None = None
        self._TLCameraSDK: Any | None = None

    def scan(self) -> list[DeviceSnapshot]:
        try:
            self._load()
            return self._scan_sdk()
        except Exception as exc:  # pragma: no cover - depends on workstation SDK and live cameras
            return [
                DeviceSnapshot(
                    unique_id="camera-sdk:error",
                    display_name="Thorlabs camera SDK",
                    family=DeviceFamily.CAMERA,
                    controller_model="ThorCam / TSI SDK",
                    status=DeviceState.ERROR,
                    connection=str(self.install_dir),
                    details={"install_dir": str(self.install_dir)},
                    warnings=[str(exc)],
                )
            ]

    def _load(self) -> None:
        if self._TLCameraSDK is not None:
            return
        if not self.install_dir.exists():
            raise CameraError(f"ThorCam install not found at {self.install_dir}")

        if hasattr(os, "add_dll_directory"):
            self._dll_dir_handle = os.add_dll_directory(str(self.install_dir))
        os.environ["PATH"] = str(self.install_dir) + os.pathsep + os.environ.get("PATH", "")

        try:
            from thorlabs_tsi_sdk.tl_camera import TLCameraSDK
        except ImportError as exc:
            raise CameraError(
                "Thorlabs TSI Python SDK is not installed. Install it from "
                r"C:\Program Files\Thorlabs\Scientific Imaging\Scientific Camera Support"
                r"\Scientific_Camera_Interfaces.zip."
            ) from exc

        self._TLCameraSDK = TLCameraSDK

    def _scan_sdk(self) -> list[DeviceSnapshot]:
        devices: list[DeviceSnapshot] = []
        with self._TLCameraSDK() as sdk:
            serials = sdk.discover_available_cameras()
            for serial in serials:
                devices.append(self._snapshot_camera(sdk, serial))
        return devices

    def _snapshot_camera(self, sdk: Any, serial: str) -> DeviceSnapshot:
        try:
            with sdk.open_camera(serial) as camera:
                model = self._read_attr(camera, "model", "Thorlabs scientific camera")
                name = self._read_attr(camera, "name", model)
                details = {
                    "serial": serial,
                    "model": model,
                    "name": name,
                    "sensor_width_pixels": self._read_attr(camera, "sensor_width_pixels"),
                    "sensor_height_pixels": self._read_attr(camera, "sensor_height_pixels"),
                    "image_width_pixels": self._read_attr(camera, "image_width_pixels"),
                    "image_height_pixels": self._read_attr(camera, "image_height_pixels"),
                    "bit_depth": self._read_attr(camera, "bit_depth"),
                    "exposure_time_us": self._read_attr(camera, "exposure_time_us"),
                }
        except Exception as exc:  # pragma: no cover - depends on live camera availability
            return DeviceSnapshot(
                unique_id=f"camera:{serial}",
                display_name=f"Thorlabs Camera {serial}",
                family=DeviceFamily.CAMERA,
                controller_model="ThorCam / TSI SDK",
                status=DeviceState.ERROR,
                serial=serial,
                connection="USB / ThorCam",
                details={"serial": serial},
                warnings=[str(exc)],
            )

        display_name = str(name or model or "Thorlabs Camera")
        return DeviceSnapshot(
            unique_id=f"camera:{serial}",
            display_name=display_name,
            family=DeviceFamily.CAMERA,
            controller_model=str(model or "ThorCam camera"),
            status=DeviceState.ONLINE,
            serial=serial,
            connection="USB / ThorCam",
            details={key: value for key, value in details.items() if value is not None},
            capabilities=["refresh", "inspect"],
            warnings=[],
        )

    @staticmethod
    def _read_attr(camera: Any, name: str, default: Any | None = None) -> Any:
        try:
            return getattr(camera, name)
        except Exception:
            return default
