# KIM101 Four-Piezo Integration Notes

This document summarizes the current application integration surface for the
Thorlabs KIM101 KCube Inertial Motor Controller and the wider Kinesis C API
surface available from the installed Kinesis header:

`C:\Program Files\Thorlabs\Kinesis\Thorlabs.MotionControl.KCube.InertialMotor.h`

The KIM101 is treated as one USB/Kinesis controller with four independently
addressable channels. In the optical system, those four channels map naturally
to the four piezo-driven degrees of freedom.

## Current Application Surface

The current Python wrapper lives in:

`src/ahdim/services/kinesis.py`

The KIM101 is represented as a `DeviceSnapshot` with:

- `unique_id`: `kinesis:<serial>`
- `display_name`: `KCube Inertial Motor Controller`
- `family`: `DeviceFamily.KIM`
- `controller_model`: `KCube Inertial Motor Controller`
- `status`: `DeviceState.ONLINE`
- `serial`: Kinesis serial number
- `connection`: `USB / Kinesis`
- `details.channels`: per-channel state for channels 1 through 4
- `capabilities`: currently exposed command names

Per-channel snapshot details currently include:

- `position_counts`: current KIM position in device counts
- `status_bits`: raw Kinesis status bits as a hex string

Current app-level KIM capabilities are:

- `refresh`
- `home_channel`
- `jog_negative_channel`
- `jog_positive_channel`
- `move_relative_counts`

The UI exposes a channel selector for channels `1`, `2`, `3`, and `4`, and a
relative move input in counts.

## Current Wrapped Methods

The current `KinesisService` wraps these KIM operations:

- `scan()`: discovers Kinesis devices and creates KIM snapshots when type ID 97
  is found.
- `home_kim(serial, channel)`: opens a KIM session, enables the selected channel,
  and calls `KIM_Home`.
- `jog_kim(serial, channel, direction)`: opens a KIM session, enables the
  selected channel, and calls `KIM_MoveJog`.
- `move_relative_kim(serial, channel, counts)`: opens a KIM session, enables the
  selected channel, and calls `KIM_MoveRelative`.

The current session lifecycle is:

1. Build/refresh the Kinesis device list.
2. Open the KIM device by serial number.
3. Start polling at 200 ms.
4. Enable computer control with `KIM_Enable`.
5. Enable the selected channel with `KIM_EnableChannel`.
6. Execute the command or read state.
7. Stop polling.
8. Close the KIM device.

## Current DLL Bindings

The current code binds the following KIM C API functions:

- `KIM_Open`
- `KIM_Close`
- `KIM_Enable`
- `KIM_EnableChannel`
- `KIM_StartPolling`
- `KIM_StopPolling`
- `KIM_RequestStatus`
- `KIM_GetCurrentPosition`
- `KIM_GetStatusBits`
- `KIM_Home`
- `KIM_MoveJog`
- `KIM_MoveRelative`

The KIM channel values are:

- `Channel1 = 1`
- `Channel2 = 2`
- `Channel3 = 3`
- `Channel4 = 4`

The jog direction values used by the application are:

- `Forward = 1`
- `Reverse = 2`

## Wider Kinesis KIM101 API Surface

The installed Kinesis DLL exposes a much larger KIM101 API than the application
currently wraps. The following groups are available for future integration.

## Connection And Device Control

- `KIM_Open(serialNumber)`
- `KIM_Close(serialNumber)`
- `KIM_CheckConnection(serialNumber)`
- `KIM_Identify(serialNumber)`
- `KIM_Enable(serialNumber)`
- `KIM_Disable(serialNumber)`
- `KIM_EnableChannel(serialNumber, channel)`
- `KIM_DisableChannel(serialNumber, channel)`
- `KIM_Reset(serialNumber)`
- `KIM_Disconnect(serialNumber)`
- `KIM_LoadSettings(serialNumber)`
- `KIM_LoadNamedSettings(serialNumber, settingsName)`
- `KIM_PersistSettings(serialNumber)`

## Motion Commands

- `KIM_Home(serialNumber, channel)`
- `KIM_MoveRelative(serialNumber, channel, stepSize)`
- `KIM_MoveAbsolute(serialNumber, channel, position)`
- `KIM_MoveJog(serialNumber, channel, jogDirection)`
- `KIM_MoveStop(serialNumber, channel)`
- `KIM_ZeroPosition(serialNumber, channel)`
- `KIM_SetPosition(serialNumber, channel, position)`

