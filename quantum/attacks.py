import math
from qiskit import QuantumCircuit

INTERCEPT_PRESETS = {
    "Low (p = 0.25)": 0.25,
    "Moderate (p = 0.50)": 0.50,
    "Full Interception (p = 1.00)": 1.00,
    "Custom": None,
}

ENTANGLING_PRESETS = {
    "Weak Probe (theta = pi/4)": math.pi / 4,
    "Moderate Probe (theta = pi/2)": math.pi / 2,
    "Maximal Coupling (theta = pi)": math.pi,
    "Custom": None,
}


def apply_intercept_and_resend(
    qc: QuantumCircuit,
    travelling_qubit: int,
    basis: str,
    eve_clbit_index: int = 0,
) -> None:
    
    basis_upper = basis.upper()
    if basis_upper not in ("X", "Z"):
        raise ValueError(f"Intercept-and-resend basis must be 'X' or 'Z', got '{basis}'.")

    c_extra = qc.cregs[-1]  

  
    if basis_upper == "X":
        qc.h(travelling_qubit)
    qc.measure(travelling_qubit, c_extra[eve_clbit_index])

   
    qc.reset(travelling_qubit)
    with qc.if_test((c_extra[eve_clbit_index], 1)):
        qc.x(travelling_qubit)
    if basis_upper == "X":
        qc.h(travelling_qubit)


def apply_entangling_attack(
    qc: QuantumCircuit,
    travelling_qubit: int,
    eve_ancilla_qubit: int,
    theta: float,
) -> None:
    
    if not (0.0 <= theta <= math.pi + 1e-9):
        raise ValueError(f"Interaction angle theta must be in [0, pi], got {theta}.")

    if theta > 0.0:
        qc.cry(theta, travelling_qubit, eve_ancilla_qubit)
