# Load-cell measurement

**TLDR:** `scale.py` reads live HX711 load-cell measurements through an Arduino, calibrates ADC readings to grams and newtons, and checks for drift and zero return.

`scale.py` reads HX711 ADC counts streamed by an Arduino, applies the
calibration data in the two summary CSVs, and reports the change in load as
mass-equivalent grams and force in newtons. It also checks for drift and
whether the load cell returns to its unloaded reading after the object is
removed.

## How the measurement works

The load cell and amplifier can have a different unloaded ADC reading on
each run. Therefore, `scale.py` takes a new unloaded baseline at the start
of every run; it does not treat an old absolute ADC reading as zero.

With the default settings, each of the three capture phases runs for 20
seconds. For each phase, the program compares the average of the first
6-second window with the average of the final 6-second window to report
within-phase drift. The final-window average is the phase reading. The
reported load is:

```text
change in counts = loaded final-window average - unloaded final-window average
mass (g)         = change in counts / calibration sensitivity (counts/g)
force (N)        = mass (g) * 0.00980665
```

The phases are:

1. **Unloaded baseline:** remove all weight and let the sensor settle. This
   fresh reading is the zero for the current run.
2. **Loaded measurement:** place the object on the load cell and keep it
   still while it is recorded.
3. **Zero-return check:** remove the object. This checks how close the sensor
   returns to the initial unloaded reading; it does not change the reported
   load.

The default calibration combines both CSVs and fits a straight line through
zero using their `mass_g` and `step_counts` columns. The low-mass data covers
2.2–10 g and the higher-mass data covers 10–400 g. The program prints the
fitted sensitivity and range when it starts. Results outside that tested
range are still calculated but produce a warning. Calibration and drift
checks are not certified measurement uncertainty.

## Arduino and serial requirements

The Arduino must be connected to the load-cell amplifier (HX711) and running
a sketch that continuously sends one reading per line in this format:

```text
arduino_milliseconds,adc_counts
```

For example: `12345,5311878`. Both fields must be integers separated by a
comma; `scale.py` uses the ADC count and reads until a newline. Optional
status/comment lines beginning with `#` are printed and ignored for
measurement. The serial connection is **115200 baud**.

The included [Arduino sketch](./sketch_nov04a.ino) uses the Arduino Library
Manager `HX711` library. It averages 3 raw HX711 readings with
`scale.read_average(3)` and prints `millis(),counts` about every 200 ms
(roughly 2 readings/second). The Python script ignores the timestamp column
and uses only the ADC count. The sketch keeps the HX711 gain at 128 with
`scale.begin(DOUT, SCK, 128)`.

Close the Arduino IDE Serial Monitor (and any other program using the port)
before running `scale.py`. Opening the serial port may reset the Arduino;
the script waits 2.5 seconds for it to restart.

## Install

Python 3 and PySerial are required:

```powershell
python -m pip install pyserial
```

Matplotlib is only required for the optional plot:

```powershell
python -m pip install matplotlib
```

The two calibration CSVs are looked up beside `scale.py` by default. To use
different files, provide `--low` and `--high` paths.

## Indefinite loaded measurement

`scale_indefinitely.py` follows the same three phases and calibration as
`scale.py`, but records the loaded phase until you press Ctrl+C in the
terminal. After the interrupt, it proceeds to the zero-return check. The
loaded force is printed in the terminal while recording; this variant has no
live plot.

Run it with the serial port, for example:

```powershell
python scale_indefinitely.py COM4
```

Its CSV is saved under a date-named folder beside the script as
`[HH-MM-SS]_Scale_Indef.csv`. The CSV records an absolute local ISO timestamp
for each Arduino reading instead of elapsed seconds. As with `scale.py`, the
baseline and zero-return phases use the `--seconds` duration and averaging
window; the loaded-phase average uses the final averaging window before
Ctrl+C.

## Step-by-step user guide

1. Connect the load cell to its amplifier and the amplifier to the Arduino.
   Upload the serial-streaming sketch, then connect the Arduino to the
   computer.
2. Install PySerial. If you want the live plot, also install Matplotlib and
   use a desktop session with a graphical display.
3. Find the Arduino serial port. On Windows it is usually a name such as
   `COM4`; on Linux it may be `/dev/ttyACM0` or `/dev/ttyUSB0`.
4. Close the Serial Monitor and any other serial-terminal program.
5. From this folder, start the script with the port name. For example:

   ```powershell
   python scale.py COM4
   ```

   On Linux, for example:

   ```sh
   python scale.py /dev/ttyACM0
   ```

   The port is optional; if omitted, the default is `/dev/ttyACM0`.
6. Review the printed calibration sensitivity and range. At each prompt,
   follow the instruction, allow the sensor to settle, and press Enter:
   remove all weight for the baseline, apply the object for the loaded
   measurement, then remove it for the zero-return check. Keep the setup
   undisturbed during each timed capture.
7. Read the final change in counts, estimated mass, equivalent force, and
   drift/zero-return warnings. A warning indicates you should let the sensor
   stabilize and repeat the run.

### Optional live monitoring

The options are supplied when starting the program and are off by default.
They are independent and can be combined:

```powershell
python scale.py COM4 --live-readout
python scale.py COM4 --live-plot
python scale.py COM4 --live-plot --live-readout
```

- `--live-readout` prints the current force in newtons about four times per
  second, using each reading returned by the Arduino.
- `--live-plot` opens a force-versus-time window and refreshes it at up to
  about 10 times per second. It requires Matplotlib and a working graphical
  display.

Both monitor the **loaded phase only** and calculate force relative to the
fresh unloaded baseline captured earlier in that same run. The plot keeps a
bounded number of recent points. Without either option, no plotting
dependency is imported and the existing capture and final averaging
behavior is unchanged.

Capture duration and averaging-window length can be changed with
`--seconds` and `--window`. The duration must be greater than twice the
window length, and the window must be at least 2 seconds. For example:

```powershell
python scale.py COM4 --seconds 30 --window 8 --live-readout
```
