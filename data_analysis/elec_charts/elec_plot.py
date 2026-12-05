# -*- coding: utf-8 -*-
"""
Created on Fri Dec  4 15:43:25 2026

@author: cookg
"""

import numpy as np
import matplotlib.pyplot as plt

plt.rcParams['figure.dpi'] = 240


path1 = "C:\\Users\\cookg\\OneDrive\\Desktop\\Capstone\\elec_charts\\16-30-19_IandVDC.csv"
path2 = "C:\\Users\\cookg\\OneDrive\\Desktop\\Capstone\\elec_charts\\17-16-55_IandVDC.csv"

data1 = np.genfromtxt(path1, delimiter=',', skip_header=True)
data2 = np.genfromtxt(path2, delimiter=',', skip_header=True)

plt.figure()

#plt.scatter(data1[:,0], data1[:,1], s=3)
#plt.scatter(data1[:,0], data1[:,2], s=3)
plt.scatter(data1[:,0], data1[:,3], s=3)



plt.show()

plt.figure()

plt.scatter(data2[:,0], data2[:,1], s=3)
plt.scatter(data2[:,0], data2[:,2], s=3)
#plt.scatter(data2[:,0], data2[:,3], s=3)





#plt.xlabel(r'Time Elapsed, $t\ (s)$')
#plt.ylabel(r'Terminal Voltage, $V\ (V)$')

#plt.axhline(36, linestyle='--', color='k')



plt.show()



plt.figure()

plt.scatter(data1[:,2], data1[:,1], s=3, label="Forward")
plt.scatter(data2[:,2], data2[:,1], s=3, label="Reverse")

plt.xlabel(r'Terminal Voltage, $V\ (\mathrm{V})$')
plt.ylabel(r'Current, $I\ (\mathrm{A})$')

#plt.xlim(25, 35)

plt.legend()

plt.show()