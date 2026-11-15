# -*- coding: utf-8 -*-
"""
Created on Thu Oct 29 17:54:48 2026

@author: cookg
"""

import numpy as np
import matplotlib.pyplot as plt

def master(B=0, I=0, V=0, R=0, sigma=0, d_e=0, d_b=0, ell=0, u=0):
    
    d_b -= 0.00635 # 1/4 in. reduction in active region width--fairing walls
    
    def Thrust(B, I, d_e):
        T = B * I * d_e
        return T
    
    def Hydraulic_Power_I(B, I, d_e, u):
        P_h = B * I * d_e * u
        return P_h
    
    def Current(V, u, B, d_e, R):
        I = (V - u * B * d_e) / R
        return I 
    
    def Resistance(d_e, sigma, ell, d_b):
        R = d_e / (sigma * ell * d_b)
        return R 
    
    def Hydraulic_Power_V(V, I, R):
        P_h = (I * V) - ((I**2) * R)
        return P_h
    
    def Stall_Thrust(sigma, B, ell, d_b, V):
        T_0 = sigma * B * ell * d_b * V 
        return T_0
    
    def No_Load_Flow(V, B, d_e):
        u_0 = V / (B * d_e)
        return u_0
    
    def Max_Power(sigma, ell, d_b, V, d_e, R):
        if V != 0 and R.all() != 0:
            P_h_max = V**2 / (4 * R)
        elif sigma != 0 and ell.all() != 0 and d_b.all() !=0 and V.all() != 0 and d_e.all() != 0:
            P_h_max = sigma * ell * d_b * V**2 / (4 * d_e)
        
        return P_h_max
    
    I = Current(V, u, B, d_e, R)
    R = Resistance(d_e, sigma, ell, d_b)
    T_0 = Stall_Thrust(sigma, B, ell, d_b, V)
    T = Thrust(B, I, d_e)
    P_h_I = Hydraulic_Power_I(B, I, d_e, u)   
    P_h_V = Hydraulic_Power_V(V, I, R)
    P_h_max = Max_Power(sigma, ell, d_b, V, d_e, R)
    u_0 = No_Load_Flow(V, B, d_e)
    
    
    if R.all() != 0: print("I=", I, "A")
    if sigma != 0 and ell != 0 and d_b.all() != 0: print("R=", R, "Ohms")
    
    print("T_0=", T_0, "N")
    print("T=", T, "N")
    print("P_h(I)=", P_h_I, "W")
    print("P_h(V)=", P_h_V, "W")
    print("(P_h)_max", P_h_max, "W")
    
    if B.all() != 0 and d_e.all() != 0: print("u_0=", u_0, "m/s")
    
    return I, R, T_0, T, P_h_I, P_h_V, P_h_max, u_0




dbs = 0.0254 * np.linspace(1e-6, 2.5, 100)
I, R, T_0, T, P_h_I, P_h_V, P_h_max, u_0 = master(0.44, 20, 3, 8.68, 4, 0.0762, dbs, 0.0508, 0.0)

plt.figure()

plt.scatter(dbs, T_0)

plt.show()

