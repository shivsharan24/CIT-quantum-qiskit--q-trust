"""Stage 2 scientific validation: ideal quantum teleportation across all 4 input states."""

import numpy as np
from qiskit_aer import AerSimulator
from config.settings import INPUT_STATES
from quantum.teleportation import build_teleportation_circuit, get_target_density_matrix


def _expectation_from_counts(counts: dict[str, int]) -> float:
    """Compute <P> = (N_0 - N_1) / N_total from Bob's c_bob bit (leftmost register)."""
    n0 = 0
    n1 = 0
    for bitstring, count in counts.items():
        # Qiskit separates classical registers with spaces, highest-index register first.
        # c_bob is registered after c_alice, so parts[0] is c_bob[0].
        bob_bit = bitstring.split()[0][-1]
        if bob_bit == "0":
            n0 += count
        else:
            n1 += count
    total = n0 + n1
    return (n0 - n1) / total if total > 0 else 0.0


def _tomography_fidelity(state_label: str, shots_per_basis: int = 2000, seed: int = 42) -> float:
    """Reconstruct Bob's density matrix via X, Y, Z measurements and return fidelity."""
    sim = AerSimulator(seed_simulator=seed)
    expectations = {}

    for basis in ("X", "Y", "Z"):
        qc = build_teleportation_circuit(state_label, measurement_basis=basis)
        result = sim.run(qc, shots=shots_per_basis).result()
        expectations[basis] = _expectation_from_counts(result.get_counts())

    I = np.eye(2, dtype=complex)
    X = np.array([[0, 1], [1, 0]], dtype=complex)
    Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
    Z = np.array([[1, 0], [0, -1]], dtype=complex)

    rho_bob = 0.5 * (
        I
        + expectations["X"] * X
        + expectations["Y"] * Y
        + expectations["Z"] * Z
    )
    rho_target = get_target_density_matrix(state_label)
    fidelity = float(np.real(np.trace(rho_target @ rho_bob)))
    return fidelity


def test_ideal_teleportation_all_states() -> None:
    """All four input states should teleport with near-unit fidelity under ideal simulation."""
    for state in INPUT_STATES:
        fidelity = _tomography_fidelity(state, shots_per_basis=2000, seed=42)
        assert fidelity > 0.98, f"Expected fidelity > 0.98 for {state}, got {fidelity:.4f}"