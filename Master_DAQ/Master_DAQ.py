"""Acquire BK 2831E meter readings and HX711 load-cell data together.

Each instrument reading is written as its own event row. Rows are not paired
or resampled, so timestamps and source labels preserve acquisition timing
differences. Arduino milliseconds are retained alongside the PC's local,
timezone-aware ISO timestamp.
"""

import argparse
import csv
import math
import queue
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from statistics import mean

import pyvisa
import serial


GRAM_FORCE_TO_NEWTON = 0.00980665
TIMEOUT_MS = 10000
BAUD_RATE = 115200
CSV_HEADER = [
    "timestamp",
    "source",
    "phase",
    "event_type",
    "current_A",
    "voltage_V",
    "arduino_milliseconds",
    "adc_counts",
    "force_N",
    "message",
]
STOP_WRITER = object()


def timestamp_now():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def read_calibration(path):
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        required = {"mass_g", "step_counts"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Missing calibration columns in {path}")

        for line_no, row in enumerate(reader, start=2):
            try:
                mass = float(row["mass_g"])
                counts = float(row["step_counts"])
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Invalid calibration number in {path.name}, "
                    f"line {line_no}"
                ) from error

            if mass <= 0 or not math.isfinite(mass) or not math.isfinite(counts):
                raise ValueError(
                    f"Invalid calibration measurement in {path.name}, "
                    f"line {line_no}"
                )
            rows.append((mass, counts))

    if not rows:
        raise ValueError(f"No calibration measurements found in {path}")
    return rows


def resolve_calibration(filename, load_cell_directory):
    path = Path(filename).expanduser()
    if not path.is_absolute():
        path = load_cell_directory / path
    if not path.is_file():
        raise FileNotFoundError(f"Calibration CSV not found: {path}")
    return path


def configure_serial_meter(meter):
    meter.baud_rate = 9600
    meter.data_bits = 8
    meter.parity = pyvisa.constants.Parity.none
    meter.stop_bits = pyvisa.constants.StopBits.one
    meter.timeout = TIMEOUT_MS
    meter.write_termination = "\n"
    meter.read_termination = "\n"


def make_event(source, phase, event_type, **values):
    event = {
        "timestamp": timestamp_now(),
        "monotonic": time.monotonic(),
        "source": source,
        "phase": phase,
        "event_type": event_type,
        "current_A": "",
        "voltage_V": "",
        "arduino_milliseconds": "",
        "adc_counts": "",
        "force_N": "",
        "message": "",
    }
    event.update(values)
    return event


def current_phase(phase_state, phase_lock):
    with phase_lock:
        return phase_state["phase"], phase_state["active"], phase_state["baseline"]


def meter_worker(
    meter,
    source,
    value_column,
    interval_s,
    events,
    phase_state,
    phase_lock,
    stop_event,
):
    next_sample = time.monotonic()
    while not stop_event.is_set():
        delay = next_sample - time.monotonic()
        if delay > 0 and stop_event.wait(delay):
            break

        phase, _, _ = current_phase(phase_state, phase_lock)
        try:
            response = meter.query(":FETCh?").strip()
            value = float(response)
            if not math.isfinite(value):
                raise ValueError(f"Non-finite meter response: {response!r}")
            event = make_event(
                source,
                phase,
                "reading",
                **{value_column: f"{value:.10g}"},
            )
        except (pyvisa.errors.VisaIOError, ValueError) as error:
            event = make_event(
                source,
                phase,
                "error",
                message=f"Read failed: {error}",
            )
        events.put(event)

        next_sample += interval_s
        now = time.monotonic()
        while next_sample <= now:
            next_sample += interval_s


