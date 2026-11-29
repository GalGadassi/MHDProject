# Hydrophone measurement

`hydrophone.py` analyzes hydrophone recordings collected using an oscilloscope.
It compares the average power spectral density (PSD) of recordings made with
the MHD thruster off (ambient) against recordings made with the MHD thruster
on, reports the change in configured frequency bands, and saves a comparison
plot.

## How the measurement works

For a selected date folder, the script reads every CSV file directly inside
its `Ambient` and `Active` subfolders. `Ambient` recordings are the background
measurements with the MHD thruster off; `Active` recordings are the MHD-on
measurements. CSV file extensions are recognized regardless of letter case.

The script analyzes a common segment of up to 2 seconds from each recording,
averages the PSDs within each group, and calculates the Active minus Ambient
difference in decibels. For each frequency band configured by the `dsp`
helper, it integrates the PSD in that band and prints the change:

```text
change (dB) = 10 * log10(Active band power / Ambient band power)
```

Positive values indicate greater measured band power with the MHD thruster on;
negative values indicate less. The plot shows the two group PSDs and their
difference from 50 to 150 Hz, with 60 Hz and 120 Hz reference lines. The PSD
is expressed relative to 1 V²/Hz; this analysis does not convert the signal
to calibrated acoustic pressure or sound-pressure level.

The number of CSVs does **not** have to be six, and the two groups do **not**
need to contain equal numbers of recordings. There must be at least one CSV
in each group. All recordings must have compatible settings and matching
frequency grids. The script stops if settings or grids differ, or if the
sample rate is too low for the configured bands. It prints a review message
for recordings with reported quality issues.

## Recording files

Organize each date's oscilloscope CSV exports like this:

```text
Hydrophone/
├── hydrophone.py
└── Nov-29/
    ├── Ambient/
    │   ├── background-reading-1.CSV
    │   └── background-reading-2.CSV
    └── Active/
        ├── mhd-on-reading-1.CSV
        └── mhd-on-reading-2.CSV
```

Use the exact folder names `Ambient` and `Active`. Put the CSV files directly
inside those folders; files in nested subfolders are not searched. The script
automatically finds and sorts all `.csv` files in each folder, so you do not
need to list recording filenames in the code.

## Install

Python 3, NumPy, Matplotlib, and the project-specific `dsp` module are
required:

```powershell
python -m pip install numpy matplotlib
```

`dsp` must be available on Python's import path and provide the CSV reading,
analysis, settings-comparison, band-integration, and quality-reporting
functions used by the script. That module is not included in the Hydrophone
folder or elsewhere in this project, so it must be obtained separately before
running an analysis. If Python cannot find it, the script reports that the
required `dsp` module is missing.

## Step-by-step user guide

1. Export the oscilloscope recordings as CSV files and place them in the
   `Ambient` and `Active` subfolders of a date folder.
2. Install NumPy and Matplotlib, and make sure the required `dsp` module is
   available on Python's import path. If it is missing, the script will name
   the missing module in its error message.
3. Open a terminal in the Hydrophone folder. Pass the date folder as the
   script's only required argument. Relative paths are resolved from the
   Hydrophone folder, so this works on both Windows and Linux:

   ```powershell
   python hydrophone.py Nov-29
   ```

   An absolute path can also be supplied if the date folder is elsewhere.
   Quote paths that contain spaces, for example:

   ```powershell
   python hydrophone.py "C:\data\Hydrophone measurements\Nov-29"
   ```

   ```sh
   python hydrophone.py "/home/user/Hydrophone measurements/Nov-29"
   ```

4. Review the printed change in each configured frequency band and any
   recording-quality messages. The script reports a clear error if the date
   folder is missing, either required subfolder is missing, or a group has no
   CSV files. If the recordings have incompatible settings or frequency
   grids, or a sample rate too low for the configured bands, the analysis
   stops and the recordings must be checked.
5. The script saves `mhd_comparison.png` in the selected date folder and opens
   the plot. Close the plot window to finish.
