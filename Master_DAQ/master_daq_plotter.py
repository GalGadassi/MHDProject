"""Plot variables from a Master_DAQ event-based CSV.

Set CSV_FILE and the corrected-data switches below to choose the input run
and load-cell series. Relative paths start from this script's folder. Use
command-line options to select variables/phases, adjust power matching or
line-gap limits, and save the figure.
"""

import argparse
import csv
import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


# USER SETTING: choose the CSV to plot. On Windows, use a raw string for an
# absolute path, e.g. r"C:\path\to\run.csv"; relative paths use this folder.
CSV_FILE = r"2026-12-07_corrected" #\15-05-53_master_daq_corrected.csv"
USE_CORRECTED_ADC = True
USE_CORRECTED_FORCE = True

# Map plot options to their CSV fields, labels, units, and event sources.
VARIABLES = ("current", "voltage", "adc", "force", "power")

# Define supported DAQ phases and the colors used to shade capture intervals.
PHASES = (
    "starting",
    "step_1_baseline",
    "step_2_loaded",
    "step_3_zero_return",
    "between_steps",
)
PHASE_LABELS = {
    "step_1_baseline": "Unloaded baseline",
    "step_2_loaded": "Loaded measurement",
    "step_3_zero_return": "Zero-return check",
}
PHASE_COLORS = {
    "step_1_baseline": "tab:blue",
    "step_2_loaded": "tab:orange",
    "step_3_zero_return": "tab:green",
}
REQUIRED_COLUMNS = {"timestamp", "source", "phase", "event_type"}
RUN_FILENAME = re.compile(
    r"^\d{2}-\d{2}-\d{2}_master_daq.*\.csv$",
    re.IGNORECASE,
)


def variable_columns():
    """Return the selected raw or corrected load-cell CSV fields."""
    adc_column = (
        "adc_counts_corrected" if USE_CORRECTED_ADC else "adc_counts"
    )
    force_column = "force_N_corrected" if USE_CORRECTED_FORCE else "force_N"
    adc_name = "Zero-corrected ADC" if USE_CORRECTED_ADC else "Raw ADC"
    force_name = (
        "Zero-corrected force" if USE_CORRECTED_FORCE else "Raw force"
    )
    return {
        "current": ("current_A", "Current", "A", "current_meter"),
        "voltage": ("voltage_V", "Voltage", "V", "voltage_meter"),
        "adc": (adc_column, adc_name, "counts", "arduino"),
        "force": (force_column, force_name, "N", "arduino"),
    }


# Store parsed CSV events and numeric plot points in compact immutable records.
@dataclass(frozen=True)
class Event:
    time_s: float
    source: str
    phase: str
    event_type: str
    row: dict


@dataclass(frozen=True)
class Point:
    time_s: float
    phase: str
    value: float


def parse_args():
    # Read plotting options, resolve CSV_FILE, and reject invalid settings.
    parser = argparse.ArgumentParser(
        description="Plot time-series data from a Master_DAQ CSV."
    )
    parser.add_argument(
        "--variables",
        nargs="+",
        choices=VARIABLES,
        default=list(VARIABLES),
        metavar="VARIABLE",
        help="Variables to plot (default: all)",
    )
    parser.add_argument(
        "--phase",
        choices=("all",) + PHASES,
        default="all",
        help="Restrict readings and phase shading to one phase",
    )
    parser.add_argument(
        "--power-max-skew",
        type=float,
        default=0.1,
        metavar="SECONDS",
        help=(
            "Maximum current/voltage timestamp difference to calculate "
            "power (default: 0.1 s)"
        ),
    )
    parser.add_argument(
        "--max-line-gap",
        type=float,
        default=1.0,
        metavar="SECONDS",
        help="Break plotted lines across larger gaps (default: 1 s)",
    )
    parser.add_argument(
        "--save",
        type=Path,
        metavar="IMAGE",
        help="Save one plot as an image, or batch plots in an output folder",
    )
    parser.add_argument(
        "--no-show",
        action="store_true",
        help="Do not open a Matplotlib window (useful with --save/headless runs)",
    )
    args = parser.parse_args()
    if not CSV_FILE.strip():
        parser.error(
            "Set CSV_FILE near the top of master_daq_plotter.py before running."
        )
    csv_path = Path(CSV_FILE).expanduser()
    if not csv_path.is_absolute():
        csv_path = Path(__file__).resolve().parent / csv_path
    if csv_path.is_dir():
        args.input_directory = csv_path
        args.csv_files = sorted(
            path
            for path in csv_path.iterdir()
            if path.is_file() and RUN_FILENAME.fullmatch(path.name)
        )
        if not args.csv_files:
            parser.error(
                f"No matching HH-MM-SS_master_daq*.csv files found in: "
                f"{csv_path}"
            )
        if args.save and args.save.suffix:
            parser.error("For folder input, --save must be an output folder.")
        if args.no_show and args.save is None:
            parser.error("For folder input with --no-show, provide --save FOLDER.")
    elif csv_path.is_file():
        args.input_directory = None
        args.csv_files = [csv_path]
    else:
        parser.error(f"CSV_FILE does not point to a CSV file or folder: {csv_path}")
    if args.save:
        args.save = args.save.expanduser()
    if not math.isfinite(args.power_max_skew) or args.power_max_skew < 0:
        parser.error("--power-max-skew must be a non-negative finite number")
    if not math.isfinite(args.max_line_gap) or args.max_line_gap <= 0:
        parser.error("--max-line-gap must be a positive finite number")
    args.variables = list(dict.fromkeys(args.variables))
    return args


