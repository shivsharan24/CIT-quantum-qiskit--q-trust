"""Stage 5 scientific validation: CHSH, Bell fidelity, detection rates, and CIs."""

import math
from simulation.monte_carlo import run_experiment


def test_ideal_experiment_chsh_and_fidelity() -> None:
    """Ideal teleportation should yield fidelity ~1.0 and CHSH ~2.828 (> 2.0)."""
    res = run_experiment(
        state_label="|+>",
        backend_name="Qiskit AerSimulator",
        condition="Ideal Teleportation",
        noise_models=[],
        noise_prob=0.0,
        attack_model=None,
        intercept_prob=0.0,
        theta=0.0,
        trials=1000,
        seed=42,
    )
    assert res["group_a"]["teleportation_fidelity"] > 0.97
    assert res["group_b"]["bell_state_fidelity"] > 0.97
    assert res["group_b"]["chsh_value"] > 2.65
    assert res["group_c"]["eve_status"] == "Disabled"
    assert res["group_c"]["false_positive_rate"] <= 0.1


def test_intercept_attack_detected_via_chsh() -> None:
    """Full intercept-and-resend should drop CHSH below 2.0 and achieve high TPR."""
    res = run_experiment(
        state_label="|+>",
        backend_name="Qiskit AerSimulator",
        condition="Teleportation with Eve",
        noise_models=[],
        noise_prob=0.0,
        attack_model="Intercept-and-Resend",
        intercept_prob=1.0,
        theta=0.0,
        trials=1000,
        seed=42,
    )
    assert res["group_b"]["chsh_value"] < 2.0
    assert res["group_c"]["true_positive_rate"] > 0.85
    assert len(res["analytics"]["noise_sweep_fidelities"]) == 7
    assert len(res["analytics"]["eve_sweep_detection"]) == 7