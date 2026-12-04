# Indefinite loaded capture variant of scale.py



import argparse
import csv
import math
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from statistics import mean


GRAM_FORCE_TO_NEWTON = 0.00980665
RUN_STARTED_AT = datetime.now()


# ============================================
# LOAD CALIBRATION FILES
# ============================================

def read_calibration(path):
    """
    Read known mass and ADC count change
    from a calibration summary CSV.
    """

    rows = []

    with path.open(
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        required = {
            "mass_g",
            "step_counts"
        }

        if not required.issubset(
            reader.fieldnames or []
        ):
            raise SystemExit(
                f"Missing calibration columns: {path}"
            )

        for line_no, row in enumerate(
            reader, start=2
        ):

            try:
                mass = float(row["mass_g"])
                change = float(row["step_counts"])

            except (TypeError, ValueError):
                raise SystemExit(
                    f"Invalid number in "
                    f"{path.name}, line {line_no}"
                )

            if (
                mass <= 0
                or not math.isfinite(mass)
                or not math.isfinite(change)
            ):
                raise SystemExit(
                    f"Invalid measurement in "
                    f"{path.name}, line {line_no}"
                )

            rows.append((mass, change))

    if not rows:
        raise SystemExit(
            f"No measurements found in {path}"
        )

    return rows


def resolve_file(filename):
    """
    Find a CSV in the same folder as this script,
    unless an absolute path is provided.
    """

    path = Path(filename).expanduser()

    if not path.is_absolute():
        path = (
            Path(__file__).resolve().parent
            / path
        )

    if not path.is_file():
        raise SystemExit(
            f"Calibration CSV not found: {path}"
        )

    return path


# ============================================
# RECORD HX711 READINGS
# ============================================

class LiveMonitor:

    def __init__(self, slope):
        self.slope = slope
        self.last_readout = 0.0

    def start_capture(self, baseline_counts):
        self.baseline_counts = baseline_counts
        self.last_readout = 0.0

    def update(self, elapsed, counts):
        force_n = (
            (counts - self.baseline_counts)
            / self.slope
            * GRAM_FORCE_TO_NEWTON
        )

        if elapsed - self.last_readout >= 0.25:
            print(
                f"\rLive force: {force_n:+.5f} N",
                end="",
                flush=True
            )
            self.last_readout = elapsed

        return force_n

    def finish_capture(self):
        print()


def capture(
    ser,
    description,
    seconds,
    window,
    slope,
    csv_path,
    step_name,
    live_monitor,
    baseline_counts=None,
    indefinite=False
):

    input(
        f"\n{description}\n"
        "Let the load cell settle, "
        "then press Enter: "
    )

    ser.reset_input_buffer()

    csv_mode = "w" if step_name == "step_1_baseline" else "a"
    with csv_path.open(
        csv_mode,
        newline="",
        encoding="utf-8"
    ) as csv_file:
        writer = csv.writer(csv_file)

        if csv_mode == "w":
            writer.writerow(
                ["step", "timestamp", "adc_counts", "force_N"]
            )
            csv_file.flush()

        try:
            if baseline_counts is not None:
                live_monitor.start_capture(baseline_counts)

            start = time.monotonic()
            first_readings = []
            recent_readings = deque()
            reading_count = 0
            maximum_count = 0

            if indefinite:
                print("Recording until Ctrl+C...")
            else:
                print(f"Recording for {seconds:g} seconds...")

            try:
                while (
                    indefinite
                    or time.monotonic() - start < seconds
                ):

                    line = ser.readline().decode(
                        "ascii",
                        errors="replace"
                    ).strip()

                    if line.startswith("#"):
                        print("Arduino:", line)
                        continue

                    try:
                        arduino_ms, counts = map(
                            int,
                            line.split(",")
                        )

                    except ValueError:
                        continue

                    elapsed = time.monotonic() - start
                    reading_count += 1
                    maximum_count = max(maximum_count, abs(counts))

                    if elapsed <= window:
                        first_readings.append(counts)

                    recent_readings.append((elapsed, counts))
                    while (
                        recent_readings
                        and recent_readings[0][0] < elapsed - window
                    ):
                        recent_readings.popleft()

                    force_n = ""
                    if baseline_counts is not None:
                        force_n = live_monitor.update(elapsed, counts)

                    writer.writerow(
                        [
                            step_name,
                            datetime.now().astimezone().isoformat(
                                timespec="milliseconds"
                            ),
                            counts,
                            f"{force_n:.10g}" if force_n != "" else ""
                        ]
                    )
                    csv_file.flush()
            except KeyboardInterrupt:
                if not indefinite:
                    raise
                print("\nCtrl+C received. Ending loaded measurement...")
        finally:
            if baseline_counts is not None:
                live_monitor.finish_capture()

    if reading_count < 10:
        raise RuntimeError(
            "Too few valid Arduino readings. "
            "Check the serial streamer."
        )

    first = first_readings
    last = [counts for _, counts in recent_readings]

    if not first or not last:
        raise RuntimeError(
            "Insufficient averaging data."
        )

    initial = mean(first)
    final = mean(last)

    # Drift during this phase
    drift_counts = final - initial
    drift_g = drift_counts / slope

    print(
        f"Average ADC: "
        f"{final:,.1f} counts"
    )

    print(
        f"Drift during phase: "
        f"{drift_g:+.3f} g-equivalent"
    )

    # Check for ADC saturation
    if maximum_count > 0.85 * 8388608:

        print(
            "WARNING: HX711 approaching "
            "ADC range limit."
        )

    return final, drift_g


# ============================================
# MAIN PROGRAM
# ============================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "OMEGA LCL-005 linear weight measurement "
            "with an indefinite loaded capture"
        )
    )

    parser.add_argument(
        "port",
        nargs="?",
        default="COM8"#"/dev/ttyACM0"
    )

    parser.add_argument(
        "--low",
        default=(
            "LCL005_lowmass_"
            "20261115_161818_summary.csv"
        ),
        help="Low-mass calibration summary CSV"
    )

    parser.add_argument(
        "--high",
        default=(
            "LCL005_calibration_"
            "20261112_160539_summary.csv"
        ),
        help="Higher-mass calibration summary CSV"
    )

    parser.add_argument(
        "--seconds",
        type=float,
        default=20.0,
        help="Unloaded baseline and zero-return capture duration in seconds"
    )

    parser.add_argument(
        "--window",
        type=float,
        default=6.0
    )

    args = parser.parse_args()

    if (
        not math.isfinite(args.seconds)
        or not math.isfinite(args.window)
        or args.window < 2
        or args.seconds <= 2 * args.window
    ):
        parser.error(
            "Use an unloaded capture duration > 2*window, "
            "and window >= 2."
        )

    script_directory = Path(__file__).resolve().parent
    date_folder = (
        script_directory
        / RUN_STARTED_AT.strftime("%Y-%m-%d")
    )
    date_folder.mkdir(parents=True, exist_ok=True)
    csv_path = (
        date_folder
        / f"{RUN_STARTED_AT.strftime('%H-%M-%S')}_Scale_Indef.csv"
    )

    # ========================================
    # READ CALIBRATION DATA
    # ========================================

    low_path = resolve_file(args.low)
    high_path = resolve_file(args.high)

    calibration = (
        read_calibration(low_path)
        + read_calibration(high_path)
    )

    # ========================================
    # CALCULATE LINEAR CALIBRATION
    # ========================================

    # Least-squares fit through the origin:
    # ADC change = slope * mass

    slope = (
        sum(
            mass * counts
            for mass, counts in calibration
        )
        /
        sum(
            mass ** 2
            for mass, _ in calibration
        )
    )

    if abs(slope) < 1:
        raise SystemExit(
            "Invalid linear calibration sensitivity."
        )

    minimum_mass = min(
        mass for mass, _ in calibration
    )

    maximum_mass = max(
        mass for mass, _ in calibration
    )

    # ========================================
    # PRINT CALIBRATION INFORMATION
    # ========================================

    print("\n====================================")
    print("OMEGA LCL-005 WEIGHT MEASUREMENT")
    print("====================================")

    print("\nCalibration: LINEAR")

    print(
        f"Sensitivity: "
        f"{slope:,.3f} ADC counts/g"
    )

    print(
        f"Calibration range: "
        f"{minimum_mass:g} to "
        f"{maximum_mass:g} g"
    )

    print(
        f"\nLow-mass file: {low_path.name}"
    )

    print(
        f"Higher-mass file: {high_path.name}"
    )

    print(
        "\nClose Arduino Serial Monitor "
        "before continuing."
    )
    print(f"Recording CSV: {csv_path}")

    live_monitor = LiveMonitor(slope)

    # ========================================
    # CONNECT TO ARDUINO
    # ========================================

    try:
        import serial

    except ImportError:
        raise SystemExit(
            "PySerial is not installed.\n"
            "Install with:\n"
            "sudo pacman -S python-pyserial on Linux or python -m pip install pyserial on Windows"
        )

    with serial.Serial(
        args.port,
        115200,
        timeout=1
    ) as ser:

        # Allow Arduino to restart
        time.sleep(2.5)

        # ====================================
        # STEP 1: UNLOADED BASELINE
        # ====================================

        zero_before, drift_before = capture(
            ser,
            "STEP 1: REMOVE ALL WEIGHT.",
            args.seconds,
            args.window,
            slope,
            csv_path,
            "step_1_baseline",
            live_monitor
        )

        # ====================================
        # STEP 2: APPLY UNKNOWN WEIGHT
        # ====================================

        loaded, drift_loaded = capture(
            ser,
            "STEP 2: PLACE THE OBJECT "
            "ON THE LOAD CELL.",
            None,
            args.window,
            slope,
            csv_path,
            "step_2_loaded",
            live_monitor=live_monitor,
            baseline_counts=zero_before,
            indefinite=True
        )

        # ====================================
        # STEP 3: REMOVE WEIGHT
        # ====================================

        zero_after, drift_after = capture(
            ser,
            "STEP 3: REMOVE THE OBJECT "
            "(ZERO-RETURN CHECK).",
            args.seconds,
            args.window,
            slope,
            csv_path,
            "step_3_zero_return",
            live_monitor
        )

    # ========================================
    # CALCULATE MASS
    # ========================================

    delta_counts = loaded - zero_before

    # Linear conversion
    mass_g = delta_counts / slope

    # Convert mass-equivalent to force
    force_N = mass_g * GRAM_FORCE_TO_NEWTON

    # Zero-return check
    zero_shift_counts = (
        zero_after - zero_before
    )

    zero_shift_g = (
        zero_shift_counts / slope
    )

    # ========================================
    # DISPLAY RESULTS
    # ========================================

    print("\n====================================")
    print("MEASUREMENT RESULT")
    print("====================================")

    print(
        f"\nChange in ADC counts: "
        f"{delta_counts:+,.1f}"
    )

    print(
        f"\nEstimated mass: "
        f"{mass_g:,.3f} g"
    )

    print(
        f"Equivalent force: "
        f"{force_N:,.5f} N"
    )

    # ========================================
    # DRIFT CHECK
    # ========================================

    print("\n====================================")
    print("DRIFT CHECK")
    print("====================================")

    print(
        f"\nUnloaded zero-return shift: "
        f"{zero_shift_g:+.3f} g-equivalent"
    )

    print(
        f"Drift before loading: "
        f"{drift_before:+.3f} g"
    )

    print(
        f"Drift while loaded: "
        f"{drift_loaded:+.3f} g"
    )

    print(
        f"Drift after unloading: "
        f"{drift_after:+.3f} g"
    )

    if (
        abs(zero_shift_g) > 1
        or abs(drift_before) > 1
        or abs(drift_loaded) > 1
        or abs(drift_after) > 1
    ):

        print(
            "\nWARNING: Significant drift or "
            "zero-return shift detected."
        )

        print(
            "Allow the sensor to stabilize "
            "and repeat the measurement."
        )

    if not (
        minimum_mass <= mass_g <= maximum_mass
    ):

        print(
            "\nWARNING: Estimated mass is "
            "outside the tested calibration range."
        )

    print(
        "\nCalibration and drift checks do not "
        "represent certified measurement uncertainty."
    )


if __name__ == "__main__":
    main()
