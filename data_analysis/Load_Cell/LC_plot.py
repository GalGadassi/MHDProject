# -*- coding: utf-8 -*-
"""
Created on Fri Dec  4 14:48:50 2026

@author: cookg
"""

import numpy as np
import matplotlib.pyplot as plt

def master(path, xlabel, ylabel, title):
    plt.rcParams['figure.dpi'] = 240

    data = np.genfromtxt(path, delimiter=',', skip_header=True, skip_footer=False)
        
    plt.figure()

    for i in range(np.size(data[0]) - 1):    
        plt.scatter(data[:,0], data[:,i + 1], s=3)
        
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)

    plt.title(title)

    plt.show()
    
    return

#%% Capstone -- MHD fwd run 1 -- 03 December 2026
    
path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03\\15-53-16_Scale.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Forward - Recording 1'

master(path, xlabel, ylabel, title)



path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03\\16-07-12_Scale.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Forward - Recording 2'

master(path, xlabel, ylabel, title)



path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03\\16-08-57_Scale.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Forward - Recording 3'

master(path, xlabel, ylabel, title)



path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03\\16-28-57_Scale.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Forward - Recording 4'

master(path, xlabel, ylabel, title)



path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03\\16-44-12_Scale.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Forward - Recording 5'

master(path, xlabel, ylabel, title)

#%% Capstone -- MHD rev run 1 -- 03 December 2026
# These need cleaning up in the CSVs to be plotted, but the annotated data is important...


path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Capstone\\Load_Cell\\2026-12-03_reverse\\17-09-46_Scale_clean.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Reverse - Recording 1'

master(path, xlabel, ylabel, title)



path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03_reverse\\17-14-19_Scale_clean.csv"

hi = np.genfromtxt(fname=path, delimiter=',', skip_header=True)

xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Reverse - Recording 2'

master(path, xlabel, ylabel, title)



path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03_reverse\\17-19-48_Scale_clean.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Reverse - Recording 3'

master(path, xlabel, ylabel, title)



path = "C:\\Users\\cookg\\OneDrive\\Desktop\\Load_Cell\\2026-12-03_reverse\\17-24-49_Scale_clean.csv"
xlabel = r'Time Elapsed, $t\ (s)$'
ylabel = r'Force, $F\ (N)$'
title = r'Reverse - Recording 4'

master(path, xlabel, ylabel, title)


