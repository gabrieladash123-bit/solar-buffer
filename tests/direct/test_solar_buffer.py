import json
import re

import pytest


DAY = "2024-06-21"
SOURCE = (f"https://archive-api.open-meteo.com/v1/archive?latitude=40.42&longitude=-3.7&start_date={DAY}&end_date={DAY}"
          "&hourly=shortwave_radiation&timezone=GMT&models=era5")
FIELD = "shortwave_radiation"
SAMPLES = [0, 0, 4] + [1] * 20 + [0]


@pytest.fixture
def contract(direct_deploy):
    return direct_deploy("contracts/solar_buffer.py", "MAD", 10, sdk_version="v0.2.16")


def supply(vm, samples, edit=None):
    body = {"latitude": 40.5, "longitude": -3.75, "utc_offset_seconds": 0,
            "hourly_units": {FIELD: "W/m²"},
            "hourly": {"time": [f"{DAY}T{i:02d}:00" for i in range(24)], FIELD: samples}}
    if edit:
        edit(body)
    vm.clear_mocks()
    vm.mock_web(re.escape(SOURCE), {"status": 200, "body": json.dumps(body).encode()})


def test_exact_cyclic_minimum_and_threshold(direct_vm, contract, direct_bob):
    supply(direct_vm, SAMPLES)
    with direct_vm.prank(direct_bob):
        result = contract.measure(DAY)
    plan = result["plan"]
    assert result["daily_surplus"] == 0
    assert plan["capacity"] == 30
    assert plan["trace"] == [20, 10, 0] + [30] * 21 + [20]
    assert direct_vm.run_validator() is True
    assert contract.fits(DAY, 29) == {"fits": False, "reason": "capacity", "gap": -1}
    assert contract.fits(DAY, 30) == {"fits": True, "reason": "capacity", "gap": 0}
    direct_vm.clear_mocks()
    assert contract.measure(DAY) == contract.get_study(DAY) == result


def test_equivalence_checks_proof_and_samples(direct_vm, contract):
    supply(direct_vm, SAMPLES)
    result = contract.measure(DAY)
    plan = result["plan"]
    alternative = {**plan, "bottleneck": [23, 3]}
    assert direct_vm.run_validator(leader_result=json.dumps({**result, "plan": alternative})) is True
    wrong_interval = {**plan, "bottleneck": [0, 2]}
    assert direct_vm.run_validator(leader_result=json.dumps({**result, "plan": wrong_interval})) is False
    unbalanced = {**plan, "trace": [plan["trace"][0] + 1, *plan["trace"][1:]]}
    assert direct_vm.run_validator(leader_result=json.dumps({**result, "plan": unbalanced})) is False
    supply(direct_vm, [0, 0, 4.1] + SAMPLES[3:])
    assert direct_vm.run_validator() is False


def test_energy_shortfall_blocks_every_capacity(direct_vm, contract):
    supply(direct_vm, [0.9] * 24)
    result = contract.measure(DAY)
    assert result["plan"] == {"status": "energy_shortfall", "shortfall": 24}
    assert direct_vm.run_validator() is True
    forged = {**result, "plan": {"status": "energy_shortfall", "shortfall": 23}}
    assert direct_vm.run_validator(leader_result=json.dumps(forged)) is False
    assert contract.fits(DAY, 1000000) == {"fits": False, "reason": "energy_shortfall", "gap": 24}


def test_zero_capacity_when_every_hour_has_surplus(direct_vm, contract):
    supply(direct_vm, [1.1] * 24)
    result = contract.measure(DAY)
    assert result["plan"] == {"status": "cyclic", "capacity": 0, "bottleneck": [0, 0],
                              "trace": [0] * 25, "spill": [1] * 24}
    assert direct_vm.run_validator() is True


@pytest.mark.parametrize("edit", [
    lambda data: data.update(latitude=0),
    lambda data: data["hourly_units"].update({FIELD: "C"}),
    lambda data: data["hourly"]["time"].reverse(),
    lambda data: data["hourly"][FIELD].__setitem__(0, None),
])
def test_rejects_malformed_archive(direct_vm, contract, edit):
    supply(direct_vm, SAMPLES, edit)
    with direct_vm.expect_revert("Expected one complete day of normalized ERA5 irradiance"):
        contract.measure(DAY)
    assert contract.get_study(DAY) is None
