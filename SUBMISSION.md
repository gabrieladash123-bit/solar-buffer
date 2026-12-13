# SolarBuffer

**Category** · Intelligent Contracts

SolarBuffer finds the smallest storage capacity that can serve a repeating daily load in an ideal lossless model. It uses public hourly ERA5 irradiance and publishes the complete normalized evidence and an exact capacity witness.

Validators fetch the profile themselves. They verify that every hour of the proposed charge trace balances and that starting and ending charge match. They also verify the deficit over a consecutive interval, including across the cycle boundary. A matching trace and deficit prove the exact minimum. A daily energy shortfall proves infeasibility at every capacity.

[Source, method and Madrid demonstration](README.md)
