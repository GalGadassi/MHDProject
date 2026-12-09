"""Correct ADC zeroing in a Master_DAQ CSV and plot raw/corrected counts.

Set CSV_FILE below to choose the input run. Relative paths start from this
script's folder.
"""

import argparse
import csv
import math
import re
import sys
from collections import deque
from datetime import datetime
from pathlib import Path
from statistics import mean

# USER SETTING: choose the CSV to process. Relative paths use this folder.
CSV_FILE = r"2026-12-08_corrected"

# USER SETTINGS: steady-state window width (seconds) and max force range (N).
STEADY_WINDOW_S = 18.0
STEADY_MAX_VARIATION_N = 0.005
POWER_MAX_SKEW_S = 0.1
SUMMARY_FILENAME = "steady_state_thrust_power_summary.csv"

BASELINE_PHASE = "step_1_baseline"
LOADED_PHASE = "step_2_loaded"
ZERO_RETURN_PHASE = "step_3_zero_return"
GRAM_FORCE_TO_NEWTON = 0.00980665
REQUIRED_COLUMNS = {"timestamp", "source", "phase", "event_type", "adc_counts"}
VARIABLES = ("raw", "corrected", "force_corrected")
RUN_FILENAME = re.compile(r"^\d{2}-\d{2}-\d{2}_master_daq.*\.csv$", re.IGNORECASE)
PHASES = (
    "starting",
    BASELINE_PHASE,
    LOADED_PHASE,
    ZERO_RETURN_PHASE,
    "between_steps",
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Correct load-cell ADC zeroing in a Master_DAQ CSV."
    )
    parser.add_argument(
        "--output",
        type=Path,
        help=(
            "Output CSV path for one input file; output directory for a folder "
            "(defaults to a sibling *_corrected folder)"
        ),
    )
    parser.add_argument(
        "--variables",
        nargs="+",
        choices=VARIABLES,
        default=list(VARIABLES),
        metavar="VARIABLE",
        help="Series to plot (default: raw, corrected ADC, and corrected force)",
    )
    parser.add_argument(
        "--phase",
        choices=("all",) + PHASES,
        default="all",
        help="Plot only this phase (default: all)",
    )
    parser.add_argument(
        "--save",
        type=Path,
        metavar="IMAGE_OR_FOLDER",
        help="Save a single-file plot as an image, or batch plots in a folder",
    )
    parser.add_argument(
        "--no-show",
        action="store_true",
        help="Do not open a Matplotlib window",
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Only write the corrected CSV",
    )
    parser.add_argument(
        "--steady-window-s",
        type=float,
        default=STEADY_WINDOW_S,
        metavar="SECONDS",
        help=(
            "Duration of each sliding window used to identify steady force; "
            f"default: {STEADY_WINDOW_S:g} s"
        ),
    )
    parser.add_argument(
        "--steady-max-variation-n",
        type=float,
        default=STEADY_MAX_VARIATION_N,
        metavar="NEWTONS",
        help=(
            "Maximum allowed max-minus-min corrected force in a steady "
            f"window; default: {STEADY_MAX_VARIATION_N:g} N"
        ),
    )
    args = parser.parse_args()
    if args.save:
        args.save = args.save.expanduser()
    if not CSV_FILE.strip():
        parser.error(
            "Set CSV_FILE near the top of Data-Analysis-MDAQ.py before running."
        )
    csv_path = Path(CSV_FILE).expanduser()
    if not csv_path.is_absolute():
        csv_path = Path(__file__).resolve().parent / csv_path
    if csv_path.is_dir():
        args.input_directory = csv_path
        args.corrected_analysis = csv_path.name.lower().endswith("_corrected")
        args.csv_files = sorted(
            path
            for path in csv_path.iterdir()
            if (
                path.is_file()
                and RUN_FILENAME.fullmatch(path.name)
                and (
                    path.stem.lower().endswith("_corrected")
                    if args.corrected_analysis
                    else not path.stem.lower().endswith("_corrected")
                )
            )
        )
        if not args.csv_files:
            parser.error(
                f"No matching {'corrected ' if args.corrected_analysis else ''}"
                f"HH-MM-SS_master_daq*.csv files found in: {csv_path}"
            )
        if args.corrected_analysis:
            if args.output is not None:
                parser.error("--output is not used when analyzing a corrected folder.")
            if (
                not math.isfinite(args.steady_window_s)
                or args.steady_window_s <= 0
            ):
                parser.error("--steady-window-s must be positive and finite.")
            if (
                not math.isfinite(args.steady_max_variation_n)
                or args.steady_max_variation_n < 0
            ):
                parser.error(
                    "--steady-max-variation-n must be non-negative and finite."
                )
            if args.save is not None:
                parser.error("--save is not used when analyzing a corrected folder.")
        else:
            if args.output is None:
                args.output = csv_path.with_name(f"{csv_path.name}_corrected")
            else:
                args.output = args.output.expanduser()
            if args.output.exists() and not args.output.is_dir():
                parser.error("For folder input, --output must be a directory.")
            if args.output.resolve() == csv_path.resolve():
                parser.error("Output directory must be different from the input.")
            if args.save and args.save.suffix:
                parser.error("For folder input, --save must be a plot directory.")
    elif csv_path.is_file():
        args.input_directory = None
        args.corrected_analysis = False
        args.csv_files = [csv_path]
        if args.output is None:
            args.output = csv_path.with_name(f"{csv_path.stem}_corrected.csv")
        else:
            args.output = args.output.expanduser()
        if args.output.exists() and args.output.is_dir():
            parser.error("For file input, --output must be a CSV file path.")
        if csv_path.resolve() == args.output.resolve():
            parser.error("Output CSV must be different from the input CSV.")
    else:
        parser.error(f"CSV_FILE does not point to a file or folder: {csv_path}")
    args.variables = list(dict.fromkeys(args.variables))
    return args


