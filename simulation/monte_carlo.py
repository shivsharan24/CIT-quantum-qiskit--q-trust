"""Monte Carlo experiment runner, controlled comparisons, and sweep generator."""

import math
import time
from datetime import datetime, timezone
from typing import Any, Optional
import numpy as np

from config.settings import NOISE_LABELS
from quantum.attacks import apply_entangling_attack, apply_intercept_and_resend
from quantum.backends import execute_circuit, get_simulator_backend
from quantum.noise import apply_sequential_channel_noise, validate_noise_config
from quantum.teleportation import build_teleportation_circuit
from quantum.verification import build_bell_correlation_circuit, build_chsh_circuit
from simulation.metrics import (
    bob_expectation_from_counts,
    compute_chsh_from_correlators,
    compute_confidence_interval,
    compute_fidelity,
    format_complex_matrix,
    reconstruct_density_matrix,
    two_qubit_correlator_from_counts,
)


def _make_channel_hook(
    condition: str,
    is_fake_backend: bool,
    noise_models: list[str],
    noise_prob: float,
    attack_model: Optional[str],
    eve_basis: Optional[str],
    theta: float,
):
    """Build the appropriate channel hook for teleportation or sacrificial Bell circuits."""
    if condition == "Noisy Teleportation" and not is_fake_backend and noise_models and noise_prob > 0.0:
        return lambda qc, q: apply_sequential_channel_noise(qc, q, noise_models, noise_prob)

    if condition == "Teleportation with Eve":
        if attack_model == "Intercept-and-Resend" and eve_basis in ("X", "Z"):
            return lambda qc, q, b=eve_basis: apply_intercept_and_resend(qc, q, b)
        if attack_model == "Entangling Interaction" and theta > 0.0:
            # Ancilla qubit is always the last qubit on the circuit
            return lambda qc, q, t=theta: apply_entangling_attack(qc, q, qc.num_qubits - 1, t)

    return None


def _run_teleportation_once(
    state_label: str,
    backend,
    is_fake: bool,
    condition: str,
    noise_models: list[str],
    noise_prob: float,
    attack_model: Optional[str],
    intercept_prob: float,
    theta: float,
    shots: int,
    rng: np.random.Generator,
    seed: Optional[int],
) -> tuple[float, np.ndarray]:
    """Run one tomography experiment (X, Y, Z) and return (fidelity, rho_bob)."""
    # Determine branch weights for Intercept-and-Resend (fast batched Monte Carlo)
    if condition == "Teleportation with Eve" and attack_model == "Intercept-and-Resend":
        probs = [1.0 - intercept_prob, 0.5 * intercept_prob, 0.5 * intercept_prob]
        counts_per_branch = rng.multinomial(shots, probs)
        branches = [
            (None, int(counts_per_branch[0]), 0, 0),
            ("X", int(counts_per_branch[1]), 0, 1),
            ("Z", int(counts_per_branch[2]), 0, 1),
        ]
    elif condition == "Teleportation with Eve" and attack_model == "Entangling Interaction":
        branches = [(None, shots, 1, 0)]
    else:
        branches = [(None, shots, 0, 0)]

    weighted_exps = {"X": 0.0, "Y": 0.0, "Z": 0.0}
    total_shots = sum(b[1] for b in branches)

    for eve_basis, branch_shots, extra_q, extra_c in branches:
        if branch_shots <= 0:
            continue
        hook = _make_channel_hook(
            condition, is_fake, noise_models, noise_prob, attack_model, eve_basis, theta
        )
        for meas_basis in ("X", "Y", "Z"):
            qc = build_teleportation_circuit(
                state_label,
                measurement_basis=meas_basis,
                channel_hook=hook,
                extra_qubits=extra_q,
                extra_clbits=extra_c,
            )
            counts = execute_circuit(qc, backend, is_fake, shots=branch_shots, seed=seed)
            exp_val = bob_expectation_from_counts(counts, has_extra_clbits=(extra_c > 0))
            weighted_exps[meas_basis] += exp_val * (branch_shots / total_shots)

    rho_bob = reconstruct_density_matrix(weighted_exps["X"], weighted_exps["Y"], weighted_exps["Z"])
    fidelity = compute_fidelity(state_label, rho_bob)
    return fidelity, rho_bob


