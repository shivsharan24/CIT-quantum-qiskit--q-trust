"""Sequential quantum channel noise models for Q-TRUST."""

from typing import Iterable
from qiskit import QuantumCircuit
from qiskit_aer.noise import QuantumError, depolarizing_error, pauli_error
from config.settings import NOISE_ORDER


def validate_noise_config(selected_models: Iterable[str], probability: float) -> list[str]:
    """Validate selected noise models and probability, returning models in documented order."""
    if not (0.0 <= probability <= 1.0):
        raise ValueError(f"Noise probability must be between 0.0 and 1.0, got {probability}.")

    selected_set = set(selected_models)
    unknown = selected_set - set(NOISE_ORDER)
    if unknown:
        raise ValueError(f"Unsupported noise model(s): {sorted(unknown)}. Allowed: {NOISE_ORDER}.")

    # Enforce the exact documented sequential order: bit_flip -> phase_flip -> depolarizing
    return [model for model in NOISE_ORDER if model in selected_set]


def create_single_qubit_error(model_name: str, probability: float) -> QuantumError:
    """Create a single-qubit Qiskit Aer QuantumError for the specified basic noise model."""
    if model_name == "bit_flip":
        return pauli_error([("X", probability), ("I", 1.0 - probability)])
    if model_name == "phase_flip":
        return pauli_error([("Z", probability), ("I", 1.0 - probability)])
    if model_name == "depolarizing":
        return depolarizing_error(probability, 1)
    raise ValueError(f"Unknown noise model: {model_name}")


def apply_sequential_channel_noise(
    qc: QuantumCircuit,
    travelling_qubit: int,
    selected_models: Iterable[str],
    probability: float,
) -> list[str]:
    """
    Append selected noise channels sequentially onto the travelling Bell qubit.
    Order is strictly: 1. bit_flip, 2. phase_flip, 3. depolarizing.
    """
    ordered_models = validate_noise_config(selected_models, probability)
    if probability == 0.0 or not ordered_models:
        return []

    for model_name in ordered_models:
        err_inst = create_single_qubit_error(model_name, probability).to_instruction()
        err_inst.label = model_name
        qc.append(err_inst, [travelling_qubit])

    return ordered_models