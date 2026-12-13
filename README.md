# SolarBuffer

**Find the smallest storage capacity that can serve a repeated daily load.**

[![GenVM checks](https://github.com/gabrieladash123-bit/solar-buffer/actions/workflows/checks.yml/badge.svg)](https://github.com/gabrieladash123-bit/solar-buffer/actions/workflows/checks.yml)

[Contract](contracts/solar_buffer.py) · [Tests](tests/direct) · [Submission](SUBMISSION.md)

SolarBuffer turns a public irradiance profile into a capacity bound for a constant hourly load. Each deployment fixes a site and demand. Anyone can publish a study for a UTC date. The result either proves an exact minimum capacity or identifies a daily energy deficit that rules out a repeating schedule at any capacity.

```mermaid
flowchart LR
    A[ERA5 hourly irradiance] --> L[Leader computes a capacity and charge trace]
    A --> V[Validators independently fetch and normalize the profile]
    L --> G{Evidence, energy balance and lower bound agree}
    V --> G
    G --> R[Store the study and serve exact capacity checks]
```

## Evidence and model

Each node fetches all 24 hours from Open-Meteo's historical ERA5 endpoint. The contract checks the returned grid, UTC timestamps, units and sample values. The normalized values use tenths of Wh/m², integrating the preceding-hour mean irradiance over one hour. Demand, capacity, charge, and spill use the same units. The model applies a constant hourly load to this irradiance profile with ideal lossless storage and unlimited charge and discharge rates. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)

## How validators prove the minimum

The leader proposes a cyclic charge trace and a consecutive interval whose load exceeds its supply by the claimed capacity. The interval can wrap around the day boundary. The deficit is a lower bound because the interval must draw at least that much from stored energy. Validators independently fetch the profile, confirm the interval's exact deficit, and check hourly energy conservation, capacity limits and equality of ending and starting charge. The trace supplies a feasible upper bound at the same capacity. A negative daily surplus rules out any repeating trace. [GenLayer nondeterminism](https://docs.genlayer.com/developers/intelligent-contracts/features/non-determinism)

| Method | Result |
| --- | --- |
| Constructor `(site, demand)` | Fix `MAD`, `OSL`, or `PHX` and the hourly demand. |
| `measure(day)` | Verify and publish a daily study or retrieve its accepted result. |
| `get_study(day)` | Read the normalized profile, daily surplus and validity witness. |
| `fits(day, capacity)` | Check the inclusive capacity threshold or report a daily energy shortfall. |

## StudioNet demonstration

The Madrid instance uses a demand of 250 Wh/m² per hour.

| ERA5 profile | Result |
| --- | --- |
| June 21, 2024 | 2,788 Wh/m² minimum capacity. The critical interval starts at record index 19 and spans 13 readings across the cycle boundary. |
| December 21, 2024 | 3,539 Wh/m² daily energy shortfall. |

The independent verifier uses a binary search over capacity and tests whether each candidate admits a repeating charge trace. The live threshold queries probe the exact summer minimum, one unit below it, and a large capacity on the winter day.

## Reproduce

```sh
python -m pip install -r requirements-dev.txt
genvm-lint download --version v0.2.16
genvm-lint check contracts/solar_buffer.py
python -m pytest tests/direct -q
npm ci
npm run preflight
```
