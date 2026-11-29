"""Stage 6 validation: hardware-safe circuits, IBM execution path, saved runs, corrections.

No IBM account is needed: the *real-hardware code path* (ISA transpile -> SamplerV2 job ->
status polling -> per-shot collection) is exercised with a local fake device standing in for
the QPU, and the IBM service object is replaced by a stub.
"""

import json
import math

import numpy as np
import pytest
from qiskit_aer import AerSimulator

import quantum.ibm_runtime as ibm
from quantum.hardware_circuits import (
    EveSpec,
    build_hw_chsh_circuit,
    build_hw_teleportation_circuit,
)
from quantum.ibm_runtime import (
    HardwareUnavailableError,
    RuntimeExecutor,
    make_local_backend,
)
from simulation.hardware_runner import (
    N_BATCHES,
    RunConfig,
    analyze,
    build_circuits,
    build_plan,
    finish_pending,
    list_saved_records,
    new_pending_record,
    run_blocking,
    save_record,
)
from simulation.metrics import compute_confidence_interval, compute_fidelity, reconstruct_density_matrix


def _aer_executor() -> RuntimeExecutor:
    return RuntimeExecutor(make_local_backend("aer"), "Aer (ideal simulator)", is_real=False)


def _fake_executor(is_real: bool = False) -> RuntimeExecutor:
    return RuntimeExecutor(make_local_backend("fake"), "FakeManilaV2 (device-noise simulator)", is_real=is_real)


def _fidelity_direct(state: str, eve=None, shots: int = 6000) -> float:
    sim = AerSimulator(seed_simulator=3)
    e = {}
    for b in "XYZ":
        c = sim.run(build_hw_teleportation_circuit(state, b, eve), shots=shots).result().get_counts()
        n0 = sum(v for k, v in c.items() if k[-1] == "0")
        e[b] = (2 * n0 - shots) / shots
    return compute_fidelity(state, reconstruct_density_matrix(e["X"], e["Y"], e["Z"]))


# ---------------------------------------------------------------- circuits
@pytest.mark.parametrize("state", ["|0>", "|1>", "|+>", "|->"])
def test_deferred_measurement_teleportation_is_exact(state: str) -> None:
    """CX/CZ feed-forward (no if_test) must reproduce ideal teleportation for every input."""
    assert _fidelity_direct(state) > 0.98


def test_hardware_circuits_contain_no_dynamic_operations() -> None:
    """No mid-circuit measurement, reset or classical control: safe for any IBM backend."""
    for eve in (None, EveSpec("ir", basis="Z"), EveSpec("ir", basis="X"), EveSpec("ent", theta=1.0)):
        qc = build_hw_teleportation_circuit("|+>", "Y", eve)
        names = [inst.operation.name for inst in qc.data]
        assert "reset" not in names and "if_else" not in names
        assert names.count("measure") == 1  # only Bob's final readout


def test_ancilla_intercept_matches_theory() -> None:
    """Basis-B intercept-and-resend dephases in B: |+> survives X-basis Eve, dies under Z-basis Eve."""
    assert _fidelity_direct("|+>", EveSpec("ir", basis="X")) > 0.98
    assert abs(_fidelity_direct("|+>", EveSpec("ir", basis="Z")) - 0.5) < 0.04
    assert _fidelity_direct("|0>", EveSpec("ir", basis="Z")) > 0.98
    assert abs(_fidelity_direct("|0>", EveSpec("ir", basis="X")) - 0.5) < 0.04


def test_hw_chsh_ideal_and_attacked() -> None:
    sim = AerSimulator(seed_simulator=5)

    def s_value(eve) -> float:
        out = {}
        for s in ("A0B0", "A0B1", "A1B0", "A1B1"):
            c = sim.run(build_hw_chsh_circuit(s, eve), shots=20000).result().get_counts()
            out[s] = sum((1 if k[0] == k[1] else -1) * v for k, v in c.items()) / 20000
        return out["A0B0"] + out["A0B1"] + out["A1B0"] - out["A1B1"]

    assert s_value(None) == pytest.approx(2 * math.sqrt(2), abs=0.08)
    assert s_value(EveSpec("ir", basis="Z")) < 2.0


# ---------------------------------------------------------------- plan
def test_plan_sizes_and_shot_granularity() -> None:
    sizes = {
        (None, 0.0, 0.0): 10,
        ("Intercept-and-Resend", 0.5, 0.0): 34,   # 3 branches x 10 + 4 baseline
        ("Intercept-and-Resend", 1.0, 0.0): 24,   # 2 branches x 10 + 4 baseline
        ("Entangling Interaction", 0.0, math.pi / 2): 14,
    }
    for (model, p, theta), n in sizes.items():
        plan = build_plan(RunConfig("|+>", model, p, theta, 2000))
        assert len(plan) == n
        # IBM requires one shot count for the whole job; it must split into 20 equal sub-batches
        assert len({e["shots"] for e in plan}) == 1
        assert all(e["shots"] % N_BATCHES == 0 and e["shots"] >= N_BATCHES for e in plan)