def _run_sacrificial_chsh(
    backend,
    is_fake: bool,
    condition: str,
    noise_models: list[str],
    noise_prob: float,
    attack_model: Optional[str],
    intercept_prob: float,
    theta: float,
    shots: int,
    rng: np.random.Generator,
    seed: Optional[int],
) -> float:
    """Measure CHSH S-parameter using separate sacrificial Bell pairs."""
    if condition == "Teleportation with Eve" and attack_model == "Intercept-and-Resend":
        probs = [1.0 - intercept_prob, 0.5 * intercept_prob, 0.5 * intercept_prob]
        counts_per_branch = rng.multinomial(shots, probs)
        branches = [
            (None, int(counts_per_branch[0]), 0, 0),
            ("X", int(counts_per_branch[1]), 0, 1),
            ("Z", int(counts_per_branch[2]), 0, 1),
        ]
    elif condition == "Teleportation with Eve" and attack_model == "Entangling Interaction":
        branches = [(None, shots, 1, 0)]
    else:
        branches = [(None, shots, 0, 0)]

    corrs = {"A0B0": 0.0, "A0B1": 0.0, "A1B0": 0.0, "A1B1": 0.0}
    total_shots = sum(b[1] for b in branches)

    for eve_basis, branch_shots, extra_q, extra_c in branches:
        if branch_shots <= 0:
            continue
        hook = _make_channel_hook(
            condition, is_fake, noise_models, noise_prob, attack_model, eve_basis, theta
        )
        for setting in corrs:
            qc = build_chsh_circuit(
                setting, channel_hook=hook, extra_qubits=extra_q, extra_clbits=extra_c
            )
            counts = execute_circuit(qc, backend, is_fake, shots=branch_shots, seed=seed)
            val = two_qubit_correlator_from_counts(counts, has_extra_clbits=(extra_c > 0))
            corrs[setting] += val * (branch_shots / total_shots)

    return compute_chsh_from_correlators(corrs)


def _run_bell_correlations(
    backend,
    is_fake: bool,
    condition: str,
    noise_models: list[str],
    noise_prob: float,
    attack_model: Optional[str],
    intercept_prob: float,
    theta: float,
    shots: int,
    rng: np.random.Generator,
    seed: Optional[int],
) -> tuple[dict[str, float], float]:
    """Measure <XX>, <YY>, <ZZ> and Bell-state fidelity F(Phi+) on sacrificial pairs."""
    if condition == "Teleportation with Eve" and attack_model == "Intercept-and-Resend":
        probs = [1.0 - intercept_prob, 0.5 * intercept_prob, 0.5 * intercept_prob]
        counts_per_branch = rng.multinomial(shots, probs)
        branches = [
            (None, int(counts_per_branch[0]), 0, 0),
            ("X", int(counts_per_branch[1]), 0, 1),
            ("Z", int(counts_per_branch[2]), 0, 1),
        ]
    elif condition == "Teleportation with Eve" and attack_model == "Entangling Interaction":
        branches = [(None, shots, 1, 0)]
    else:
        branches = [(None, shots, 0, 0)]

    corrs = {"XX": 0.0, "YY": 0.0, "ZZ": 0.0}
    total_shots = sum(b[1] for b in branches)

    for eve_basis, branch_shots, extra_q, extra_c in branches:
        if branch_shots <= 0:
            continue
        hook = _make_channel_hook(
            condition, is_fake, noise_models, noise_prob, attack_model, eve_basis, theta
        )
        for pair in corrs:
            qc = build_bell_correlation_circuit(
                pair, channel_hook=hook, extra_qubits=extra_q, extra_clbits=extra_c
            )
            counts = execute_circuit(qc, backend, is_fake, shots=branch_shots, seed=seed)
            val = two_qubit_correlator_from_counts(counts, has_extra_clbits=(extra_c > 0))
            corrs[pair] += val * (branch_shots / total_shots)

    bell_fidelity = float(np.clip(0.25 * (1.0 + corrs["XX"] - corrs["YY"] + corrs["ZZ"]), 0.0, 1.0))
    return corrs, bell_fidelity