For a robust four-piezo integration, `KIM_MoveStop` and `KIM_ZeroPosition` are
important additions to the current wrapper.

## Status And Readback

- `KIM_RequestStatus(serialNumber)`
- `KIM_RequestStatusBits(serialNumber)`
- `KIM_RequestCurrentPosition(serialNumber, channel)`
- `KIM_GetCurrentPosition(serialNumber, channel)`
- `KIM_GetStatusBits(serialNumber, channel)`
- `KIM_GetNextMessage(serialNumber, messageType, messageID, messageData)`
- `KIM_WaitForMessage(serialNumber, messageType, messageID, messageData)`
- `KIM_MessageQueueSize(serialNumber)`
- `KIM_ClearMessageQueue(serialNumber)`

Current snapshots only expose `position_counts` and `status_bits`. Additional
status decoding would make the UI safer and more readable.

## Hardware And Version Properties

- `KIM_GetHardwareInfo(...)`
- `KIM_GetHardwareInfoBlock(serialNumber, hardwareInfo)`
- `KIM_GetFirmwareVersion(serialNumber)`
- `KIM_GetSoftwareVersion(serialNumber)`

Useful hardware information includes:

- model number
- number of channels
- firmware version
- hardware version
- modification state
- device notes

## Front Panel And User Interface

- `KIM_CanDeviceLockFrontPanel(serialNumber)`
- `KIM_GetFrontPanelLocked(serialNumber)`
- `KIM_RequestFrontPanelLocked(serialNumber)`
- `KIM_SetFrontPanelLock(serialNumber, locked)`
- `KIM_GetLEDBrightness(serialNumber)`
- `KIM_SetLEDBrightness(serialNumber, brightness)`

Front panel locking may be useful when the application should have exclusive
control during alignment or automated sequences.

## Stage Type

- `KIM_SupportsStageType(serialNumber)`
- `KIM_GetStageType(serialNumber)`
- `KIM_SetStageType(serialNumber, stageType)`
- `KIM_RequestStageType(serialNumber)`

Available stage types include:

- `Undefined_stage = 0`
- `PIA_stage = 1`
- `PDR_Stage = 2`

## Drive Operation Parameters

Drive operation parameters are per channel.

Functions:

- `KIM_RequestDriveOPParameters(serialNumber, channel)`
- `KIM_GetDriveOPParameters(serialNumber, channel, maxVoltage, stepRate, stepAcceleration)`
- `KIM_SetDriveOPParameters(serialNumber, channel, maxVoltage, stepRate, stepAcceleration)`
- `KIM_GetDriveOPParametersStruct(serialNumber, channel, driveOPParameters)`
- `KIM_SetDriveOPParametersStruct(serialNumber, channel, driveOPParameters)`

Fields:

- `maxVoltage`
- `stepRate`
- `stepAcceleration`

These are central to proper piezo behavior because they define how aggressively
each channel is driven.

## Jog Parameters

Jog parameters are per channel.

Functions:

- `KIM_RequestJogParameters(serialNumber, channel)`
- `KIM_GetJogParameters(serialNumber, channel, jogMode, jogStepSizeFwd, jogStepSizeRev, jogStepRate, jogStepAcceleration)`
- `KIM_SetJogParameters(serialNumber, channel, jogMode, jogStepSizeFwd, jogStepSizeRev, jogStepRate, jogStepAcceleration)`
- `KIM_GetJogParametersStruct(serialNumber, channel, jogParameters)`
- `KIM_SetJogParametersStruct(serialNumber, channel, jogParameters)`

Fields:

- `jogMode`
- `jogStepSizeFwd`
- `jogStepSizeRev`
- `jogStepRate`
- `jogStepAcceleration`

Jog modes:

- `JogContinuous = 1`
- `JogStep = 2`

## Home Parameters

Home parameters are per channel.

Functions:

