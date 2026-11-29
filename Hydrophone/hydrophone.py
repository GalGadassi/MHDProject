import argparse
from pathlib import Path


def discover_recordings(date_dir):
    date_dir = Path(date_dir).expanduser()
    if not date_dir.is_absolute():
        date_dir = Path(__file__).resolve().parent / date_dir
    date_dir = date_dir.resolve()

    if not date_dir.is_dir():
        raise ValueError(f"Date folder does not exist: {date_dir}")

    recordings = {}
    for group in ("Ambient", "Active"):
        group_dir = date_dir / group
        if not group_dir.is_dir():
            raise ValueError(
                f"Missing {group} folder in date folder: {group_dir}"
            )

        files = sorted(
            (
                path for path in group_dir.iterdir()
                if path.is_file() and path.suffix.lower() == ".csv"
            ),
            key=lambda path: path.name.casefold(),
        )
        if not files:
            raise ValueError(f"No CSV recordings found in: {group_dir}")

        recordings[group] = files

    return date_dir, recordings["Ambient"], recordings["Active"]


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Compare oscilloscope hydrophone recordings from Ambient and "
            "Active folders inside a date folder."
        )
    )
    parser.add_argument(
        "date_folder",
        type=Path,
        help=(
            "Date folder containing Ambient and Active subfolders. A relative "
            "path is resolved from the folder containing hydrophone.py."
        ),
    )
    args = parser.parse_args()

    try:
        date_dir, ambient_paths, active_paths = discover_recordings(
            args.date_folder
        )
    except ValueError as exc:
        parser.error(str(exc))

    import matplotlib.pyplot as plt
    import numpy as np

    try:
        import dsp as h
    except ModuleNotFoundError as exc:
        if exc.name != "dsp":
            raise
        raise SystemExit(
            "Required module 'dsp' was not found. Add the project DSP helper "
            "to Python's import path before running the analysis."
        ) from exc

    paths = ambient_paths + active_paths
    print(
        f"Loading {len(ambient_paths)} ambient and "
        f"{len(active_paths)} active recording(s) from {date_dir}"
    )
    loaded = [h.read_csv(path) for path in paths]

    seconds = min(2.0, *(len(data) / fs for _, data, fs, _ in loaded))

    records = [
        h.analyze(path, segment_seconds=seconds, loaded=data)
        for path, data in zip(paths, loaded)
    ]

    f = records[0]["f"]

    for record in records:
        settings, critical = h.compare_settings(records[0], record)

        if critical or any(s["status"] == "different" for s in settings):
            raise ValueError(f"Different recording settings: {record['path']}")

        if len(record["f"]) != len(f) or not np.allclose(record["f"], f):
            raise ValueError("Frequency grids must match.")

        if not all(b["available"] for b in record["bands"].values()):
            raise ValueError("Sample rate is too low for both bands.")

        if record["quality_issues"]:
            print("Review:", record["path"], h.quality_summary(record))

    ambient = np.mean([r["psd"] for r in records[:len(ambient_paths)]], axis=0)
    active = np.mean([r["psd"] for r in records[len(ambient_paths):]], axis=0)

    ambient_db = 10 * np.log10(np.where(ambient > 0, ambient, np.nan))
    active_db = 10 * np.log10(np.where(active > 0, active, np.nan))

    difference = active_db - ambient_db

    band_changes = {}

    for band, edges in h.EDGES.items():
        p_ambient = h.integrate_psd(f, ambient, [edges])
        p_active = h.integrate_psd(f, active, [edges])

        band_changes[band] = h.change_db(p_active, p_ambient)

        print(f"{band} Hz band: {band_changes[band]:+.2f} dB")

    fig, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True)

    axes[1].sharey(axes[0])

    titles = [
        "Ambient",
        "MHD on",
        "MHD on relative to ambient | "
        + " | ".join(f"{b} Hz: {v:+.2f} dB" for b, v in band_changes.items())
    ]

    signals = [ambient_db, active_db, difference]
    colors = ["tab:blue", "tab:orange", "tab:green"]

    visible = (f >= 50) & (f <= 150)

    for ax, y, title, color in zip(axes, signals, titles, colors):
        ax.plot(f[visible], y[visible], color=color, linewidth=1.5)

        for band, (lo, hi) in h.EDGES.items():
            ax.axvspan(lo, hi, color="gray", alpha=0.15,
                       label=f"{band} Hz band")

        for freq in (60, 120):
            ax.axvline(freq, color="red", linestyle=":", linewidth=1)

        ax.set_xlim(50, 150)
        ax.set_title(title)
        ax.grid(alpha=0.25)

    axes[0].set_ylabel("PSD (dB re 1 V²/Hz)")
    axes[1].set_ylabel("PSD (dB re 1 V²/Hz)")
    axes[2].set_ylabel("Difference (dB)")
    axes[2].set_xlabel("Frequency (Hz)")

    axes[0].legend()
    axes[2].axhline(0, color="black", linewidth=0.8)

    fig.tight_layout()
    fig.savefig(date_dir / "mhd_comparison.png", dpi=180)

    plt.show()


if __name__ == "__main__":
    main()
