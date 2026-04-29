# Thorlabs Camera API Notes

This note captures the camera-control surface available to aHDIM through the installed Thorlabs Scientific Imaging / ThorCam stack.

## Local Sources Checked

- Python SDK package: `C:\Program Files\Python311\Lib\site-packages\thorlabs_tsi_sdk`
- Camera SDK native DLL folder: `C:\Program Files\Thorlabs\Scientific Imaging\ThorCam`
- Python toolkit bundle: `C:\Program Files\Thorlabs\Scientific Imaging\Scientific Camera Support\Scientific_Camera_Interfaces.zip`
- Installed Python reference: `C:\Program Files\Thorlabs\Scientific Imaging\Documentation\Scientific Camera Documents\Thorlabs_Camera_Python_API_Reference.pdf`
- Installed Python reference CHM: `C:\Program Files\Thorlabs\Scientific Imaging\Documentation\Scientific Camera Documents\Thorlabs_Camera_Python_API_Reference.chm`
- Installed camera user guide for the attached model family: `C:\Program Files\Thorlabs\Scientific Imaging\Documentation\Scientific Camera Documents\CS165_Series_Camera_User_Guide.pdf`
- Other related installed references: C API, DotNET/LabVIEW/MATLAB API, LabVIEW guide, MATLAB guide, color-processing API, mono-to-color API, and polarization API PDFs/CHMs in the same documentation folder.

## Installed Python Modules

- `thorlabs_tsi_sdk.tl_camera`
- `thorlabs_tsi_sdk.tl_camera_enums`
- `thorlabs_tsi_sdk.tl_color_enums`
- `thorlabs_tsi_sdk.tl_mono_to_color_enums`
- `thorlabs_tsi_sdk.tl_mono_to_color_processor`
- `thorlabs_tsi_sdk.tl_polarization_enums`
- `thorlabs_tsi_sdk.tl_polarization_processor`

The SDK requires the ThorCam native DLL directory on the DLL search path before importing/creating a camera SDK object.

```python
import os
from pathlib import Path

thorcam = Path(r"C:\Program Files\Thorlabs\Scientific Imaging\ThorCam")
os.add_dll_directory(str(thorcam))
os.environ["PATH"] = str(thorcam) + os.pathsep + os.environ.get("PATH", "")
```

## Basic Discovery And Acquisition Workflow

```python
from thorlabs_tsi_sdk.tl_camera import TLCameraSDK, OPERATION_MODE

with TLCameraSDK() as sdk:
    serials = sdk.discover_available_cameras()
    with sdk.open_camera(serials[0]) as camera:
        camera.exposure_time_us = 11000
        camera.frames_per_trigger_zero_for_unlimited = 0
        camera.image_poll_timeout_ms = 1000
        camera.operation_mode = OPERATION_MODE.SOFTWARE_TRIGGERED
        camera.arm(2)
        camera.issue_software_trigger()
        frame = camera.get_pending_frame_or_null()
        if frame is not None:
            image = frame.image_buffer.copy()
        camera.disarm()
```

Important behavior:

- Use `with TLCameraSDK()` and `with sdk.open_camera(...)` where possible so SDK and camera resources are disposed cleanly.
- `arm(frames_to_buffer)` is required before triggering or polling frames.
- `frames_per_trigger_zero_for_unlimited = 0` gives continuous acquisition.
- `get_pending_frame_or_null()` blocks up to `image_poll_timeout_ms`.
- `Frame.image_buffer` is temporary and can be invalidated by the next poll, rearm, or close. Copy it if the data must live longer.
- Some properties raise SDK errors when unsupported by a specific camera model; query support/ranges before enabling controls.

## Current Live Camera

The SDK currently discovers one camera:

| Field | Value |
| --- | --- |
| Serial | `24484` |
| Model | `CS165CU` |
| Name | `CS165CU` |
| Firmware | `66-ITN004385-IMG v0.9.6` |
| Sensor type | `SENSOR_TYPE.BAYER` |
| Interface | `COMMUNICATION_INTERFACE.USB` |
| USB port type | `USB_PORT_TYPE.USB2_0` |
| Sensor size | `1440 x 1080` pixels |
| Current image size | `1440 x 1080` pixels |
| Bit depth | `10` |
| Pixel size | `3.45 x 3.45` um |
| Exposure | `28724` us |
| Exposure range | `64` to `26843418` us |
| Gain | `0` |
| Gain range | `0` to `480` |
| Black level | `1` |
| Black level range | `0` to `511` |
| Binning | `binx=1`, `biny=1` |
| Binning ranges | `1` to `16` for X and Y |
| ROI | `(0, 0) to (1439, 1079)` |
| Frame rate control range | `0.906` to `18.005` fps |
| Frame rate control enabled | `False` |
| LED supported/on | `True` / `True` |
| Cooling supported | `False` |
| EEP supported | `False` |
| Hot-pixel correction range | `0` to `0`, not supported on this camera |
| NIR boost supported | `False` |

Unsupported or not applicable on this camera during the live query:

- `trigger_polarity`
- `data_rate`
- `is_cooling_enabled`
- `is_eep_enabled`
- `eep_status`
- `is_hot_pixel_correction_enabled`
- `hot_pixel_correction_threshold`

## TLCameraSDK Methods

| Method | Purpose |
| --- | --- |
| `discover_available_cameras()` | Returns a list of available camera serial numbers. |
| `open_camera(camera_serial_number)` | Opens a camera and returns a `TLCamera`. |
| `set_camera_connect_callback(handler, *args, **kwargs)` | Registers a callback for USB camera connection events. |
| `set_camera_disconnect_callback(handler, *args, **kwargs)` | Registers a callback for USB camera disconnection events. |
| `dispose()` | Releases SDK resources. Called automatically by `with`. |

## TLCamera Acquisition Methods

| Method | Purpose |
| --- | --- |
| `arm(frames_to_buffer)` | Prepares the camera for imaging. Required before triggers/polling. |
| `disarm()` | Stops armed acquisition and allows changing restricted settings such as ROI or operation mode. |
| `issue_software_trigger()` | Generates a software trigger when `operation_mode` is software-triggered. |
| `get_pending_frame_or_null()` | Polls for the next frame, returning `Frame` or `None` on timeout. |
| `get_measured_frame_rate_fps()` | Returns the current delivered frame rate. |
| `dispose()` | Releases camera resources. Called automatically by `with`. |

## TLCamera Capability/Conversion Methods

| Method | Purpose |
| --- | --- |
| `get_is_data_rate_supported(data_rate)` | Checks whether a `DATA_RATE` value is supported. |
| `get_is_operation_mode_supported(operation_mode)` | Checks support for software, hardware, or bulb triggering. |
| `get_is_taps_supported(tap)` | Checks support for a `TAPS` readout mode. |
| `convert_gain_to_decibels(gain)` | Converts a gain index to dB. |
| `convert_decibels_to_gain(gain_db)` | Converts dB back to a gain index. |
| `get_color_correction_matrix()` | Returns the camera color correction matrix for color processing. |
| `get_default_white_balance_matrix()` | Returns the default white balance matrix for color processing. |

## TLCamera Properties

Writable properties are candidates for GUI controls. Read-only properties are useful for status, validation, and capability display.

