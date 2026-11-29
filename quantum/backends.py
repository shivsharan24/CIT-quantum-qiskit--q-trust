from typing import Optional, Tuple
from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator
from qiskit_ibm_runtime.fake_provider import FakeManilaV2
from config.settings import BACKENDS


def get_simulator_backend(
    backend_name: str,
    seed: Optional[int] = None,
) -> Tuple[AerSimulator, bool]:
   
    if backend_name not in BACKENDS:
        raise ValueError(f"Unsupported backend '{backend_name}'. Choose from {BACKENDS}.")

    if backend_name == "Qiskit AerSimulator":
        return AerSimulator(seed_simulator=seed), False

    
    fake_device = FakeManilaV2()
    sim = AerSimulator.from_backend(fake_device, seed_simulator=seed)
    return sim, True


def execute_circuit(
    qc: QuantumCircuit,
    backend: AerSimulator,
    is_fake_backend: bool,
    shots: int,
    seed: Optional[int] = None,
) -> dict[str, int]:
    
    if is_fake_backend:
        compiled = transpile(qc, backend=backend, seed_transpiler=seed)
    else:
        compiled = qc

    job = backend.run(compiled, shots=shots, seed_simulator=seed)
    result = job.result()
    return result.get_counts()
