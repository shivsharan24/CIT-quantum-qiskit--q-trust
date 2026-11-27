"""Stage 4 scientific validation: Intercept-and-Resend and Entangling Interaction attacks."""

import math
import numpy as np
from quantum.attacks import apply_entangling_attack, apply_intercept_and_resend
from quantum.backends import execute_circuit, get_simulator_backend
from quantum.teleportation import build_teleportation_circuit, get_target_density_matrix


def _expectation_from_counts(counts: dict[str, int]) -> float:
    """Extract <P> from Bob's c_bob register (always at index 1 when c_extra is index 0)."""
    n0 = 0
    n1 = 0
    for bitstring, count in counts.items():
        parts = bitstring.split()
        # Register order in Qiskit count keys is reversed: [c_extra?, c_bob, c_alice]
        bob_bit = parts[-2][-1]
        if bob_bit == "0":
            n0 += count
        else:
            n1 += count
    total = n0 + n1
    return (n0 - n1) / total if total > 0 else 0.0


def _fidelity_from_expectations(state_label: str, exp_x: float, exp_y: float, exp_z: float) -> float:
    I = np.eye(2, dtype=complex)
    X = np.array([[0, 1], [1, 0]], dtype=complex)
    Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
    Z = np.array([[1, 0], [0, -1]], dtype=complex)
    rho_bob = 0.5 * (I + exp_x * X + exp_y * Y + exp_z * Z)
    rho_target = get_target_density_matrix(state_label)
    return float(np.real(np.trace(rho_target @ rho_bob)))


def test_intercept_and_resend_full_attack() -> None:
    """
    With p_intercept=1.0 and 50/50 X/Z bases:
    Z-basis intercept preserves |0> (F~1.0) but destroys |+> (F~0.5).
    X-basis intercept preserves |+> (F~1.0) but destroys |0> (F~0.5).
    Average fidelity over random X/Z bases is ~0.75.
    """
    backend, is_fake = get_simulator_backend("Qiskit AerSimulator", seed=42)
    fidelities = []

    for eve_basis in ("X", "Z"):
        exps = {}
        for meas_basis in ("X", "Y", "Z"):
            qc = build_teleportation_circuit(
                "|+>",
                measurement_basis=meas_basis,
                channel_hook=lambda c, q, b=eve_basis: apply_intercept_and_resend(c, q, b),
                extra_clbits=1,
            )
            counts = execute_circuit(qc, backend, is_fake, shots=1500, seed=42)
            exps[meas_basis] = _expectation_from_counts(counts)
        fidelities.append(_fidelity_from_expectations("|+>", exps["X"], exps["Y"], exps["Z"]))

    f_x_eve, f_z_eve = fidelities
    avg_f = 0.5 * (f_x_eve + f_z_eve)
    assert f_x_eve > 0.97, f"X-basis Eve should preserve |+>, got {f_x_eve:.4f}"
    assert 0.42 < f_z_eve < 0.58, f"Z-basis Eve should reduce |+> to ~0.5, got {f_z_eve:.4f}"
    assert 0.68 < avg_f < 0.82, f"Expected average fidelity ~0.75, got {avg_f:.4f}"


def test_entangling_attack_monotonic_degradation() -> None:
    """
    Controlled-Ry(theta) on |+> should give F~1.0 at theta=0, intermediate at theta=pi/2,
    and F~0.5 at theta=pi.
    """
    backend, is_fake = get_simulator_backend("Qiskit AerSimulator", seed=42)
    results = []

    for theta in (0.0, math.pi / 2, math.pi):
        exps = {}
        for meas_basis in ("X", "Y", "Z"):
            qc = build_teleportation_circuit(
                "|+>",
                measurement_basis=meas_basis,
                channel_hook=lambda c, q, t=theta: apply_entangling_attack(c, q, 3, t),
                extra_qubits=1,
            )
            counts = execute_circuit(qc, backend, is_fake, shots=1500, seed=42)
            exps[meas_basis] = _expectation_from_counts(counts)
        results.append(_fidelity_from_expectations("|+>", exps["X"], exps["Y"], exps["Z"]))

    f_zero, f_half, f_pi = results
    assert f_zero > 0.98, f"theta=0 should be ideal, got {f_zero:.4f}"
    assert 0.65 < f_half < 0.90, f"theta=pi/2 should give partial degradation, got {f_half:.4f}"
    assert 0.42 < f_pi < 0.58, f"theta=pi should reduce |+> fidelity to ~0.5, got {f_pi:.4f}"
    assert f_zero > f_half > f_pi