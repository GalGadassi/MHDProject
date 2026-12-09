# Master data acquisition

**TLDR:** `Master_DAQ.py` combines current, voltage, and load-cell measurements into a timestamped CSV while displaying live readings and allowing three-phase force measurements.

[`Master_DAQ.py`](./Master_DAQ.py) acquires DC current and voltage from two
B&K Precision 2831E multimeters while recording HX711 load-cell readings
streamed by an Arduino. It displays the latest values in the terminal and
writes the independent readings and capture phases to one CSV file.

## Requirements

- Python 3
- Two B&K Precision 2831E multimeters connected over serial/USB virtual COM
  ports
- An Arduino connected to the HX711 load-cell amplifier and running a
  compatible serial-streaming sketch, such as
  [`sketch_nov04a.ino`](../Load_Cell/sketch_nov04a/sketch_nov04a.ino)
- PyVISA, a VISA backend that supports serial resources, and PySerial:

  ```powershell
  python -m pip install pyvisa pyvisa-py pyserial
  ```

- The meter USB/serial driver, if required by the operating system
- The two calibration CSVs in the sibling `Load_Cell` folder:
  - `LCL005_lowmass_20261115_161818_summary.csv`
  - `LCL005_calibration_20261112_160539_summary.csv`

`Master_DAQ.py` does not need Matplotlib and does not open a plot. The
companion [`master_daq_plotter.py`](./master_daq_plotter.py) requires
Matplotlib:

```powershell
python -m pip install matplotlib
```

## Measurement and timing decisions

The meter and Arduino streams are acquired independently:

- Each multimeter has its own polling thread. The requested interval defaults
  to 0.04 seconds (25 requests per second per meter); actual rate depends on
  response time and communication. Missed intervals are skipped rather than
  followed by a burst of catch-up queries.
- A separate reader consumes the Arduino's newline-delimited stream. The
  expected format is `arduino_milliseconds,adc_counts`, for example
  `12345,5311878`.
- Every reading is saved as its own event row with its own local,
  timezone-aware ISO timestamp. The script does **not** pair readings by row
  number, interpolate, or claim that readings from different devices were
  simultaneous. This preserves the timing difference between sources for
  later analysis.
- A meter timestamp is recorded after its query returns; an Arduino timestamp
  is recorded when the received line is parsed. These are host-observed
  times, not hardware-triggered synchronized sample times. Serial and query
  latency may therefore contribute to the apparent difference between
  events. The CSV row order is event-queue arrival order; sort by `timestamp`
  when strict chronological order is needed.
- The Arduino's `millis()` value is retained as `arduino_milliseconds`. It is
  the Arduino's own clock, not a conversion to PC time. Use the `timestamp`
  column to compare events across devices; do not assume the Arduino clock is
  synchronized with the computer.
- Terminal status is refreshed about twice a second and shows the latest
  current, voltage, and load values, along with their ages. A stale value
  remains visible with an increasing age; it is not presented as a fresh
  reading.

The load-cell measurement follows three phases:

1. **Unloaded baseline:** with all weight removed, the script records for the
   configured duration. The average of the final window is used as this run's
   zero.
2. **Loaded measurement:** apply the object and press Enter. Recording
   continues until you press **Ctrl+C**. The baseline-relative force is
   displayed live and recorded for each Arduino sample.
3. **Zero-return check:** remove the object and press Enter. The script
   records for the configured duration and compares its final average with
   the original baseline.

For each phase, drift is calculated as the difference between the average of
the first window and the average of the final window. The fitted calibration
combines both calibration CSVs and fits a straight line through zero:

```text
sensitivity (counts/g) = sum(mass_g * step_counts) / sum(mass_g^2)
change in counts       = loaded final-window average - baseline final-window average
mass-equivalent (g)    = change in counts / sensitivity
force (N)               = mass-equivalent (g) * 0.00980665
```

Results outside the calibration range are still calculated but produce a
warning. Drift and calibration checks are not certified measurement
uncertainty.

## Configuration