def read_csv(csv_path):
    with csv_path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        fieldnames = reader.fieldnames or []
        missing = REQUIRED_COLUMNS.difference(fieldnames)
        if missing:
            raise ValueError(
                f"CSV is missing required columns: {', '.join(sorted(missing))}"
            )
        return fieldnames, list(reader)


def numeric_adc(row):
    return numeric_value(row.get("adc_counts"))


def numeric_value(raw_value):
    raw_value = (raw_value or "").strip()
    if not raw_value:
        return None
    try:
        value = float(raw_value)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def timestamp_seconds(row):
    try:
        timestamp = datetime.fromisoformat((row.get("timestamp") or "").strip())
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("timestamp has no UTC offset")
    except ValueError:
        return None
    return timestamp.timestamp()


def corrected_force_points(csv_path):
    with csv_path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        required = {
            "timestamp",
            "source",
            "phase",
            "event_type",
            "force_N_corrected",
        }
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"CSV is missing required corrected-data columns: "
                f"{', '.join(sorted(missing))}"
            )

        points = []
        invalid = 0
        for row in reader:
            if (
                row.get("source") != "arduino"
                or row.get("event_type") != "reading"
                or row.get("phase") != LOADED_PHASE
            ):
                continue
            time_s = timestamp_seconds(row)
            force_n = numeric_value(row.get("force_N_corrected"))
            if time_s is None or force_n is None:
                invalid += 1
                continue
            points.append((time_s, force_n))

    if invalid:
        print(
            f"Warning: ignored {invalid} invalid loaded force reading(s) in "
            f"{csv_path.name}.",
            file=sys.stderr,
        )
    if not points:
        raise ValueError(
            f"No valid corrected loaded force readings in {csv_path.name}."
        )
    return sorted(points)


def steady_state_segments(points, window_s, maximum_variation_n):
    """Return the longest interval meeting duration and full-range limits."""
    times = [point[0] for point in points]
    forces = [point[1] for point in points]
    minimum_indices = deque()
    maximum_indices = deque()
    right = 0
    longest = None

    for left in range(len(points)):
        if right < left:
            right = left
        while right < len(points):
            force = forces[right]
            minimum = min(
                force,
                forces[minimum_indices[0]] if minimum_indices else force,
            )
            maximum = max(
                force,
                forces[maximum_indices[0]] if maximum_indices else force,
            )
            if maximum - minimum > maximum_variation_n:
                break

            while minimum_indices and forces[minimum_indices[-1]] >= force:
                minimum_indices.pop()
            minimum_indices.append(right)
            while maximum_indices and forces[maximum_indices[-1]] <= force:
                maximum_indices.pop()
            maximum_indices.append(right)
            right += 1

        end = right - 1
        if end >= left and times[end] - times[left] >= window_s:
            duration = times[end] - times[left]
            if longest is None or duration > longest["duration"]:
                segment_forces = forces[left : end + 1]
                longest = {
                    "start": times[left],
                    "end": times[end],
                    "duration": duration,
                    "average_force_n": mean(segment_forces),
                    "minimum_force_n": min(segment_forces),
                    "maximum_force_n": max(segment_forces),
                    "maximum_variation_n": (
                        max(segment_forces) - min(segment_forces)
                    ),
                    "sample_count": len(segment_forces),
                }

        if minimum_indices and minimum_indices[0] == left:
            minimum_indices.popleft()
        if maximum_indices and maximum_indices[0] == left:
            maximum_indices.popleft()

    return [longest] if longest is not None else []


