# SolarBuffer

**Category** · Intelligent Contracts

SolarBuffer finds the smallest storage capacity that can serve a repeating daily load in an ideal lossless model. It uses public hourly ERA5 irradiance and publishes the complete normalized evidence and an exact capacity witness.

Validators fetch the profile themselves. They verify that every hour of the proposed charge trace balances and that starting and ending charge match. They also verify the deficit over a consecutive interval, including across the cycle boundary. A matching trace and deficit prove the exact minimum. A daily energy shortfall proves infeasibility at every capacity.

The finalized Madrid demo runs at 250 Wh/m² per hour. The summer study proves a minimum of 2,788 Wh/m². The winter study verifies a daily shortfall of 3,539 Wh/m².

[Source and method](README.md) · [StudioNet contract](https://explorer-studio.genlayer.com/address/0x6d3C0e48f9AF71285b51C6A79A1ee1305e95ba9a) · [Summer receipt](https://explorer-studio.genlayer.com/tx/0x5d26eac5829b28dbcc9dba17f7c9b584d6c1d021a8af16e1daff50d71dc5d9fd) · [Winter receipt](https://explorer-studio.genlayer.com/tx/0x5e9f4f475c4e226ebe594ebfb6a679bf951ac865f9b52443af99ba2756beba1f) · [Proof journal](proofs/studionet.json)
