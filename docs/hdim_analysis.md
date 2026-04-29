# HDIM Paper Analysis And Software Implications

## Scientific Takeaways

The 2019 HDIM paper defines hyperdimensional imaging microscopy as a detection scheme that captures fluorescence spectra, polarization, and lifetime simultaneously at every pixel, rather than treating those channels as separate imaging modes. The key systems result is that the instrument returns a 2048-value photophysical signature per pixel, built from `16 spectral bins x 2 polarization states x 64 time bins`, which is then projected into physically meaningful or statistically useful views during analysis. Source: [PMC article](https://pmc.ncbi.nlm.nih.gov/articles/PMC6531829/).

The supporting material is important for software because it clarifies that the HDIM system is not just a detector block. It is an integrated optical chain whose performance depends on controlled polarization, calibrated spectral dispersion, matched detector paths, and stable mechanical alignment. The article points to the supporting figures (`S2`, `S3`) for the system design and notes that the hardware/software integration was developed in-house. Source: [PMC article](https://pmc.ncbi.nlm.nih.gov/articles/PMC6531829/) and the linked supplementary material listing on [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S0006349519303339).

## Implications For The Alignment App

Your detector-alignment software should treat the system as a sequence of coupled subsystems rather than a flat list of motors:

- Upstream mirror steering changes how light reaches every downstream element.
- The iris and the diagnostic sliders change which photons reach the calibration and detector paths.
- The Fresnel rhomb controls polarization conditioning, which is directly tied to the HDIM measurement space.
- The detector seat controls focus, centering, and detector-to-detector offset, which determine whether the split spectra land correctly on the two downstream detectors.

That is why the first GUI milestone in this repo shows an optical-train overview alongside the live device list. The operator needs mechanical control in the context of the spectroscopy chain, not only in the context of USB devices.

## Why The First Version Focuses On Diagnostics

The first app milestone is intentionally a diagnostic console rather than a full acquisition package.

- It establishes trustworthy hardware discovery on this workstation.
- It creates a single place to confirm controller presence, serial numbers, and basic state.
- It provides guarded motion actions for the devices already visible through Kinesis.
- It keeps room for later camera viewers, calibration routines, detector landing metrics, and automated alignment recipes.

That matches the paper’s spirit: the value of HDIM comes from coordinated multidimensional measurement, so the control software has to be instrument-aware from the start.

## External Control References

For the Thorlabs side, the most relevant official references are:

- [Thorlabs Motion Control Examples](https://github.com/Thorlabs/Motion_Control_Examples): confirms Python support using `ctypes` and `pythonnet` on top of a local Kinesis installation.
- [Thorlabs Camera Examples](https://github.com/Thorlabs/Camera_Examples): camera-side examples for Zelux and related devices, designed to work with a local ThorCam installation.
- [Thorlabs Zelux software page](https://www.thorlabs.com/1.6-mp-cmos-compact-scientific-cameras?aID=427ca6843210d023d8d50600f23735db&aC=2&tabName=Software): official entry point for the compact scientific camera software bundle used by Zelux-family devices.
- [Thorlabs Elliptec software](https://www.thorlabs.com/software-pages/ELL): official download point for the ELLO software bundle used by the ELL15 iris and ELL6B sliders.
- [Thorlabs GitHub Organization](https://github.com/Thorlabs): current public entry point for official example repositories.

## Recommended Next Steps

1. Use `config/device_roles.json` to assign the currently discovered serial numbers to their physical roles on the bench.
2. Add a camera service for Zelux discovery and frame preview so the diagnostic ports become visually actionable.
3. Add a geometry/calibration workflow that ties motor state to image-derived metrics from `CAM1` and `CAM2`.
4. Add saved alignment presets for known operating modes such as pass-through, diagnostic, and polarization-calibration setups.