def arduino_worker(
    ser,
    events,
    readings,
    phase_state,
    phase_lock,
    serial_lock,
    stop_event,
    worker_errors,
):
    while not stop_event.is_set():
        try:
            with serial_lock:
                raw_line = ser.readline()
                phase, active, baseline = current_phase(
                    phase_state, phase_lock
                )
        except (serial.SerialException, OSError) as error:
            phase, _, _ = current_phase(phase_state, phase_lock)
            events.put(
                make_event(
                    "arduino",
                    phase,
                    "error",
                    message=f"Serial read failed: {error}",
                )
            )
            worker_errors.put(f"Arduino serial read failed: {error}")
            stop_event.set()
            return

        if not raw_line:
            continue

        line = raw_line.decode("ascii", errors="replace").strip()
        if line.startswith("#"):
            events.put(make_event("arduino", phase, "status", message=line))
            continue

        try:
            arduino_ms, counts = map(int, line.split(","))
        except ValueError:
            events.put(
                make_event(
                    "arduino",
                    phase,
                    "error",
                    message=f"Invalid Arduino line: {line!r}",
                )
            )
            continue

        force = ""
        if phase == "step_2_loaded" and baseline is not None:
            force = (
                (counts - baseline)
                / phase_state["slope"]
                * GRAM_FORCE_TO_NEWTON
            )

        event = make_event(
            "arduino",
            phase,
            "reading",
            arduino_milliseconds=arduino_ms,
            adc_counts=counts,
            force_N=f"{force:.10g}" if force != "" else "",
        )
        events.put(event)
        if active:
            readings.put((event["monotonic"], arduino_ms, counts))


def event_writer(csv_file, events, latest, latest_lock, phase_state, phase_lock,
                 display_paused, stop_event, worker_errors):
    writer = csv.writer(csv_file)
    last_display = 0.0
    try:
        while True:
            try:
                event = events.get(timeout=0.25)
            except queue.Empty:
                event = None

            if event is STOP_WRITER:
                return
            if event is not None:
                writer.writerow([event[column] for column in CSV_HEADER])
                csv_file.flush()

                with latest_lock:
                    if event["event_type"] == "reading":
                        if event["source"] == "current_meter":
                            latest["current"] = (
                                event["monotonic"],
                                event["current_A"],
                            )
                        elif event["source"] == "voltage_meter":
                            latest["voltage"] = (
                                event["monotonic"],
                                event["voltage_V"],
                            )
                        elif event["source"] == "arduino":
                            latest["arduino"] = (
                                event["monotonic"],
                                event["adc_counts"],
                            )
                    if event["event_type"] == "error":
                        latest["error"] = (
                            event["monotonic"],
                            f'{event["source"]}: {event["message"]}',
                        )

                if event["event_type"] == "phase_end":
                    continue

            if display_paused.is_set():
                continue

            now = time.monotonic()
            if now - last_display < 0.5:
                continue
            last_display = now
            phase, phase_start, baseline, slope = read_display_phase(
                phase_state, phase_lock
            )
            with latest_lock:
                current = latest.get("current")
                voltage = latest.get("voltage")
                arduino = latest.get("arduino")
                last_error = latest.get("error")

            current_text = display_value(current, now, " A")
            voltage_text = display_value(voltage, now, " V")
            load_text = "n/a"
            if (
                arduino is not None
                and baseline is not None
                and phase == "step_2_loaded"
                and arduino[0] >= phase_start
            ):
                force = (
                    (float(arduino[1]) - baseline)
                    / slope
                    * GRAM_FORCE_TO_NEWTON
                )
                load_text = f"{force:+.5f} N ({now - arduino[0]:.1f}s old)"

            error_text = ""
            if last_error is not None:
                error_text = (
                    f' | Last error ({now - last_error[0]:.0f}s ago): '
                    f'{last_error[1][:35]}'
                )
            status = (
                f"Live [{phase}] I={current_text} | V={voltage_text} "
                f"| Load={load_text}{error_text}"
            )
            print("\r" + status[:180].ljust(180), end="", flush=True)
    except OSError as error:
        worker_errors.put(f"CSV write failed: {error}")
        stop_event.set()


def display_value(sample, now, unit):
    if sample is None:
        return "n/a"
    return f'{float(sample[1]):.6g}{unit} ({now - sample[0]:.1f}s old)'


def read_display_phase(phase_state, phase_lock):
    with phase_lock:
        return (
            phase_state["phase"],
            phase_state["phase_start"],
            phase_state["baseline"],
            phase_state["slope"],
        )


def set_phase(
    phase,
    active,
    ser,
    events,
    phase_state,
    phase_lock,
    serial_lock,
    readings,
    clear_serial=False,
):
    marker_phase = phase
    with serial_lock:
        if clear_serial:
            ser.reset_input_buffer()
            while True:
                try:
                    readings.get_nowait()
                except queue.Empty:
                    break

        phase_start = time.monotonic()
        with phase_lock:
            if not active:
                marker_phase = phase_state["phase"]
            phase_state["phase"] = phase
            phase_state["active"] = active
            phase_state["phase_start"] = phase_start
        events.put(
            make_event(
                "controller",
                marker_phase,
                "phase_start" if active else "phase_end",
                message=(
                    "Capture phase started"
                    if active
                    else f"Capture phase ended: {marker_phase}"
                ),
            )
        )
    return phase_start