def test_config_validation() -> None:
    with pytest.raises(ValueError):
        RunConfig("|+>", None, 0.0, 0.0, 50).validate()
    with pytest.raises(ValueError):
        RunConfig("bad", None, 0.0, 0.0, 2000).validate()
    with pytest.raises(ValueError):
        RunConfig("|+>", "Intercept-and-Resend", 1.5, 0.0, 2000).validate()


# ---------------------------------------------------------------- runner
def test_runner_ideal_aer() -> None:
    res = run_blocking(RunConfig("|+>", None, 0.0, 0.0, 2000), _aer_executor())
    assert res["group_a"]["teleportation_fidelity"] > 0.97
    assert res["group_b"]["bell_state_fidelity"] > 0.97
    assert res["group_b"]["chsh_value"] > 2.65
    assert res["group_c"]["eve_status"] == "Disabled"
    assert res["group_c"]["false_positive_rate"] <= 0.1
    assert len(res["analytics"]["subbatch_fidelities"]) == N_BATCHES


def test_runner_fake_device_is_noisier_than_ideal() -> None:
    cfg = RunConfig("|+>", None, 0.0, 0.0, 2000)
    ideal = run_blocking(cfg, _aer_executor())
    fake = run_blocking(cfg, _fake_executor())
    assert 0.6 < fake["group_a"]["teleportation_fidelity"] < ideal["group_a"]["teleportation_fidelity"]
    assert fake["group_b"]["chsh_value"] < ideal["group_b"]["chsh_value"]


def test_runner_full_intercept_is_detected() -> None:
    res = run_blocking(RunConfig("|+>", "Intercept-and-Resend", 1.0, 0.0, 2000), _aer_executor())
    assert res["group_b"]["chsh_value"] < 2.0
    assert res["group_c"]["true_positive_rate"] > 0.9
    assert res["group_c"]["false_positive_rate"] <= 0.1
    assert res["group_a"]["teleportation_fidelity"] < 0.85


def test_result_schema_matches_simulator_runner() -> None:
    """The Results/Analytics pages must be able to render a hardware-path result."""
    res = run_blocking(RunConfig("|0>", None, 0.0, 0.0, 400), _aer_executor())
    for group, keys in {
        "group_a": ["input_state", "reconstructed_matrix", "teleportation_fidelity",
                    "reconstruction_error", "mean_fidelity", "fidelity_std_dev"],
        "group_b": ["bell_state_fidelity", "bell_correlations", "chsh_value", "entanglement_verification"],
        "group_c": ["eve_status", "attack_model", "attack_detection_rate",
                    "false_positive_rate", "true_positive_rate"],
        "group_d": ["backend", "noise_configuration", "noise_probability", "completed_trials",
                    "execution_time_sec", "confidence_interval_95"],
    }.items():
        for k in keys:
            assert k in res[group], f"{group}.{k} missing"
    json.dumps(res)  # must be JSON-serialisable (Supabase payload + saved runs)


# ---------------------------------------------------------------- async "real device" path
def test_async_job_flow_and_saved_run_roundtrip(tmp_path) -> None:
    """submit -> status -> collect -> analyse -> save -> reload, exactly as for a real QPU."""
    executor = _fake_executor(is_real=True)  # fake chip standing in for the real device
    cfg = RunConfig("|+>", "Entangling Interaction", 0.0, math.pi / 2, 1000)
    plan = build_plan(cfg)

    job, stats = executor.submit(build_circuits(cfg, plan), [e["shots"] for e in plan])
    record = new_pending_record(cfg, plan, executor, executor.job_id(job), stats)
    assert record["job_id"]
    assert stats["max_two_qubit_gates"] >= 3  # teleportation cannot compile to fewer

    path = save_record(record, tmp_path)  # pending record is recoverable by job id
    assert list_saved_records(tmp_path)[0][1]["result"] is None

    raw, qpu = RuntimeExecutor.collect(job, len(plan))
    assert RuntimeExecutor.status(job) == "DONE"
    assert len(raw) == len(plan) and all(len(r) == e["shots"] for r, e in zip(raw, plan))

    result = finish_pending(record, raw, qpu)
    assert result["group_d"]["real_device"] is True
    assert result["group_d"]["job_id"] == record["job_id"]
    save_record(record, tmp_path)

    (loaded_path, loaded), = list_saved_records(tmp_path)
    assert loaded_path == path  # same file overwritten, not duplicated
    assert loaded["result"]["group_a"] == result["group_a"]
    # re-analysing the stored raw shots reproduces the stored result
    again = analyze(RunConfig.from_dict(loaded["cfg"]), loaded["plan"], loaded["raw"],
                    loaded["backend_label"], 1.0)
    assert again["group_a"]["teleportation_fidelity"] == result["group_a"]["teleportation_fidelity"]
    assert again["group_b"]["chsh_value"] == result["group_b"]["chsh_value"]