The defaults are defined by the command-line options:

| Option | Default | Description |
| --- | --- | --- |
| `--current-resource` | `ASRL11::INSTR` | VISA resource for the current meter |
| `--voltage-resource` | `ASRL9::INSTR` | VISA resource for the voltage meter |
| `--arduino-port` | `COM8` | Arduino serial port |
| `--sample-interval` | `0.04` | Requested polling interval for each meter, in seconds |
| `--seconds` | `20` | Duration of unloaded and zero-return captures |
| `--window` | `6` | Initial/final averaging window, in seconds |
| `--low` | `LCL005_lowmass_20261115_161818_summary.csv` | Low-mass calibration CSV |
| `--high` | `LCL005_calibration_20261112_160539_summary.csv` | Higher-mass calibration CSV |

Relative calibration filenames are resolved from the sibling `Load_Cell`
folder; absolute paths can also be supplied. The duration must be greater
than twice the window, and the window must be at least 2 seconds.

To find VISA resources recognized by PyVISA:

```powershell
python -c "import pyvisa; rm=pyvisa.ResourceManager(); print(rm.list_resources()); rm.close()"
```

On Windows, check **Device Manager → Ports (COM & LPT)** for the Arduino and
meter COM ports. Use the VISA resource names reported by PyVISA for the
meters; do not assume the example defaults match another computer.

## Instrument communication

Each 2831E connection is configured for 9600 baud, 8 data bits, no parity,
one stop bit, newline termination, and a 10-second VISA timeout. The script
queries `*IDN?`, selects DC current with `:FUNCtion CURRent:DC` and DC voltage
with `:FUNCtion VOLTage:DC`, then polls each meter with `:FETCh?`. It does not
send remote range or measurement-rate commands.

The Arduino connection uses 115200 baud and a one-second serial read timeout.
The script waits 2.5 seconds after opening the port because opening it may
reset the board. The Arduino sketch should continue sending one
`millis(),counts` pair per line; lines beginning with `#` are stored as status
events rather than measurements.

## Step-by-step user guide

1. **Check the wiring and ranges.** Connect the current meter in series and
   the voltage meter in parallel. Select suitable front-panel ranges; the
   script does not remotely change ranges. The current meter's 20 A range
   must be selected manually if it is required for your setup.
2. **Prepare the load cell.** Connect the HX711 to the Arduino and run a
   sketch that sends integer `millis(),counts` lines at 115200 baud. The
   included sketch uses HX711 data/clock pins 22/24 and gain 128. Confirm the
   sketch is appropriate for your Arduino and wiring.
