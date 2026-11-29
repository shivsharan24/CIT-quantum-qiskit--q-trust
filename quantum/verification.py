import math
from typing import Callable, Optional
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister


def build_bell_correlation_circuit(
    basis_pair: str,
    channel_hook: Optional[Callable[[QuantumCircuit, int], None]] = None,
    extra_qubits: int = 0,
    extra_clbits: int = 0,
) -> QuantumCircuit:
   
    qreg = QuantumRegister(2 + extra_qubits, "q")
    c_bell = ClassicalRegister(2, "c_bell")
    registers = [qreg, c_bell]
    if extra_clbits > 0:
        registers.append(ClassicalRegister(extra_clbits, "c_extra"))

    qc = QuantumCircuit(*registers)
    qc.h(0)
    qc.cx(0, 1)

    if channel_hook is not None:
        channel_hook(qc, 1)

    pair = basis_pair.upper()
    if pair == "XX":
        qc.h(0)
        qc.h(1)
    elif pair == "YY":
        qc.sdg(0)
        qc.h(0)
        qc.sdg(1)
        qc.h(1)
    elif pair != "ZZ":
        raise ValueError(f"Unsupported Bell basis pair '{basis_pair}'. Use 'XX', 'YY', or 'ZZ'.")

    qc.measure(0, c_bell[0])
    qc.measure(1, c_bell[1])
    return qc


def build_chsh_circuit(
    setting: str,
    channel_hook: Optional[Callable[[QuantumCircuit, int], None]] = None,
    extra_qubits: int = 0,
    extra_clbits: int = 0,
) -> QuantumCircuit:
   
    if setting not in ("A0B0", "A0B1", "A1B0", "A1B1"):
        raise ValueError(f"Unsupported CHSH setting '{setting}'.")

    qreg = QuantumRegister(2 + extra_qubits, "q")
    c_bell = ClassicalRegister(2, "c_bell")
    registers = [qreg, c_bell]
    if extra_clbits > 0:
        registers.append(ClassicalRegister(extra_clbits, "c_extra"))

    qc = QuantumCircuit(*registers)
    qc.h(0)
    qc.cx(0, 1)

    if channel_hook is not None:
        channel_hook(qc, 1)

   
    if setting.startswith("A1"):
        qc.h(0)

    
    if setting.endswith("B0"):
        qc.ry(-math.pi / 4.0, 1)
    else:
        qc.ry(math.pi / 4.0, 1)

    qc.measure(0, c_bell[0])
    qc.measure(1, c_bell[1])
    return qc