def prompt_for_phase(description, display_paused):
    display_paused.set()
    print("\r" + " " * 180 + "\r", end="", flush=True)
    input(f"\n{description}\nLet the load cell settle, then press Enter: ")
    display_paused.clear()


def check_worker_errors(worker_errors):
    try:
        message = worker_errors.get_nowait()
    except queue.Empty:
        return
    raise RuntimeError(message)


def capture_phase(
    phase,
    duration_s,
    window_s,
    slope,
    ser,
    events,
    readings,
    phase_state,
    phase_lock,
    serial_lock,
    display_paused,
    worker_errors,
    baseline=None,
):
    if phase == "step_1_baseline":
        description = "STEP 1: REMOVE ALL WEIGHT."
    elif phase == "step_2_loaded":
        description = "STEP 2: PLACE THE OBJECT ON THE LOAD CELL."
    else:
        description = "STEP 3: REMOVE THE OBJECT (ZERO-RETURN CHECK)."

    prompt_for_phase(description, display_paused)
    with phase_lock:
        phase_state["baseline"] = baseline
    start = set_phase(
        phase,
        True,
        ser,
        events,
        phase_state,
        phase_lock,
        serial_lock,
        readings,
        clear_serial=True,
    )
    deadline = start + duration_s if duration_s is not None else None
    first_readings = []
    recent_readings = deque()
    interrupted = False

    if deadline is None:
        print("Recording loaded measurement until Ctrl+C...")
    else:
        print(f"Recording {phase} for {duration_s:g} seconds...")

    try:
        while deadline is None or time.monotonic() < deadline:
            check_worker_errors(worker_errors)
            timeout = 0.25
            if deadline is not None:
                timeout = max(0.01, min(timeout, deadline - time.monotonic()))
            try:
                sample_time, _, counts = readings.get(timeout=timeout)
            except queue.Empty:
                continue

            if deadline is not None and sample_time > deadline:
                continue
            elapsed = sample_time - start
            if elapsed < 0:
                continue
            if elapsed <= window_s:
                first_readings.append(counts)
            recent_readings.append((elapsed, counts))
            while recent_readings and recent_readings[0][0] < elapsed - window_s:
                recent_readings.popleft()
    except KeyboardInterrupt:
        if deadline is not None:
            raise
        interrupted = True
        print("\nCtrl+C received. Ending loaded measurement...")
    finally:
        set_phase(
            "between_steps",
            False,
            ser,
            events,
            phase_state,
            phase_lock,
            serial_lock,
            readings,
        )

    while True:
        try:
            sample_time, _, counts = readings.get_nowait()
        except queue.Empty:
            break
        elapsed = sample_time - start
        if elapsed < 0 or (deadline is not None and sample_time > deadline):
            continue
        if elapsed <= window_s:
            first_readings.append(counts)
        recent_readings.append((elapsed, counts))
        while recent_readings and recent_readings[0][0] < elapsed - window_s:
            recent_readings.popleft()

    if len(first_readings) < 10 or not recent_readings:
        raise RuntimeError(
            f"Too few Arduino readings during {phase}; check the serial streamer."
        )

    initial = mean(first_readings)
    final = mean(counts for _, counts in recent_readings)
    drift_g = (final - initial) / slope
    print(f"Average ADC: {final:,.1f} counts")
    print(f"Drift during phase: {drift_g:+.3f} g-equivalent")
    if phase == "step_2_loaded" and interrupted:
        print("Loaded capture stopped by the user.")
    return final, drift_g


