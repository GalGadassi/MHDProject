# -*- coding: utf-8 -*-
"""
Created on Wed Oct 28 16:54:42 2026

@author: cookg
"""

import matplotlib.pyplot as plt
import numpy as np
import scipy.optimize as optimize

plt.rcParams['figure.dpi'] = 240

def B(ds, bs, d_b):

    def Parabola(x, a, b, c):
        return a*(x-b)**2 + c

    d_err = 0.1 * np.ones_like(ds)
    b_err = 0.02*bs
    
    b_mean = np.mean(bs)
    b_mean_err = np.sqrt(np.sum(b_err**2)) / np.size(b_err)
    print(f'Mean B-field= {b_mean} +\\- {b_mean_err} kGs')
    
    out = optimize.curve_fit(Parabola, ds, bs, (1, 1.1, 0.6))
    fit_a = out[0][0]
    fit_b = out[0][1]
    fit_c = out[0][2]
    
    fit_xs = np.linspace(ds[0] - 0.25, ds[-1]+ 0.25, 100)
    fit_ys = Parabola(fit_xs, fit_a, fit_b, fit_c)
    
    
    
    
    plt.figure()
    
    plt.scatter(ds, bs, color='k')
    plt.errorbar(ds, bs, b_err, d_err, ',k')
    
    plt.scatter(fit_xs, fit_ys, s=3)
    
    plt.title(f'Magnet Spacing at {d_b} in.')
    
    plt.xlabel(r'Distance from Inside Face M1, $r$ $(\mathrm{in.})$')
    plt.ylabel(r'Magnetic Field Strength, $\left|\vec{B}\right|$ $(\mathrm{kGs})$')
    
    plt.show()
    
    return

def B_IO(ds, bs, d_b):
    
    d_err = 0.1 * np.ones_like(ds)
    b_err = 0.02*bs
    
    b_mean = np.mean(bs)
    
    b_mean_err = np.sqrt(np.sum(b_err**2)) / np.size(b_err)
    print(f'Mean B-field= {b_mean} +\\- {b_mean_err} kGs')
    
    coeffs = np.polyfit(ds, bs, 4)
    a = coeffs[0]
    b = coeffs[1]
    c = coeffs[2]
    d = coeffs[3]
    e = coeffs[4]

    fit_xs = np.linspace(ds[0] - 0.25, ds[-1]+ 0.25, 100)    

    plt.figure()
    
    plt.scatter(ds, bs, color='k')
    plt.errorbar(ds, bs, b_err, d_err, ',k')
    
    plt.scatter(fit_xs, a * fit_xs **4 + b * fit_xs**3 + c * fit_xs**2 + d * fit_xs + e, s=3)
    
    plt.title(f'Magnet Spacing at {d_b} in.')
    
    plt.xlabel(r'Distance from Inside Face M1, $r$ $(\mathrm{in.})$')
    plt.ylabel(r'Magnetic Field Strength, $\left|\vec{B}\right|$ $(\mathrm{kGs})$')
    
    plt.show()
    
    return

#%% Measurement Run 1
        
"""
ds_250 = np.array([0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2])
bs_250 = np.array([1.9, 1.5, 0.9, 0.8, 0.7, 0.8, 1.1, 1.5])

B(ds_250, bs_250, 2.50)

ds_125 = np.array([0, 0.25, 0.5, 0.75, 1, 1.25])
bs_125 = np.array([4.4, 2.8, 2.3, 2.5, 3.2, 4.3])

B(ds_125, bs_125, 1.25)



ds_075 = ([ 0, 0.25, 0.5, 0.75])
bs_075 = np.array(([4.9, 3.7, 3.8, 4.9]))

B(ds_075, bs_075, "0.75 inside")
"""
ds_075 = ([-1, -0.75, -0.5, 0, 0.25, 0.5, 0.75, 1.25, 1.5, 1.75])
bs_075 = np.array(([1.8, 2.5, 4.3, 4.9, 3.7, 3.8, 4.9, 4.1, 2.6, 1.5 ]))

B_IO(ds_075, bs_075, 0.75)


plt.figure()

plt.scatter([2.5, 1.25, 0.75], [0.115, 0.325, 0.4325])
plt.show()

def lin(x, m, b):
    return m*x + b

optimize.curve_fit(lin, [2.5, 1.25, 0.75], [0.115, 0.325, 0.4325])

#%% Measurement Run 2

"""
ds_075 = np.array([-1.000, -0.750, -0.500, 0.000, 0.250, 0.375, 0.500, 0.750, 1.250, 1.500, 1.750])
bs_075 = np.array([1.6, 3.0, 4.2, 4.9, 4.2, 4.0, 4.1, 4.8, 4.3, 3.0, 1.7])

ds_125 = np.array([-1.000, -0.750, -0.500, 0.000, 0.250, 0.500, 0.625, 0.750, 1.000, 1.250, 1.750, 2.000, 2.250])
bs_125 = np.array([1.7, 2.7, 4.1 ,4.5, 3.2, 2.6, 2.5 ,2.6, 3.2, 4.2, 4.0, 2.8, 1.6])

ds_250 = np.array([-1.000, -0.75, -0.500, 0.000, 0.250, 0.500, 0.750, 1.000, 1.250, 1.500, 1.750, 2.000, 2.250, 2.500, 3.000, 3.250, 3.500])
bs_250 = np.array([1.5, 2.7, 4.0, 4.0, 2.6, 1.8, 1.2, 1.0, 0.8, 0.9, 1.3, 1.8, 2.7, 4.0, 4.0, 2.6, 1.6])
"""

ds_075 = np.array([0.000, 0.250, 0.375, 0.500, 0.750])
bs_075 = np.array([4.9, 4.2, 4.0, 4.1, 4.8])
B(ds_075, bs_075, "0.75 inside")

ds_125 = np.array([0.000, 0.250, 0.500, 0.625, 0.750, 1.000, 1.250])
bs_125 = np.array([4.5, 3.2, 2.6, 2.5 ,2.6, 3.2, 4.2])
B(ds_125, bs_125, 1.25)

ds_250 = np.array([0.000, 0.250, 0.500, 0.750, 1.000, 1.250, 1.500, 1.750, 2.000, 2.250, 2.500])
bs_250 = np.array([4.0, 2.6, 1.8, 1.2, 1.0, 0.8, 0.9, 1.3, 1.8, 2.7, 4.0])
B(ds_250, bs_250, 2.50)

optimize.curve_fit(lin, [2.5, 1.25, 0.75], [0.201, 0.326, 0.44])