- `KIM_RequestHomeParameters(serialNumber, channel)`
- `KIM_GetHomeParameters(serialNumber, channel, homeDirection, homeLimitSwitch, homeStepRate, homeOffset)`
- `KIM_SetHomeParameters(serialNumber, channel, homeDirection, homeLimitSwitch, homeStepRate, homeOffset)`
- `KIM_GetHomeParametersStruct(serialNumber, channel, homeParameters)`
- `KIM_SetHomeParametersStruct(serialNumber, channel, homeParameters)`

Fields:

- `homeDirection`
- `homeLimitSwitch`
- `homeStepRate`
- `homeOffset`

Travel directions:

- `Forward = 1`
- `Reverse = 2`

## Limit Switch Parameters

Limit switch parameters are per channel.

Functions:

- `KIM_RequestLimitSwitchParameters(serialNumber, channel)`
- `KIM_GetLimitSwitchParameters(serialNumber, channel, forwardLimit, reverseLimit, stageID)`
- `KIM_SetLimitSwitchParameters(serialNumber, channel, forwardLimit, reverseLimit, stageID)`
- `KIM_GetLimitSwitchParametersStruct(serialNumber, channel, limitSwitchParameters)`
- `KIM_SetLimitSwitchParametersStruct(serialNumber, channel, limitSwitchParameters)`

Limit switch modes:

- `Ignore = 1`
- `SwitchMakes = 2`
- `SwitchBreaks = 3`
- `SwitchMakes_HomeOnly = 4`
- `SwitchBreaks_HomeOnly = 5`

## Absolute And Relative Move Parameters

The API has separate parameter storage for relative and absolute moves.

Relative move:

- `KIM_RequestRelativeMoveParameter(serialNumber, channel)`
- `KIM_GetRelativeMoveParameter(serialNumber, channel, relativeMoveStep)`
- `KIM_SetRelativeMoveParameter(serialNumber, channel, relativeMove)`

Absolute move:

- `KIM_RequestAbsoluteMoveParameters(serialNumber, channel)`
- `KIM_GetAbsoluteMoveParameters(serialNumber, channel, absoluteMove)`
- `KIM_SetAbsoluteMoveParameters(serialNumber, channel, absoluteMove)`

The app currently passes relative move counts directly to `KIM_MoveRelative`
instead of using the stored relative move parameter.

## Feedback Signal Parameters

Feedback signal parameters are per channel.

Functions:

- `KIM_RequestFeedbackSigParameters(serialNumber, channel)`
- `KIM_GetFeedbackSigParameters(serialNumber, channel, feedbackSignalMode, encoderConst)`
- `KIM_SetFeedbackSigParameters(serialNumber, channel, feedbackSignalMode, encoderConst)`
- `KIM_GetFeedbackSigParametersStruct(serialNumber, channel, fbSigParameters)`
- `KIM_SetFeedbackSigParametersStruct(serialNumber, channel, fbSigParameters)`

Feedback modes:

- `FB_LimitSwitch = 1`
- `FB_Encoder = 2`

Fields:

- `feedbackSignalMode`
- `encoderConst`

## Trigger IO

Trigger IO is device-level, with channels selected for trigger routing.

Functions:

- `KIM_RequestTrigIOParameters(serialNumber)`
- `KIM_GetTrigIOParameters(serialNumber, trig1Mode, trig1Polarity, trigChannel1, trig2Mode, trig2Polarity, trigChannel2)`
- `KIM_SetTrigIOParameters(serialNumber, trig1Mode, trig1Polarity, trigChannel1, trig2Mode, trig2Polarity, trigChannel2)`
- `KIM_GetTrigIOParametersStruct(serialNumber, trigIOParameters)`
- `KIM_SetTrigIOParametersStruct(serialNumber, trigIOParameters)`

Trigger modes include:

- `Trig_Disabled = 0`
- `Trig_In_GPI = 1`
- `Trig_InRelativeMove = 2`
- `Trig_InAbsoluteMove = 3`
- `Trig_InResetCount = 4`
- `Trig_Out_GP0 = 10`
- `Trig_Out_InMotion = 11`
- `Trig_Out_AtMaxVelocity = 12`
- `Trig_Out_PosStepFwd = 13`
- `Trig_Out_PosStepRev = 14`
- `Trig_Out_PosStepBoth = 15`
- `Trig_Out_AtFwdLimit = 16`
- `Trig_Out_AtRevLimit = 17`
- `Trig_Out_AtEitherLimit = 18`