def unique_output_path(script_directory, run_started_at):
    date_folder = script_directory / run_started_at.strftime("%Y-%m-%d")
    date_folder.mkdir(parents=True, exist_ok=True)
    stem = f"{run_started_at.strftime('%H-%M-%S')}_master_daq"
    path = date_folder / f"{stem}.csv"
    suffix = 1
    while path.exists():
        path = date_folder / f"{stem}_{suffix:03d}.csv"
        suffix += 1
    return path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Acquire two BK 2831E meters and an Arduino HX711 stream."
    )
    ##CHANGE THESE TO MATCH THE COM PORTS IN DEVICE MANAGER
    parser.add_argument("--current-resource", default="ASRL9::INSTR")
    parser.add_argument("--voltage-resource", default="ASRL11::INSTR")
    parser.add_argument("--arduino-port", default="COM8")
    parser.add_argument("--sample-interval", type=float, default=0.04)
    parser.add_argument("--seconds", type=float, default=20.0)
    parser.add_argument("--window", type=float, default=6.0)
    parser.add_argument(
        "--low",
        default="LCL005_lowmass_20261115_161818_summary.csv",
        help="Low-mass calibration CSV, relative to the Load_Cell folder",
    )
    parser.add_argument(
        "--high",
        default="LCL005_calibration_20261112_160539_summary.csv",
        help="Higher-mass calibration CSV, relative to the Load_Cell folder",
    )
    args = parser.parse_args()
    if not math.isfinite(args.sample_interval) or args.sample_interval <= 0:
        parser.error("--sample-interval must be a positive finite number")
    if (
        not math.isfinite(args.seconds)
        or not math.isfinite(args.window)
        or args.window < 2
        or args.seconds <= 2 * args.window
    ):
        parser.error("Use --seconds > 2*--window and --window >= 2")
    return args