| Property | Access | Notes |
| --- | --- | --- |
| `name` | read/write | User camera name. Useful for left/right or CAM1/CAM2 naming. |
| `exposure_time_us` | read/write | Exposure in microseconds. Check `exposure_time_range_us`. |
| `frames_per_trigger_zero_for_unlimited` | read/write | `0` means continuous frames per trigger; positive values limit frame count. |
| `image_poll_timeout_ms` | read/write | Maximum blocking wait for frame polling. |
| `operation_mode` | read/write | Software trigger, hardware trigger, or bulb where supported. |
| `trigger_polarity` | read/write | Hardware trigger edge polarity where supported. |
| `roi` | read/write | Region of interest. Change while disarmed. Check `roi_range`. |
| `binx`, `biny` | read/write | Horizontal and vertical binning. Check `binx_range`, `biny_range`. |
| `gain` | read/write | Camera gain index. Check `gain_range`; max 0 means unsupported. |
| `black_level` | read/write | Pixel offset. Check `black_level_range`. |
| `data_rate` | read/write | Sensor-level data/readout rate where supported. |
| `is_frame_rate_control_enabled` | read/write | Enables controlled frame rate. |
| `frame_rate_control_value` | read/write | Target fps when frame-rate control is enabled. |
| `is_led_on` | read/write | LED indicator state where LED is supported. |
| `is_eep_enabled` | read/write | Equal Exposure Pulse mode where supported. |
| `is_hot_pixel_correction_enabled` | read/write | Enables hot-pixel correction where supported. |
| `hot_pixel_correction_threshold` | read/write | Hot-pixel threshold where supported. |
| `model` | read-only | Camera model string. |
| `serial_number` | read-only | Unique camera serial. |
| `firmware_version` | read-only | Firmware component version string. |
| `camera_sensor_type` | read-only | Monochrome, Bayer color, or polarized monochrome. |
| `communication_interface` | read-only | USB, GigE, or Camera Link. |
| `usb_port_type` | read-only | USB port speed/type. |
| `sensor_width_pixels`, `sensor_height_pixels` | read-only | Physical sensor dimensions. |
| `image_width_pixels`, `image_height_pixels` | read-only | Current image dimensions after ROI/binning. |
| `image_width_range_pixels`, `image_height_range_pixels` | read-only | Supported image size ranges. |
| `roi_range` | read-only | Legal ROI bounds. |
| `binx_range`, `biny_range` | read-only | Legal binning ranges. |
| `bit_depth` | read-only | Relevant lower bits in each 16-bit pixel value. |
| `sensor_pixel_width_um`, `sensor_pixel_height_um` | read-only | Physical pixel pitch. |
| `sensor_pixel_size_bytes` | read-only | Bytes per pixel in frame buffer. |
| `sensor_readout_time_ns` | read-only | Sensor readout time where supported. |
| `frame_time_us` | read-only | Exposure plus readout timing where supported. |
| `frames_per_trigger_range` | read-only | Legal frame-count range. |
| `exposure_time_range_us` | read-only | Legal exposure range. |
| `gain_range` | read-only | Legal gain range. |
| `black_level_range` | read-only | Legal black-level range. |
| `frame_rate_control_value_range` | read-only | Legal frame-rate target range. |
| `is_frame_rate_control_enabled` | read/write | Status/control for frame-rate control. |
| `is_armed` | read-only | Whether `arm()` has been called. |
| `is_led_supported` | read-only | Whether LED control is available. |
| `is_cooling_supported`, `is_cooling_enabled` | read-only | Cooling availability/state. |
| `is_eep_supported`, `eep_status` | read-only | Equal Exposure Pulse capability/status. |
| `hot_pixel_correction_threshold_range` | read-only | Legal hot-pixel threshold range. |
| `is_nir_boost_supported` | read-only | Whether NIR boost exists on the camera. |
| `color_filter_array_phase` | read-only | Bayer phase for color cameras. |
| `camera_color_correction_matrix_output_color_space` | read-only | Output color space for camera color matrix. |
| `polar_phase` | read-only | Polarization filter phase for polarization cameras. |
| `name_string_length_range` | read-only | Legal camera-name string length range. |
| `serial_number_string_length_range` | read-only | Serial string length range. |

## Frame Properties

| Property | Notes |
| --- | --- |
| `image_buffer` | Numpy array of pixel data. Temporary; copy it if needed after the next poll/rearm/close. |
| `frame_count` | Camera-assigned frame number. |
| `time_stamp_relative_ns_or_null` | Relative timestamp in ns, or `None` if unsupported. |

## Enums

### `OPERATION_MODE`

- `SOFTWARE_TRIGGERED = 0`
- `HARDWARE_TRIGGERED = 1`
- `BULB = 2`

### `TRIGGER_POLARITY`

- `ACTIVE_HIGH = 0`
- `ACTIVE_LOW = 1`