def loaded_meter_readings(csv_path):
    required = {
        "timestamp",
        "source",
        "phase",
        "event_type",
        "current_A",
        "voltage_V",
    }
    currents = []
    voltages = []
    invalid = 0
    with csv_path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"CSV is missing electrical-reading columns: "
                f"{', '.join(sorted(missing))}"
            )
        for row in reader:
            if (
                row.get("phase") != LOADED_PHASE
                or row.get("event_type") != "reading"
            ):
                continue
            time_s = timestamp_seconds(row)
            if time_s is None:
                invalid += 1
                continue
            if row.get("source") == "current_meter":
                value = numeric_value(row.get("current_A"))
                if value is not None:
                    currents.append((time_s, value))
                else:
                    invalid += 1
            elif row.get("source") == "voltage_meter":
                value = numeric_value(row.get("voltage_V"))
                if value is not None:
                    voltages.append((time_s, value))
                else:
                    invalid += 1

    if invalid:
        print(
            f"Warning: ignored {invalid} invalid loaded meter reading(s) in "
            f"{csv_path.name}.",
            file=sys.stderr,
        )
    return sorted(currents), sorted(voltages)


def paired_power_in_interval(currents, voltages, start_s, end_s):
    """Pair closest same-phase readings once, matching the DAQ plotter."""
    pairs = []
    current_index = 0
    voltage_index = 0
    while current_index < len(currents) and voltage_index < len(voltages):
        current = currents[current_index]
        voltage = voltages[voltage_index]
        skew = current[0] - voltage[0]

        if skew < -POWER_MAX_SKEW_S:
            current_index += 1
            continue
        if skew > POWER_MAX_SKEW_S:
            voltage_index += 1
            continue

        absolute_skew = abs(skew)
        next_current_skew = (
            abs(currents[current_index + 1][0] - voltage[0])
            if current_index + 1 < len(currents)
            else math.inf
        )
        next_voltage_skew = (
            abs(current[0] - voltages[voltage_index + 1][0])
            if voltage_index + 1 < len(voltages)
            else math.inf
        )

        if next_current_skew < absolute_skew:
            current_index += 1
        elif next_voltage_skew < absolute_skew:
            voltage_index += 1
        else:
            midpoint = (current[0] + voltage[0]) / 2
            if start_s <= midpoint <= end_s:
                pairs.append(
                    {
                        "time": midpoint,
                        "current_a": current[1],
                        "voltage_v": voltage[1],
                        "power_w": current[1] * voltage[1],
                        "skew_s": absolute_skew,
                    }
                )
            current_index += 1
            voltage_index += 1
    return pairs


def analyze_corrected_csv(csv_path, window_s, maximum_variation_n):
    points = corrected_force_points(csv_path)
    segments = steady_state_segments(points, window_s, maximum_variation_n)
    if not segments:
        raise ValueError(
            f"No steady-state segment at least {window_s:g} s long with a "
            f"full-segment force range no greater than "
            f"{maximum_variation_n:g} N."
        )
    segment = segments[0]
    currents, voltages = loaded_meter_readings(csv_path)
    power_pairs = paired_power_in_interval(
        currents, voltages, segment["start"], segment["end"]
    )
    powers = [pair["power_w"] for pair in power_pairs]
    currents_in_segment = [pair["current_a"] for pair in power_pairs]
    voltages_in_segment = [pair["voltage_v"] for pair in power_pairs]
    skews = [pair["skew_s"] for pair in power_pairs]

    def average_or_empty(values):
        return mean(values) if values else ""

    start = datetime.fromtimestamp(segment["start"]).astimezone().isoformat(
        timespec="milliseconds"
    )
    end = datetime.fromtimestamp(segment["end"]).astimezone().isoformat(
        timespec="milliseconds"
    )
    summary = {
        "run_file": csv_path.name,
        "steady_start": start,
        "steady_end": end,
        "steady_duration_s": segment["duration"],
        "force_sample_count": segment["sample_count"],
        "mean_steady_thrust_N": segment["average_force_n"],
        "steady_force_min_N": segment["minimum_force_n"],
        "steady_force_max_N": segment["maximum_force_n"],
        "steady_force_range_N": segment["maximum_variation_n"],
        "mean_current_A": average_or_empty(currents_in_segment),
        "mean_voltage_V": average_or_empty(voltages_in_segment),
        "mean_electrical_power_W": average_or_empty(powers),
        "matched_power_pairs": len(power_pairs),
        "maximum_pair_skew_s": max(skews) if skews else "",
    }
    return summary


