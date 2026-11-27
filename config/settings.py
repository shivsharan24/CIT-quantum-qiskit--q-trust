"""Central configuration constants for Q-TRUST."""

PROJECT_NAME = "Quantum Teleportation Research Lab"
SHORT_NAME = "Q-TRUST"

# Monte Carlo trial limits
DEFAULT_TRIALS = 1000
MIN_TRIALS = 100
MAX_TRIALS = 10000

# Supported input states (v1)
INPUT_STATES = ("|0>", "|1>", "|+>", "|->")

# Mutually exclusive experiment conditions (v1)
EXPERIMENT_CONDITIONS = (
    "Ideal Teleportation",
    "Noisy Teleportation",
    "Teleportation with Eve",
)

# Sequential noise application order (strictly enforced)
NOISE_ORDER = ("bit_flip", "phase_flip", "depolarizing")
NOISE_LABELS = {
    "bit_flip": "Bit-Flip Noise",
    "phase_flip": "Phase-Flip Noise",
    "depolarizing": "Depolarizing Noise",
}

# Simulation backends
BACKENDS = (
    "Qiskit AerSimulator",
    "IBM Fake Backend (FakeManilaV2)",
)

# Attack models
ATTACK_MODELS = (
    "Intercept-and-Resend",
    "Entangling Interaction",
)