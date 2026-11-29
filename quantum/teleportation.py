from typing import Callable, Optional
import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from config.settings import INPUT_STATES


def prepare_input_state(qc: QuantumCircuit, qubit: int, state_label: str) -> None:
    
    if state_label not in INPUT_STATES:
        raise ValueError(f"Unsupported input state '{state_label}'. Must be one of {INPUT_STATES}.")

    if state_label == "|0>":
        pass  
    elif state_label == "|1>":
        qc.x(qubit)
    elif state_label == "|+>":
        qc.h(qubit)
    elif state_label == "|->":
        qc.x(qubit)
        qc.h(qubit)


def get_target_density_matrix(state_label: str) -> np.ndarray:
    
    if state_label not in INPUT_STATES:
        raise ValueError(f"Unsupported input state '{state_label}'. Must be one of {INPUT_STATES}.")

    if state_label == "|0>":
        vec = np.array([1.0, 0.0], dtype=complex)
    elif state_label == "|1>":
        vec = np.array([0.0, 1.0], dtype=complex)
    elif state_label == "|+>":
        vec = np.array([1.0, 1.0], dtype=complex) / np.sqrt(2.0)
    else:  # "|->"
        vec = np.array([1.0, -1.0], dtype=complex) / np.sqrt(2.0)

    return np.outer(vec, vec.conj())


def build_teleportation_circuit(
    state_label: str,
    measurement_basis: Optional[str] = "Z",
    channel_hook: Optional[Callable[[QuantumCircuit, int], None]] = None,
    extra_qubits: int = 0,
    extra_clbits: int = 0,
) -> QuantumCircuit:
    
    total_qubits = 3 + extra_qubits
    qreg = QuantumRegister(total_qubits, "q")
    c_alice = ClassicalRegister(2, "c_alice")
    c_bob = ClassicalRegister(1, "c_bob")

    registers = [qreg, c_alice, c_bob]
    if extra_clbits > 0:
        c_extra = ClassicalRegister(extra_clbits, "c_extra")
        registers.append(c_extra)

    qc = QuantumCircuit(*registers)

    
    prepare_input_state(qc, 0, state_label)
    qc.barrier(label="Input")

    
    qc.h(1)
    qc.cx(1, 2)
    qc.barrier(label="Channel")

    
    if channel_hook is not None:
        channel_hook(qc, 2)
        qc.barrier(label="Post-Channel")

    
    qc.cx(0, 1)
    qc.h(0)
    qc.measure(0, c_alice[0])
    qc.measure(1, c_alice[1])
    qc.barrier(label="Bell Meas")

    
    with qc.if_test((c_alice[1], 1)):
        qc.x(2)
    with qc.if_test((c_alice[0], 1)):
        qc.z(2)

    
    if measurement_basis is not None:
        basis = measurement_basis.upper()
        if basis == "X":
            qc.h(2)
        elif basis == "Y":
            qc.sdg(2)
            qc.h(2)
        elif basis != "Z":
            raise ValueError(f"Unsupported measurement basis '{measurement_basis}'. Use 'X', 'Y', 'Z', or None.")
        qc.measure(2, c_bob[0])

    return qc
