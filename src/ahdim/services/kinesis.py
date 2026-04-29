from __future__ import annotations

import os
import threading
import time
from ctypes import (
    POINTER,
    Structure,
    WinDLL,
    byref,
    c_bool,
    c_char,
    c_char_p,
    c_double,
    c_int,
    c_short,
    c_uint32,
    c_ulong,
    create_string_buffer,
)
from pathlib import Path

from ahdim.models.devices import DeviceFamily, DeviceSnapshot, DeviceState


class KinesisError(RuntimeError):
    """Raised when a Kinesis command fails."""


class _TLI_DeviceInfo(Structure):
    _pack_ = 1
    _fields_ = [
        ("typeID", c_uint32),
        ("description", c_char * 65),
        ("serialNo", c_char * 16),
        ("PID", c_uint32),
        ("isKnownType", c_bool),
        ("motorType", c_int),
        ("isPiezoDevice", c_bool),
        ("isLaser", c_bool),
        ("isCustomType", c_bool),
        ("isRack", c_bool),
        ("maxChannels", c_short),
    ]


class KinesisService:
    _TYPE_ID_KCUBE_BRUSHED = 27
    _TYPE_ID_KCUBE_INERTIAL = 97
    _DISTANCE_UNIT = 0
    _JOG_FORWARD = 1
    _JOG_BACKWARD = 2

    def __init__(self, install_dir: str | Path | None = None) -> None:
        self.install_dir = Path(install_dir or r"C:\Program Files\Thorlabs\Kinesis")
        self._lock = threading.Lock()
        self._loaded = False
        self._device_manager = None
        self._dc = None
        self._kim = None
        self._dll_dir_handle = None
        self._load()

    def _load(self) -> None:
        if self._loaded:
            return
        if not self.install_dir.exists():
            raise KinesisError(f"Kinesis install not found at {self.install_dir}")

        if hasattr(os, "add_dll_directory"):
            self._dll_dir_handle = os.add_dll_directory(str(self.install_dir))

        self._device_manager = WinDLL(str(self.install_dir / "Thorlabs.MotionControl.DeviceManager.dll"))
        self._dc = WinDLL(str(self.install_dir / "Thorlabs.MotionControl.KCube.DCServo.dll"))
        self._kim = WinDLL(str(self.install_dir / "Thorlabs.MotionControl.KCube.InertialMotor.dll"))

        self._device_manager.TLI_BuildDeviceList.restype = c_short
        self._device_manager.TLI_GetDeviceListExt.argtypes = [c_char_p, c_uint32]
        self._device_manager.TLI_GetDeviceListExt.restype = c_short
        self._device_manager.TLI_GetDeviceInfo.argtypes = [c_char_p, POINTER(_TLI_DeviceInfo)]
        self._device_manager.TLI_GetDeviceInfo.restype = c_short

        self._dc.CC_Open.argtypes = [c_char_p]
        self._dc.CC_Open.restype = c_short
        self._dc.CC_Close.argtypes = [c_char_p]
        self._dc.CC_LoadSettings.argtypes = [c_char_p]
        self._dc.CC_LoadSettings.restype = c_bool
        self._dc.CC_EnableChannel.argtypes = [c_char_p]
        self._dc.CC_EnableChannel.restype = c_short
        self._dc.CC_StartPolling.argtypes = [c_char_p, c_int]
        self._dc.CC_StartPolling.restype = c_bool
        self._dc.CC_StopPolling.argtypes = [c_char_p]
        self._dc.CC_RequestPosition.argtypes = [c_char_p]
        self._dc.CC_RequestPosition.restype = c_short
        self._dc.CC_GetPosition.argtypes = [c_char_p]
        self._dc.CC_GetPosition.restype = c_int
        self._dc.CC_GetStatusBits.argtypes = [c_char_p]
        self._dc.CC_GetStatusBits.restype = c_ulong
        self._dc.CC_GetMotorTravelMode.argtypes = [c_char_p]
        self._dc.CC_GetMotorTravelMode.restype = c_short
        self._dc.CC_GetRealValueFromDeviceUnit.argtypes = [c_char_p, c_int, POINTER(c_double), c_int]
        self._dc.CC_GetRealValueFromDeviceUnit.restype = c_short
        self._dc.CC_GetDeviceUnitFromRealValue.argtypes = [c_char_p, c_double, POINTER(c_int), c_int]
        self._dc.CC_GetDeviceUnitFromRealValue.restype = c_short
        self._dc.CC_Home.argtypes = [c_char_p]
        self._dc.CC_Home.restype = c_short
        self._dc.CC_MoveJog.argtypes = [c_char_p, c_short]
        self._dc.CC_MoveJog.restype = c_short
        self._dc.CC_MoveRelative.argtypes = [c_char_p, c_int]
        self._dc.CC_MoveRelative.restype = c_short
        self._dc.CC_MoveToPosition.argtypes = [c_char_p, c_int]
        self._dc.CC_MoveToPosition.restype = c_short
        self._dc.CC_StopImmediate.argtypes = [c_char_p]
        self._dc.CC_StopImmediate.restype = c_short

        self._kim.KIM_Open.argtypes = [c_char_p]
        self._kim.KIM_Open.restype = c_short
        self._kim.KIM_Close.argtypes = [c_char_p]
        self._kim.KIM_Enable.argtypes = [c_char_p]
        self._kim.KIM_Enable.restype = c_short
        self._kim.KIM_EnableChannel.argtypes = [c_char_p, c_short]
        self._kim.KIM_EnableChannel.restype = c_short
        self._kim.KIM_StartPolling.argtypes = [c_char_p, c_int]
        self._kim.KIM_StartPolling.restype = c_bool
        self._kim.KIM_StopPolling.argtypes = [c_char_p]
        self._kim.KIM_RequestStatus.argtypes = [c_char_p]
        self._kim.KIM_RequestStatus.restype = c_short
        self._kim.KIM_GetCurrentPosition.argtypes = [c_char_p, c_short]
        self._kim.KIM_GetCurrentPosition.restype = c_int
        self._kim.KIM_GetStatusBits.argtypes = [c_char_p, c_short]
        self._kim.KIM_GetStatusBits.restype = c_ulong
        self._kim.KIM_Home.argtypes = [c_char_p, c_short]
        self._kim.KIM_Home.restype = c_short
        self._kim.KIM_MoveJog.argtypes = [c_char_p, c_short, c_short]
        self._kim.KIM_MoveJog.restype = c_short
        self._kim.KIM_MoveRelative.argtypes = [c_char_p, c_short, c_int]
        self._kim.KIM_MoveRelative.restype = c_short
        self._kim.KIM_MoveAbsolute.argtypes = [c_char_p, c_short, c_int]
        self._kim.KIM_MoveAbsolute.restype = c_short

        self._loaded = True

    def scan(self) -> list[DeviceSnapshot]:
        with self._lock:
            serials = self._list_serials()
            devices: list[DeviceSnapshot] = []
            for serial in serials:
                info = self._get_device_info(serial)
                if info["type_id"] == self._TYPE_ID_KCUBE_BRUSHED:
                    devices.append(self._snapshot_kdc(serial, info))
                elif info["type_id"] == self._TYPE_ID_KCUBE_INERTIAL:
                    devices.append(self._snapshot_kim(serial, info))
            return devices

    def home_kdc(self, serial: str) -> None:
        serial_b = serial.encode()
        with self._kdc_session(serial_b):
            rc = self._dc.CC_Home(serial_b)
            self._raise_on_error(rc, f"Failed to home {serial}")
            self._wait_for_kdc_position(serial_b, 0, f"Timed out homing {serial}", timeout_s=90.0)

    def jog_kdc(self, serial: str, direction: int) -> None:
        serial_b = serial.encode()
        with self._kdc_session(serial_b):
            rc = self._dc.CC_MoveJog(serial_b, direction)
            self._raise_on_error(rc, f"Failed to jog {serial}")

    def move_relative_kdc(self, serial: str, distance_mm: float) -> None:
        serial_b = serial.encode()
        with self._kdc_session(serial_b):
            device_units = c_int()
            rc = self._dc.CC_GetDeviceUnitFromRealValue(
                serial_b, distance_mm, byref(device_units), self._DISTANCE_UNIT
            )
            self._raise_on_error(rc, f"Failed to convert {distance_mm} mm for {serial}")
            if distance_mm != 0.0 and device_units.value == 0:
                raise KinesisError(f"Requested move {distance_mm} mm is below the device-unit resolution for {serial}")
            start_position = self._kdc_position_raw(serial_b)
            target_position = start_position + device_units.value
            rc = self._dc.CC_MoveRelative(serial_b, device_units.value)
            self._raise_on_error(rc, f"Failed to move {serial} by {distance_mm} mm")
            self._wait_for_kdc_position(serial_b, target_position, f"Timed out moving {serial} by {distance_mm} mm")

    def move_absolute_kdc(self, serial: str, position_mm: float) -> None:
        serial_b = serial.encode()
        with self._kdc_session(serial_b):
            device_units = c_int()
            rc = self._dc.CC_GetDeviceUnitFromRealValue(
                serial_b, position_mm, byref(device_units), self._DISTANCE_UNIT
            )
            self._raise_on_error(rc, f"Failed to convert {position_mm} mm for {serial}")
            rc = self._dc.CC_MoveToPosition(serial_b, device_units.value)
            self._raise_on_error(rc, f"Failed to move {serial} to {position_mm} mm")
            self._wait_for_kdc_position(serial_b, device_units.value, f"Timed out moving {serial} to {position_mm} mm")

    def stop_kdc(self, serial: str) -> None:
        serial_b = serial.encode()
        with self._kdc_session(serial_b):
            rc = self._dc.CC_StopImmediate(serial_b)
            self._raise_on_error(rc, f"Failed to stop {serial}")

    def home_kim(self, serial: str, channel: int) -> None:
        serial_b = serial.encode()
        with self._kim_session(serial_b):
            self._enable_kim_channel(serial_b, channel)
            rc = self._kim.KIM_Home(serial_b, channel)
            self._raise_on_error(rc, f"Failed to home channel {channel} on {serial}")

    def jog_kim(self, serial: str, channel: int, direction: int) -> None:
        serial_b = serial.encode()
        with self._kim_session(serial_b):
            self._enable_kim_channel(serial_b, channel)
            rc = self._kim.KIM_MoveJog(serial_b, channel, direction)
            self._raise_on_error(rc, f"Failed to jog channel {channel} on {serial}")

    def move_relative_kim(self, serial: str, channel: int, counts: int) -> None:
        serial_b = serial.encode()
        with self._kim_session(serial_b):
            self._enable_kim_channel(serial_b, channel)
            rc = self._kim.KIM_MoveRelative(serial_b, channel, counts)
            self._raise_on_error(rc, f"Failed to move channel {channel} on {serial}")

    def move_absolute_kim(self, serial: str, channel: int, counts: int) -> None:
        serial_b = serial.encode()
        with self._kim_session(serial_b):
            self._enable_kim_channel(serial_b, channel)
            rc = self._kim.KIM_MoveAbsolute(serial_b, channel, counts)
            self._raise_on_error(rc, f"Failed to move channel {channel} on {serial} to {counts} counts")

    def _list_serials(self) -> list[str]:
        self._raise_on_error(self._device_manager.TLI_BuildDeviceList(), "Failed to build Kinesis device list")
        buffer = create_string_buffer(4096)
        self._raise_on_error(
            self._device_manager.TLI_GetDeviceListExt(buffer, 4096),
            "Failed to fetch Kinesis device list",
        )
        raw = buffer.value.decode(errors="ignore").strip().strip(",")
        if not raw:
            return []
        return [item for item in raw.split(",") if item]

    def _get_device_info(self, serial: str) -> dict[str, object]:
        info = _TLI_DeviceInfo()
        rc = self._device_manager.TLI_GetDeviceInfo(serial.encode(), byref(info))
        if rc not in (0, 1):
            raise KinesisError(f"Failed to query device info for {serial} (error {rc})")
        return {
            "type_id": int(info.typeID),
            "description": info.description.decode(errors="ignore").strip("\x00"),
            "serial": info.serialNo.decode(errors="ignore").strip("\x00"),
        }

    def _snapshot_kdc(self, serial: str, info: dict[str, object]) -> DeviceSnapshot:
        serial_b = serial.encode()
        with self._kdc_session(serial_b):
            self._dc.CC_RequestPosition(serial_b)
            time.sleep(0.15)
            position_raw = int(self._dc.CC_GetPosition(serial_b))
            status_bits = int(self._dc.CC_GetStatusBits(serial_b))
            travel_mode = int(self._dc.CC_GetMotorTravelMode(serial_b))
            position_display = self._real_value_from_device_units(serial_b, position_raw)

        mode_label = "linear" if travel_mode == 1 else "rotational" if travel_mode == 2 else "unknown"
        details = {
            "position_raw": position_raw,
            "position_display": None if position_display is None else round(position_display, 4),
            "position_units": "mm" if travel_mode == 1 else "deg" if travel_mode == 2 else "device units",
            "status_bits": hex(status_bits),
            "travel_mode": mode_label,
        }
        display = "KCube Brushed Motor Controller"
        if position_display is not None:
            display = f"{display} ({position_display:.3f} {details['position_units']})"

        return DeviceSnapshot(
            unique_id=f"kinesis:{serial}",
            display_name=display,
            family=DeviceFamily.KDC,
            controller_model="KCube Brushed Motor Controller",
            status=DeviceState.ONLINE,
            serial=serial,
            connection="USB / Kinesis",
            details=details,
            capabilities=["refresh", "home", "jog_negative", "jog_positive", "move_relative_mm", "move_absolute_mm", "stop"],
            warnings=[],
        )

    def _snapshot_kim(self, serial: str, info: dict[str, object]) -> DeviceSnapshot:
        serial_b = serial.encode()
        with self._kim_session(serial_b):
            self._kim.KIM_RequestStatus(serial_b)
            time.sleep(0.15)
            channels: dict[str, dict[str, object]] = {}
            for channel in range(1, 5):
                channels[f"channel_{channel}"] = {
                    "position_counts": int(self._kim.KIM_GetCurrentPosition(serial_b, channel)),
                    "status_bits": hex(int(self._kim.KIM_GetStatusBits(serial_b, channel))),
                }

        return DeviceSnapshot(
            unique_id=f"kinesis:{serial}",
            display_name="KCube Inertial Motor Controller",
            family=DeviceFamily.KIM,
            controller_model="KCube Inertial Motor Controller",
            status=DeviceState.ONLINE,
            serial=serial,
            connection="USB / Kinesis",
            details={"channels": channels},
            capabilities=["refresh", "home_channel", "jog_negative_channel", "jog_positive_channel", "move_relative_counts"],
            warnings=[],
        )

    def _real_value_from_device_units(self, serial_b: bytes, raw_position: int) -> float | None:
        real_value = c_double()
        rc = self._dc.CC_GetRealValueFromDeviceUnit(serial_b, raw_position, byref(real_value), self._DISTANCE_UNIT)
        if rc != 0:
            return None
        return float(real_value.value)

    def _kdc_position_raw(self, serial_b: bytes) -> int:
        self._dc.CC_RequestPosition(serial_b)
        time.sleep(0.05)
        return int(self._dc.CC_GetPosition(serial_b))

    def _wait_for_kdc_position(self, serial_b: bytes, target_position: int, message: str, timeout_s: float = 20.0) -> None:
        deadline = time.monotonic() + timeout_s
        tolerance = 8
        while time.monotonic() < deadline:
            position = self._kdc_position_raw(serial_b)
            if abs(position - target_position) <= tolerance:
                return
            time.sleep(0.1)
        position = self._kdc_position_raw(serial_b)
        real_position = self._real_value_from_device_units(serial_b, position)
        suffix = f"; current position {real_position:.4f} mm" if real_position is not None else f"; current raw position {position}"
        raise KinesisError(f"{message}{suffix}")

    def _enable_kim_channel(self, serial_b: bytes, channel: int) -> None:
        self._raise_on_error(
            self._kim.KIM_EnableChannel(serial_b, channel),
            f"Failed to enable channel {channel} on {serial_b.decode()}",
        )

    def _raise_on_error(self, code: int, message: str) -> None:
        if code != 0:
            raise KinesisError(f"{message} (error {code})")

    def _kdc_session(self, serial_b: bytes):
        service = self

        class _Session:
            def __enter__(self_inner):
                service._raise_on_error(
                    service._device_manager.TLI_BuildDeviceList(),
                    "Failed to refresh Kinesis device list",
                )
                service._raise_on_error(service._dc.CC_Open(serial_b), f"Failed to open {serial_b.decode()}")
                service._dc.CC_LoadSettings(serial_b)
                service._dc.CC_StartPolling(serial_b, 200)
                service._raise_on_error(
                    service._dc.CC_EnableChannel(serial_b),
                    f"Failed to enable {serial_b.decode()} for computer control",
                )
                time.sleep(0.25)
                return self_inner

            def __exit__(self_inner, exc_type, exc, tb):
                try:
                    service._dc.CC_StopPolling(serial_b)
                finally:
                    service._dc.CC_Close(serial_b)
                return False

        return _Session()

    def _kim_session(self, serial_b: bytes):
        service = self

        class _Session:
            def __enter__(self_inner):
                service._raise_on_error(
                    service._device_manager.TLI_BuildDeviceList(),
                    "Failed to refresh Kinesis device list",
                )
                service._raise_on_error(service._kim.KIM_Open(serial_b), f"Failed to open {serial_b.decode()}")
                service._kim.KIM_StartPolling(serial_b, 200)
                service._raise_on_error(
                    service._kim.KIM_Enable(serial_b),
                    f"Failed to enable {serial_b.decode()} for computer control",
                )
                time.sleep(0.25)
                return self_inner

            def __exit__(self_inner, exc_type, exc, tb):
                try:
                    service._kim.KIM_StopPolling(serial_b)
                finally:
                    service._kim.KIM_Close(serial_b)
                return False

        return _Session()