def read_events(csv_path, required_columns=()):
    # Load valid timezone-aware events and sort them chronologically.
    events = []
    skipped_timestamps = 0
    with csv_path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        required = REQUIRED_COLUMNS.union(required_columns)
        missing = required.difference(reader.fieldnames or [])
        if missing:
            correction_hint = ""
            corrected_columns = {
                "adc_counts_corrected",
                "force_N_corrected",
            }
            if missing.intersection(corrected_columns):
                correction_hint = (
                    " Use a corrected CSV from Data-Analysis-MDAQ.py, or "
                    "disable the corresponding corrected-data setting."
                )
            raise ValueError(
                f"CSV is missing required columns: "
                f"{', '.join(sorted(missing))}.{correction_hint}"
            )

        for line_no, row in enumerate(reader, start=2):
            try:
                raw_timestamp = (row.get("timestamp") or "").strip()
                timestamp = datetime.fromisoformat(raw_timestamp)
                if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                    raise ValueError("timestamp has no UTC offset")
            except (TypeError, ValueError) as error:
                skipped_timestamps += 1
                print(
                    f"Warning: skipping CSV line {line_no} with invalid "
                    f"timezone-aware timestamp: {error}",
                    file=sys.stderr,
                )
                continue

            events.append(
                Event(
                    time_s=timestamp.timestamp(),
                    source=row["source"],
                    phase=row["phase"],
                    event_type=row["event_type"],
                    row=row,
                )
            )

    if not events:
        raise ValueError("The CSV contains no rows with valid timestamps.")
    if skipped_timestamps:
        print(
            f"Skipped {skipped_timestamps} row(s) with invalid timestamps.",
            file=sys.stderr,
        )
    return sorted(events, key=lambda event: event.time_s)


def selected(event, phase):
    # Apply the optional phase filter consistently to each data series.
    return phase == "all" or event.phase == phase


def reading_points(events, variable, phase):
    # Extract finite numeric values from the correct source and CSV column.
    column, _, _, expected_source = variable_columns()[variable]
    points = []
    skipped_values = 0
    for event in events:
        if (
            event.event_type != "reading"
            or event.source != expected_source
            or not selected(event, phase)
        ):
            continue
        raw_value = event.row.get(column, "")
        if raw_value is None or not raw_value.strip():
            continue
        try:
            value = float(raw_value)
        except ValueError:
            skipped_values += 1
            continue
        if not math.isfinite(value):
            skipped_values += 1
            continue
        points.append(Point(event.time_s, event.phase, value))
    if skipped_values:
        print(
            f"Warning: skipped {skipped_values} invalid {variable} value(s).",
            file=sys.stderr,
        )
    return points