def write_run_summary(output_path, summaries):
    fieldnames = [
        "run_file",
        "steady_start",
        "steady_end",
        "steady_duration_s",
        "force_sample_count",
        "mean_steady_thrust_N",
        "steady_force_min_N",
        "steady_force_max_N",
        "steady_force_range_N",
        "mean_current_A",
        "mean_voltage_V",
        "mean_electrical_power_W",
        "matched_power_pairs",
        "maximum_pair_skew_s",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summaries)


def print_run_summary(summaries, output_path):
    print("\nLongest steady-state segment per run")
    print(
        f"{'Run':48} {'Duration (s)':>12} {'Mean thrust (N)':>17} "
        f"{'Mean power (W)':>17} {'Power pairs':>12}"
    )
    for summary in summaries:
        power = summary["mean_electrical_power_W"]
        power_text = f"{power:+.6g}" if power != "" else "n/a"
        print(
            f"{summary['run_file'][:48]:48} "
            f"{summary['steady_duration_s']:12.1f} "
            f"{summary['mean_steady_thrust_N']:+17.6g} "
            f"{power_text:>17} "
            f"{summary['matched_power_pairs']:12d}"
        )

    paired = [
        summary
        for summary in summaries
        if summary["mean_electrical_power_W"] != ""
    ]
    if len(paired) >= 2:
        thrusts = [summary["mean_steady_thrust_N"] for summary in paired]
        powers = [summary["mean_electrical_power_W"] for summary in paired]
        thrust_mean = mean(thrusts)
        power_mean = mean(powers)
        numerator = sum(
            (thrust - thrust_mean) * (power - power_mean)
            for thrust, power in zip(thrusts, powers)
        )
        denominator = math.sqrt(
            sum((thrust - thrust_mean) ** 2 for thrust in thrusts)
            * sum((power - power_mean) ** 2 for power in powers)
        )
        if denominator:
            print(
                "Across-run Pearson correlation (descriptive only): "
                f"r={numerator / denominator:+.4f} "
                f"(n={len(paired)} runs)."
            )
    print(f"Saved summary CSV: {output_path.resolve()}")


def phase_zero(rows, phase):
    """Average every valid Arduino ADC reading and timestamp in a zero phase."""
    counts = []
    times = []
    invalid_counts = 0
    invalid_timestamps = 0
    for row in rows:
        if (
            row.get("source") != "arduino"
            or row.get("event_type") != "reading"
            or row.get("phase") != phase
        ):
            continue
        value = numeric_adc(row)
        if value is None:
            invalid_counts += 1
            continue
        time_s = timestamp_seconds(row)
        if time_s is None:
            invalid_timestamps += 1
            continue
        counts.append(value)
        times.append(time_s)

    if invalid_counts:
        print(
            f"Warning: ignored {invalid_counts} invalid ADC value(s) in "
            f"{phase}.",
            file=sys.stderr,
        )
    if invalid_timestamps:
        print(
            f"Warning: ignored {invalid_timestamps} reading(s) with invalid "
            f"timestamps in {phase}.",
            file=sys.stderr,
        )
    if not counts:
        raise ValueError(
            f"No valid Arduino ADC readings with timestamps found in "
            f"phase {phase!r}."
        )
    return mean(counts), mean(times)


def corrected_fieldnames(fieldnames):
    derived_columns = {"adc_counts_corrected", "force_N_corrected"}
    names = [name for name in fieldnames if name not in derived_columns]
    anchor = "message" if "message" in names else "adc_counts"
    insertion_point = names.index(anchor) + 1
    names[insertion_point:insertion_point] = [
        "adc_counts_corrected",
        "force_N_corrected",
    ]
    return names