3. **Install dependencies** with the command under [Requirements](#requirements).
4. **Find and set the ports.** Check the VISA resources and Arduino COM port.
   If they differ from the defaults, pass the values on the command line.
5. **Close other serial users.** Close the Arduino IDE Serial Monitor and any
   other application using the Arduino or meter ports. Opening the Arduino
   port may reset it; the script waits 2.5 seconds for startup.
6. **Start the program** from this folder. With the defaults:

   ```powershell
   python Master_DAQ.py
   ```

   Or specify the ports explicitly:

   ```powershell
   python Master_DAQ.py --current-resource ASRL11::INSTR --voltage-resource ASRL9::INSTR --arduino-port COM8
   ```

   Use `python Master_DAQ.py --help` to see all options.
7. **Follow each prompt.** Remove all weight for the baseline, apply the
   object for the loaded measurement, then remove it for the zero-return
   check. Allow the sensor to settle before pressing Enter at each prompt.
   Press **Ctrl+C during the loaded measurement** to end that phase and
   continue to the zero-return prompt.
8. **Review the terminal results** for estimated mass, equivalent force,
   drift, zero-return shift, and any calibration-range warning. The CSV is
   flushed after each event so readings are saved during acquisition.

The meter and Arduino readers continue running while the script waits at a
load-cell prompt. Those readings are recorded with the current phase label
(`starting` or `between_steps`); terminal live status is paused while the
prompt is displayed.

## Output files and CSV format

The CSV is saved beside `Master_DAQ.py`, not relative to the shell's current
directory:

```text
Master_DAQ/
└── YYYY-MM-DD/
    └── HH-MM-SS_master_daq.csv
```

The path date and time are based on the local time when the run starts. If
that filename already exists, the script adds `_001`, `_002`, and so on
rather than overwriting it.

Columns:

- `timestamp` — local ISO 8601 timestamp including the UTC offset, such as
  `2026-12-04T16:21:58.458-05:00`
- `source` — `current_meter`, `voltage_meter`, `arduino`, or `controller`
- `phase` — `starting`, `step_1_baseline`, `step_2_loaded`,
  `step_3_zero_return`, or `between_steps`
- `event_type` — `metadata`, `reading`, `error`, `status`, `phase_start`, or
  `phase_end`
- `current_A` — current reading in amperes; populated on current-meter
  reading rows
- `voltage_V` — voltage reading in volts; populated on voltage-meter
  reading rows
- `arduino_milliseconds` — raw Arduino `millis()` value on Arduino reading
  rows
- `adc_counts` — raw HX711 ADC counts on Arduino reading rows
- `force_N` — baseline-relative force in newtons during the loaded phase;
  blank in other phases
- `message` — calibration/resource metadata, status text, phase-boundary
  message, or error detail as appropriate

Columns that do not apply to a particular event are blank, not zero. Failed
meter reads and invalid Arduino lines are represented by error events.
Arduino status/comment lines beginning with `#` are stored as status events.
Controller metadata rows at the beginning record the ports and calibration
used; phase-start and phase-end events mark capture boundaries.

Because rows represent independent events, do not treat a row as a
simultaneous current/voltage/load-cell sample. For analysis, select the
source(s) of interest and align by `timestamp` using an appropriate tolerance
or resampling method. Check the `phase` and `event_type` columns before using
values.

## Plotting a run

`master_daq_plotter.py` reads a saved CSV only; it does not connect to or
control the meters or Arduino. It creates one Matplotlib figure with separate
vertically stacked panels sharing a time axis. By default it plots current,
voltage, load-cell ADC counts, load-cell force, and calculated electrical
power. Corrected ADC counts and corrected force are selected by default.

Set `CSV_FILE` near the top of `master_daq_plotter.py` to either one corrected
CSV produced by `Data-Analysis-MDAQ.py` or a folder of run CSVs. The
`USE_CORRECTED_ADC` and
`USE_CORRECTED_FORCE` settings both default to `True`; set either one to
`False` to plot that variable's original raw column instead. These choices
are independent. Corrected CSVs include `adc_counts_corrected` and
`force_N_corrected`, populated in the loaded phase. Corrected ADC counts are
relative to the interpolated zero and are not the raw, multi-million-count
HX711 values. To use an uncorrected acquisition CSV, set both corrected-data
settings to `False`.

On Windows, use a raw string with backslashes for an absolute CSV path:

```python
CSV_FILE = r"C:\Users\Admin\OneDrive - Queen's University\Desktop\MHDProject\MHDProject\Master_DAQ\2026-12-07_corrected\12-45-20_master_daq_test1_rev_corrected.csv"
```

An absolute path is recommended. Relative paths are resolved from the
`Master_DAQ` script folder. After setting the path, run the plotter from this
folder without a CSV positional argument:

```powershell
python master_daq_plotter.py
```

When `CSV_FILE` is a folder, the plotter processes matching CSV files directly
inside that folder, in filename order. It recognizes names matching
`HH-MM-SS_master_daq*.csv`, including corrected files with a
`_corrected.csv` suffix. Each Matplotlib window blocks until closed, then the
next file's plot is shown. For example:

```python
CSV_FILE = r"C:\path\to\Master_DAQ\2026-12-07_corrected"
```

By default a Matplotlib window opens for each file. To also save one PNG per
CSV into an output folder:

```powershell
python master_daq_plotter.py --save "plots"
```

For a single CSV, `--save` takes an image path; for a folder, it takes an
output directory and images are named after their CSVs. Save paths are
relative to the current working directory unless absolute. Use `--no-show`
with `--save` to batch-save without opening windows, such as on a headless
computer. If one file is invalid or lacks the selected corrected-data
columns, the plotter reports that file and continues with the remaining runs;
it summarizes failures when the batch finishes.

Select only the variables or phase of interest with `--variables` and
`--phase`:

```powershell
python master_daq_plotter.py --variables current voltage power --phase step_2_loaded
```

Available variables are `current`, `voltage`, `adc`, `force`, and `power`.
Available phases are `all` (the default), `starting`, `step_1_baseline`,
`step_2_loaded`, `step_3_zero_return`, and `between_steps`. Phase capture
intervals are shaded on the plots. The x-axis is elapsed seconds from the
first valid timestamp in the CSV; the original CSV timestamps remain
unchanged.

### Power calculation and plot interpretation

Power is calculated as signed `current_A * voltage_V`, in watts. Because
current and voltage are separate asynchronous readings, the plotter matches
each power point to a nearby, unused current/voltage pair from the **same
phase**. It does not interpolate or reuse either measurement. A pair is
accepted only when its timestamp difference is no more than 0.1 seconds by
default; the power point is placed at the midpoint of the two timestamps.
Unmatched readings are omitted from the power panel, and the terminal reports
the number of pairs and their observed skew.

Change the tolerance with `--power-max-skew SECONDS` if the instrument
response timing for a particular run justifies it. A larger tolerance may
combine measurements taken farther apart and make calculated power less
representative of an instantaneous value. In the attached test run, the
current and voltage timestamps were at most 0.008 seconds apart, so the
default tolerance includes those pairs. The power sign follows the
multimeters' polarity/sign conventions; it is not converted to an absolute
magnitude.

The plotter reads `force_N` from the CSV rather than recalculating it. That
column is populated during the loaded phase only, so the force panel is empty
for a baseline-only or zero-return-only selection. `adc` plots raw
`adc_counts` during all phases. Empty CSV fields and non-finite values are
not treated as zero. Lines are broken at phase changes and at time gaps
larger than one second by default; change this with `--max-line-gap SECONDS`.
The plotted lines are visual guides between acquired points, not additional
measurements.

## Correcting load-cell ADC zeroing

[`Data-Analysis-MDAQ.py`](./Data-Analysis-MDAQ.py) averages all valid Arduino
ADC readings and their timestamps in `step_1_baseline` and
`step_3_zero_return`. It linearly interpolates the zero offset between those
phase averages across the loaded `step_2_loaded` phase, then subtracts the
estimated offset from each loaded ADC reading. The outputs are
`adc_counts_corrected` and `force_N_corrected`, populated only for loaded
Arduino readings. Corrected force uses the run's recorded
`calibration_slope_counts_per_g`:

```text
corrected force (N) = corrected ADC counts / calibration sensitivity (counts/g) * 0.00980665
```

Corrected ADC counts are a *relative* signal, not the original approximately
6.8-million raw HX711 count value. Fractional counts are expected because the
zero is calculated from phase averages and linearly interpolated. For example,
369.885 corrected counts with the example run's sensitivity of 2489.718
counts/g correspond to about 0.1486 g or 0.00146 N. The original
`adc_counts` and `force_N` columns remain unchanged.

Set `CSV_FILE` near the top of `Data-Analysis-MDAQ.py` to a single input CSV
or a date folder, then run the script from any working directory:

```powershell
python Data-Analysis-MDAQ.py
```

Relative paths are resolved from the script's folder; absolute paths are also
supported. For a folder, the script processes matching CSV files directly
inside it with names of the form `HH-MM-SS_master_daq*.csv`. The processed
files go into a sibling folder named with `_corrected` appended to the input
folder name, and each filename gets a `_corrected` suffix. For example,
`2026-12-07\15-57-39_master_daq.csv` becomes
`2026-12-07_corrected\15-57-39_master_daq_corrected.csv`. The input files are
never overwritten. Files missing either zero phase, loaded readings, or
calibration sensitivity are reported as failed while the remaining files
continue processing.

After correction, set `CSV_FILE` to the generated folder ending in
`_corrected` to analyze steady-state force. Set the two steady-state
parameters near `CSV_FILE` in `Data-Analysis-MDAQ.py`:

```python
STEADY_WINDOW_S = 18.0
STEADY_MAX_VARIATION_N = 0.005
```

Run normally with `python Data-Analysis-MDAQ.py`; command-line options
`--steady-window-s` and `--steady-max-variation-n` can optionally override
the code settings. The window value is the minimum segment duration in
seconds; the variation is the maximum allowed full-segment force range
(`max - min`) in newtons. For each run, the script selects the longest
loaded interval meeting both limits and reports its start/end timestamps,
duration, sample count, mean corrected thrust/force, and measured range.

The current 18 s / 0.005 N settings were checked against all 11 complete runs
in the `2026-12-07_corrected` folder: every run has a qualifying segment, and
18 s is the largest whole-second minimum duration that preserves a qualifying
segment in all runs at the 0.005 N range limit. The resulting per-run
force-and-power table is saved as
`steady_state_thrust_power_summary.csv` inside the corrected folder.

Electrical power is calculated from current and voltage readings in the
selected steady interval using the plotter's method: pair closest readings
from the same phase once each, accept only pairs no more than 0.1 s apart,
and calculate signed `current_A * voltage_V` at each pair. The report includes
mean signed electrical power, mean paired current/voltage, pair count, and
maximum observed skew. Power sign follows the meter polarity; it is not
converted to an absolute value. The script also prints a descriptive
across-run Pearson correlation between the selected mean force and mean
power; this is not a causal or calibrated efficiency measure.

For a single-file input, the script plots raw ADC counts, corrected ADC
counts, and corrected force by default. Choose a series, phase, output
location, or plot image/folder as needed:

```powershell
python Data-Analysis-MDAQ.py --variables corrected force_corrected --phase step_2_loaded --save "plots" --no-show
python Data-Analysis-MDAQ.py --output "processed" --no-plot
```

For folder input, `--output` sets the output directory and `--save` sets a
directory for one plot image per run. Use `--no-plot` for a processing-only
batch. For a single-file input, `--output` is a CSV file path and `--save` is
an image path.

## Troubleshooting

**A meter resource cannot be opened**

- Confirm the meter is powered on and its resource string matches PyVISA's
  `list_resources()` output.
- Close other applications using the port and check the required USB/serial
  driver.
- Confirm serial settings and termination are correct for the meter.

**The Arduino port cannot be opened or no load readings arrive**

- Confirm `--arduino-port` names the correct COM port and close the Serial
  Monitor.
- Check that the sketch is running at 115200 baud and emits
  `arduino_milliseconds,adc_counts` lines.
- Check HX711 power, wiring, and readiness. The included sketch emits
  `# ERROR` status lines when the HX711 is not ready.

**Calibration CSV is not found or rejected**

- Keep the default CSVs in the sibling `Load_Cell` folder, or pass valid
  `--low` and `--high` CSV paths.
- Each file must contain finite numeric `mass_g` and `step_counts` columns.

**Readings are delayed or the live display shows old values**

- Meter requests can take longer than the requested interval, and Arduino
  data arrive at the rate set by its sketch. The CSV preserves each event's
  own timestamp; the live display shows the age of the latest value.
- A timeout or parse failure is not a zero reading. Inspect the CSV's
  `event_type` and `message` columns for the associated error.

## Safety

- Connect a current-measuring meter **in series**. Never connect it in
  current mode across a voltage source.
- Connect the voltage meter **in parallel** and use appropriate inputs and
  ranges.
- Stay within each meter's input, fuse, and circuit ratings. The script does
  not enforce electrical limits or remotely set meter ranges.
- Verify the load-cell and HX711 wiring before applying a load.
