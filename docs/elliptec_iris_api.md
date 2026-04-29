# ELL15 Iris Integration Notes

This note captures the current IRIS integration surface in the HDIM alignment app and the relevant Thorlabs ELLO DLL members available for the ELL15 motorized iris.

## Current App Model

The app represents discovered hardware as `DeviceSnapshot` objects from `src/ahdim/models/devices.py`.

Available snapshot fields:

- `unique_id`
- `display_name`
- `family`
- `controller_model`
- `status`
- `serial`
- `role`
- `location`
- `connection`
- `details`
- `capabilities`
- `warnings`

For an Elliptec iris scan, `details` currently includes:

- `port`
- `address`
- `device_type`
- `travel`
- `units`
- `position`

For the ELL15, `device_type` is reported as:

```text
MotorizedIris15
```

The app assigns the first discovered `MotorizedIris15` to the role:

```text
IRIS
```

unless an explicit mapping is supplied in `config/device_roles.json`.

## Current App Capabilities

For `MotorizedIris15`, `ElliptecService._capabilities_for_type(...)` currently advertises:

- `refresh`
- `home`
- `open`
- `close`
- `move_absolute`

The hardware execution layer also has generic Elliptec action branches for:

- `jog_negative`
- `jog_positive`
- `move_relative`

These are implemented in `HardwareService.execute(...)`, but they are not currently advertised as iris capabilities.

## Current App Actions

The app-level Elliptec wrapper exposes:

- `scan(preferred_ports=None)`
- `home(port, address)`
- `jog(port, address, positive)`
- `forward(port, address)`
- `backward(port, address)`
- `move_relative(port, address, delta)`
- `move_absolute(port, address, position)`

For an iris device, `HardwareService.execute(...)` maps:

- `home` to `ElliptecService.home(...)`
- `open` to `move_absolute(..., configured_open_position)`
- `close` to `move_absolute(..., configured_closed_position)`
- `move_absolute` to `move_absolute(..., value)`
- `jog_negative` to `jog(..., positive=False)`
- `jog_positive` to `jog(..., positive=True)`
- `move_relative` to `move_relative(..., value)`

## Iris Position Mapping

Iris open and closed positions are read from the `elliptec_roles` section of `config/device_roles.json`.

Example:

```json
{
  "elliptec_roles": {
    "IRIS": {
      "port": "COM7",
      "address": "0",
      "closed_position": 0.0,
      "open_position": 5.0
    }
  }
}
```

Current behavior:

- `open_position` is used if configured.
- If `open_position` is missing, the app falls back to the device `travel` value from the scan.
- `closed_position` is used if configured.
- If `closed_position` is missing, the app falls back to `0.0`.

## Thorlabs ELLO DLL Surface

The installed DLL is:

```text
C:\Program Files\Thorlabs\Elliptec\Thorlabs.Elliptec.ELLO_DLL.dll
```

The DLL does not expose a separate Python/.NET class named `MotorizedIris15`. The scanned device reports `DeviceInfo.DeviceType == MotorizedIris15`, but the live object is the generic `ELLDevice` / `ELLBaseDevice` API.

## ELLDevice Properties

Useful public properties on `Thorlabs.Elliptec.ELLO_DLL.ELLDevice`:

- `Address`
- `AutoSave`
- `DeviceInfo`
- `DeviceStatus`
- `HomeOffset`
- `JogstepSize`
- `Position`
- `Item`

`Item` indexes motor information by motor ID.

## ELLDevice Methods

Useful public methods on `ELLDevice`:

- `GetPosition()`
- `MoveAbsolute(Decimal position)`
- `MoveRelative(Decimal step)`
- `MoveToPosition(Int32 position)`
- `Home(DeviceDirection direction)`
- `JogForward()`
- `JogBackward()`
- `JogForwardStart()`
- `JogBackwardStart()`
- `JogStop()`
- `GetDeviceStatus()`
- `IsDeviceBusy()`
- `IsValidAddress()`
- `GetHomeOffset()`
- `SetHomeOffset(Decimal offset)`
- `GetJogstepSize()`
- `SetJogstepSize(Decimal jogstepSize)`
- `GetMotorInfo(Char motorID)`
- `SaveUserData()`
- `SetAddress(Char newAddress)`
- `SetToGroupAddress(IEnumerable addresses)`
- `FStopMove(Decimal fStop, Decimal focalLength)`
- `ResetPeriod()`
- `SearchPeriod(Char motorID, Boolean permanent)`
- `SetPeriod(Char motorID, Boolean fwd, Decimal frequency, Boolean permanent, Boolean hardSaveFrequency)`
- `NormalizePeriod(Decimal frequency)`
- `ScanCurrentCurve(Char motorID)`
- `SendCleanAndOptimize()`
- `SendCleanMachine()`
- `SendStopCleaning()`
- `TestCleaningState()`
- `TestThermalInitialized()`

Several movement methods also expose overloads that accept a list of addresses for grouped operation.

## DeviceInfo Properties

Useful public properties on `DeviceID` / `DeviceInfo`:

- `Address`
- `DeviceType`
- `FormatStr`
- `Imperial`
- `MotorCount`
- `PulsePerPosition`
- `Travel`
- `Units`

Useful public methods:

- `Description()`
- `FormatPosition(Decimal position, Boolean showUnits, Boolean showSpace)`
- `FormatSpecificPosition(Decimal position, Int32 decimals, Boolean showUnits, Boolean showSpace)`
- `PulseToUnit(Decimal pulses)`
- `UnitToPulse(Decimal units)`

## Device Status

`DeviceStatus.Status` can report:

- `OK`
- `CommunicationError`
- `MechanicalTimeOut`
- `CommandError`
- `ValueOutOfRange`
- `ModuleIsolated`
- `ModuleOutOfIsolation`
- `InitializationError`
- `ThermalError`
- `Busy`
- `SensorError`
- `MotorError`
- `OutOfRangeError`
- `OverCurrentError`
- `GeneralError`

These should be surfaced in the app when tightening the IRIS integration, especially after motion commands.

## MotorInfo Properties

Useful public properties on `MotorInfo`:

- `Current`
- `FwdFreq`
- `IsValid`
- `LoopState`
- `MotorID`
- `MotorState`
- `RampDown`
- `RampUp`
- `RevFreq`

Useful public method:

- `Description()`

## Device Directions

`ELLBaseDevice.DeviceDirection` enum values:

- `Linear`
- `Clockwise`
- `AntiClockwise`

Important note: the current app wrapper calls `device.Home()` with no argument, but the DLL exposes `Home(DeviceDirection direction)`. This should be verified and corrected during the proper IRIS integration work.

## Recommended Integration Direction

The IRIS should be promoted from a generic Elliptec device with open/close actions into an iris-specific control surface that tracks and exposes:

- current `Position`
- `Travel`
- `Units`
- `DeviceStatus.Status`
- `HomeOffset`
- `JogstepSize`
- configured `open_position`
- configured `closed_position`

Motion should continue to use `MoveAbsolute(...)` for open, close, and aperture presets, while the scan and post-command refresh should read back `GetPosition()` and `GetDeviceStatus()` so the GUI reflects the real iris state.
