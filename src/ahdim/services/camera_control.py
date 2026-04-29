from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal


_DLL_DIRECTORY_HANDLES: list[Any] = []


@dataclass(slots=True)
class CameraRuntimeSettings:
    exposure_time_us: int = 11000
    gain: int = 0
    black_level: int = 0
    frame_rate_control_enabled: bool = False
    frame_rate_fps: float = 10.0
    image_poll_timeout_ms: int = 20
    frames_to_buffer: int = 3


def configure_thorcam_path(install_dir: str | Path | None = None) -> Path:
    thorcam = Path(install_dir or r"C:\Program Files\Thorlabs\Scientific Imaging\ThorCam")
    if not thorcam.exists():
        raise RuntimeError(f"ThorCam install not found at {thorcam}")
    if hasattr(os, "add_dll_directory"):
        _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(str(thorcam)))
    os.environ["PATH"] = str(thorcam) + os.pathsep + os.environ.get("PATH", "")
    return thorcam


def discover_cameras(install_dir: str | Path | None = None) -> list[str]:
    configure_thorcam_path(install_dir)
    from thorlabs_tsi_sdk.tl_camera import TLCameraSDK

    with TLCameraSDK() as sdk:
        return list(sdk.discover_available_cameras())


class CameraPollingSession(QObject):
    frame_ready = Signal(object)
    properties_ready = Signal(object)
    status_changed = Signal(str)
    error = Signal(str)
    finished = Signal()

    def __init__(
        self,
        serial: str,
        settings: CameraRuntimeSettings,
        install_dir: str | Path | None = None,
    ) -> None:
        super().__init__()
        self.serial = serial
        self.install_dir = install_dir
        self._settings = settings
        self._sdk: Any | None = None
        self._camera: Any | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._poll)
        self._frame_counter = 0
        self._stats_started = time.monotonic()
        self._TLCameraSDK: Any | None = None
        self._OPERATION_MODE: Any | None = None

    def open(self) -> None:
        if self._camera is not None:
            return
        configure_thorcam_path(self.install_dir)
        from thorlabs_tsi_sdk.tl_camera import OPERATION_MODE, TLCameraSDK

        self._TLCameraSDK = TLCameraSDK
        self._OPERATION_MODE = OPERATION_MODE
        self._sdk = TLCameraSDK()
        serials = list(self._sdk.discover_available_cameras())
        if not serials:
            raise RuntimeError("No Thorlabs cameras were discovered.")
        if not self.serial:
            self.serial = serials[0]
        if self.serial not in serials:
            raise RuntimeError(f"Camera {self.serial} was not discovered. Available cameras: {', '.join(serials)}")
        self._camera = self._sdk.open_camera(self.serial)
        self._emit_properties()
        self.status_changed.emit(f"Camera {self.serial} opened")

    def start(self) -> None:
        try:
            self.open()
            self._apply_settings(armed=False)
            self._camera.operation_mode = self._OPERATION_MODE.SOFTWARE_TRIGGERED
            self._camera.frames_per_trigger_zero_for_unlimited = 0
            self._camera.arm(max(1, self._settings.frames_to_buffer))
            self._camera.issue_software_trigger()
            self._frame_counter = 0
            self._stats_started = time.monotonic()
            self._timer.start()
            self.status_changed.emit(f"Camera {self.serial} running")
        except Exception as exc:
            self._cleanup()
            self.error.emit(str(exc))
            self.finished.emit()

    def update_settings(self, settings: CameraRuntimeSettings) -> None:
        self._settings = settings
        if self._camera is not None:
            self._apply_settings(armed=True)

    def stop(self) -> None:
        self._timer.stop()
        if self._camera is not None:
            try:
                if self._safe_get(self._camera, "is_armed", False):
                    self._camera.disarm()
            except Exception:
                pass
        self.status_changed.emit(f"Camera {self.serial} stopped")
        self.finished.emit()

    def close(self) -> None:
        self._timer.stop()
        self._cleanup()

    def wait(self, timeout_ms: int | None = None) -> bool:
        return True

    def _poll(self) -> None:
        if self._camera is None:
            return
        try:
            frame = self._camera.get_pending_frame_or_null()
        except Exception as exc:
            self.error.emit(str(exc))
            self.stop()
            return
        if frame is None:
            return
        image = np.copy(frame.image_buffer)
        self.frame_ready.emit(
            {
                "image": image,
                "frame_count": frame.frame_count,
                "timestamp_ns": frame.time_stamp_relative_ns_or_null,
                "bit_depth": self._safe_get(self._camera, "bit_depth", 16),
            }
        )
        self._frame_counter += 1
        elapsed = time.monotonic() - self._stats_started
        if elapsed >= 1.0:
            self.status_changed.emit(f"Camera {self.serial} running at {self._frame_counter / elapsed:.1f} fps")
            self._frame_counter = 0
            self._stats_started = time.monotonic()

    def _apply_settings(self, armed: bool) -> None:
        if self._camera is None:
            return
        self._set_if_supported(self._camera, "image_poll_timeout_ms", self._settings.image_poll_timeout_ms)
        self._set_if_supported(self._camera, "exposure_time_us", self._settings.exposure_time_us)
        self._set_if_supported(self._camera, "gain", self._settings.gain)
        self._set_if_supported(self._camera, "black_level", self._settings.black_level)
        self._set_if_supported(
            self._camera,
            "is_frame_rate_control_enabled",
            self._settings.frame_rate_control_enabled,
        )
        if self._settings.frame_rate_control_enabled:
            self._set_if_supported(self._camera, "frame_rate_control_value", self._settings.frame_rate_fps)
        if not armed:
            self._set_if_supported(self._camera, "frames_per_trigger_zero_for_unlimited", 0)

    def _emit_properties(self) -> None:
        if self._camera is None:
            return
        names = [
            "model",
            "name",
            "serial_number",
            "firmware_version",
            "sensor_width_pixels",
            "sensor_height_pixels",
            "image_width_pixels",
            "image_height_pixels",
            "bit_depth",
            "exposure_time_us",
            "exposure_time_range_us",
            "gain",
            "gain_range",
            "black_level",
            "black_level_range",
            "frame_rate_control_value",
            "frame_rate_control_value_range",
            "is_frame_rate_control_enabled",
            "is_led_supported",
            "is_led_on",
        ]
        self.properties_ready.emit({name: self._safe_get(self._camera, name) for name in names})

    def _cleanup(self) -> None:
        camera = self._camera
        sdk = self._sdk
        self._camera = None
        self._sdk = None
        if camera is not None:
            try:
                if self._safe_get(camera, "is_armed", False):
                    camera.disarm()
            except Exception:
                pass
            try:
                camera.dispose()
            except Exception:
                pass
        if sdk is not None:
            try:
                sdk.dispose()
            except Exception:
                pass

    @staticmethod
    def _safe_get(camera: Any, name: str, default: Any | None = None) -> Any:
        try:
            return getattr(camera, name)
        except Exception:
            return default

    @staticmethod
    def _set_if_supported(camera: Any, name: str, value: Any) -> None:
        try:
            setattr(camera, name, value)
        except Exception:
            return