def pair_power(current_points, voltage_points, max_skew_s):
    """Pair nearby same-phase readings once each; do not interpolate or reuse."""
    current_by_phase = defaultdict(list)
    voltage_by_phase = defaultdict(list)
    for point in current_points:
        current_by_phase[point.phase].append(point)
    for point in voltage_points:
        voltage_by_phase[point.phase].append(point)

    power_points = []
    pair_skews = []
    unmatched_current = 0
    unmatched_voltage = 0

    for phase in sorted(set(current_by_phase) | set(voltage_by_phase)):
        currents = current_by_phase[phase]
        voltages = voltage_by_phase[phase]
        i = 0
        j = 0
        while i < len(currents) and j < len(voltages):
            current = currents[i]
            voltage = voltages[j]
            skew = current.time_s - voltage.time_s

            if skew < -max_skew_s:
                unmatched_current += 1
                i += 1
                continue
            if skew > max_skew_s:
                unmatched_voltage += 1
                j += 1
                continue

            # Keep the closest chronological pair when the next sample is nearer.
            absolute_skew = abs(skew)
            next_current_skew = (
                abs(currents[i + 1].time_s - voltage.time_s)
                if i + 1 < len(currents)
                else math.inf
            )
            next_voltage_skew = (
                abs(current.time_s - voltages[j + 1].time_s)
                if j + 1 < len(voltages)
                else math.inf
            )

            if next_current_skew < absolute_skew:
                unmatched_current += 1
                i += 1
            elif next_voltage_skew < absolute_skew:
                unmatched_voltage += 1
                j += 1
            else:
                power_points.append(
                    Point(
                        (current.time_s + voltage.time_s) / 2,
                        phase,
                        current.value * voltage.value,
                    )
                )
                pair_skews.append(absolute_skew)
                i += 1
                j += 1

        unmatched_current += len(currents) - i
        unmatched_voltage += len(voltages) - j

    return power_points, pair_skews, unmatched_current, unmatched_voltage


def phase_spans(events, phase_filter, origin_s, end_s):
    # Convert phase boundary events to elapsed-time intervals for plot shading.
    open_phases = {}
    spans = []
    for event in events:
        if phase_filter != "all" and event.phase != phase_filter:
            continue
        if event.event_type == "phase_start":
            open_phases[event.phase] = event.time_s
        elif event.event_type == "phase_end":
            start = open_phases.pop(event.phase, None)
            if start is not None and event.time_s >= start:
                spans.append((event.phase, start - origin_s, event.time_s - origin_s))

    for phase, start in open_phases.items():
        spans.append((phase, start - origin_s, end_s - origin_s))
    return spans


def plot_line(axis, points, origin_s, color, max_line_gap_s):
    # Plot points in time order and break lines at phase changes or long gaps.
    points.sort(key=lambda point: point.time_s)
    x_values = []
    y_values = []
    previous = None
    for point in points:
        x_value = point.time_s - origin_s
        if previous is not None and (
            point.phase != previous.phase
            or x_value - (previous.time_s - origin_s) > max_line_gap_s
        ):
            x_values.append(math.nan)
            y_values.append(math.nan)
        x_values.append(x_value)
        y_values.append(point.value)
        previous = point

    axis.plot(
        x_values,
        y_values,
        color=color,
        marker=".",
        markersize=3,
        linewidth=0.9,
    )


