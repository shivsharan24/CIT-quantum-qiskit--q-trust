"""IBM Quantum connection + execution layer (Qiskit Runtime ``SamplerV2``).

One executor class drives three kinds of backend through the *same* code path:

* a real IBM QPU            -> ``connect()`` + ``pick_backend()``
* a device-noise simulation -> ``make_local_backend("fake")``  (FakeManilaV2)
* an ideal simulator        -> ``make_local_backend("aer")``

so a simulator-vs-hardware comparison is apples-to-apples (identical circuits,
identical transpiler settings, identical post-processing).

Nothing here depends on Streamlit, so the same module is used by the web app and by
the ``run_hardware_job.py`` command-line script.
"""

import os
from dataclasses import dataclass
from typing import Any, Optional, Sequence

from qiskit import QuantumCircuit
from qiskit.transpiler.preset_passmanagers import generate_preset_pass_manager
from qiskit_aer import AerSimulator
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
from qiskit_ibm_runtime.fake_provider import FakeManilaV2

IBM_TOKEN_ENV = "IBM_QUANTUM_TOKEN"
IBM_INSTANCE_ENV = "IBM_QUANTUM_INSTANCE"
# Other names people commonly use in .env files (checked after IBM_QUANTUM_TOKEN)
IBM_TOKEN_ALIASES = (
    "IBM_QUANTUM_TOKEN", "IBM_QUANTUM_API_KEY", "IBM_API_KEY", "IBM_TOKEN",
    "IBM_QUANTUM_KEY", "QISKIT_IBM_TOKEN", "IBM_QUANTUM_API_TOKEN", "IBM_CLOUD_API_KEY",
)
IBM_INSTANCE_ALIASES = ("IBM_QUANTUM_INSTANCE", "IBM_INSTANCE", "IBM_QUANTUM_CRN", "IBM_CRN", "QISKIT_IBM_INSTANCE")


def _env_first(names) -> Optional[str]:
    for n in names:
        v = os.getenv(n, "").strip().strip('"').strip("'")
        if v:
            return v
    return None
IBM_CHANNEL = "ibm_quantum_platform"


class HardwareUnavailableError(RuntimeError):
    """Raised with a human-readable message when IBM hardware cannot be used."""


# --------------------------------------------------------------------------- #
# Credentials
# --------------------------------------------------------------------------- #
def resolve_credentials(
    token: Optional[str] = None, instance: Optional[str] = None
) -> tuple[Optional[str], Optional[str]]:
    """Explicit value (typed in the UI) wins, then environment variables / .env."""
    try:  # optional: load .env if python-dotenv is available
        from dotenv import load_dotenv

        from pathlib import Path

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")  # project folder
        load_dotenv()  # and current folder
    except Exception:
        pass
    tok = (token or "").strip() or _env_first(IBM_TOKEN_ALIASES)
    inst = (instance or "").strip() or _env_first(IBM_INSTANCE_ALIASES)
    if tok and tok.lower().startswith("your-"):  # untouched .env.example placeholder
        tok = None
    return tok, inst


# --------------------------------------------------------------------------- #
# Connecting to IBM
# --------------------------------------------------------------------------- #
@dataclass
class BackendInfo:
    name: str
    num_qubits: int
    pending_jobs: Optional[int]


def connect(token: Optional[str], instance: Optional[str] = None) -> QiskitRuntimeService:
    """Open an IBM Quantum Platform session. Raises HardwareUnavailableError on failure."""
    tok, inst = resolve_credentials(token, instance)
    if not tok:
        raise HardwareUnavailableError(
            "No IBM Quantum API key found. Paste it into the key box, or set "
            f"{IBM_TOKEN_ENV} in the .env file."
        )
    kwargs: dict[str, Any] = {"channel": IBM_CHANNEL, "token": tok}
    if inst:
        kwargs["instance"] = inst
    try:
        return QiskitRuntimeService(**kwargs)
    except Exception as exc:  # network, bad key, wrong instance ...
        raise HardwareUnavailableError(f"Could not connect to IBM Quantum: {exc}") from exc


