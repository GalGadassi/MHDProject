# README

First and foremost, my apologies in how late I am uploading this. I wanted to make a change in the newest implementation of the MHD model that took me too long to get to, in addition to me not having Git or something setup. 

The different versions of the MHD thruster model are perhaps a bit useless, but given the fact that my comments are a bit sparse, I just wanted to include all of my work. The two scripts of interest are:

### 1. mhd_model_V2.py
Computes and outputs key quantities pertaining to the MHD thruster given inputs regarding magnetics, electrical voltage and current, and thruster geometry. As a whole, this model is  over-parameterized, which was very helpful during the iterative design process. 

All of the inputs should be able to accept either arrays (probably need to be numpy) or single values. I have a sample implementation included at the bottom using real values from the design.

### 2. bfield.py
Just data analysis from the magnetic flux density measurements that we took for the different magnet configurations (separation distances). Note that all of the graphics produced from this script are either in the midterm report or the team notebook, this is just if you want to see under the hood!

---
### Edit: 27 November 2026
Added 'Load_Cell' directory, containing files pertaining to the load cell, and data acquisition with it.

---

Graeme Cook

_Last updated: 27 November 2026_
