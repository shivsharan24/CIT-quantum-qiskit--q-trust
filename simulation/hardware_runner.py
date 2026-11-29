"""Lean experiment runner for real devices (and for comparable simulator runs).

The full Monte-Carlo runner in ``monte_carlo.py`` builds 500+ circuits per click, which is
right for a simulator but far too much for a real QPU with a ~10 minute allowance.
This runner instead builds a small, fixed set of circuits (10 without Eve, ~34 with Eve),
submits them as ONE job, keeps every individual shot, and then slices the shots into 20
contiguous sub-batches so the same statistics are produced as in the simulator:
mean / std-dev / 95 % CI of fidelity, CHSH per sub-batch, TPR and FPR.

Result dictionaries have exactly the same layout as ``run_experiment`` so the Results and
Analytics pages work unchanged.
"""

import json
import math
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from config.settings import ATTACK_MODELS, INPUT_STATES
from quantum.hardware_circuits import (
    EveSpec,
    build_hw_bell_circuit,
    build_hw_chsh_circuit,
    build_hw_teleportation_circuit,
)
from quantum.ibm_runtime import RuntimeExecutor
from simulation.metrics import (
    compute_chsh_from_correlators,
    compute_confidence_interval,
    compute_fidelity,
    format_complex_matrix,
    reconstruct_density_matrix,
)

N_BATCHES = 20
MIN_SHOTS = 200
MAX_SHOTS = 8000
SAVED_RUNS_DIR = Path(__file__).resolve().parent.parent / "saved_runs"

CONDITION_NO_EVE = "Teleportation (no Eve)"
CONDITION_EVE = "Teleportation with Eve"


# --------------------------------------------------------------------------- #
# Configuration + plan
# --------------------------------------------------------------------------- #
@dataclass
class RunConfig:
    state_label: str = "|+>"
    attack_model: Optional[str] = None  # None | "Intercept-and-Resend" | "Entangling Interaction"
    intercept_prob: float = 0.0
    theta: float = 0.0
    shots: int = 2000  # nominal shots per circuit

    def validate(self) -> None:
        if self.state_label not in INPUT_STATES:
            raise ValueError(f"Unsupported input state '{self.state_label}'.")
        if self.attack_model is not None and self.attack_model not in ATTACK_MODELS:
            raise ValueError(f"Unsupported attack model '{self.attack_model}'.")
        if not (0.0 <= self.intercept_prob <= 1.0):
            raise ValueError("intercept_prob must be in [0, 1].")
        if not (0.0 <= self.theta <= math.pi + 1e-9):
            raise ValueError("theta must be in [0, pi].")
        if not (MIN_SHOTS <= self.shots <= MAX_SHOTS):
            raise ValueError(f"shots must be between {MIN_SHOTS} and {MAX_SHOTS}.")

    @property
    def eve_active(self) -> bool:
        if self.attack_model == "Intercept-and-Resend":
            return self.intercept_prob > 0.0
        if self.attack_model == "Entangling Interaction":
            return self.theta > 0.0
        return False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "RunConfig":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


def _branches(cfg: RunConfig) -> list[tuple[Optional[str], float]]:
    """(branch label, weight). Branch label: None = no Eve, 'X'/'Z' = IR basis, 'ENT'.

    Intercept-and-resend with probability p is a mixture: with prob 1-p Eve does nothing,
    with prob p/2 she measures in X, with prob p/2 in Z. Each branch is run as its own
    circuit and the expectation values are combined with these weights.
    """
    if not cfg.eve_active:
        return [(None, 1.0)]
    if cfg.attack_model == "Intercept-and-Resend":
        p = cfg.intercept_prob
        out = [(None, 1.0 - p), ("X", p / 2.0), ("Z", p / 2.0)]
        return [(b, w) for b, w in out if w > 1e-12]
    return [("ENT", 1.0)]


def _uniform_shots(shots: int) -> int:
    """Shots for EVERY circuit: a positive multiple of N_BATCHES.

    IBM's SamplerV2 requires all circuits in one job to use the same number of shots
    ("All pubs must have the same number of shots"), so attack-branch weights are applied
    when the results are analysed, not by giving branches different shot counts.
    """
    return max(N_BATCHES, int(round(shots / N_BATCHES)) * N_BATCHES)


def build_plan(cfg: RunConfig) -> list[dict]:
    """The ordered list of circuits to run. Fully JSON-serialisable."""
    cfg.validate()
    plan: list[dict] = []
    groups = [
        ("tomo", ("X", "Y", "Z"), _branches(cfg)),
        ("bell", ("XX", "YY", "ZZ"), _branches(cfg)),
        ("chsh", ("A0B0", "A0B1", "A1B0", "A1B1"), _branches(cfg)),
    ]
    if cfg.eve_active:  # matched no-Eve baseline on the same device -> false-positive rate
        groups.append(("chsh_base", ("A0B0", "A0B1", "A1B0", "A1B1"), [(None, 1.0)]))
    for kind, settings, branches in groups:
        for branch, weight in branches:
            for setting in settings:
                plan.append(
                    {
                        "kind": kind,
                        "setting": setting,
                        "branch": branch,
                        "weight": weight,
                        "shots": _uniform_shots(cfg.shots),
                    }
                )
    return plan


