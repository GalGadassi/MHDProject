# BK Precision 2831E DC Current and Voltage Logger

**TLDR:** `MultiMultimeters.py` reads DC current and voltage from two B&K Precision 2831E meters and logs successful measurements to timestamped CSV files.

`MultiMultimeters.py` reads DC current and DC voltage from two B&K Precision 2831E multimeters, prints readings to the terminal, and saves successful readings to a CSV file. It uses PyVISA over the meters’ serial/USB virtual-COM connections.

## Requirements

- Python 3
- Two B&K Precision 2831E multimeters connected to the computer
- PyVISA and a VISA backend that supports serial resources. For example:

  ```bash
  python -m pip install pyvisa pyvisa-py
  ```

- The meter’s USB/serial driver, if required by your operating system

The script uses Python’s standard-library `csv`, `time`, `datetime`, and `pathlib` modules; these do not need separate installation.

## Setup

1. Connect both meters to the computer and confirm their VISA resource names.
   - On Windows, check **Device Manager → Ports (COM & LPT)**.
   - On Linux, serial devices may appear as `/dev/ttyUSB0` or `/dev/ttyACM0`; the exact names depend on the system.
   - To list resources recognized by PyVISA, run:

     ```python
     import pyvisa

     rm = pyvisa.ResourceManager()
     print(rm.list_resources())
     rm.close()
     ```

2. Set `CURRENT_RESOURCE` and `VOLTAGE_RESOURCE` near the top of `MultiMultimeters.py` to the resources for the current and voltage meters.
   - The current script uses `ASRL9::INSTR` (COM9) for current and `ASRL10::INSTR` (COM10) for voltage. These are examples from this project, not universal names.
   - Use the resource strings returned on your own computer; Windows and Linux resource names may differ.

3. Connect the current meter in series with the circuit and use its **20 A input/range**, selected manually on the front panel. Connect the voltage meter in parallel with the component being measured and select a suitable voltage range on its front panel. Stay within the meters’ ratings.

4. Run `MultiMultimeters.py` with Python. Stop acquisition with **Ctrl+C**.

## Output files

The script stores the CSV beside `MultiMultimeters.py`, not relative to the terminal’s current working directory. The folder and filename structure is:

```text
script-folder/
└── YYYY-MM-DD/
    └── HH-MM-SS_IandVDC.csv
```

The date and time in the path are based on when the script starts. Hyphens are used in the timestamp because colons are not allowed in Windows filenames.

The CSV columns are:

- `elapsed_s` — seconds since acquisition began
- `current_A` — measured current in amperes
- `voltage_V` — measured voltage in volts

Each sampling cycle queries both meters. If either meter returns a valid reading, the script prints and writes a row; the column for a failed read is left blank. VISA read failures are reported in the terminal. If both reads fail in a cycle, no data row is written. The CSV is flushed after each row so collected data is written promptly.

If two runs start within the same second, they produce the same CSV filename. The script opens the file in write mode, so the later run can overwrite the earlier one.

## How the script works

- **VISA resource setup:** `ResourceManager()` creates a PyVISA resource manager, and `open_resource()` opens the current and voltage meter connections.
- **Serial configuration:** baud rate, data bits, parity, and stop bits configure the serial connection. The line endings and timeout configure command/response handling.
- **Instrument identification:** `*IDN?` asks each meter for its identification string.
- **Measurement selection:** `:FUNCtion CURRent:DC` selects DC current on the current meter, and `:FUNCtion VOLTage:DC` selects DC voltage on the voltage meter. The script does not remotely change either meter’s range.
- **Reading acquisition:** `:FETCh?` requests a reading from each meter. Successful responses are converted to floating-point numbers and written to the CSV.
- **Sampling schedule:** `SAMPLE_INTERVAL_S` sets the requested interval between sampling cycles. At `0.04`, the script requests up to 25 cycles per second. The actual interval depends on both meters’ response times and serial communication; it is not guaranteed to produce a cycle precisely every 0.04 seconds.
- **CSV creation:** `Path.mkdir(..., exist_ok=True)` creates the date folder if needed. `csv.writer` writes the header and data rows.
- **Cleanup:** `finally` closes any opened meters and the VISA resource manager, including when acquisition is interrupted.

Select suitable measurement ranges on the meters’ front panels before starting. The script does not remotely set ranges or measurement rates.

## Troubleshooting

**One or both VISA resources are not listed**

- Check both USB cables and confirm both meters are powered on.
- Check the operating system’s device list for the port.
- On Linux, check whether your user has permission to access the serial device.
- Close other applications that may be using the port.

**The script reports that it cannot open a port**

- Update `CURRENT_RESOURCE` and `VOLTAGE_RESOURCE` to match the VISA resources returned by `rm.list_resources()`.
- Confirm neither port is already open in another program.

**`VI_ERROR_TMO` / VISA read timeout**

- Confirm the affected meter is in remote mode and its serial settings and termination characters match the script.
- A timeout means a complete response did not arrive before the configured timeout; it is not a zero-current reading.
- If timeouts recur, restart the meter and rerun the script. The PyVISA documentation notes that timeouts can result from communication settings, command/response handling, or an instrument that is slow to respond. <citation src="3"></citation>

**`BUS BAD COMMAND` appears on the display**

- A command sent to the meter was rejected. Remove unverified remote range or measurement-rate commands.
- The function-selection and fetch commands used in the current script were confirmed to work in this setup.
- If the error remains, clear it using the meter’s front-panel controls or restart the meter before trying again.

**The timing is not exactly the requested interval**

- `SAMPLE_INTERVAL_S` is the requested schedule, not a guarantee of measurement completion at that exact rate. Each query must be sent and answered before the next reading can be printed.
- A slow or timed-out response creates a gap. The loop skips missed sample slots instead of issuing a burst of catch-up queries.
- The PyVISA guidance recommends checking serial settings and termination characters when communication is unreliable. <citation src="3"></citation>

**Readings are unavailable, zero, or vary unexpectedly**

- A near-zero current is expected when no current is flowing through a complete circuit; a near-zero voltage may be expected when measuring across a short or an unpowered component.
- Confirm the current meter is connected **in series** and the voltage meter **in parallel**.
- Check that the source is operating as expected, the meter inputs and ranges are appropriate, and connections are secure.

## Safety

- Connect the current meter **in series** and the voltage meter **in parallel**. Do not connect a meter in current-measurement mode across a voltage source.
- Use the appropriate inputs and ranges, and do not exceed either meter’s input, fuse, or circuit ratings. Verify these limits in the manuals before testing.
- The current meter’s 20 A input/range is selected manually. The script does not enforce current or voltage limits.

## Sources and command notes

- The script uses `*IDN?`, `:FUNCtion CURRent:DC`, `:FUNCtion VOLTage:DC`, and `:FETCh?`. It does not send remote range or rate-setting commands. <citation src="7,11"></citation>
- PyVISA’s documentation describes serial-resource configuration, termination settings, timeouts, and diagnosing communication errors. <citation src="3"></citation>