def list_real_backends(service: Any, min_qubits: int = 5) -> list[BackendInfo]:
    """Operational real devices with enough qubits, shortest queue first."""
    try:
        backends = service.backends(simulator=False, operational=True, min_num_qubits=min_qubits)
    except Exception as exc:
        raise HardwareUnavailableError(f"Could not list IBM backends: {exc}") from exc
    infos: list[BackendInfo] = []
    for be in backends:
        try:
            pending = int(be.status().pending_jobs)
        except Exception:
            pending = None
        infos.append(BackendInfo(be.name, int(be.num_qubits), pending))
    infos.sort(key=lambda b: (b.pending_jobs is None, b.pending_jobs or 0))
    return infos


def pick_backend(service: Any, name: Optional[str] = None, min_qubits: int = 5) -> Any:
    """A named backend, or the least busy operational real device."""
    try:
        if name:
            return service.backend(name)
        return service.least_busy(simulator=False, operational=True, min_num_qubits=min_qubits)
    except Exception as exc:
        raise HardwareUnavailableError(f"Could not select an IBM backend: {exc}") from exc


def make_local_backend(kind: str) -> Any:
    """Local stand-ins that run through the same SamplerV2 code path."""
    if kind == "aer":
        return AerSimulator()
    if kind == "fake":
        return FakeManilaV2()
    raise ValueError(f"Unknown local backend kind '{kind}'.")


# --------------------------------------------------------------------------- #
# Executor
# --------------------------------------------------------------------------- #
def normalise_status(status: Any) -> str:
    """Map any Qiskit job-status object/string to QUEUED/RUNNING/DONE/ERROR/CANCELLED/..."""
    text = str(getattr(status, "name", status)).split(".")[-1].upper()
    return text


class RuntimeExecutor:
    """Transpile (ISA) -> submit via SamplerV2 -> collect per-shot results."""

    def __init__(self, backend: Any, label: str, is_real: bool, optimization_level: int = 3):
        self.backend = backend
        self.label = label
        self.is_real = is_real
        self.optimization_level = optimization_level

    # -- compile -------------------------------------------------------------
    def transpile(self, circuits: Sequence[QuantumCircuit]) -> list[QuantumCircuit]:
        pm = generate_preset_pass_manager(
            backend=self.backend, optimization_level=self.optimization_level
        )
        return list(pm.run(list(circuits)))

    @staticmethod
    def circuit_stats(isa_circuits: Sequence[QuantumCircuit]) -> dict[str, Any]:
        """Depth and two-qubit-gate count of the compiled circuits (shown in the UI)."""
        if not isa_circuits:
            return {}
        depths = [c.depth() for c in isa_circuits]
        twoq = [c.num_nonlocal_gates() for c in isa_circuits]
        return {
            "max_depth": int(max(depths)),
            "max_two_qubit_gates": int(max(twoq)),
        }

    # -- submit / collect ----------------------------------------------------
    def submit(self, circuits: Sequence[QuantumCircuit], shots: Sequence[int]) -> tuple[Any, dict]:
        """Submit all circuits as ONE job. Returns (job, compile_stats)."""
        if len(circuits) != len(shots):
            raise ValueError("circuits and shots must have the same length.")
        isa = self.transpile(circuits)
        stats = self.circuit_stats(isa)
        sampler = SamplerV2(mode=self.backend)  # job mode: works on the free Open plan
        pubs = [(c, None, int(s)) for c, s in zip(isa, shots)]
        try:
            job = sampler.run(pubs)
        except Exception as exc:
            raise HardwareUnavailableError(f"IBM rejected the job: {exc}") from exc
        return job, stats

    @staticmethod
    def job_id(job: Any) -> Optional[str]:
        try:
            return str(job.job_id())
        except Exception:
            return None

    @staticmethod
    def status(job: Any) -> str:
        return normalise_status(job.status())

    @staticmethod
    def collect(job: Any, n_circuits: int) -> tuple[list[str], Optional[float]]:
        """Block until finished. Returns (per-circuit shot strings, QPU seconds or None).

        Each circuit's result is a string with one character per shot; the character
        is the measured classical value (0-3).
        """
        result = job.result()
        raw: list[str] = []
        for i in range(n_circuits):
            bits = result[i].data.c.get_bitstrings()
            raw.append("".join(str(int(b, 2)) for b in bits))
        qpu_seconds: Optional[float] = None
        try:
            usage = job.usage()
            qpu_seconds = float(usage) if usage is not None else None
        except Exception:
            qpu_seconds = None
        return raw, qpu_seconds
