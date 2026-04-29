from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QObject, QThread, Signal, Slot

from ahdim.models.devices import AppSnapshot, DeviceFamily, DeviceSnapshot, DeviceState, OpticalStageStatus
from ahdim.services.hardware import HardwareService


class _DiscoveryWorker(QObject):
    completed = Signal(object)

    def __init__(self, hardware: HardwareService) -> None:
        super().__init__()
        self.hardware = hardware

    @Slot()
    def run(self) -> None:
        try:
            self.completed.emit((self.hardware.scan(), None))
        except Exception as exc:
            self.completed.emit(([], exc))


class AppController(QObject):
    snapshot_changed = Signal(object)
    selection_changed = Signal(object)
    log_changed = Signal(str)
    refresh_started = Signal()
    refresh_finished = Signal()

    def __init__(self, hardware: HardwareService) -> None:
        super().__init__()
        self.hardware = hardware
        self.snapshot = AppSnapshot(devices=[], optical_train=[])
        self.selected_device: DeviceSnapshot | None = None
        self._refresh_thread: QThread | None = None
        self._refresh_worker: _DiscoveryWorker | None = None

    def refresh(self) -> None:
        devices = self.hardware.scan()
        self._commit_devices(devices)

    def refresh_async(self) -> None:
        if self._refresh_thread is not None and self._refresh_thread.isRunning():
            self.log("Discovery refresh is already running.")
            return

        self._refresh_thread = QThread(self)
        self._refresh_worker = _DiscoveryWorker(self.hardware)
        self._refresh_worker.moveToThread(self._refresh_thread)

        self._refresh_thread.started.connect(self._refresh_worker.run)
        self._refresh_worker.completed.connect(self._finish_async_refresh)
        self._refresh_worker.completed.connect(self._refresh_thread.quit)
        self._refresh_worker.completed.connect(self._refresh_worker.deleteLater)
        self._refresh_thread.finished.connect(self._refresh_thread.deleteLater)
        self._refresh_thread.finished.connect(self._clear_async_refresh)

        self.refresh_started.emit()
        self.log("Discovery refresh started.")
        self._refresh_thread.start()

    def _commit_devices(self, devices: list[DeviceSnapshot]) -> None:
        optical_train = self._build_optical_train(devices)
        self.snapshot = AppSnapshot(devices=devices, optical_train=optical_train)
        self.snapshot_changed.emit(self.snapshot)
        if self.selected_device is not None:
            self.select_device(self.selected_device.unique_id)
        self.log(f"Discovery refreshed: {len(devices)} live device(s) found.")

    @Slot(object)
    def _finish_async_refresh(self, result: object) -> None:
        devices, error = result
        if error is not None:
            self.log(f"Discovery refresh failed: {error}")
        else:
            self._commit_devices(devices)
        self.refresh_finished.emit()

    @Slot()
    def _clear_async_refresh(self) -> None:
        self._refresh_thread = None
        self._refresh_worker = None

    def select_device(self, unique_id: str | None) -> None:
        self.selected_device = next((device for device in self.snapshot.devices if device.unique_id == unique_id), None)
        self.selection_changed.emit(self.selected_device)

    def execute_action(self, action: str, value: float | int | None = None, channel: int | None = None) -> None:
        if self.selected_device is None:
            raise ValueError("No device is selected.")
        kwargs = {}
        if value is not None:
            kwargs["value"] = value
        if channel is not None:
            kwargs["channel"] = channel
        kwargs["device_family"] = self.selected_device.family
        self.hardware.execute(self.selected_device.unique_id, action, **kwargs)
        self.log(f"Executed `{action}` on {self.selected_device.display_name}.")

    def log(self, message: str) -> None:
        self.log_changed.emit(message)

    def _build_optical_train(self, devices: list[DeviceSnapshot]) -> list[OpticalStageStatus]:
        counts = Counter(device.family for device in devices if device.status == DeviceState.ONLINE)
        role_index = {device.role.lower(): device for device in devices if device.role}

        def elliptec_state(name: str) -> tuple[DeviceState, str]:
            for role, device in role_index.items():
                if name.lower() in role:
                    return device.status, f"{device.display_name} mapped via role '{device.role}'"
            return DeviceState.OFFLINE, "No mapped Elliptec device detected"

        detector_summary = f"{counts[DeviceFamily.KDC]} KDC-class controller(s) online"
        detector_status = DeviceState.ONLINE if counts[DeviceFamily.KDC] >= 3 else DeviceState.PARTIAL if counts[DeviceFamily.KDC] else DeviceState.OFFLINE

        mirror_summary = f"{counts[DeviceFamily.KIM]} KIM-class controller(s) online"
        mirror_status = DeviceState.ONLINE if counts[DeviceFamily.KIM] else DeviceState.OFFLINE

        iris_status, iris_summary = elliptec_state("iris")
        dia1_status, dia1_summary = elliptec_state("dia1")
        dia2_status, dia2_summary = elliptec_state("dia2")
        dia3_status, dia3_summary = elliptec_state("dia3")

        return [
            OpticalStageStatus(
                key="mirrors",
                label="M1 / M2",
                description="KIM101 controller for the two alignment mirrors and four degrees of freedom.",
                status=mirror_status,
                summary=mirror_summary,
            ),
            OpticalStageStatus(
                key="iris",
                label="IRIS",
                description="ELL15 motorized iris between the two mirrors.",
                status=iris_status,
                summary=iris_summary,
            ),
            OpticalStageStatus(
                key="dia1",
                label="DIA1 / CAM1",
                description="ELL6B diagnostic branch before the polarization optics.",
                status=dia1_status,
                summary=dia1_summary,
            ),
            OpticalStageStatus(
                key="retarder",
                label="Rhomb Retarder",
                description="Fresnel rhomb half-wave retarder on a K10CR2 rotation stage.",
                status=DeviceState.OFFLINE,
                summary="No K10CR2-class controller detected in the current USB scan.",
            ),
            OpticalStageStatus(
                key="relay",
                label="Relay Optics",
                description="Beam displacer, direct-vision prism, lens, and knife-edge relay.",
                status=DeviceState.PARTIAL,
                summary="Passive optics, represented for orientation only.",
            ),
            OpticalStageStatus(
                key="dia2",
                label="DIA2",
                description="Diagnostic branch on detector path A.",
                status=dia2_status,
                summary=dia2_summary,
            ),
            OpticalStageStatus(
                key="dia3",
                label="DIA3",
                description="Diagnostic branch on detector path B.",
                status=dia3_status,
                summary=dia3_summary,
            ),
            OpticalStageStatus(
                key="detectors",
                label="Detector Seat",
                description="Three KDC101 linear axes for focus, centering, and detector-to-detector offset.",
                status=detector_status,
                summary=detector_summary,
            ),
        ]
