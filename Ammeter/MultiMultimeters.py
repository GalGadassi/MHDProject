import csv
import time
from datetime import datetime
from pathlib import Path

import pyvisa

CURRENT_RESOURCE = "ASRL11::INSTR"  # COM9
VOLTAGE_RESOURCE = "ASRL9::INSTR"  # COM11
SAMPLE_INTERVAL_S = 0.04
TIMEOUT_MS = 10000

run_started_at = datetime.now()
script_directory = Path(__file__).resolve().parent
date_folder = script_directory / run_started_at.strftime("%Y-%m-%d")
date_folder.mkdir(parents=True, exist_ok=True)
csv_path = date_folder / f"{run_started_at.strftime('%H-%M-%S')}_IandVDC.csv"

rm = pyvisa.ResourceManager()
current_meter = None
voltage_meter = None


def configure_serial_meter(meter):
    """Apply the serial settings used by the connected 2831E."""
    meter.baud_rate = 9600
    meter.data_bits = 8
    meter.parity = pyvisa.constants.Parity.none
    meter.stop_bits = pyvisa.constants.StopBits.one
    meter.timeout = TIMEOUT_MS
    meter.write_termination = "\n"
    meter.read_termination = "\n"


try:
    current_meter = rm.open_resource(CURRENT_RESOURCE)
    voltage_meter = rm.open_resource(VOLTAGE_RESOURCE)
    configure_serial_meter(current_meter)
    configure_serial_meter(voltage_meter)

    print(f"Current meter: {current_meter.query('*IDN?').strip()}")
    print(f"Connected through: {CURRENT_RESOURCE}")
    print(f"Voltage meter: {voltage_meter.query('*IDN?').strip()}")
    print(f"Connected through: {VOLTAGE_RESOURCE}")
    print(f"CSV file: {csv_path}")

    # Keep the current meter's 20 A range set manually on its front panel.
    current_meter.write(":FUNCtion CURRent:DC")
    voltage_meter.write(":FUNCtion VOLTage:DC")
    time.sleep(1)

    start = time.monotonic()
    next_sample = start

    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["elapsed_s", "current_A", "voltage_V"])
        csv_file.flush()

        print(f"Requested sampling interval: {SAMPLE_INTERVAL_S:g} s (Ctrl+C to stop)")

        while True:
            elapsed = time.monotonic() - start
            current_amps = ""
            voltage_volts = ""

            try:
                current_amps = float(current_meter.query(":FETCh?").strip())
            except pyvisa.errors.VisaIOError as error:
                print(f"t = {elapsed:.3f} s, COM9 current read failed: {error}", flush=True)

            try:
                voltage_volts = float(voltage_meter.query(":FETCh?").strip())
            except pyvisa.errors.VisaIOError as error:
                print(f"t = {elapsed:.3f} s, COM11 voltage read failed: {error}", flush=True)

            # Record a row if at least one instrument returned a valid reading.
            if current_amps != "" or voltage_volts != "":
                elapsed = time.monotonic() - start
                current_text = (
                    f"{current_amps:.10g}" if current_amps != "" else ""
                )
                voltage_text = (
                    f"{voltage_volts:.10g}" if voltage_volts != "" else ""
                )

                print(
                    f"t = {elapsed:.3f} s, "
                    f"I = {current_text or 'unavailable'} A, "
                    f"V = {voltage_text or 'unavailable'} V",
                    flush=True,
                )
                writer.writerow([f"{elapsed:.3f}", current_text, voltage_text])
                csv_file.flush()

            # Skip missed sample slots instead of issuing catch-up requests.
            next_sample += SAMPLE_INTERVAL_S
            now = time.monotonic()
            while next_sample <= now:
                next_sample += SAMPLE_INTERVAL_S
            time.sleep(max(0, next_sample - time.monotonic()))

except KeyboardInterrupt:
    print("\nReading stopped.")
finally:
    if current_meter is not None:
        current_meter.close()
    if voltage_meter is not None:
        voltage_meter.close()
    rm.close()