def _eve_for(cfg: RunConfig, branch: Optional[str]) -> Optional[EveSpec]:
    if branch is None:
        return None
    if branch == "ENT":
        return EveSpec("ent", theta=cfg.theta)
    return EveSpec("ir", basis=branch)


def build_circuits(cfg: RunConfig, plan: list[dict]):
    circuits = []
    for e in plan:
        eve = _eve_for(cfg, e["branch"])
        if e["kind"] == "tomo":
            circuits.append(build_hw_teleportation_circuit(cfg.state_label, e["setting"], eve))
        elif e["kind"] == "bell":
            circuits.append(build_hw_bell_circuit(e["setting"], eve))
        else:  # chsh / chsh_base
            circuits.append(build_hw_chsh_circuit(e["setting"], eve))
    return circuits


# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #
def _batch_means(raw: str, kind: str) -> np.ndarray:
    """Per-sub-batch expectation value from one circuit's shot string."""
    vals = np.frombuffer(raw.encode("ascii"), dtype=np.uint8) - ord("0")
    if kind == "tomo":
        per_shot = 1.0 - 2.0 * (vals & 1)  # Bob's bit: 0 -> +1, 1 -> -1
    else:
        same = ((vals & 1) == ((vals >> 1) & 1))  # two bits equal -> +1
        per_shot = np.where(same, 1.0, -1.0)
    chunks = np.array_split(per_shot, N_BATCHES)
    return np.array([float(c.mean()) if len(c) else 0.0 for c in chunks])


def analyze(
    cfg: RunConfig,
    plan: list[dict],
    raw: list[str],
    backend_label: str,
    execution_time_sec: float,
    job_id: Optional[str] = None,
    qpu_seconds: Optional[float] = None,
    compile_stats: Optional[dict] = None,
    is_real_device: bool = False,
) -> dict[str, Any]:
    """Turn per-shot data into a result dict with the same schema as run_experiment."""
    if len(raw) != len(plan):
        raise ValueError(f"Expected {len(plan)} circuit results, got {len(raw)}.")

    tomo = {s: np.zeros(N_BATCHES) for s in "XYZ"}
    bell = {s: np.zeros(N_BATCHES) for s in ("XX", "YY", "ZZ")}
    chsh = {s: np.zeros(N_BATCHES) for s in ("A0B0", "A0B1", "A1B0", "A1B1")}
    base = {s: np.zeros(N_BATCHES) for s in chsh}
    target = {"tomo": tomo, "bell": bell, "chsh": chsh, "chsh_base": base}

    for entry, shots_str in zip(plan, raw):
        means = _batch_means(shots_str, "tomo" if entry["kind"] == "tomo" else "corr")
        target[entry["kind"]][entry["setting"]] += entry["weight"] * means

    if not cfg.eve_active:
        base = chsh  # no Eve: the CHSH run IS the baseline

    # Teleportation fidelity (per sub-batch and overall)
    batch_fids = [
        compute_fidelity(
            cfg.state_label,
            reconstruct_density_matrix(tomo["X"][i], tomo["Y"][i], tomo["Z"][i]),
        )
        for i in range(N_BATCHES)
    ]
    exp_mean = {s: float(tomo[s].mean()) for s in "XYZ"}
    rho = reconstruct_density_matrix(exp_mean["X"], exp_mean["Y"], exp_mean["Z"])
    overall_fid = compute_fidelity(cfg.state_label, rho)
    mean_fid, std_fid, ci_low, ci_high = compute_confidence_interval(batch_fids)

    # Bell-pair verification + CHSH
    bell_corrs = {k: float(v.mean()) for k, v in bell.items()}
    bell_fid = float(
        np.clip(0.25 * (1.0 + bell_corrs["XX"] - bell_corrs["YY"] + bell_corrs["ZZ"]), 0.0, 1.0)
    )
    s_batches = [
        compute_chsh_from_correlators({k: chsh[k][i] for k in chsh}) for i in range(N_BATCHES)
    ]
    s_base = [
        compute_chsh_from_correlators({k: base[k][i] for k in base}) for i in range(N_BATCHES)
    ]
    chsh_mean = float(np.mean(s_batches))
    det_rate = float(np.mean([1.0 if s < 2.0 else 0.0 for s in s_batches]))
    fpr = float(np.mean([1.0 if s < 2.0 else 0.0 for s in s_base]))
    eve_on = cfg.eve_active

    total_shots = int(sum(e["shots"] for e in plan))
    group_d: dict[str, Any] = {
        "backend": backend_label,
        "noise_configuration": (
            "Native noise of the real quantum processor (nothing injected)"
            if is_real_device
            else "Native device-model noise (nothing injected)"
            if "Fake" in backend_label
            else "None (ideal simulation, nothing injected)"
        ),
        "noise_probability": 0.0,
        "completed_trials": int(cfg.shots),
        "execution_time_sec": round(execution_time_sec, 3),
        "confidence_interval_95": [round(ci_low, 4), round(ci_high, 4)],
        "num_circuits": len(plan),
        "total_shots": total_shots,
        "real_device": bool(is_real_device),
    }
    if job_id:
        group_d["job_id"] = job_id
    if qpu_seconds is not None:
        group_d["qpu_seconds"] = round(qpu_seconds, 3)
    if compile_stats:
        group_d["compiled_max_depth"] = compile_stats.get("max_depth")
        group_d["compiled_max_two_qubit_gates"] = compile_stats.get("max_two_qubit_gates")

    return {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "condition": CONDITION_EVE if eve_on else CONDITION_NO_EVE,
        "group_a": {
            "input_state": cfg.state_label,
            "reconstructed_matrix": format_complex_matrix(rho),
            "teleportation_fidelity": round(overall_fid, 4),
            "reconstruction_error": round(1.0 - overall_fid, 4),
            "mean_fidelity": round(mean_fid, 4),
            "fidelity_std_dev": round(std_fid, 4),
        },
        "group_b": {
            "bell_state_fidelity": round(bell_fid, 4),
            "bell_correlations": {k: round(v, 4) for k, v in bell_corrs.items()},
            "chsh_value": round(chsh_mean, 4),
            "entanglement_verification": (
                "Bell Inequality Violated (S > 2.0)"
                if chsh_mean > 2.0
                else "Classical Bound Not Violated (S <= 2.0)"
            ),
        },
        "group_c": {
            "eve_status": "Enabled" if eve_on else "Disabled",
            "attack_model": cfg.attack_model if eve_on else "None",
            "attack_detection_rate": round(det_rate, 4),
            "false_positive_rate": round(fpr, 4),
            "true_positive_rate": round(det_rate if eve_on else 0.0, 4),
        },
        "group_d": group_d,
        "analytics": {
            "hardware_mode": True,
            "chsh_value": round(chsh_mean, 4),
            "bloch_expectations": {k: round(v, 4) for k, v in exp_mean.items()},
            "subbatch_fidelities": [round(float(x), 4) for x in batch_fids],
            "subbatch_chsh": [round(float(x), 4) for x in s_batches],
            "subbatch_chsh_baseline": [round(float(x), 4) for x in s_base],
        },
    }


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def run_blocking(cfg: RunConfig, executor: RuntimeExecutor, timeout_s: Optional[float] = None) -> dict:
    """Submit, wait and analyse in one call. Used for the (fast) simulators."""
    plan = build_plan(cfg)
    t0 = time.perf_counter()
    job, stats = executor.submit(build_circuits(cfg, plan), [e["shots"] for e in plan])
    raw, qpu = executor.collect(job, len(plan))
    return analyze(
        cfg, plan, raw, executor.label, time.perf_counter() - t0,
        job_id=executor.job_id(job), qpu_seconds=qpu, compile_stats=stats,
        is_real_device=executor.is_real,
    )


