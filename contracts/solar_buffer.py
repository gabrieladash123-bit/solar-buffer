# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from datetime import date
from decimal import Decimal
import json
import re

from genlayer import *


BASE = "https://archive-api.open-meteo.com/v1/archive"
SITES = {"MAD": ("40.42", "-3.7"), "OSL": ("59.91", "10.75"), "PHX": ("33.45", "-112.07")}
FIELD = "shortwave_radiation"
HOURS = 24


def _fixed(value, scale: int) -> int:
    if type(value) not in (int, Decimal):
        raise ValueError("Expected numeric evidence")
    scaled = value * scale
    if not -10_000_000 <= scaled <= 10_000_000 or scaled != int(scaled):
        raise ValueError("Unsupported source precision or range")
    return int(scaled)


def _acquire(site: str, day: str) -> dict:
    lat, lon = SITES[site]
    url = (f"{BASE}?latitude={lat}&longitude={lon}&start_date={day}&end_date={day}"
           f"&hourly={FIELD}&timezone=GMT&models=era5")
    response = gl.nondet.web.get(url)
    if response.status != 200:
        raise gl.vm.UserError("ERA5 archive unavailable")
    try:
        if len(response.body) > 80_000:
            raise ValueError("Oversize archive response")
        body = json.loads(response.body.decode("utf-8"), parse_float=Decimal)
        grid = [_fixed(body["latitude"], 10_000), _fixed(body["longitude"], 10_000)]
        expected = [int(Decimal(lat) * 10_000), int(Decimal(lon) * 10_000)]
        if any(abs(value - requested) > 2600 for value, requested in zip(grid, expected)):
            raise ValueError("Unexpected ERA5 grid location")
        hourly = body["hourly"]
        timestamps = [f"{day}T{index:02d}:00" for index in range(HOURS)]
        if (body["utc_offset_seconds"] != 0 or body["hourly_units"][FIELD] != "W/m²"
                or hourly["time"] != timestamps or len(hourly[FIELD]) != HOURS):
            raise ValueError("Unexpected archive units or UTC hours")
        values = [_fixed(value, 10) for value in hourly[FIELD]]
        if any(not 0 <= value <= 20_000 for value in values):
            raise ValueError("Irradiance outside supported range")
    except (ArithmeticError, KeyError, TypeError, ValueError):
        raise gl.vm.UserError("Expected one complete day of normalized ERA5 irradiance")
    return {"day": day, "site": site, "grid_e4": grid, "url": url, "supply": values}


def _charge(net: list[int], capacity: int, initial: int) -> tuple[list[int], list[int]]:
    trace = [initial]
    spill = []
    for value in net:
        next_charge = trace[-1] + value
        rejected = max(0, next_charge - capacity)
        trace.append(next_charge - rejected)
        spill.append(rejected)
    return trace, spill


def _solve(net: list[int]) -> dict:
    daily = sum(net)
    if daily < 0:
        return {"status": "energy_shortfall", "shortfall": -daily}
    capacity, witness = 0, [0, 0]
    for start in range(HOURS):
        deficit = 0
        for length in range(1, HOURS + 1):
            deficit -= net[(start + length - 1) % HOURS]
            if deficit > capacity:
                capacity, witness = deficit, [start, length]
    full_trace, _ = _charge(net, capacity, capacity)
    trace, spill = _charge(net, capacity, full_trace[-1])
    return {"status": "cyclic", "capacity": capacity, "bottleneck": witness, "trace": trace, "spill": spill}


def _valid_plan(plan, net: list[int]) -> bool:
    daily = sum(net)
    if daily < 0:
        return json.dumps(plan, sort_keys=True) == json.dumps({"status": "energy_shortfall", "shortfall": -daily}, sort_keys=True)
    if not isinstance(plan, dict) or set(plan) != {"status", "capacity", "bottleneck", "trace", "spill"} or plan["status"] != "cyclic":
        return False
    capacity = plan["capacity"]
    witness, trace, spill = plan["bottleneck"], plan["trace"], plan["spill"]
    if (type(capacity) is not int or capacity < 0 or not isinstance(witness, list) or len(witness) != 2
            or any(type(value) is not int for value in witness)
            or not isinstance(trace, list) or len(trace) != HOURS + 1
            or not isinstance(spill, list) or len(spill) != HOURS):
        return False
    start, length = witness
    if not 0 <= start < HOURS or not 0 <= length <= HOURS:
        return False
    deficit = -sum(net[(start + offset) % HOURS] for offset in range(length))
    if deficit != capacity or trace[0] != trace[-1]:
        return False
    if any(type(value) is not int or not 0 <= value <= capacity for value in trace):
        return False
    for hour, (net_energy, unused) in enumerate(zip(net, spill)):
        if (type(unused) is not int or not 0 <= unused <= max(net_energy, 0)
                or trace[hour] + net_energy - unused != trace[hour + 1]):
            return False
    return True


class SolarBuffer(gl.Contract):
    site: str
    demand: u32
    studies: TreeMap[str, str]

    def __init__(self, site: str, demand: u32):
        if site not in SITES or not 1 <= int(demand) <= 20_000:
            raise gl.vm.UserError("Expected MAD, OSL or PHX and demand from 1 to 20000")
        self.site = site
        self.demand = demand

    @gl.public.view
    def get_study(self, day: str) -> dict | None:
        return json.loads(self.studies[day]) if day in self.studies else None

    @gl.public.write
    def measure(self, day: str) -> dict:
        if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", day):
            raise gl.vm.UserError("Expected a UTC date from 2000 to 2099")
        try:
            date.fromisoformat(day)
        except ValueError:
            raise gl.vm.UserError("Invalid Gregorian date")
        if day in self.studies:
            return json.loads(self.studies[day])
        site, demand = self.site, int(self.demand)

        def leader():
            evidence = _acquire(site, day)
            net = [supply - demand for supply in evidence["supply"]]
            return json.dumps({"evidence": evidence, "demand": demand, "daily_surplus": sum(net), "plan": _solve(net)})

        def validator(outcome):
            if not isinstance(outcome, gl.vm.Return) or not isinstance(outcome.calldata, str):
                return False
            try:
                evidence = _acquire(site, day)
                proposed = json.loads(outcome.calldata)
            except (ValueError, gl.vm.UserError):
                return False
            if not isinstance(proposed, dict):
                return False
            plan = proposed.pop("plan", None)
            net = [supply - demand for supply in evidence["supply"]]
            expected = {"evidence": evidence, "demand": demand, "daily_surplus": sum(net)}
            return (json.dumps(proposed, sort_keys=True) == json.dumps(expected, sort_keys=True)
                    and _valid_plan(plan, net))

        result = gl.vm.run_nondet_unsafe(leader, validator)
        self.studies[day] = result
        return json.loads(result)

    @gl.public.view
    def fits(self, day: str, capacity: u32) -> dict:
        study = self.get_study(day)
        if study is None:
            raise gl.vm.UserError("Unknown measured day")
        plan = study["plan"]
        if plan["status"] == "energy_shortfall":
            return {"fits": False, "reason": "energy_shortfall", "gap": plan["shortfall"]}
        delta = int(capacity) - plan["capacity"]
        return {"fits": delta >= 0, "reason": "capacity", "gap": delta}
