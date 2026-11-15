# -*- coding: utf-8 -*-
"""
Created on Tue Oct  6 16:52:23 2026

@author: cookg
"""

import numpy as np
import matplotlib.pyplot as plt



# This model doesn't really correspond to a real setup.
def cyl_thrust(sigma, V, s, L, D):
    vol = np.pi * (s**2) * L
    inlet = 1 # m/s
    
    def B(inlet, D, V):
        print("B=", V / (2*inlet*D), "T")

    return sigma * V**2 * vol / (4 * D**2), B(inlet, D, V)

# This model is a square-duct MHD 
def sqr_thrust(sigma, V, s, L, D):
    vol = (s**2) * L
    inlet = 5 # m/s
    
    def B(inlet, D, V):
        print("B=", V / (10*inlet*D), "T") # This is 10% electrical efficiency...
        # I think we need a different way to compute B--see below BofThrust_P

    return sigma * V**2 * vol / (2 * D**2), B(inlet, D, V)

# Trying to model ...
def BofThrust_I(P, I, U, D):
    return P/(I*U*D)

# I like this! 
def BofThrust_P(P_w, P_e, V, U, D):
    print("B=", (P_w*V)/(P_e*U*D), "T;", " I=", P_e/V, "A")
    return 





sigma = 4 # 1/ohm.m
V = 1 # V 
s = D = 0.0254 # m
L = 0.0508 # m
d_e = 0.0762



def over_param(V, I, d_b, d_e, ell):
    P_e = V*I
    
    P_w = V * P_e * d_b * ell / I / d_e
    
    #print("P_e=", P_e, "W")
    #print("P_w=", P_w, "W")
    return P_e, P_w

def something(P_w, P_e, U, d_b, d_e, ell):
    V = np.sqrt(P_w*d_e / (d_b * ell))
    #print("V=", V, "V")
    
    B = (P_w*V)/(P_e*U*d_e)
    #print("B=", B, "T;", " I=", P_e/V, "A")
    return B

"""
def Stall_Thrust(sigma, B, ell, d_b, V): # Thrust in standing water (finally)!
    return sigma * B * ell * (d_b - 0.25) * V     # All we need?
"""

def Stall_Thrust(sigma, ell, d_b, V): # Thrust in standing water (finally)!
    return sigma * (-0.12954 * d_b + 0.517) * ell * (d_b - 0.25 * 0.0254) * V     # All we need?



dbs = np.linspace(1e-2, 2.75, 1000)
Ts = Stall_Thrust(4, L, dbs, 3)

P_e, P_ws = over_param(2, 30, dbs, d_e, L)
Bs = something (P_ws, P_e, .1, dbs, d_e, L)

"""
nice_idx = int(np.round(np.average(np.where(np.isclose(dbs, 2.5* .0254, .001, .001)))))

nice_B = Bs[nice_idx]
nice_space = dbs[nice_idx]
nice_P_w = P_ws[nice_idx]
"""



"""
plt.figure()

plt.scatter(dbs * 39.37, P_ws, s=3)

plt.xlabel(r'Magnet Spacing, $d_B$ $(in.)$')
plt.ylabel(r'Thruster Output Power, $P_W$ $(W)$')

plt.axhline(nice_P_w, linestyle='--', color='k')
plt.axvline(nice_space * 39.37, linestyle='--', color='k')

plt.show()

plt.figure()
plt.scatter(dbs * 39.37, Bs, s=3)

plt.xlabel(r'Magnet Spacing, $d_B$ $(in.)$')
plt.ylabel(r'Field Strength, $B$ $(T)$')

plt.axhline(nice_B, linestyle='--', color='k')
plt.axvline(nice_space * 39.37, linestyle='--', color='k')

plt.show()
"""

nice_idx = np.where(Ts == np.max(Ts))


nice_space = dbs[nice_idx]
nice_thrust = Ts[nice_idx]

print(nice_space)

print(nice_thrust)



plt.figure()

plt.scatter(dbs, Ts, s=3, color='k')
plt.axhline(Ts[nice_idx], linestyle='--', color='k', )
plt.axvline(dbs[nice_idx], linestyle='--', color='k')

plt.xlabel(r'Magnet Spacing, $d_b$ $(\mathrm{in.})$')
plt.ylabel(r'Stall Thrust, $T_0$ $(\mathrm{N})$')

#plt.ylim(0, 0.25)

plt.title('MHD Thrust Curve')

plt.show()
