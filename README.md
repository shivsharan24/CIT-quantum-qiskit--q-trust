# Q-TRUST — Quantum Teleportation Research Lab

**Q-TRUST** is an interactive quantum-information simulation platform for studying quantum teleportation under configurable channel noise and eavesdropping-style disturbances. It is built with **Python**, **Qiskit**, **Qiskit Aer**, **IBM Fake-Backend Noise Profiles**, **Streamlit**, and **Supabase PostgreSQL**.

* **GitHub Repository:** [github.com/shivsharan24/CIT-quantum-qiskit--q-trust](https://github.com/shivsharan24/CIT-quantum-qiskit--q-trust)

> **Research Question:**

> *"Can quantum teleportation maintain reliable state reconstruction under configurable quantum-channel noise, and can eavesdropping-style interactions be identified through disturbances in entanglement correlations?"*

> **Scientific Scope & Disclaimers:**

> * Q-TRUST is an educational and experimental simulator, not a formal proof of quantum cryptographic security.

> * A high CHSH value or attack-detection rate does not, by itself, guarantee complete security.

> * The IBM `FakeManilaV2` backend is a device-inspired software noise model executed via Qiskit Aer—not a real quantum computer. The **Simulator vs Real Device** page additionally runs the same experiment on a genuine IBM quantum processor.

> * Quantum teleportation does not transmit Alice's unknown input qubit directly through the channel; it uses a shared entangled Bell pair and two classical measurement bits so Bob can reconstruct the state on his qubit.

## Features

### 1\. Three-Qubit Quantum Teleportation

The simulator implements the standard three-qubit teleportation protocol:

| Qubit | Role |
| :---- | :---- |
| `q[0]` | Alice's input qubit, prepared in one of the four supported states |
| `q[1]` | Alice's half of the shared Bell pair |
| `q[2]` | Bob's half of the Bell pair (the travelling qubit exposed to channel noise or Eve) |

**Supported input states:** `|0⟩`, `|1⟩`, `|+⟩ = (|0⟩ + |1⟩) / √2`, and `|−⟩ = (|0⟩ − |1⟩) / √2`.

The circuit generates a $\vert{}\Phi^+\rangle$ Bell pair using a Hadamard gate and a CNOT gate. Alice performs a Bell-state measurement on `q[0]` and `q[1]`, and Bob applies dynamic conditional `X` and `Z` feed-forward corrections (`qc.if_test`) using Alice's two classical bits.

### 2\. Sequential Quantum Channel Noise

The simulator supports three single-qubit noise channels:

| Noise Model | Qiskit Representation | Effect |
| :---- | :---- | :---- |
| **Bit-Flip** | `pauli_error([("X", p), ("I", 1 - p)])` | Applies an `X` error with probability `p` |
| **Phase-Flip** | `pauli_error([("Z", p), ("I", 1 - p)])` | Applies a `Z` error with probability `p` |
| **Depolarizing** | `depolarizing_error(p, 1)` | Applies a single-qubit depolarizing channel |

When multiple custom noise models are selected, they are appended sequentially onto `q[2]` in this fixed order:

`bit_flip → phase_flip → depolarizing`

Each selected channel uses the configured probability `p`. When `FakeManilaV2` is selected, custom basic noise is automatically disabled so the two noise mechanisms are never stacked.

### 3\. Eavesdropping-Style Attack Models

**Intercept-and-Resend**

* Eve intercepts the travelling qubit `q[2]` with probability `p_int ∈ [0, 1]`.

* When interception occurs, Eve randomly selects the `X` or `Z` measurement basis.

* Eve measures the qubit, resets it, prepares a replacement qubit in the measured outcome, and forwards it to Bob—disturbing shared entanglement.

**Entangling Interaction**

* Eve introduces an ancilla qubit `q[3]` initialized in `|0⟩`.

* A controlled-`RY(θ)` gate couples `q[2]` to `q[3]`, where `θ ∈ [0, π]` controls coupling strength (`θ = 0` is undisturbed; `θ = π` produces maximal computational-basis entanglement).

### 4\. State Tomography and Fidelity

Bob's output state is estimated by measuring `q[2]` in the Pauli `X`, `Y`, and `Z` bases across Monte Carlo shots to reconstruct the single-qubit density matrix:

$$
\rho_{\text{Bob}} = \frac{1}{2}\left(I + \langle X \rangle X + \langle Y \rangle Y + \langle Z \rangle Z\right)
$$

&nbsp;

Teleportation fidelity and reconstruction error are computed as:

$$
F = \operatorname{Tr}\left(\rho_{\text{target}} \rho_{\text{Bob}}\right), \qquad \text{Error} = 1 - F
$$

&nbsp;

### 5\. Sacrificial Bell-Pair Verification and CHSH Analysis

Entanglement verification uses separate sacrificial $\vert{}\Phi^+\rangle$ Bell pairs rather than the Bell pair used for teleportation. The simulator measures `XX`, `YY`, and `ZZ` correlations to estimate Bell-state fidelity:

$$
F(\Phi^+) = \frac{1}{4}\left(1 + \langle XX \rangle - \langle YY \rangle + \langle ZZ \rangle\right)
$$

&nbsp;

It also evaluates the CHSH parameter:

$$S=E({A}_{0},{B}_{0})+E({A}_{0},{B}_{1})+E({A}_{1},{B}_{0})-E({A}_{1},{B}_{1})$$

&nbsp;

Against the classical bound $\vert{}S\vert{} \le 2.0$, sub-batches with $S<2.0$ trigger an attack detection flag. This threshold is a simulation heuristic, not a formal proof of security or compromise.

### 6\. Monte Carlo Simulation and Statistics

* **Trial range:** `100` to `10,000` (default `1,000`), with an optional integer random seed

* **Sub-batching:** 20 statistical sub-batches for mean, standard deviation, and 95% confidence intervals

* **Detection metrics:** True-Positive Rate (TPR) under active attack and False-Positive Rate (FPR) against a matched unattacked baseline

* **Analytics data:** Controlled 3-condition comparison and 7-point noise/attack parameter sweeps

### 7\. Real IBM Quantum Hardware (new)

The **Simulator vs Real Device** page runs one identical experiment on three backends and compares them:

| Column | What it is |
| :---- | :---- |
| **Aer (ideal simulator)** | Noise-free reference |
| **FakeManilaV2 (device-noise simulator)** | Software model of an IBM chip's noise |
| **Real IBM quantum computer** | A genuine QPU, chosen as the least-busy operational device (or picked by name) |

To make that possible the experiment is rebuilt in a *hardware-safe* form (`quantum/hardware_circuits.py`):

* **Deferred measurement.** The `if_test` feed-forward corrections become `CX(q1→q2)` and `CZ(q0→q2)`; only Bob's qubit is measured. This is mathematically identical but needs no mid-circuit measurement.
* **Ancilla-based Eve.** Intercept-and-resend (measure and resend in basis B) dephases the travelling qubit in basis B, which a CNOT onto an unread ancilla reproduces exactly. The entangling attack (`CRY(θ)`) is already unitary. A mixed-basis attack with probability *p* is run as separate circuits that are weighted in the analysis.
* **No injected noise on hardware.** All noise on the real device is the device's own. The custom bit/phase/depolarizing channels remain simulator-only.
* **One lean job.** 10 circuits without Eve (up to 34 with Eve) are sent as a single job instead of the 500+ circuits the full Monte-Carlo runner builds, so it fits a small QPU allowance. Every individual shot is kept and split into 20 sub-batches, so fidelity mean / std-dev / 95 % CI, CHSH per sub-batch, TPR and FPR are computed exactly as in the simulator.
* **Same code path for all three columns.** Transpile (ISA) → `SamplerV2` job → collect per-shot bits, so differences between columns come from the hardware, not from the software.

Finished and pending jobs are stored in `saved_runs/` (no API keys inside). A pending job can be fetched later by its job ID, and a finished one can be re-opened instantly without the queue.

## Application Pages

1. **Experiment Lab:** Segmented controls for input state and condition, backend selection (`AerSimulator` or `FakeManilaV2`), sequential noise and Eve attack settings, trial count, optional seed, and a live Qiskit circuit diagram.

2. **Results:** Numerical-only metrics organized into four groups (*Teleportation Performance*, *Entanglement Performance*, *Security and Eavesdropping*, and *Simulation and Statistics*), plus session-isolated history with **Open** and **Delete** actions.

3. **Simulator vs Real Device:** Connect to IBM Quantum, set the experiment, run both simulators and/or submit to a real device, watch the job, and compare all three side by side (table, charts and a written gap analysis).

4. **Graphs & Analytics:** Manual selection of a single saved experiment to display four interactive Plotly charts: Fidelity vs. Noise Probability, Ideal vs. Noisy vs. Eavesdropping Fidelity, Attack Detection Rate vs. Attack Parameter, and CHSH Value vs. Classical Bound.

## Architecture

```
q-trust/
├── app.py                              # Streamlit entry point, session init & sidebar navigation
├── requirements.txt                    # Python dependencies
├── .env.example                        # Environment variable template
├── .gitignore                          # Excludes .env, .venv, __pycache__, secrets.toml
├── .streamlit/config.toml              # Light theme configuration
├── config/settings.py                  # Constants, input states, noise order & presets
├── quantum/
│   ├── teleportation.py                # 3-qubit teleportation circuit & ideal density matrices
│   ├── noise.py                        # Sequential Bit-flip, Phase-flip, Depolarizing channels
│   ├── attacks.py                      # Intercept-and-Resend & Entangling CR_y(theta) attacks
│   ├── verification.py                 # Sacrificial Bell-pair correlation & CHSH circuits
│   ├── backends.py                     # AerSimulator & FakeManilaV2 wrapper
│   ├── hardware_circuits.py            # Hardware-safe teleportation / Bell / CHSH / Eve circuits
│   └── ibm_runtime.py                  # IBM connection + SamplerV2 executor (real QPU or local stand-in)
├── simulation/
│   ├── monte_carlo.py                  # Batched Monte Carlo runner & parameter sweeps
│   ├── hardware_runner.py              # Lean real-device runner, analysis, saved runs
│   └── metrics.py                      # Tomography, fidelity, CHSH & 95% confidence intervals
├── database/
│   ├── supabase_client.py              # Server-side Supabase client (.env / st.secrets)
│   └── history_repo.py                 # Session-isolated CRUD with ownership checks
├── ui/
│   ├── styles.py                       # Custom light-theme CSS & KPI cards
│   ├── experiment_lab.py               # Controls, validation & live circuit visualization
│   ├── results_page.py                 # 4-group numerical dashboard & session history
│   ├── analytics_page.py               # Manual selector & Plotly analytics graphs
│   └── hardware_page.py                # Simulator vs Real Device page
├── run_hardware_job.py                 # Command-line job submit/fetch (run before the demo)
├── saved_runs/                         # Stored real-device jobs (JSON)
└── tests/
    ├── test_stage2_teleportation.py    # Ideal teleportation across all 4 states
    ├── test_stage3_noise_and_backends.py # Sequential noise physics & FakeManilaV2
    ├── test_stage4_attacks.py          # Intercept-and-Resend & Entangling attacks
    ├── test_stage5_statistics.py       # CHSH, Bell fidelity, TPR/FPR & sweeps
    ├── test_stage6_hardware_path.py    # Hardware-safe circuits, IBM job flow, saved runs, fixes
    └── test_stage7_ui_smoke.py         # Headless UI tests of every page and both run types

```

## Installation & Setup

### Prerequisites

* Python 3.11 or 3.12 (64-bit)

* Git

* Visual Studio Code (recommended)

### 1\. Clone and Create Virtual Environment

```
git clone https://github.com/shivsharan24/CIT-quantum-qiskit--q-trust.git
cd CIT-quantum-qiskit--q-trust
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

```

*(On macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`.)*

### 2\. Verify Qiskit & Qiskit Aer

```
python -c "import qiskit, qiskit_aer, qiskit_ibm_runtime; print('Qiskit:', qiskit.__version__, 'Aer:', qiskit_aer.__version__)"

```

### 3\. Configure Supabase PostgreSQL

1. Create a free project at [supabase.com](https://supabase.com).

2. Open **SQL Editor \-\> New query** and run:

```
CREATE TABLE IF NOT EXISTS public.experiments (
    id UUID PRIMARY KEY,
    session_id UUID NOT NULL,
    label TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_experiments_session_created
    ON public.experiments (session_id, created_at DESC);

ALTER TABLE public.experiments ENABLE ROW LEVEL SECURITY;
GRANT SELECT, INSERT, DELETE ON public.experiments TO service_role;

CREATE EXTENSION IF NOT EXISTS pg_cron;
SELECT cron.schedule(
    'qtrust-delete-old-experiments',
    '0 3 * * *',
    $$DELETE FROM public.experiments WHERE created_at < NOW() - INTERVAL '30 days';$$
);

```

3. Copy `.env.example` to `.env` and set your **Project URL** and **`service_role` / Secret key**:

```
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_KEY=your-secret-key

```

### 4\. (Optional) Connect IBM Quantum hardware

1. Create a free account at [quantum.cloud.ibm.com](https://quantum.cloud.ibm.com) and copy your **API key** from the dashboard.
2. Give the app the key:
   * Put `IBM_QUANTUM_TOKEN=...` in `.env` (see `.env.example`). If IBM asks for a specific instance, also set `IBM_QUANTUM_INSTANCE` to the CRN shown on the dashboard.
3. Optional check that uses **no** quantum time: `python run_hardware_job.py --check`

> **Qiskit version.** This project now requires **Qiskit 2.x** (`qiskit>=2,<3`). Current `qiskit-ibm-runtime` releases are built for Qiskit 2, and an older `qiskit<2` install logs plugin errors. If you upgrade an existing environment, run `pip install -U -r requirements.txt`.

## Running Locally & Testing

Run the scientific validation suite:

```
pytest -v

```

Launch the Streamlit application:

```
streamlit run app.py

```

Open `http://localhost:8501` in your browser.

## Metrics Reference

| Metric | Meaning |
| :---- | :---- |
| **Teleportation Fidelity** | Estimated overlap $F = \operatorname{Tr}(\rho_{\text{target}} \rho_{\text{Bob}})$ between target and reconstructed states |
| **Reconstruction Error** | $1-F$ |
| **Bell-State Fidelity** | Estimated overlap of sacrificial verification pairs with $\vert{}\Phi^+\rangle$ |
| **CHSH `S` Value** | Bell correlation statistic compared against the classical bound of `2.0` |
| **True-Positive Rate (TPR)** | Fraction of active-attack sub-batches flagged by $S<2.0$ |
| **False-Positive Rate (FPR)** | Fraction of matched unattacked baseline sub-batches flagged by $S<2.0$ |
| **Mean & Std Dev** | Summary statistics across the 20 Monte Carlo sub-batches |
| **95% Confidence Interval** | Uncertainty interval around the mean teleportation fidelity |

&nbsp;

## Running on a real device

**From the app:** Simulator vs Real Device → the page connects automatically using the key in `.env` → choose settings and tick the simulators you want (they run automatically) → *Submit to real IBM quantum computer*. The page shows the job ID and status (refreshing every 10 s) and fills in the comparison when the job finishes. Queue time on a free plan can be anything from seconds to hours, which is why finished runs are saved.

**From the command line (recommended a few hours before a demo):**

```
python run_hardware_job.py --check                       # key + device list, uses no QPU time
python run_hardware_job.py --state "|+>" --wait          # no Eve, wait and save the result
python run_hardware_job.py --state "|0>" --attack ir --p 1.0 --wait
python run_hardware_job.py --attack ent --theta 1.5708   # submit only; fetch later in the app
```

Then open the app → *Saved runs* → **Load** (finished) or **Fetch** (pending).

## Known limitations

* Teleportation, CHSH and intercept-and-resend are standard textbook protocols; this is an educational simulator, not a proof of cryptographic security.
* The **S < 2** attack flag is a heuristic. Weak attacks (for example an entangling probe at θ = π/2 gives S ≈ 2.4) are not flagged, and on real hardware device noise alone can occasionally push a sub-batch below 2, which shows up as a non-zero false-positive rate.
* The real-device path uses no error mitigation; teleportation needs three two-qubit gates plus routing on the chip's coupling map, so real fidelity is noticeably below the simulator's. That gap is the point of the comparison.
* Parameter sweeps (noise vs fidelity, detection vs attack strength) are simulator-only; they would need hundreds of circuits on hardware.
