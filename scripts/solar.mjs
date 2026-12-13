import assert from "node:assert/strict";
import { createHash } from "node:crypto";

const days = ["2024-06-21", "2024-12-21"];
const demand = 2500;
export const deploymentArgs = ["MAD", BigInt(demand)];
export const sha = input => createHash("sha256").update(input).digest("hex");

export function canonical(value) {
  if (typeof value === "bigint") {
    assert(Number.isSafeInteger(Number(value)));
    return Number(value);
  }
  if (Array.isArray(value)) return value.map(canonical);
  if (value instanceof Map) return canonical(Object.fromEntries(value));
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
  }
  return value;
}

async function acquire(day) {
  const url = `https://archive-api.open-meteo.com/v1/archive?latitude=40.42&longitude=-3.7&start_date=${day}&end_date=${day}`
    + "&hourly=shortwave_radiation&timezone=GMT&models=era5";
  const response = await fetch(url, { signal: AbortSignal.timeout(18000) });
  assert(response.ok, `Archive HTTP ${response.status}`);
  const data = await response.json();
  assert.equal(data.utc_offset_seconds, 0);
  assert.equal(data.hourly_units.shortwave_radiation, "W/m²");
  const grid_e4 = [data.latitude, data.longitude].map(value => value * 10000);
  assert.deepEqual(grid_e4, [405000, -37500]);
  assert.deepEqual(data.hourly.time, Array.from({ length: 24 }, (_, i) => `${day}T${String(i).padStart(2, "0")}:00`));
  const supply = data.hourly.shortwave_radiation.map(value => value * 10);
  assert(supply.length === 24 && supply.every(value => Number.isSafeInteger(value) && value >= 0 && value <= 20000));
  return { day, site: "MAD", grid_e4, url, supply };
}

function simulate(net, capacity, before) {
  const trace = [before];
  const spill = [];
  for (const hour of net) {
    const available = trace.at(-1) + hour;
    if (available < 0) return null;
    const after = Math.min(capacity, available);
    trace.push(after);
    spill.push(available - after);
  }
  return { trace, spill };
}

function cyclic(net, capacity) {
  const full = simulate(net, capacity, capacity);
  if (!full) return null;
  const initial = full.trace.at(-1);
  const result = simulate(net, capacity, initial);
  return result?.trace.at(-1) === initial ? result : null;
}

function verifyMinimum(net) {
  let lo = 0, hi = demand * net.length;
  assert(cyclic(net, hi));
  while (lo < hi) {
    const candidate = Math.floor((lo + hi) / 2);
    if (cyclic(net, candidate)) hi = candidate;
    else lo = candidate + 1;
  }
  const capacity = lo;
  const netTwice = [...net, ...net];
  const intervals = net.flatMap((_, start) => net.map((_, i) => [start, i + 1]));
  const bottleneck = capacity === 0 ? [0, 0] : intervals.find(([start, length]) =>
    netTwice.slice(start, start + length).reduce((sum, value) => sum + value, 0) === -capacity);
  assert(bottleneck);
  return { status: "cyclic", capacity, bottleneck, ...cyclic(net, capacity) };
}

export async function independentlyEvaluate() {
  const sources = await Promise.all(days.map(acquire));
  const studies = sources.map(evidence => {
    const net = evidence.supply.map(supply => supply - demand);
    const daily_surplus = net.reduce((sum, number) => sum + number, 0);
    const plan = daily_surplus < 0 ? { status: "energy_shortfall", shortfall: -daily_surplus } : verifyMinimum(net);
    return canonical({ evidence, demand, daily_surplus, plan });
  });
  const capacity = studies[0].plan.capacity;
  assert.equal(capacity, 27880);
  assert.equal(studies[1].plan.shortfall, 35390);
  const checks = [
    { day: days[0], capacity: capacity - 1, result: { fits: false, reason: "capacity", gap: -1 } },
    { day: days[0], capacity, result: { fits: true, reason: "capacity", gap: 0 } },
    { day: days[1], capacity: 1000000, result: { fits: false, reason: "energy_shortfall", gap: 35390 } },
  ].map(canonical);
  const steps = [{ label: "deploy" }, ...studies.map((record, i) => ({
    label: i === 0 ? "summer" : "winter", method: "measure", args: [record.evidence.day], record,
  }))];
  return { studies, checks, steps };
}
