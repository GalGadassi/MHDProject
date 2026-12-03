### DEPRECATED: This script is no longer used. The MultiMultimeters.py script is now used to read the ammeter and voltmeter simultaneously.

import csv
import time
from datetime import datetime
from pathlib import Path

import pyvisa

# Capture the run start time and create the date folder beside this script.
run_started_at = datetime.now()
script_directory = Path(__file__).resolve().parent
date_folder = script_directory / run_started_at.strftime("%Y-%m-%d")
date_folder.mkdir(parents=True, exist_ok=True)

# Colons are invalid in Windows filenames, so use hyphens in the timestamp.
csv_path = date_folder / f"{run_started_at.strftime('%H-%M-%S')}_IDC.csv"

resource = "ASRL9::INSTR"  # VISA address for COM9
sample_interval_s = 0.04

rm = pyvisa.ResourceManager()
meter = rm.open_resource(resource)

meter.baud_rate = 9600
meter.data_bits = 8
meter.parity = pyvisa.constants.Parity.none
meter.stop_bits = pyvisa.constants.StopBits.one
meter.timeout = 10000
meter.write_termination = "\n"
meter.read_termination = "\n"

try:
    print(f"Instrument: {meter.query('*IDN?').strip()}")
    print(f"Connected through: {resource}")
    print(f"CSV file: {csv_path}")

    # Select DC current; leave the manually selected 20 A range unchanged.
    meter.write(":FUNCtion CURRent:DC")
    time.sleep(1)

    start = time.monotonic()
    next_sample = start

    # Write each successful reading to both the terminal and the CSV.
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["elapsed_s", "current_A"])
        csv_file.flush()

        print(f"Sampling every {sample_interval_s:g} s (Ctrl+C to stop):")

        while True:
            try:
                reading_amps = float(meter.query(":FETCh?").strip())
                elapsed = time.monotonic() - start

                print(f"t = {elapsed:.3f} s, I = {reading_amps:.7g} A", flush=True)
                writer.writerow([f"{elapsed:.3f}", f"{reading_amps:.10g}"])
                csv_file.flush()

            except pyvisa.errors.VisaIOError as error:
                elapsed = time.monotonic() - start
                print(f"t = {elapsed:.3f} s, VISA read failed: {error}", flush=True)

            # Skip missed slots rather than issuing catch-up requests.
            next_sample += sample_interval_s
            now = time.monotonic()
            while next_sample <= now:
                next_sample += sample_interval_s
            time.sleep(max(0, next_sample - time.monotonic()))

except KeyboardInterrupt:
    print("\nReading stopped.")
finally:
    meter.close()
    rm.close()
