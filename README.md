# HDIM Alignment Console

This repository contains the first milestone of a Python MVC-style diagnostic application for the motorized HDIM detector-alignment hardware.

The current app focuses on three jobs:

1. Discover live Thorlabs hardware already attached to the workstation.
2. Present the HDIM optical train as a readable alignment map.
3. Expose guarded, operator-in-the-loop motion controls for the controllers that are already reachable from Python.

## Current Scope

- `KCube Brushed Motor Controller` discovery and motion via the installed Thorlabs Kinesis C API.
- `KCube Inertial Motor Controller` discovery and per-channel motion via the installed Thorlabs Kinesis C API.
- Elliptec bus discovery hooks via the installed `Thorlabs.Elliptec.ELLO_DLL.dll` from Thorlabs' official Elliptec software bundle and Python serial-port enumeration.
- A PySide6 GUI with a live device list, optical overview, details pane, and an action log.

## Vendor Software Dependencies

- `Kinesis`: expected at `C:\Program Files\Thorlabs\Kinesis`
- `Elliptec / ELLO`: expected at `C:\Program Files\Thorlabs\Elliptec`
- `ThorCam / Zelux support`: expected under `C:\Program Files\Thorlabs\Scientific Imaging`
- `Thorlabs TSI Python SDK`: install from the local ThorCam bundle with:

```powershell
python -m pip install "$env:TEMP\thorlabs_tsi_camera_python_sdk_package.zip"
```

If that temp file is not present, extract `Scientific_Camera_Interfaces.zip` from
`C:\Program Files\Thorlabs\Scientific Imaging\Scientific Camera Support` and install the nested
`SDK\Python Toolkit\thorlabs_tsi_camera_python_sdk_package.zip`.

For the ELL15 iris and ELL6B diagnostic sliders, use Thorlabs' official Elliptec software page:

- [Thorlabs Elliptec software](https://www.thorlabs.com/software-pages/ELL)

For the Zelux cameras and future live-view support, use the official Thorlabs camera/software resources:

- [Thorlabs Zelux software page](https://www.thorlabs.com/1.6-mp-cmos-compact-scientific-cameras?aID=427ca6843210d023d8d50600f23735db&aC=2&tabName=Software)
- [Thorlabs Camera Examples](https://github.com/Thorlabs/Camera_Examples)
- [Thorlabs Motion Control Examples](https://github.com/Thorlabs/Motion_Control_Examples)

Thorlabs' product/software documentation states that the Elliptec software bundle includes the GUI, C# source, and .NET DLLs used for custom applications.

## Run

From the repository root:

```powershell
python .\run_app.py
```

For a one-click PowerShell launcher:

```powershell
.\run_hdim_app.ps1
```

If you use VS Code, two workspace actions are now available:

- `Run HDIM App`
- `Run HDIM Headless Scan`

For a non-GUI discovery smoke test:

```powershell
python .\run_app.py --headless-scan
```

For the standalone KDC101 / Z825B linear-stage visual test:

```powershell
python .\run_linear_stage_test.py
```

The demo reads the configured KDC roles from `config/device_roles.json`. You can override the controllers explicitly:

```powershell
python .\run_linear_stage_test.py --serials 27252035,27252091,27265651
```

## Optional Role Mapping

If you want the GUI to label devices by their physical role rather than only by controller family and serial number:

1. Copy [config/device_roles.example.json](/C:/Users/ae275/HILIGHTHer/aHDIM/config/device_roles.example.json) to `config/device_roles.json`.
2. Edit the serial-to-role and Elliptec port/address mappings for your bench.
3. Restart the app.

## Design Notes

- Motion commands are intentionally gated behind an explicit checkbox in the GUI.
- The optical diagram shows expected subsystems even when they are not yet online.
- The code is structured so that camera integration can be added without rewriting the GUI.

Further context is captured in [docs/hdim_analysis.md](/C:/Users/ae275/HILIGHTHer/aHDIM/docs/hdim_analysis.md).