def main():
    args = parse_args()
    script_directory = Path(__file__).resolve().parent
    load_cell_directory = script_directory.parent / "Load_Cell"
    low_path = resolve_calibration(args.low, load_cell_directory)
    high_path = resolve_calibration(args.high, load_cell_directory)
    calibration = read_calibration(low_path) + read_calibration(high_path)
    slope = sum(mass * counts for mass, counts in calibration) / sum(
        mass**2 for mass, _ in calibration
    )
    if abs(slope) < 1:
        raise ValueError("Invalid linear calibration sensitivity.")
    minimum_mass = min(mass for mass, _ in calibration)
    maximum_mass = max(mass for mass, _ in calibration)

    run_started_at = datetime.now().astimezone()
    csv_path = unique_output_path(script_directory, run_started_at)
    resource_manager = None
    current_meter = None
    voltage_meter = None
    ser = None
    stop_event = threading.Event()
    display_paused = threading.Event()
    events = queue.Queue()
    readings = queue.Queue()
    worker_errors = queue.Queue()
    phase_lock = threading.Lock()
    serial_lock = threading.Lock()
    latest_lock = threading.Lock()
    latest = {}
    phase_state = {
        "phase": "starting",
        "active": False,
        "phase_start": time.monotonic(),
        "baseline": None,
        "slope": slope,
    }
    threads = []
    csv_file = None

    try:
        resource_manager = pyvisa.ResourceManager()
        current_meter = resource_manager.open_resource(args.current_resource)
        voltage_meter = resource_manager.open_resource(args.voltage_resource)
        configure_serial_meter(current_meter)
        configure_serial_meter(voltage_meter)

        print(f"Current meter: {current_meter.query('*IDN?').strip()}")
        print(f"Connected through: {args.current_resource}")
        print(f"Voltage meter: {voltage_meter.query('*IDN?').strip()}")
        print(f"Connected through: {args.voltage_resource}")
        print("Set the current meter range manually; ranges are not changed remotely.")
        current_meter.write(":FUNCtion CURRent:DC")
        voltage_meter.write(":FUNCtion VOLTage:DC")

        ser = serial.Serial(args.arduino_port, BAUD_RATE, timeout=1)
        time.sleep(2.5)

        csv_file = csv_path.open("x", newline="", encoding="utf-8")
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow(CSV_HEADER)
        metadata = (
            f"current_resource={args.current_resource}; "
            f"voltage_resource={args.voltage_resource}; "
            f"arduino_port={args.arduino_port}",
            f"calibration_slope_counts_per_g={slope:.10g}; "
            f"calibration_range_g={minimum_mass:g}..{maximum_mass:g}",
            f"calibration_files={low_path.name};{high_path.name}",
        )
        for message in metadata:
            csv_writer.writerow(
                [
                    timestamp_now(),
                    "controller",
                    "starting",
                    "metadata",
                    "",
                    "",
                    "",
                    "",
                    "",
                    message,
                ]
            )
        csv_file.flush()
        print(f"CSV file: {csv_path}")
        print(f"Load-cell sensitivity: {slope:,.3f} ADC counts/g")
        print(f"Calibration range: {minimum_mass:g} to {maximum_mass:g} g")
        print("All instrument data are recorded as independently timestamped events.")

        writer_thread = threading.Thread(
            target=event_writer,
            args=(
                csv_file,
                events,
                latest,
                latest_lock,
                phase_state,
                phase_lock,
                display_paused,
                stop_event,
                worker_errors,
            ),
            name="csv-writer",
        )
        writer_thread.start()
        threads.append(writer_thread)

        for meter, source, column in (
            (current_meter, "current_meter", "current_A"),
            (voltage_meter, "voltage_meter", "voltage_V"),
        ):
            thread = threading.Thread(
                target=meter_worker,
                args=(
                    meter,
                    source,
                    column,
                    args.sample_interval,
                    events,
                    phase_state,
                    phase_lock,
                    stop_event,
                ),
                name=source,
            )
            thread.start()
            threads.append(thread)

        arduino_thread = threading.Thread(
            target=arduino_worker,
            args=(
                ser,
                events,
                readings,
                phase_state,
                phase_lock,
                serial_lock,
                stop_event,
                worker_errors,
            ),
            name="arduino-reader",
        )
        arduino_thread.start()
        threads.append(arduino_thread)

        print(f"Requested meter sampling interval: {args.sample_interval:g} s")
        print("Close Arduino Serial Monitor before starting; Ctrl+C ends loaded capture.")
        zero_before, drift_before = capture_phase(
            "step_1_baseline",
            args.seconds,
            args.window,
            slope,
            ser,
            events,
            readings,
            phase_state,
            phase_lock,
            serial_lock,
            display_paused,
            worker_errors,
        )

        with phase_lock:
            phase_state["baseline"] = zero_before
        loaded, drift_loaded = capture_phase(
            "step_2_loaded",
            None,
            args.window,
            slope,
            ser,
            events,
            readings,
            phase_state,
            phase_lock,
            serial_lock,
            display_paused,
            worker_errors,
            baseline=zero_before,
        )
        zero_after, drift_after = capture_phase(
            "step_3_zero_return",
            args.seconds,
            args.window,
            slope,
            ser,
            events,
            readings,
            phase_state,
            phase_lock,
            serial_lock,
            display_paused,
            worker_errors,
        )

        delta_counts = loaded - zero_before
        mass_g = delta_counts / slope
        force_n = mass_g * GRAM_FORCE_TO_NEWTON
        zero_shift_g = (zero_after - zero_before) / slope
        print("\n\nMEASUREMENT RESULT")
        print(f"Change in ADC counts: {delta_counts:+,.1f}")
        print(f"Estimated mass: {mass_g:,.3f} g")
        print(f"Equivalent force: {force_n:,.5f} N")
        print(f"Unloaded zero-return shift: {zero_shift_g:+.3f} g-equivalent")
        print(f"Drift before/loaded/after: {drift_before:+.3f} / "
              f"{drift_loaded:+.3f} / {drift_after:+.3f} g-equivalent")
        if (
            abs(zero_shift_g) > 1
            or abs(drift_before) > 1
            or abs(drift_loaded) > 1
            or abs(drift_after) > 1
        ):
            print("WARNING: Significant drift or zero-return shift detected.")
        if not minimum_mass <= mass_g <= maximum_mass:
            print("WARNING: Estimated mass is outside the tested calibration range.")
        print("Calibration and drift checks are not certified measurement uncertainty.")
        print(f"CSV saved to: {csv_path}")
    except KeyboardInterrupt:
        print("\nAcquisition stopped.")
    finally:
        stop_event.set()
        for thread in threads:
            if thread.name != "csv-writer":
                thread.join(timeout=TIMEOUT_MS / 1000 + 2)
        if threads:
            events.put(STOP_WRITER)
            threads[0].join()
        if ser is not None:
            ser.close()
        if current_meter is not None:
            current_meter.close()
        if voltage_meter is not None:
            voltage_meter.close()
        if resource_manager is not None:
            resource_manager.close()
        if csv_file is not None:
            csv_file.close()

    if not worker_errors.empty():
        raise RuntimeError(worker_errors.get())


if __name__ == "__main__":
    main()