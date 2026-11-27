"""Stage 3 scientific validation: basic noise channels, sequential order, and backends."""

import numpy as np
from config.settings import NOISE_ORDER
from quantum.backends import execute_circuit, get_simulator_backend
from quantum.noise import apply_sequential_channel_noise, validate_noise_config
from quantum.teleportation import build_teleportation_circuit, get_target_density_matrix


def _expectation_from_counts(counts: dict[str, int]) -> float:
    n0 = sum(c for bits, c in counts.items() if bits.split()[0][-1] == "0")
    n1 = sum(c for bits, c in counts.items() if bits.split()[0][-1] == "1")
    total = n0 + n1
    return (n0 - n1) / total if total > 0 else 0.0


def _run_tomography_fidelity(
    state_label: str,
    backend_name: str = "Qiskit AerSimulator",
    noise_models: list[str] | None = None,
    noise_prob: float = 0.0,
    shots_per_basis: int = 1500,
    seed: int = 42,
) -> float:
    backend, is_fake = get_simulator_backend(backend_name, seed=seed)

    def noise_hook(qc, qubit: int) -> None:
        # Never stack custom noise on top of a fake backend's device noise
        if not is_fake and noise_models:
            apply_sequential_channel_noise(qc, qubit, noise_models, noise_prob)

    expectations = {}
    for basis in ("X", "Y", "Z"):
        qc = build_teleportation_circuit(
            state_label,
            measurement_basis=basis,
            channel_hook=noise_hook if (not is_fake and noise_models) else None,
        )
        counts = execute_circuit(qc, backend, is_fake, shots=shots_per_basis, seed=seed)
        expectations[basis] = _expectation_from_counts(counts)

    I = np.eye(2, dtype=complex)
    X = np.array([[0, 1], [1, 0]], dtype=complex)
    Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
    Z = np.array([[1, 0], [0, -1]], dtype=complex)
    rho_bob = 0.5 * (I + expectations["X"] * X + expectations["Y"] * Y + expectations["Z"] * Z)
    rho_target = get_target_density_matrix(state_label)
    return float(np.real(np.trace(rho_target @ rho_bob)))


def test_sequential_noise_order_enforced() -> None:
    """Selected models must always sort to bit_flip -> phase_flip -> depolarizing."""
    ordered = validate_noise_config(["depolarizing", "bit_flip", "phase_flip"], 0.1)
    assert ordered == list(NOISE_ORDER)


def test_bit_flip_physics() -> None:
    """Bit-flip degrades |0> to ~1-p while leaving |+> invariant (~1.0)."""
    f_zero = _run_tomography_fidelity("|0>", noise_models=["bit_flip"], noise_prob=0.2)
    f_plus = _run_tomography_fidelity("|+>", noise_models=["bit_flip"], noise_prob=0.2)
    assert 0.72 < f_zero < 0.88, f"Expected ~0.80 for |0> under p=0.2 bit-flip, got {f_zero:.4f}"
    assert f_plus > 0.97, f"Expected |+> invariant to bit-flip, got {f_plus:.4f}"


def test_phase_flip_physics() -> None:
    """Phase-flip degrades |+> to ~1-p while leaving |0> invariant (~1.0)."""
    f_plus = _run_tomography_fidelity("|+>", noise_models=["phase_flip"], noise_prob=0.2)
    f_zero = _run_tomography_fidelity("|0>", noise_models=["phase_flip"], noise_prob=0.2)
    assert 0.72 < f_plus < 0.88, f"Expected ~0.80 for |+> under p=0.2 phase-flip, got {f_plus:.4f}"
    assert f_zero > 0.97, f"Expected |0> invariant to phase-flip, got {f_zero:.4f}"


def test_depolarizing_and_sequential_combined_noise() -> None:
    """Depolarizing and combined sequential noise both reduce fidelity below ideal."""
    f_depol = _run_tomography_fidelity("|0>", noise_models=["depolarizing"], noise_prob=0.2)
    f_combo = _run_tomography_fidelity(
        "|0>", noise_models=["bit_flip", "phase_flip", "depolarizing"], noise_prob=0.15
    )
    assert f_depol < 0.92
    assert f_combo < 0.85


def test_fake_manila_backend_runs() -> None:
    """IBM FakeManilaV2 should execute teleportation with realistic noisy fidelity (< 1.0, > 0.6)."""
    f_fake = _run_tomography_fidelity("|+>", backend_name="IBM Fake Backend (FakeManilaV2)")
    assert 0.60 < f_fake < 0.99, f"Unexpected FakeManilaV2 fidelity: {f_fake:.4f}"