Trigger polarities:

- `Trig_High = 1`
- `Trig_Low = 2`

## Trigger Position And Pulse Parameters

Trigger position/pulse parameters are per channel.

Functions:

- `KIM_RequestTrigParamsParameters(serialNumber, channel)`
- `KIM_GetTrigParamsParameters(serialNumber, channel, startPosFwd, intervalFwd, numberOfPulsesFwd, startPosRev, intervalRev, numberOfPulsesRev, pulseWidth, numberOfCycles)`
- `KIM_SetTrigParamsParameters(serialNumber, channel, trigParameters, startPosFwd, intervalFwd, numberOfPulsesFwd, startPosRev, intervalRev, numberOfPulsesRev, pulseWidth, numberOfCycles)`
- `KIM_GetTrigParamsParametersStruct(serialNumber, channel, trigParameters)`
- `KIM_SetTrigParamsParametersStruct(serialNumber, channel, trigParameters)`

Fields:

- `startPosFwd`
- `intervalFwd`
- `numberOfPulsesFwd`
- `startPosRev`
- `intervalRev`
- `numberOfPulsesRev`
- `pulseWidth`
- `numberOfCycles`

## MMI And Joystick Parameters

Device-level MMI functions:

- `KIM_GetMMIDeviceParameters(...)`
- `KIM_SetMMIDeviceParameters(...)`
- `KIM_GetMMIDeviceParametersStruct(...)`
- `KIM_SetMMIDeviceParametersStruct(...)`

Channel-level MMI functions:

- `KIM_GetMMIChannelParameters(serialNumber, channel, presetPos1, presetPos2)`
- `KIM_SetMMIChannelParameters(serialNumber, channel, presetPos1, presetPos2)`
- `KIM_GetMMIChannelParametersStruct(serialNumber, channel, mmiParameters)`
- `KIM_SetMMIChannelParametersStruct(serialNumber, channel, mmiParameters)`
- `KIM_RequestMMIParameters(serialNumber, channel)`

Joystick modes:

- `JS_Velocity = 1`
- `JS_Jog = 2`
- `JS_GotoPosition = 3`

Direction sense:

- `Dir_Disabled = 0`
- `Dir_Forward = 1`
- `Dir_Reverse = 2`

MMI fields include:

- `joystickMode`
- `maxStepRate`
- `directionSense`
- `displayIntensity`
- `presetPos1`
- `presetPos2`

## Dual Channel Mode

- `KIM_SupportsDualChannelMode(serialNumber)`
- `KIM_IsDualChannelMode(serialNumber)`
- `KIM_SetDualChannelMode(serialNumber, enableDualChannel)`

This should be understood carefully before use because the current application
assumes four independently selectable channels.

## Polling And Last Message Timer

- `KIM_StartPolling(serialNumber, milliseconds)`
- `KIM_PollingDuration(serialNumber)`
- `KIM_StopPolling(serialNumber)`
- `KIM_TimeSinceLastMsgReceived(serialNumber, lastUpdateTimeMS)`
- `KIM_EnableLastMsgTimer(serialNumber, enable, lastMsgTimeout)`
- `KIM_HasLastMsgTimerOverrun(serialNumber)`
- `KIM_RequestSettings(serialNumber)`

The current wrapper starts polling at 200 ms inside each temporary KIM session.
For richer live control, keeping a longer-lived session may avoid repeated open
and close cycles.

## Recommended Next Integration Steps

For a proper four-piezo implementation, the next wrapper additions should be:

1. Add `KIM_MoveStop` so every channel has an immediate stop command.
2. Add `KIM_ZeroPosition` so each piezo channel can reset its displayed count.
3. Add `KIM_MoveAbsolute` for target-count moves.
4. Add get/set wrappers for drive operation parameters.
5. Add get/set wrappers for jog parameters.
6. Expand channel snapshots with drive, jog, and decoded status information.
7. Represent the four channels as named logical axes in configuration, rather
   than only as raw channel numbers.
8. Add guardrails for maximum move counts, voltage, step rate, and acceleration.

The most useful high-level application model would be:

- one physical KIM101 controller device
- four logical piezo channel objects
- each channel exposes position, status, stop, zero, home, jog, relative move,
  absolute move, and tunable motion parameters