def run_experiment(
    state_label: str,
    backend_name: str,
    condition: str,
    noise_models: list[str],
    noise_prob: float,
    attack_model: Optional[str],
    intercept_prob: float,
    theta: float,
    trials: int,
    seed: Optional[int] = None,
) -> dict[str, Any]:
    """Execute a complete Q-TRUST experiment and return all 4 result groups + analytics data."""
    t_start = time.perf_counter()
    rng = np.random.default_rng(seed)
    ordered_noise = validate_noise_config(noise_models, noise_prob) if noise_models else []
    backend, is_fake = get_simulator_backend(backend_name, seed=seed)

    # Split trials into 20 statistical sub-batches for mean, std dev, CI, and TPR/FPR
    n_batches = 20
    shots_per_batch = max(20, trials // n_batches)

    batch_fidelities = []
    batch_chsh = []
    baseline_chsh = []
    rho_accum = np.zeros((2, 2), dtype=complex)

    for idx in range(n_batches):
        b_seed = int(seed + idx) if seed is not None else None
        fid, rho_b = _run_teleportation_once(
            state_label, backend, is_fake, condition, ordered_noise, noise_prob,
            attack_model, intercept_prob, theta, shots_per_batch, rng, b_seed
        )
        batch_fidelities.append(fid)
        rho_accum += rho_b

        s_val = _run_sacrificial_chsh(
            backend, is_fake, condition, ordered_noise, noise_prob,
            attack_model, intercept_prob, theta, shots_per_batch, rng, b_seed
        )
        batch_chsh.append(s_val)

        # Unattacked baseline under same backend/noise to measure False-Positive Rate
        base_cond = "Noisy Teleportation" if condition == "Noisy Teleportation" else "Ideal Teleportation"
        s_base = _run_sacrificial_chsh(
            backend, is_fake, base_cond, ordered_noise, noise_prob,
            None, 0.0, 0.0, shots_per_batch, rng, b_seed
        )
        baseline_chsh.append(s_base)

    rho_mean = rho_accum / n_batches
    overall_fidelity = compute_fidelity(state_label, rho_mean)
    mean_fid, std_fid, ci_low, ci_high = compute_confidence_interval(batch_fidelities)

    bell_corrs, bell_fidelity = _run_bell_correlations(
        backend, is_fake, condition, ordered_noise, noise_prob,
        attack_model, intercept_prob, theta, trials, rng, seed
    )
    chsh_mean = float(np.mean(batch_chsh))

    # Detection rule: S < 2.0 on sacrificial Bell pairs
    eve_enabled = condition == "Teleportation with Eve"
    det_rate = float(np.mean([1.0 if s < 2.0 else 0.0 for s in batch_chsh]))
    fpr = float(np.mean([1.0 if s < 2.0 else 0.0 for s in baseline_chsh]))
    tpr = det_rate if eve_enabled else 0.0

    # --- Analytics Data (Graphs 1, 2, 3, 4) ---
    sweep_shots = min(trials, 600)
    # Graph 1: Fidelity vs Noise Probability
    noise_grid = [0.0, 0.08, 0.16, 0.25, 0.33, 0.42, 0.50]
    active_noise_for_sweep = ordered_noise if ordered_noise else ["depolarizing"]
    noise_sweep_fidelities = []
    for p_val in noise_grid:
        f_p, _ = _run_teleportation_once(
            state_label, backend, is_fake, "Noisy Teleportation",
            active_noise_for_sweep, p_val, None, 0.0, 0.0, sweep_shots, rng, seed
        )
        noise_sweep_fidelities.append(f_p)

    # Graph 2: Controlled 3-condition comparison within same workflow
    comp_ideal, _ = _run_teleportation_once(
        state_label, backend, is_fake, "Ideal Teleportation", [], 0.0, None, 0.0, 0.0, sweep_shots, rng, seed
    )
    comp_noisy, _ = _run_teleportation_once(
        state_label, backend, is_fake, "Noisy Teleportation",
        active_noise_for_sweep, noise_prob if noise_prob > 0 else 0.15, None, 0.0, 0.0, sweep_shots, rng, seed
    )
    comp_attack_model = attack_model if attack_model else "Intercept-and-Resend"
    comp_p = intercept_prob if intercept_prob > 0 else 0.5
    comp_theta = theta if theta > 0 else math.pi / 2
    comp_eve, _ = _run_teleportation_once(
        state_label, backend, is_fake, "Teleportation with Eve",
        [], 0.0, comp_attack_model, comp_p, comp_theta, sweep_shots, rng, seed
    )

    # Graph 3: Attack detection rate vs Eve parameter
    eve_grid = [0.0, 0.17, 0.33, 0.50, 0.67, 0.83, 1.00]
    eve_sweep_detection = []
    for param in eve_grid:
        p_cur = param if comp_attack_model == "Intercept-and-Resend" else 0.0
        t_cur = param * math.pi if comp_attack_model == "Entangling Interaction" else 0.0
        sub_det = []
        for idx in range(10):
            s_val = _run_sacrificial_chsh(
                backend, is_fake, "Teleportation with Eve", [], 0.0,
                comp_attack_model, p_cur, t_cur, max(40, sweep_shots // 10), rng, seed
            )
            sub_det.append(1.0 if s_val < 2.0 else 0.0)
        eve_sweep_detection.append(float(np.mean(sub_det)))

    exec_time = time.perf_counter() - t_start
    noise_desc = (
        "FakeManilaV2 Device Profile (custom noise disabled)"
        if is_fake
        else (", ".join(NOISE_LABELS[m] for m in ordered_noise) if ordered_noise else "None")
    )

    return {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "condition": condition,
        "group_a": {
            "input_state": state_label,
            "reconstructed_matrix": format_complex_matrix(rho_mean),
            "teleportation_fidelity": round(overall_fidelity, 4),
            "reconstruction_error": round(1.0 - overall_fidelity, 4),
            "mean_fidelity": round(mean_fid, 4),
            "fidelity_std_dev": round(std_fid, 4),
        },
        "group_b": {
            "bell_state_fidelity": round(bell_fidelity, 4),
            "bell_correlations": {k: round(v, 4) for k, v in bell_corrs.items()},
            "chsh_value": round(chsh_mean, 4),
            "entanglement_verification": (
                "Bell Inequality Violated (S > 2.0)"
                if chsh_mean > 2.0
                else "Classical Bound Not Violated (S <= 2.0)"
            ),
        },
        "group_c": {
            "eve_status": "Enabled" if eve_enabled else "Disabled",
            "attack_model": attack_model if eve_enabled else "None",
            "attack_detection_rate": round(det_rate, 4),
            "false_positive_rate": round(fpr, 4),
            "true_positive_rate": round(tpr, 4),
        },
        "group_d": {
            "backend": backend_name,
            "noise_configuration": noise_desc,
            "noise_probability": round(noise_prob, 4) if (condition == "Noisy Teleportation" and not is_fake) else 0.0,
            "completed_trials": trials,
            "execution_time_sec": round(exec_time, 3),
            "confidence_interval_95": [round(ci_low, 4), round(ci_high, 4)],
        },
        "analytics": {
            "noise_grid": noise_grid,
            "noise_sweep_fidelities": [round(x, 4) for x in noise_sweep_fidelities],
            "condition_comparison": {
                "Ideal": round(comp_ideal, 4),
                "Noisy": round(comp_noisy, 4),
                "Eavesdropping": round(comp_eve, 4),
            },
            "eve_param_grid": eve_grid,
            "eve_param_label": (
                "Interception Probability (p)"
                if comp_attack_model == "Intercept-and-Resend"
                else "Normalized Interaction Strength (theta / pi)"
            ),
            "eve_sweep_detection": [round(x, 4) for x in eve_sweep_detection],
            "chsh_value": round(chsh_mean, 4),
        },
    }