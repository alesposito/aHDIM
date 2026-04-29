from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class DeviceFamily(str, Enum):
    KDC = "kdc"
    KIM = "kim"
    ELLIPTEC = "elliptec"
    CAMERA = "camera"
    EXPECTED = "expected"


class DeviceState(str, Enum):
    ONLINE = "online"
    PARTIAL = "partial"
    OFFLINE = "offline"
    ERROR = "error"


@dataclass(slots=True)
class DeviceSnapshot:
    unique_id: str
    display_name: str
    family: DeviceFamily
    controller_model: str
    status: DeviceState
    serial: str | None = None
    role: str | None = None
    location: str | None = None
    connection: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    capabilities: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class OpticalStageStatus:
    key: str
    label: str
    description: str
    status: DeviceState
    summary: str


@dataclass(slots=True)
class AppSnapshot:
    devices: list[DeviceSnapshot]
    optical_train: list[OpticalStageStatus]
    generated_at: datetime = field(default_factory=datetime.now)