def create_plot(args, events):
    # Prepare selected series, including asynchronous power pairs if requested.
    try:
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch
    except ImportError as error:
        raise SystemExit(
            "Matplotlib is required to plot data. Install it with: "
            "python -m pip install matplotlib"
        ) from error

    origin_s = min(event.time_s for event in events)
    end_s = max(event.time_s for event in events)
    points_by_variable = {
        variable: reading_points(events, variable, args.phase)
        for variable in ("current", "voltage", "adc", "force")
    }

    if "power" in args.variables:
        power, skews, unmatched_current, unmatched_voltage = pair_power(
            points_by_variable["current"],
            points_by_variable["voltage"],
            args.power_max_skew,
        )
        points_by_variable["power"] = power
        print(
            f"Power pairs: {len(power)}; maximum allowed current/voltage "
            f"skew: {args.power_max_skew:g} s."
        )
        if skews:
            print(
                f"Matched skew: median {sorted(skews)[len(skews) // 2]:.4g} s, "
                f"maximum {max(skews):.4g} s."
            )
        if unmatched_current or unmatched_voltage:
            print(
                f"Unpaired meter readings within the selected phase filter: "
                f"{unmatched_current} current, {unmatched_voltage} voltage."
            )

    available = []
    for variable in args.variables:
        if points_by_variable.get(variable):
            available.append(variable)
        else:
            print(
                f"Warning: no {variable} data to plot for phase "
                f"{args.phase!r}; omitting that panel.",
                file=sys.stderr,
            )
    if not available:
        raise ValueError(
            "No selected variables have plottable data. Check the CSV, "
            "phase filter, and power skew limit."
        )

    # Create stacked panels that share a single elapsed-time axis.
    figure, axes = plt.subplots(
        len(available),
        1,
        sharex=True,
        figsize=(11, max(3.0, 2.5 * len(available))),
        squeeze=False,
    )
    axes = [row[0] for row in axes]
    figure.suptitle(
        f"Master DAQ: {args.csv_file.name}\n"
        "Elapsed time from first CSV event"
    )

    # Shade recorded capture phases and add a compact legend.
    spans = phase_spans(events, args.phase, origin_s, end_s)
    phase_handles = []
    for phase, start_x, end_x in spans:
        color = PHASE_COLORS.get(phase, "0.8")
        for axis in axes:
            axis.axvspan(
                start_x,
                end_x,
                color=color,
                alpha=0.10,
                linewidth=0,
            )
        if phase in PHASE_LABELS:
            phase_handles.append(
                Patch(
                    facecolor=color,
                    alpha=0.20,
                    label=PHASE_LABELS[phase],
                )
            )

    labels = {
        "current": "Current (A)",
        "voltage": "Voltage (V)",
        "adc": (
            "Zero-corrected \n ADC counts \n(relative to zero)"
            if USE_CORRECTED_ADC
            else "Raw ADC counts"
        ),
        "force": (
            "Zero-corrected\nforce (N)"
            if USE_CORRECTED_FORCE
            else "Raw force (N)"
        ),
        "power": "Power (W)",
    }
    # Draw each available series with its unit label and a common time scale.
    for index, (axis, variable) in enumerate(zip(axes, available)):
        plot_line(
            axis,
            points_by_variable[variable],
            origin_s,
            f"C{index}",
            args.max_line_gap,
        )
        axis.set_ylabel(labels[variable], fontsize="small")
        axis.grid(True, alpha=0.3)
        if index == 0 and phase_handles:
            axis.legend(handles=phase_handles, loc="best", fontsize="small")

    axes[-1].set_xlabel("Time since first CSV event (s)")
    figure.align_ylabels(axes)
    figure.tight_layout(rect=(0, 0, 1, 0.94), h_pad=2.5)

    # Save the requested image, then show the interactive window unless disabled.
    if args.save:
        output_path = args.save.expanduser()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output_path, dpi=180, bbox_inches="tight")
        print(f"Saved plot to: {output_path.resolve()}")
    if not args.no_show:
        plt.show(block=True)
    elif not args.save:
        print("Plot created; use --save IMAGE to write it to a file.")
    plt.close(figure)


def main():
    # Plot each configured CSV; blocking display makes folder plots sequential.
    args = parse_args()
    batch_mode = args.input_directory is not None
    save_directory = args.save if batch_mode else None
    if save_directory is not None:
        save_directory.mkdir(parents=True, exist_ok=True)

    required_columns = set()
    if USE_CORRECTED_ADC:
        required_columns.add("adc_counts_corrected")
    if USE_CORRECTED_FORCE:
        required_columns.add("force_N_corrected")

    failures = []
    for csv_path in args.csv_files:
        args.csv_file = csv_path
        if batch_mode and save_directory is not None:
            args.save = save_directory / f"{csv_path.stem}.png"
        try:
            events = read_events(csv_path, required_columns)
            create_plot(args, events)
        except (OSError, ValueError) as error:
            failures.append((csv_path, error))
            print(f"Error plotting {csv_path.name}: {error}", file=sys.stderr)

    if failures:
        failed_files = ", ".join(path.name for path, _ in failures)
        raise SystemExit(
            f"Plotted {len(args.csv_files) - len(failures)} of "
            f"{len(args.csv_files)} CSV file(s); failed: {failed_files}"
        )


if __name__ == "__main__":
    main()