from __future__ import annotations

from dataclasses import dataclass, field

from ahdim.models.devices import DeviceState


@dataclass(frozen=True, slots=True)
class ExpectedDevice:
    key: str
    label: str
    expected_family: str
    description: str
    channels: list[int] = field(default_factory=list)
    role: str | None = None
    identify_action: str | None = None


@dataclass(slots=True)
class ConfigurationRow:
    expected: ExpectedDevice
    unique_id: str | None
    connection: str
    status: DeviceState
    status_text: str
    warnings: list[str] = field(default_factory=list)