class CameraCaptureThread(QObject):
    frame_ready = Signal(object)
    properties_ready = Signal(object)
    status_changed = Signal(str)
    error = Signal(str)
    finished = Signal()

    def __init__(
        self,
        serial: str,
        settings: CameraRuntimeSettings,
        install_dir: str | Path | None = None,
    ) -> None:
        super().__init__()
        self.serial = serial
        self.install_dir = install_dir
        self._settings = settings
        self._settings_lock = threading.Lock()
        self._stop_requested = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_requested.clear()
        self._thread = threading.Thread(target=self.run, name=f"CameraCapture-{self.serial}", daemon=True)
        self._thread.start()

    def update_settings(self, settings: CameraRuntimeSettings) -> None:
        with self._settings_lock:
            self._settings = settings

    def stop(self) -> None:
        self._stop_requested.set()

    def wait(self, timeout_ms: int | None = None) -> bool:
        if self._thread is None:
            return True
        timeout = None if timeout_ms is None else timeout_ms / 1000.0
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def run(self) -> None:
        try:
            configure_thorcam_path(self.install_dir)
            from thorlabs_tsi_sdk.tl_camera import OPERATION_MODE, TLCameraSDK
        except Exception as exc:
            self.error.emit(str(exc))
            self.finished.emit()
            return

        frame_counter = 0
        stats_started = time.monotonic()
        try:
            with TLCameraSDK() as sdk:
                with self._open_camera_with_retry(sdk) as camera:
                    self._emit_properties(camera)
                    self._apply_settings(camera, armed=False)
                    camera.operation_mode = OPERATION_MODE.SOFTWARE_TRIGGERED
                    camera.frames_per_trigger_zero_for_unlimited = 0
                    camera.arm(max(1, self._snapshot_settings().frames_to_buffer))
                    camera.issue_software_trigger()
                    self.status_changed.emit(f"Camera {self.serial} running")

                    while not self._stop_requested.is_set():
                        self._apply_settings(camera, armed=True)
                        frame = camera.get_pending_frame_or_null()
                        if frame is None:
                            continue
                        image = np.copy(frame.image_buffer)
                        self.frame_ready.emit(
                            {
                                "image": image,
                                "frame_count": frame.frame_count,
                                "timestamp_ns": frame.time_stamp_relative_ns_or_null,
                                "bit_depth": self._safe_get(camera, "bit_depth", 16),
                            }
                        )
                        frame_counter += 1
                        elapsed = time.monotonic() - stats_started
                        if elapsed >= 1.0:
                            self.status_changed.emit(
                                f"Camera {self.serial} running at {frame_counter / elapsed:.1f} fps"
                            )
                            frame_counter = 0
                            stats_started = time.monotonic()

                    try:
                        camera.disarm()
                    finally:
                        self.status_changed.emit(f"Camera {self.serial} stopped")
        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            self.finished.emit()

    def _open_camera_with_retry(self, sdk: Any) -> Any:
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                return sdk.open_camera(self.serial)
            except Exception as exc:
                last_error = exc
                self.status_changed.emit(f"Camera {self.serial} open failed, retry {attempt}/3...")
                time.sleep(0.75)
        raise RuntimeError(
            f"Could not open camera {self.serial}. Close ThorCam or any other live-view window and retry. "
            f"Last SDK error: {last_error}"
        )

    def _snapshot_settings(self) -> CameraRuntimeSettings:
        with self._settings_lock:
            return CameraRuntimeSettings(
                exposure_time_us=self._settings.exposure_time_us,
                gain=self._settings.gain,
                black_level=self._settings.black_level,
                frame_rate_control_enabled=self._settings.frame_rate_control_enabled,
                frame_rate_fps=self._settings.frame_rate_fps,
                image_poll_timeout_ms=self._settings.image_poll_timeout_ms,
                frames_to_buffer=self._settings.frames_to_buffer,
            )

    def _apply_settings(self, camera: Any, armed: bool) -> None:
        settings = self._snapshot_settings()
        self._set_if_supported(camera, "image_poll_timeout_ms", settings.image_poll_timeout_ms)
        self._set_if_supported(camera, "exposure_time_us", settings.exposure_time_us)
        self._set_if_supported(camera, "gain", settings.gain)
        self._set_if_supported(camera, "black_level", settings.black_level)
        self._set_if_supported(camera, "is_frame_rate_control_enabled", settings.frame_rate_control_enabled)
        if settings.frame_rate_control_enabled:
            self._set_if_supported(camera, "frame_rate_control_value", settings.frame_rate_fps)
        if not armed:
            self._set_if_supported(camera, "frames_per_trigger_zero_for_unlimited", 0)

    def _emit_properties(self, camera: Any) -> None:
        names = [
            "model",
            "name",
            "serial_number",
            "firmware_version",
            "sensor_width_pixels",
            "sensor_height_pixels",
            "image_width_pixels",
            "image_height_pixels",
            "bit_depth",
            "exposure_time_us",
            "exposure_time_range_us",
            "gain",
            "gain_range",
            "black_level",
            "black_level_range",
            "frame_rate_control_value",
            "frame_rate_control_value_range",
            "is_frame_rate_control_enabled",
            "is_led_supported",
            "is_led_on",
        ]
        self.properties_ready.emit({name: self._safe_get(camera, name) for name in names})

    @staticmethod
    def _safe_get(camera: Any, name: str, default: Any | None = None) -> Any:
        try:
            return getattr(camera, name)
        except Exception:
            return default

    @staticmethod
    def _set_if_supported(camera: Any, name: str, value: Any) -> None:
        try:
            setattr(camera, name, value)
        except Exception:
            return