def calibration_slope(rows, input_path):
    for row in rows:
        message = row.get("message") or ""
        key = "calibration_slope_counts_per_g="
        if row.get("event_type") != "metadata" or key not in message:
            continue
        raw_slope = message.split(key, 1)[1].split(";", 1)[0].strip()
        slope = numeric_value(raw_slope)
        if slope is None or slope <= 0:
            raise ValueError(
                f"Invalid calibration sensitivity in {input_path.name}: "
                f"{raw_slope!r}"
            )
        return slope
    raise ValueError(
        f"No calibration_slope_counts_per_g metadata found in {input_path.name}."
    )


def correct_loaded_readings(
    rows,
    zero_before,
    before_time,
    zero_after,
    after_time,
    slope_counts_per_g,
):
    if after_time <= before_time:
        raise ValueError(
            "The zero-return readings must occur after the baseline readings."
        )

    invalid_counts = 0
    invalid_timestamps = 0
    corrected_count = 0
    for row in rows:
        row["adc_counts_corrected"] = ""
        row["force_N_corrected"] = ""
        if (
            row.get("source") != "arduino"
            or row.get("event_type") != "reading"
            or row.get("phase") != LOADED_PHASE
        ):
            continue

        value = numeric_adc(row)
        if value is None:
            invalid_counts += 1
            continue
        time_s = timestamp_seconds(row)
        if time_s is None:
            invalid_timestamps += 1
            continue

        fraction = (time_s - before_time) / (after_time - before_time)
        estimated_zero = zero_before + fraction * (zero_after - zero_before)
        corrected_counts = value - estimated_zero
        corrected_force = (
            corrected_counts / slope_counts_per_g * GRAM_FORCE_TO_NEWTON
        )
        row["adc_counts_corrected"] = str(corrected_counts)
        row["force_N_corrected"] = str(corrected_force)
        corrected_count += 1

    if invalid_counts:
        print(
            f"Warning: left {invalid_counts} loaded ADC reading(s) without "
            "corrected values because their counts were invalid.",
            file=sys.stderr,
        )
    if invalid_timestamps:
        print(
            f"Warning: left {invalid_timestamps} loaded ADC reading(s) without "
            "corrected values because their timestamps were invalid.",
            file=sys.stderr,
        )
    if not corrected_count:
        raise ValueError(
            f"No valid Arduino ADC readings found in phase {LOADED_PHASE!r}."
        )


def write_corrected_csv(output_path, fieldnames, rows):
    output_fields = corrected_fieldnames(fieldnames)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=output_fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return output_fields


def process_csv(input_path, output_path):
    fieldnames, rows = read_csv(input_path)
    zero_before, before_time = phase_zero(rows, BASELINE_PHASE)
    zero_after, after_time = phase_zero(rows, ZERO_RETURN_PHASE)
    slope_counts_per_g = calibration_slope(rows, input_path)
    correct_loaded_readings(
        rows,
        zero_before,
        before_time,
        zero_after,
        after_time,
        slope_counts_per_g,
    )
    output_fields = write_corrected_csv(output_path, fieldnames, rows)
    print(f"Mean initial zero ({BASELINE_PHASE}): {zero_before:,.3f} counts.")
    print(f"Mean returned zero ({ZERO_RETURN_PHASE}): {zero_after:,.3f} counts.")
    print(f"Zero-return shift: {zero_after - zero_before:+,.3f} counts.")
    print(f"Calibration sensitivity: {slope_counts_per_g:,.6g} counts/g.")
    print(f"Saved corrected CSV to: {output_path.resolve()}")
    return output_fields, rows


