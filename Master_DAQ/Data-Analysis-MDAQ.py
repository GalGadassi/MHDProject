"""Correct ADC zeroing in a Master_DAQ CSV and plot raw/corrected counts.

Set CSV_FILE below to choose the input run. Relative paths start from this
script's folder.
"""

import argparse
import csv
import math
import sys
from datetime import datetime
from pathlib import Path
from statistics import mean

# USER SETTING: choose the CSV to process. Relative paths use this folder.
CSV_FILE = r"2026-12-07\16-03-57_master_daq.csv"#"2026-12-07\15-17-26_master_daq.csv"

BASELINE_PHASE = "step_1_baseline"
LOADED_PHASE = "step_2_loaded"
ZERO_RETURN_PHASE = "step_3_zero_return"
REQUIRED_COLUMNS = {"timestamp", "source", "phase", "event_type", "adc_counts"}
VARIABLES = ("raw", "corrected")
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
        help="Output CSV path (default: INPUT_corrected.csv)",
    )
    parser.add_argument(
        "--variables",
        nargs="+",
        choices=VARIABLES,
        default=list(VARIABLES),
        metavar="VARIABLE",
        help="ADC series to plot (default: raw and corrected)",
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
        metavar="IMAGE",
        help="Save the plot to an image file",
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
    args = parser.parse_args()
    if not CSV_FILE.strip():
        parser.error(
            "Set CSV_FILE near the top of Data-Analysis-MDAQ.py before running."
        )
    csv_path = Path(CSV_FILE).expanduser()
    if not csv_path.is_absolute():
        csv_path = Path(__file__).resolve().parent / csv_path
    if not csv_path.is_file():
        parser.error(f"CSV_FILE does not point to a file: {csv_path}")
    args.csv_file = csv_path
    if args.output is None:
        args.output = args.csv_file.with_name(
            f"{args.csv_file.stem}_corrected.csv"
        )
    else:
        args.output = args.output.expanduser()
    if args.csv_file.resolve() == args.output.resolve():
        parser.error("Output CSV must be different from the input CSV.")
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
    names = [name for name in fieldnames if name != "adc_counts_corrected"]
    anchor = "message" if "message" in names else "adc_counts"
    insertion_point = names.index(anchor) + 1
    names.insert(insertion_point, "adc_counts_corrected")
    return names


def correct_loaded_readings(rows, zero_before, before_time, zero_after, after_time):
    if after_time <= before_time:
        raise ValueError(
            "The zero-return readings must occur after the baseline readings."
        )

    invalid_counts = 0
    invalid_timestamps = 0
    corrected_count = 0
    for row in rows:
        row["adc_counts_corrected"] = ""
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
        row["adc_counts_corrected"] = str(value - estimated_zero)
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
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=output_fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return output_fields


def process_csv(input_path, output_path):
    fieldnames, rows = read_csv(input_path)
    zero_before, before_time = phase_zero(rows, BASELINE_PHASE)
    zero_after, after_time = phase_zero(rows, ZERO_RETURN_PHASE)
    correct_loaded_readings(
        rows, zero_before, before_time, zero_after, after_time
    )
    output_fields = write_corrected_csv(output_path, fieldnames, rows)
    print(f"Mean initial zero ({BASELINE_PHASE}): {zero_before:,.3f} counts.")
    print(f"Mean returned zero ({ZERO_RETURN_PHASE}): {zero_after:,.3f} counts.")
    print(f"Zero-return shift: {zero_after - zero_before:+,.3f} counts.")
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
    try:
        _, rows = process_csv(args.csv_file, args.output)
        if not args.no_plot:
            plot_csv(args, rows)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