# ---------------------------------------------------------------- IBM service layer (stubbed)
class _StubStatus:
    def __init__(self, pending):
        self.pending_jobs = pending


class _StubBackend:
    def __init__(self, name, qubits, pending):
        self.name, self.num_qubits, self._p = name, qubits, pending

    def status(self):
        return _StubStatus(self._p)


class _StubService:
    last_kwargs: dict = {}

    def __init__(self, **kwargs):
        if kwargs.get("token") == "bad":
            raise RuntimeError("401 invalid key")
        _StubService.last_kwargs = kwargs
        self._b = [_StubBackend("ibm_busy", 156, 40), _StubBackend("ibm_quiet", 133, 2),
                   _StubBackend("ibm_unknown", 127, None)]

    def backends(self, **kwargs):
        assert kwargs.get("simulator") is False and kwargs.get("operational") is True
        return self._b

    def least_busy(self, **kwargs):
        return min(self._b, key=lambda b: b._p if b._p is not None else 10**9)

    def backend(self, name):
        return next(b for b in self._b if b.name == name)


def test_connect_lists_least_busy_first(monkeypatch) -> None:
    monkeypatch.setattr(ibm, "QiskitRuntimeService", _StubService)
    monkeypatch.delenv(ibm.IBM_TOKEN_ENV, raising=False)
    service = ibm.connect("good-key", "crn:abc")
    assert _StubService.last_kwargs == {"channel": "ibm_quantum_platform", "token": "good-key", "instance": "crn:abc"}
    infos = ibm.list_real_backends(service)
    assert [b.name for b in infos] == ["ibm_quiet", "ibm_busy", "ibm_unknown"]
    assert ibm.pick_backend(service).name == "ibm_quiet"
    assert ibm.pick_backend(service, "ibm_busy").name == "ibm_busy"


def test_missing_or_bad_key_gives_clear_error(monkeypatch) -> None:
    monkeypatch.setattr(ibm, "QiskitRuntimeService", _StubService)
    monkeypatch.delenv(ibm.IBM_TOKEN_ENV, raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    with pytest.raises(HardwareUnavailableError, match="No IBM Quantum API key"):
        ibm.connect("")
    with pytest.raises(HardwareUnavailableError, match="Could not connect"):
        ibm.connect("bad")


def test_credentials_resolution_order(monkeypatch) -> None:
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv(ibm.IBM_TOKEN_ENV, "env-key")
    assert ibm.resolve_credentials("typed-key")[0] == "typed-key"   # UI input wins
    assert ibm.resolve_credentials("")[0] == "env-key"              # then environment / .env
    monkeypatch.setenv(ibm.IBM_TOKEN_ENV, "your-ibm-quantum-api-key")  # untouched placeholder
    assert ibm.resolve_credentials("")[0] is None


# ---------------------------------------------------------------- corrections
def test_confidence_interval_uses_student_t() -> None:
    vals = [0.90, 0.92, 0.88, 0.91, 0.89] * 4  # n = 20
    mean, std, lo, hi = compute_confidence_interval(vals)
    z_half = 1.95996 * std / math.sqrt(20)
    assert (hi - lo) / 2 > z_half  # t(19) = 2.093 > 1.96, so the interval is wider than the z version
    assert (hi - lo) / 2 == pytest.approx(2.0930 * std / math.sqrt(20), rel=1e-3)


def test_noise_sweep_not_flat_on_fake_backend() -> None:
    """Regression: custom-noise sweep used to be a flat line on FakeManilaV2."""
    from simulation.monte_carlo import run_experiment

    res = run_experiment(
        state_label="|0>", backend_name="IBM Fake Backend (FakeManilaV2)",
        condition="Noisy Teleportation", noise_models=[], noise_prob=0.0,
        attack_model=None, intercept_prob=0.0, theta=0.0, trials=100, seed=11,
    )
    sweep = res["analytics"]["noise_sweep_fidelities"]
    assert sweep[0] - sweep[-1] > 0.15, f"sweep still flat: {sweep}"
