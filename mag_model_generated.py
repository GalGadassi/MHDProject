# -*- coding: utf-8 -*-
"""
Created on Sun Dec 13 18:42:06 2026

@author: cookg
"""

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import magpylib as magpy

# Magnet dimensions: x = magnetization/thickness, y = 1", z = 2"
thickness = 0.5 * 25.4e-3
width = 1.0 * 25.4e-3
height = 2.0 * 25.4e-3

gap = 1.7 * 25.4e-3          # CHANGE to the actual face-to-face gap
polarization = 1.4    # T; approximate placeholder, not a measured value

pitch = thickness + gap
centers = [(i - 1.5) * pitch for i in range(4)]

magnets = [
    magpy.magnet.Cuboid(
        polarization=(polarization, 0, 0),  # N points in +x
        dimension=(thickness, width, height),
        position=(x, 0, 0),
    )
    for x in centers
]

# Sample a central portion of each pole face, avoiding the edges.
# This makes the comparison less dominated by the sharpest edge effects.
ys = np.linspace(-0.8 * width / 2, 0.8 * width / 2, 41)
zs = np.linspace(-0.8 * height / 2, 0.8 * height / 2, 41)
Y, Z = np.meshgrid(ys, zs)
face_points = np.column_stack([np.zeros(Y.size), Y.ravel(), Z.ravel()])

def gap_uniformity(gap_index):
    # gap_index 0, 1, 2 means left outer, middle, right outer gap
    x_left = centers[gap_index] + thickness / 2
    x_right = centers[gap_index + 1] - thickness / 2
    x_mid = (x_left + x_right) / 2

    points = face_points.copy()
    points[:, 0] = x_mid

    B = magpy.getB(magnets, points, sumup=True)
    Bx = B[:, 0]  # field component along the row / pole axis

    mean = np.mean(Bx)
    return {
        "mean_Bx_T": mean,
        "min_Bx_T": np.min(Bx),
        "max_Bx_T": np.max(Bx),
        "range_percent_of_mean": 100 * (np.max(Bx) - np.min(Bx)) / abs(mean),
    }

for i, name in enumerate(["left outer", "middle", "right outer"]):
    result = gap_uniformity(i)
    print(
        f"{name:12s}: "
        f"mean Bx={result['mean_Bx_T']:.4f} T, "
        f"range/mean={result['range_percent_of_mean']:.2f}%"
    )


# Plot region: include the whole four-magnet row and some space around it
x_min = centers[0] - thickness / 2 - 0.5 * pitch
x_max = centers[-1] + thickness / 2 + 0.5 * pitch
y_min = -1.2 * width / 2
y_max =  1.2 * width / 2

x = np.linspace(x_min, x_max, 300)
y = np.linspace(y_min, y_max, 180)
X, Y = np.meshgrid(x, y)
Z = np.zeros_like(X)  # mid-height plane

points = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
B = magpy.getB(magnets, points, sumup=True)

Bx = B[:, 0].reshape(X.shape)
By = B[:, 1].reshape(X.shape)
Bmag = np.sqrt(Bx**2 + By**2)

fig, ax = plt.subplots(figsize=(13, 4.5))

# Color map: field component along the magnet row
levels = np.linspace(np.nanmin(Bx), np.nanmax(Bx), 40)
filled = ax.contourf(X * 1e3, Y * 1e3, Bx, levels=levels, cmap="coolwarm")
fig.colorbar(filled, ax=ax, label=r"$B_x$ (T)")

# Field direction in the plotted plane
ax.streamplot(
    x * 1e3, y * 1e3, Bx, By,
    color="black",
    density=1.2,
    linewidth=0.7,
    arrowsize=0.8,
)

# Draw magnet outlines
for xc in centers:
    ax.add_patch(Rectangle(
        ((xc - thickness / 2) * 1e3, -width / 2 * 1e3),
        thickness * 1e3,
        width * 1e3,
        facecolor="white",
        edgecolor="black",
        linewidth=1.5,
        zorder=5,
    ))

ax.set(
    xlabel="x along the row (mm)",
    ylabel="y across the magnet width (mm)",
    title="Four-magnet field: mid-height x–y plane",
    aspect="equal",
)
plt.tight_layout()
plt.show()
