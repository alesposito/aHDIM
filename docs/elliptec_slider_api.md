# Elliptec Slider Integration Reference

This note captures the Elliptec slider surface currently available in the HDIM app and the relevant public API exposed by the installed Thorlabs `Thorlabs.Elliptec.ELLO_DLL.dll`.

## Current App Surface

ELL sliders detected as `DeviceType == "Shutter"` are treated as ELL6-style diagnostic sliders.

The app currently exposes these slider capabilities:

- `refresh`
- `pass_through`
- `diagnostic`

The two named slider states are mapped through `config/device_roles.json` or `config/device_roles.example.json`:

- `pass_through` uses `pass_through_state`, defaulting to `backward`.
- `diagnostic` uses `diagnostic_state`, defaulting to `forward`.

Example role mapping:

```json
"DIA1": {
  "port": "COM7",
  "address": "1",
  "pass_through_state": "backward",
  "diagnostic_state": "forward"
}
```

Relevant implementation points:

- `src/ahdim/services/elliptec.py`: scans the Elliptec bus, builds `DeviceSnapshot` entries, and maps device types to capabilities.
- `src/ahdim/services/hardware.py`: dispatches Elliptec actions and translates named slider states into forward/backward motion.
- `src/ahdim/views/main_window.py`: shows `Pass Through` and `Diagnostic` buttons for Elliptec devices with the `diagnostic` capability.
- `config/device_roles.example.json`: documents the bench-level port/address/state mapping.

## Device Snapshot Fields

Each discovered Elliptec device is represented as a `DeviceSnapshot`.

Common fields:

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

Elliptec-specific `details` currently populated by the app:

- `port`
- `address`
- `device_type`
- `travel`
- `units`
- `position`

For a slider on `COM7`, address `1`, the generated `unique_id` is:

```text
elliptec:COM7:1
```

## App Wrapper Methods

`ElliptecService` currently exposes these methods:

- `scan(preferred_ports=None)`
- `home(port, address)`
- `jog(port, address, positive)`
- `forward(port, address)`
- `backward(port, address)`
- `move_relative(port, address, delta)`
- `move_absolute(port, address, position)`

The wrapper already contains hooks for relative and absolute movement. The current ELL6 slider capability table only exposes `refresh`, `pass_through`, and `diagnostic` to the GUI.

## App Action Dispatch

`HardwareService.execute(...)` supports these Elliptec actions:

- `home`
- `open`
- `close`
- `move_absolute`
- `pass_through`
- `diagnostic`
- `jog_negative`
- `jog_positive`
- `move_relative`

For ELL6 sliders, the advertised capabilities currently limit the visible GUI actions to:

- `refresh`
- `pass_through`
- `diagnostic`

## Device Type Capability Mapping

Current app mapping:

| Vendor device type | Friendly name | Capabilities |
| --- | --- | --- |
| `MotorizedIris15` | `ELL15 Motorized Iris` | `refresh`, `home`, `open`, `close`, `move_absolute` |
| `Shutter` | `ELL6 Slider` | `refresh`, `pass_through`, `diagnostic` |
| `Shutter4` | `ELL9 Slider` | `refresh`, `home`, `move_absolute` |
| `Shutter6` | `ELL12 Slider` | `refresh`, `home`, `move_absolute` |
| Other Elliptec device types | `Elliptec {device_type}` | `refresh`, `home`, `jog_negative`, `jog_positive`, `move_relative` |

## Vendor DLL Surface

The installed Thorlabs DLL exposes more than the app currently wraps. The following was reflected from:

```text
C:\Program Files\Thorlabs\Elliptec\Thorlabs.Elliptec.ELLO_DLL.dll
```

### `ELLDevice`

Properties:

- `Address`
- `AutoSave`
- `DeviceInfo`
- `DeviceStatus`
- `HomeOffset`
- `Item`
- `JogstepSize`
- `Position`

Methods:

- `FStopMove(fStop, focalLength)`
- `GetDeviceStatus()`
- `GetHomeOffset()`
- `GetJogstepSize()`
- `GetMotorInfo(motorID)`
- `GetPosition()`
- `Home(direction)`
- `Home(addresses, direction)`
- `IsDeviceBusy()`
- `IsValidAddress()`
- `JogBackward()`
- `JogBackward(addresses)`
- `JogBackwardStart()`
- `JogForward()`
- `JogForward(addresses)`
- `JogForwardStart()`
- `JogStop()`
- `MoveAbsolute(position)`
- `MoveAbsolute(addresses, position)`
- `MoveRelative(step)`
- `MoveRelative(addresses, step)`
- `MoveToPosition(position)`
- `MoveToPosition(addresses, position)`
- `NormalizePeriod(frequency)`
- `ResetPeriod()`
- `SaveUserData()`
- `ScanCurrentCurve(motorID)`
- `SearchPeriod(motorID, permanent)`
- `SendCleanAndOptimize()`
- `SendCleanMachine()`
- `SendStopCleaning()`
- `SetAddress(newAddress)`
- `SetHomeOffset(offset)`
- `SetJogstepSize(jogstepSize)`
- `SetPeriod(motorID, fwd, frequency, permanent, hardSaveFrequencey)`
- `SetToGroupAddress(addresses)`
- `TestCleaningState()`
- `TestThermalInitialized()`

### `ELLDevicePort`

Properties:

- `IsConnected`

Methods:

- `ClearResponses()`
- `ClearResponses(address)`
- `ClearResponses(addresses)`
- `Connect(portName)`
- `Disconnect()`
- `GetNextResponse()`
- `GetNextResponse(address)`
- `GetNextResponse(addresses)`
- `HasResponse()`
- `HasResponse(address)`
- `HasResponse(addresses)`
- `SendFreeString(text)`
- `SendString(address, command)`
- `SendStringB(address, command, b)`
- `SendStringI16(address, command, i)`
- `SendStringI32(address, command, i)`
- `WaitForResponse(address, response, timeout)`
- `WaitForResponse(address, responses, timeout)`
- `WaitForResponse(addresses, responses, timeout)`

### `ELLDevices`

Properties:

- `IsConnected`
- `MessageUpdates`
- `SelectedDevice`
- `ValidAddress`

Methods:

- `AddressedDevice(address)`
- `ClearDevices()`
- `Configure(deviceID)`
- `Connect()`
- `Disconnect()`
- `ReaddressDevice(oldAddress, newAddress)`
- `ScanAddresses(minDeviceAddress, maxDeviceAddress)`
- `SendFreeCommand(freeCommand)`
- `ValidAddresses(addresses)`

### `DeviceID`

Properties:

- `Address`
- `DeviceType`
- `FormatStr`
- `Imperial`
- `MotorCount`
- `PulsePerPosition`
- `Travel`
- `Units`

Methods:

- `Description()`
- `FormatPosition(position, showUnits, showSpace)`
- `FormatSpecificPosition(position, decimals, showUnits, showSpace)`
- `PulseToUnit(pulses)`
- `UnitToPulse(units)`

### `DeviceStatus`

Properties:

- `Status`

### `MotorInfo`

Properties:

- `Current`
- `FwdFreq`
- `IsValid`
- `LoopState`
- `MotorID`
- `MotorState`
- `RampDown`
- `RampUp`
- `RevFreq`

Methods:

- `Description()`

### `ELLBaseDevice`

Properties:

- `Address`
- `AutoSave`
- `DeviceInfo`
- `DeviceStatus`
- `Item`
- `ValidAddresses`

Methods:

- `Configure(deviceID, messageUpdater)`
- `GetDeviceStatus()`
- `GetMotorInfo(motorID)`
- `IsValidAddress()`
- `IsValidAddress(address)`
- `NormalizePeriod(frequency)`
- `ResetPeriod()`
- `SaveUserData()`
- `ScanCurrentCurve(motorID)`
- `SearchPeriod(motorID, permanent)`
- `SetAddress(newAddress)`
- `SetPeriod(motorID, fwd, frequency, permanent, hardSaveFrequencey)`

## Integration Notes

- If we want richer slider controls, the smallest app-level change is to add capabilities for `Shutter`, such as `home`, `jog_negative`, `jog_positive`, and possibly `move_relative`.
- If physical slider end states are best represented as fixed named states, keep `pass_through` and `diagnostic` as the user-facing commands and treat forward/backward as implementation details.
- If exact positions matter, use `GetPosition()` during refresh and add explicit `move_absolute` support for sliders after validating the ELL6 units/travel on the bench.
- Use `JogForwardStart()`, `JogBackwardStart()`, and `JogStop()` only if the GUI grows press-and-hold controls. The current wrapper uses one-shot `JogForward()` and `JogBackward()`.
