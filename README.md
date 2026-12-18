# MHD Project

**TLDR:** This repository contains MHD thruster models, measurement acquisition tools, and analysis scripts for electrical, load-cell, magnetic-field, and hydrophone data.

## Project documentation

Start with the [documentation index](./docs/README.md) for verified project facts, measurement methods, data formats, and analysis workflows. These documents describe what the checked-in code currently does; they do not certify the physical models or measurements.

## Main tools

- [Master DAQ](./Master_DAQ/README.md) records independent current, voltage, and load-cell events to one timestamped CSV.
- [Load-cell tools](./Load_Cell/README.md) collect HX711 readings and estimate load using the included calibration summaries.
- [Ammeter logger](./Ammeter/README.md) reads DC current and voltage with two B&K Precision 2831E meters.
- [Hydrophone analysis](./Hydrophone/README.md) compares oscilloscope recordings made with the thruster off and on.
- The root-level Python scripts contain exploratory MHD model variants and magnetic-field analysis; see [methods](./docs/methods.md) for their implemented calculations and limitations.

Each component README covers its own setup and use. Hardware-dependent tools require the specified instruments and serial/VISA connections; analysis scripts may require additional Python packages or external modules.

Note: "new_mhd_model.py" is in fact an out-of-date version of "mhd_model_V2.py."