### `SENSOR_TYPE`

- `MONOCHROME = 0`
- `BAYER = 1`
- `MONOCHROME_POLARIZED = 2`

### `COMMUNICATION_INTERFACE`

- `GIG_E = 0`
- `LINK = 1`
- `USB = 2`

### `USB_PORT_TYPE`

- `USB1_0 = 0`
- `USB2_0 = 1`
- `USB3_0 = 2`

### `DATA_RATE`

- `FPS_30 = 2`
- `FPS_50 = 3`
- `RESERVED1 = 0`
- `RESERVED2 = 1`

### `EEP_STATUS`

- `DISABLED = 0`
- `ENABLED_ACTIVE = 1`
- `ENABLED_INACTIVE = 2`
- `ENABLED_BULB = 3`

### `TAPS`

- `SINGLE_TAP = 0`
- `DUAL_TAP = 1`
- `QUAD_TAP = 2`

### Color/Polarization Enums

- `FILTER_ARRAY_PHASE`: `BAYER_RED`, `BAYER_BLUE`, `GREEN_LEFT_OF_RED`, `GREEN_LEFT_OF_BLUE`
- `FILTER_TYPE`: `BAYER`
- `FORMAT`: `BGR_PLANAR`, `BGR_PIXEL`, `RGB_PIXEL`
- `COLOR_SPACE`: `SRGB`, `LINEAR_SRGB`
- `POLAR_PHASE`: `PolarPhase0`, `PolarPhase45`, `PolarPhase90`, `PolarPhase135`

## Related Processing APIs

### Mono-To-Color

Classes:

- `MonoToColorProcessorSDK`
- `MonoToColorProcessor`

Methods/properties found:

- `MonoToColorProcessorSDK.create_mono_to_color_processor(...)`
- `MonoToColorProcessorSDK.dispose()`
- `MonoToColorProcessor.dispose()`
- `MonoToColorProcessor.transform_to_24(...)`
- `MonoToColorProcessor.transform_to_32(...)`
- `MonoToColorProcessor.transform_to_48(...)`
- `bit_depth`
- `camera_sensor_type`
- `color_filter_array_phase`
- `color_correction_matrix`
- `default_white_balance_matrix`
- `color_space`
- `output_format`
- `red_gain`
- `green_gain`
- `blue_gain`

Use this for Bayer color cameras if the GUI needs a color preview instead of raw Bayer/mono display.

### Polarization

Classes:

- `PolarizationProcessorSDK`
- `PolarizationProcessor`

Methods found:

- `PolarizationProcessorSDK.create_polarization_processor(...)`
- `PolarizationProcessorSDK.dispose()`
- `PolarizationProcessor.dispose()`
- `PolarizationProcessor.transform_to_intensity(...)`
- `PolarizationProcessor.transform_to_azimuth(...)`
- `PolarizationProcessor.transform_to_dolp(...)`

This is only relevant for polarized camera models. The currently attached `CS165CU` reports `SENSOR_TYPE.BAYER`, so these are not needed for the current camera.

## GUI Control Candidates

Useful first-pass controls for aHDIM:

- Exposure: `exposure_time_us`, bounded by `exposure_time_range_us`
- Gain: `gain`, bounded by `gain_range`
- Black level: `black_level`, bounded by `black_level_range`
- ROI: `roi`, bounded by `roi_range`
- Binning: `binx`, `biny`, bounded by `binx_range`, `biny_range`
- Frame mode: `frames_per_trigger_zero_for_unlimited`
- Poll timeout: `image_poll_timeout_ms`
- Software trigger/live mode: `operation_mode`, `arm()`, `issue_software_trigger()`, `get_pending_frame_or_null()`, `disarm()`
- Frame-rate control: `is_frame_rate_control_enabled`, `frame_rate_control_value`
- LED: `is_led_supported`, `is_led_on`

For this CS165CU on this workstation, avoid exposing unsupported controls unless disabled with a clear status:

- Cooling
- EEP
- Hot-pixel correction
- NIR boost
- Data rate
- Trigger polarity unless hardware-trigger support is confirmed