def plot_csv(args, rows):
    try:
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise SystemExit(
            "Matplotlib is required to plot data. Install it with: "
            "python -m pip install matplotlib"
        ) from error

    points = {variable: [] for variable in args.variables}
    skipped_timestamps = 0
    for row in rows:
        if row.get("source") != "arduino" or row.get("event_type") != "reading":
            continue
        if args.phase != "all" and row.get("phase") != args.phase:
            continue
        time_s = timestamp_seconds(row)
        if time_s is None:
            skipped_timestamps += 1
            continue

        values = {
            "raw": numeric_adc(row),
            "corrected": numeric_value(row.get("adc_counts_corrected")),
            "force_corrected": numeric_value(row.get("force_N_corrected")),
        }
        for variable in points:
            value = values[variable]
            if value is not None:
                points[variable].append((time_s, row.get("phase", ""), value))

    if skipped_timestamps:
        print(
            f"Warning: skipped {skipped_timestamps} row(s) with invalid "
            "timezone-aware timestamps.",
            file=sys.stderr,
        )
    available = [variable for variable in args.variables if points[variable]]
    for variable in args.variables:
        if not points[variable]:
            print(
                f"Warning: no {variable} ADC data for phase {args.phase!r}.",
                file=sys.stderr,
            )
    if not available:
        raise ValueError("No selected ADC data is available to plot.")

    origin = min(point[0] for variable in available for point in points[variable])
    figure, axes = plt.subplots(
        len(available),
        1,
        sharex=True,
        figsize=(11, max(3.0, 2.8 * len(available))),
        squeeze=False,
    )
    axes = [row[0] for row in axes]
    figure.suptitle(f"ADC zero correction: {args.csv_file.name}")
    labels = {
        "raw": ("Raw ADC counts", "ADC counts"),
        "corrected": (
            "Zero-corrected ADC counts",
            "ADC counts relative to baseline",
        ),
        "force_corrected": (
            "Zero-corrected force",
            "Force (N)",
        ),
    }

    for axis, variable in zip(axes, available):
        series = sorted(points[variable], key=lambda point: point[0])
        axis.plot(
            [point[0] - origin for point in series],
            [point[2] for point in series],
            marker=".",
            markersize=3,
            linewidth=0.9,
        )
        axis.set_title(labels[variable][0])
        axis.set_ylabel(labels[variable][1])
        axis.grid(True, alpha=0.3)
    axes[-1].set_xlabel("Time since first plotted ADC reading (s)")
    figure.tight_layout(rect=(0, 0, 1, 0.95))

    if args.save:
        output_path = args.save.expanduser()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output_path, dpi=180, bbox_inches="tight")
        print(f"Saved plot to: {output_path.resolve()}")
    if not args.no_show:
        plt.show()
    elif not args.save:
        print("Plot created; use --save IMAGE to write it to a file.")


def main():
    args = parse_args()
    if args.corrected_analysis:
        failures = []
        summaries = []
        for csv_path in args.csv_files:
            try:
                summaries.append(
                    analyze_corrected_csv(
                        csv_path,
                        args.steady_window_s,
                        args.steady_max_variation_n,
                    )
                )
            except (OSError, ValueError) as error:
                failures.append((csv_path, error))
                print(
                    f"Error analyzing {csv_path.name}: {error}",
                    file=sys.stderr,
                )
        summary_path = args.input_directory / SUMMARY_FILENAME
        if summaries:
            write_run_summary(summary_path, summaries)
            print_run_summary(summaries, summary_path)
        if failures:
            failed_files = ", ".join(path.name for path, _ in failures)
            raise SystemExit(
                f"Analyzed {len(args.csv_files) - len(failures)} of "
                f"{len(args.csv_files)} CSV file(s); failed: {failed_files}"
            )
        return

    failures = []
    batch_mode = args.input_directory is not None
    if batch_mode:
        args.output.mkdir(parents=True, exist_ok=True)
        if args.save:
            args.save.mkdir(parents=True, exist_ok=True)
        elif not args.no_plot:
            print(
                "Batch mode does not open one plot per run; use --save FOLDER "
                "to save plots."
            )

    for csv_path in args.csv_files:
        if batch_mode:
            output_path = args.output / f"{csv_path.stem}_corrected.csv"
        else:
            output_path = args.output
        args.csv_file = csv_path
        try:
            _, rows = process_csv(csv_path, output_path)
            if not args.no_plot and (not batch_mode or args.save):
                if batch_mode:
                    args.save = args.save / f"{csv_path.stem}_corrected.png"
                try:
                    plot_csv(args, rows)
                finally:
                    if batch_mode:
                        args.save = args.save.parent
        except (OSError, ValueError) as error:
            failures.append((csv_path, error))
            print(f"Error processing {csv_path.name}: {error}", file=sys.stderr)

    if failures:
        failed_files = ", ".join(path.name for path, _ in failures)
        raise SystemExit(
            f"Processed {len(args.csv_files) - len(failures)} of "
            f"{len(args.csv_files)} CSV file(s); failed: {failed_files}"
        )


if __name__ == "__main__":
    main()