def new_pending_record(cfg: RunConfig, plan: list[dict], executor: RuntimeExecutor,
                       job_id: Optional[str], stats: dict) -> dict:
    """Everything needed to finish (and re-open) a submitted job later, by job ID."""
    return {
        "version": 1,
        "cfg": cfg.to_dict(),
        "plan": plan,
        "backend_label": executor.label,
        "backend_name": getattr(executor.backend, "name", executor.label),
        "is_real": executor.is_real,
        "job_id": job_id,
        "submitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "submitted_perf": time.time(),
        "compile_stats": stats,
        "raw": None,
        "qpu_seconds": None,
        "result": None,
    }


def finish_pending(record: dict, raw: list[str], qpu_seconds: Optional[float]) -> dict:
    """Analyse a pending record once its shots are available. Returns the result dict."""
    cfg = RunConfig.from_dict(record["cfg"])
    elapsed = max(0.0, time.time() - float(record.get("submitted_perf") or time.time()))
    result = analyze(
        cfg, record["plan"], raw, record["backend_label"], elapsed,
        job_id=record.get("job_id"), qpu_seconds=qpu_seconds,
        compile_stats=record.get("compile_stats"), is_real_device=bool(record["is_real"]),
    )
    record["raw"] = raw
    record["qpu_seconds"] = qpu_seconds
    record["result"] = result
    return result


# --------------------------------------------------------------------------- #
# Saved runs (fallback for the demo: finished runs are kept on disk)
# --------------------------------------------------------------------------- #
def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")[:40] or "run"


def save_record(record: dict, directory: Path = SAVED_RUNS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = record["submitted_at"].replace(":", "").replace("-", "")
    jid = (record.get("job_id") or "nojob")[:8]
    path = directory / f"{stamp}_{_safe(record['backend_name'])}_{jid}.json"
    path.write_text(json.dumps(record, indent=1), encoding="utf-8")
    return path


def list_saved_records(directory: Path = SAVED_RUNS_DIR) -> list[tuple[Path, dict]]:
    out: list[tuple[Path, dict]] = []
    if not directory.exists():
        return out
    for p in sorted(directory.glob("*.json"), reverse=True):
        try:
            out.append((p, json.loads(p.read_text(encoding="utf-8"))))
        except Exception:
            continue
    return out
