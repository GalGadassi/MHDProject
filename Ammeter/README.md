# BK Precision 2831E DC Current Logger

This Python script reads DC current from a B&K Precision 2831E multimeter, prints readings to the terminal, and saves successful readings to a CSV file. It uses PyVISA over the meter’s serial/USB virtual-COM connection.

## Requirements

- Python 3
- The B&K Precision 2831E connected to the computer
- PyVISA and the PyVISA-py backend installed:

  ```bash
  python -m pip install pyvisa pyvisa-py
  ```

- The meter’s USB/serial driver, if required by your operating system

The script uses Python’s standard-library `csv`, `time`, `datetime`, and `pathlib` modules; these do not need separate installation.

## Setup

1. Connect the meter to the computer and confirm its assigned port.
   - On Windows, check **Device Manager → Ports (COM & LPT)**.
   - On Linux, the port may appear as a device such as `/dev/ttyUSB0` or `/dev/ttyACM0`; the exact name depends on the system.

2. Set the meter to **DC current** and select the **20 A input/range** using the front panel. The script selects DC current remotely but leaves the current range unchanged. Use the correct current input and keep the circuit within the meter’s ratings.

3. Set `resource` in the script to the VISA resource for your meter:
   - The example uses `ASRL9::INSTR`, which worked for the Windows COM9 setup in this project.
   - To see resources recognized by PyVISA, run:

     ```python
     import pyvisa

     rm = pyvisa.ResourceManager()
     print(rm.list_resources())
     rm.close()
     ```

   - Use the resource string returned for your meter. Do not assume the same resource name on another computer or operating system.

4. Save the script as a `.py` file and run it with Python. Stop acquisition with **Ctrl+C**.

## Output files

The script creates the CSV folder beside the Python script, not relative to the terminal’s current working directory. Its structure is:

```text
script-folder/
└── YYYY-MM-DD/
    └── HH-MM-SS_IDC.csv
```

The date and time are based on when the script starts. Hyphens are used in the filename’s time because colons are not allowed in Windows filenames.

The CSV contains:

- `elapsed_s` — seconds since acquisition began
- `current_A` — measured current in amperes

Each successful reading is printed to the terminal and written to the CSV. The file is flushed after each reading so collected data is written promptly. VISA read failures are printed to the terminal but are not written as measurement rows.

If two runs start within the same second, they produce the same CSV filename; the current script opens the file in write mode, so the later run can overwrite the earlier one.

## How the script works

- **VISA resource setup:** `ResourceManager()` creates a PyVISA resource manager, and `open_resource()` opens the meter connection.
- **Serial configuration:** baud rate, data bits, parity, and stop bits configure the serial connection. The line endings and timeout configure command/response handling.
- **Instrument identification:** `*IDN?` asks the meter for its identification string.
- **DC-current selection:** `:FUNCtion CURRent:DC` selects the measurement function. This command was tested successfully with this meter.
- **Reading acquisition:** `:FETCh?` requests a current reading. The script converts the response to a floating-point number.
- **Sampling schedule:** `sample_interval_s` sets the requested interval between readings. At `0.04`, the script requests up to 25 readings per second. Actual timing depends on the meter’s response and serial communication speed; it is not guaranteed to produce a reading at precisely every interval.
- **CSV creation:** `Path.mkdir(..., exist_ok=True)` creates the date folder if needed. `csv.writer` writes the header and data rows.
- **Cleanup:** `finally` closes the meter and VISA resource manager, including when acquisition is interrupted.

The script does not remotely set the current range or measurement rate. Those commands previously caused `BUS BAD COMMAND` on this setup, so the range should be selected on the meter’s front panel.

## Troubleshooting

**No VISA resource is listed**

- Check the USB cable and confirm the meter is powered on.
- Check the operating system’s device list for the port.
- On Linux, check whether your user has permission to access the serial device.
- Close other applications that may be using the port.

**The script reports that it cannot open the port**

- Update `resource` to match the VISA resource returned by `rm.list_resources()`.
- Confirm the port is not already open in another program.

**`VI_ERROR_TMO` / VISA read timeout**

- Confirm the meter is in remote mode and the serial settings and termination characters match the meter’s configuration.
- A timeout means a complete response did not arrive before the configured timeout; it is not a zero-current reading.
- If timeouts recur, restart the meter and rerun the script. The PyVISA documentation notes that timeouts can result from communication settings, command/response handling, or an instrument that is slow to respond. <citation src="3"></citation>

**`BUS BAD COMMAND` appears on the display**

- A command sent to the meter was rejected. Remove unverified remote range or measurement-rate commands.
- The function-selection and fetch commands used in the current script were confirmed to work in this setup.
- If the error remains, clear it using the meter’s front-panel controls or restart the meter before trying again.

**The timing is not exactly the requested interval**

- `sample_interval_s` is the requested schedule, not a guarantee of measurement completion at that exact rate. Each query must be sent and answered before the next reading can be printed.
- A slow or timed-out response creates a gap. The loop skips missed sample slots instead of issuing a burst of catch-up queries.
- The PyVISA guidance recommends checking serial settings and termination characters when communication is unreliable. <citation src="3"></citation>

**Readings are zero or vary unexpectedly**

- A near-zero reading is expected when no current is flowing through a complete circuit.
- Confirm that the meter is connected **in series** with the circuit and that the source is operating as expected.
- Check the polarity and ensure that connections are secure.

## Safety

- Connect the meter **in series** when measuring current; do not connect it across a voltage source in current-measurement mode.
- Use the appropriate current input and do not exceed the meter’s input, fuse, or circuit ratings. Verify these limits in the meter’s manual before testing.
- The 20 A input/range is selected manually on the meter for this script. The script does not enforce a current limit.

## Sources and command notes

- The meter commands used here—`*IDN?`, `:FUNCtion CURRent:DC`, and `:FETCh?`—were checked against the 2831E remote-control documentation and tested in this setup. Range and rate-setting commands are intentionally not included because they produced `BUS BAD COMMAND` on this instrument. <citation src="7,11"></citation>
- PyVISA’s documentation describes serial-resource configuration, termination settings, timeouts, and diagnosing communication errors. <citation src="3"></citation>
