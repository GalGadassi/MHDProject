# -*- coding: utf-8 -*-
"""
Created on Wed Dec  2 16:15:59 2026

@author: cookg
"""

import csv
import time
from datetime import datetime

import pyvisa

import numpy as np

# Unique instrument identifier. May be different on your computer
# You can figure it out by calling rm.list_resources() (need rm defined)
RESOURCE = "ASRL4::INSTR"   

# Measurement query. This is what is wrong in the code currently
# Common are MEAS? , READ? 
QUERY = "FUNC CURR:DC?"

# Measurement period (might want to play with this later when things are working)
INTERVAL_SECONDS = 0.1

rm = pyvisa.ResourceManager() # Create a resource manager object

with rm.open_resource(RESOURCE) as meter: # Now that I'm looking at things, maybe this is wrong
    meter.write("*RST?") # Reset the meter (nice to do as a first command)
    time.sleep(5) # It takes a few seconds for the instrument to reset--don't want it to miss our commands
    
    meter.timeout = 5000  # Set the timeout (5s)

    # Get the insturment to self-ident. Good to ensure that two-way comms are working
    print(meter.query("*IDN?").strip()) 
    
    meter.write("FUNC CURR:DC:RANG AUTO") # Put the meter in DC current reading mode with auto-ranging
    #print(meter.query("CURR:DC:RANG:AUTO?")) # Can check that the above worked properly if wanted


    # I don't care for this method
    with open("readings.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["timestamp", "reading"])

        print("Recording; press Ctrl+C to stop.")
        try:
            while True:
                # This is the important part
                reading = meter.query(QUERY).strip() # Get the live current value
                timestamp = datetime.now().astimezone().isoformat(timespec="milliseconds") # Get a timestamp
                
                writer.writerow([timestamp, reading])
                file.flush()  # Save each row as it is recorded
                print(timestamp, reading)
                time.sleep(INTERVAL_SECONDS)
        except KeyboardInterrupt:
            
            print("\nStopped.")

# Need as well code to close the connection properly. 