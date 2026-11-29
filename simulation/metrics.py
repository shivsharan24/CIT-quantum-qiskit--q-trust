import math
import numpy as np
from scipy.stats import t as student_t
from quantum.teleportation import get_target_density_matrix


def bob_expectation_from_counts(counts: dict[str, int], has_extra_clbits: bool = False) -> float:
    
    n0 = 0
    n1 = 0
    for bitstring, count in counts.items():
        parts = bitstring.split()
        
        bob_part = parts[-2] if has_extra_clbits else parts[0]
        if bob_part[-1] == "0":
            n0 += count
        else:
            n1 += count
    total = n0 + n1
    return (n0 - n1) / total if total > 0 else 0.0


def two_qubit_correlator_from_counts(counts: dict[str, int], has_extra_clbits: bool = False) -> float:
    
    n_same = 0
    n_diff = 0
    for bitstring, count in counts.items():
        parts = bitstring.split()
        bell_bits = parts[-1] if not has_extra_clbits else parts[1]
        if bell_bits[0] == bell_bits[1]:
            n_same += count
        else:
            n_diff += count
    total = n_same + n_diff
    return (n_same - n_diff) / total if total > 0 else 0.0


def reconstruct_density_matrix(exp_x: float, exp_y: float, exp_z: float) -> np.ndarray:
   
    I = np.eye(2, dtype=complex)
    X = np.array([[0, 1], [1, 0]], dtype=complex)
    Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
    Z = np.array([[1, 0], [0, -1]], dtype=complex)
    return 0.5 * (I + exp_x * X + exp_y * Y + exp_z * Z)


def compute_fidelity(state_label: str, rho_bob: np.ndarray) -> float:
    
    rho_target = get_target_density_matrix(state_label)
    raw = float(np.real(np.trace(rho_target @ rho_bob)))
    return float(np.clip(raw, 0.0, 1.0))


def compute_confidence_interval(values: list[float], confidence: float = 0.95) -> tuple[float, float, float, float]:
    """Mean, sample std-dev and a Student-t confidence interval (small-n correct)."""
    arr = np.asarray(values, dtype=float)
    mean = float(np.mean(arr))
    if len(arr) < 2:
        return mean, 0.0, mean, mean
    std = float(np.std(arr, ddof=1))
    # With only ~20 sub-batches the normal z-value (1.96) under-covers; use Student-t.
    t_crit = float(student_t.ppf(0.5 + confidence / 2.0, df=len(arr) - 1))
    margin = t_crit * std / math.sqrt(len(arr))
    return mean, std, float(max(0.0, mean - margin)), float(min(1.0, mean + margin))


def format_complex_matrix(rho: np.ndarray) -> list[list[str]]:
    
    formatted = []
    for row in rho:
        formatted.append([f"{val.real:+.4f}{val.imag:+.4f}j" for val in row])
    return formatted


def compute_chsh_from_correlators(corrs: dict[str, float]) -> float:
    
    return corrs["A0B0"] + corrs["A0B1"] + corrs["A1B0"] - corrs["A1B1"]
