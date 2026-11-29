"""Hardware-safe circuit builders (no mid-circuit measurement, no reset, no if_test).

Real IBM devices do not reliably support dynamic circuits on every backend, and each
mid-circuit measurement costs time and fidelity. These builders therefore use two
standard, mathematically equivalent rewrites:

1. Deferred measurement
   ``if c1: X(q2)`` and ``if c0: Z(q2)``  ->  ``CX(q1 -> q2)`` and ``CZ(q0 -> q2)``.
   Alice's two qubits are never measured; only Bob's qubit is read out at the end.

2. Ancilla-based Eve
   "Measure in basis B, then resend the collapsed state" dephases the travelling
   qubit in basis B. That is exactly what a CNOT (in basis B) onto an ancilla that is
   never read does to the travelling qubit's reduced state, so no measure/reset is
   needed. The entangling-interaction attack (controlled-RY) is already unitary.

Every circuit has ONE classical register called ``c`` so results can be read with
``pub_result.data.c``.
"""

import math
from dataclasses import dataclass
from typing import Optional

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister

from quantum.teleportation import prepare_input_state


@dataclass(frozen=True)
class EveSpec:
    """Eve configuration for one circuit.

    kind  : "ir"  -> intercept-and-resend in ``basis`` ("X" or "Z")
            "ent" -> entangling interaction with angle ``theta``
    """

    kind: str
    basis: Optional[str] = None
    theta: float = 0.0

    def __post_init__(self) -> None:
        if self.kind == "ir" and self.basis not in ("X", "Z"):
            raise ValueError("Intercept-and-resend basis must be 'X' or 'Z'.")
        if self.kind not in ("ir", "ent"):
            raise ValueError(f"Unknown Eve kind '{self.kind}'.")
        if self.kind == "ent" and not (0.0 <= self.theta <= math.pi + 1e-9):
            raise ValueError("Entangling angle theta must be in [0, pi].")


def _apply_eve(qc: QuantumCircuit, travelling: int, ancilla: int, eve: EveSpec) -> None:
    if eve.kind == "ir":
        if eve.basis == "X":
            qc.h(travelling)
        qc.cx(travelling, ancilla)  # copy basis information to Eve's (unread) ancilla
        if eve.basis == "X":
            qc.h(travelling)
    else:
        if eve.theta > 0.0:
            qc.cry(eve.theta, travelling, ancilla)


def build_hw_teleportation_circuit(
    state_label: str,
    measurement_basis: str,
    eve: Optional[EveSpec] = None,
) -> QuantumCircuit:
    """3-qubit teleportation with deferred measurement; Bob's qubit is the only readout."""
    n_qubits = 4 if eve is not None else 3
    qreg = QuantumRegister(n_qubits, "q")
    creg = ClassicalRegister(1, "c")
    qc = QuantumCircuit(qreg, creg)

    prepare_input_state(qc, 0, state_label)
    qc.barrier()
    qc.h(1)
    qc.cx(1, 2)
    qc.barrier()

    if eve is not None:
        _apply_eve(qc, 2, 3, eve)
        qc.barrier()

    # Alice's Bell-state "measurement" basis change ...
    qc.cx(0, 1)
    qc.h(0)
    # ... and Bob's feed-forward, deferred (replaces c_if / if_test corrections)
    qc.cx(1, 2)
    qc.cz(0, 2)

    basis = measurement_basis.upper()
    if basis == "X":
        qc.h(2)
    elif basis == "Y":
        qc.sdg(2)
        qc.h(2)
    elif basis != "Z":
        raise ValueError(f"Unsupported measurement basis '{measurement_basis}'.")
    qc.measure(2, creg[0])
    return qc


def _bell_pair_with_eve(eve: Optional[EveSpec]) -> QuantumCircuit:
    n_qubits = 3 if eve is not None else 2
    qreg = QuantumRegister(n_qubits, "q")
    creg = ClassicalRegister(2, "c")
    qc = QuantumCircuit(qreg, creg)
    qc.h(0)
    qc.cx(0, 1)
    if eve is not None:
        _apply_eve(qc, 1, 2, eve)
    return qc


def build_hw_bell_circuit(basis_pair: str, eve: Optional[EveSpec] = None) -> QuantumCircuit:
    """Sacrificial Bell pair measured in XX / YY / ZZ."""
    qc = _bell_pair_with_eve(eve)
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
        raise ValueError(f"Unsupported Bell basis pair '{basis_pair}'.")
    qc.measure(0, qc.cregs[0][0])
    qc.measure(1, qc.cregs[0][1])
    return qc


def build_hw_chsh_circuit(setting: str, eve: Optional[EveSpec] = None) -> QuantumCircuit:
    """Sacrificial Bell pair measured for one CHSH setting (A0/A1 x B0/B1)."""
    if setting not in ("A0B0", "A0B1", "A1B0", "A1B1"):
        raise ValueError(f"Unsupported CHSH setting '{setting}'.")
    qc = _bell_pair_with_eve(eve)
    if setting.startswith("A1"):
        qc.h(0)
    qc.ry(-math.pi / 4.0 if setting.endswith("B0") else math.pi / 4.0, 1)
    qc.measure(0, qc.cregs[0][0])
    qc.measure(1, qc.cregs[0][1])
    return qc
