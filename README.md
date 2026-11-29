# Q-TRUST — Quantum Teleportation Research Lab

**Q-TRUST** is an interactive quantum-information simulation platform for studying quantum teleportation under configurable channel noise and eavesdropping-style disturbances. It is built with **Python**, **Qiskit**, **Qiskit Aer**, **IBM Fake-Backend Noise Profiles**, **Streamlit**, and **Supabase PostgreSQL**.

* **GitHub Repository:** [github.com/shivsharan24/CIT-quantum-qiskit--q-trust](https://github.com/shivsharan24/CIT-quantum-qiskit--q-trust)

> **Research Question:**

> *"Can quantum teleportation maintain reliable state reconstruction under configurable quantum-channel noise, and can eavesdropping-style interactions be identified through disturbances in entanglement correlations?"*

> **Scientific Scope & Disclaimers:**

> * Q-TRUST is an educational and experimental simulator, not a formal proof of quantum cryptographic security.

> * A high CHSH value or attack-detection rate does not, by itself, guarantee complete security.

> * The IBM `FakeManilaV2` backend is a device-inspired software noise model executed via Qiskit Aer—not a real quantum computer.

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

## Application Pages

1. **Experiment Lab:** Segmented controls for input state and condition, backend selection (`AerSimulator` or `FakeManilaV2`), sequential noise and Eve attack settings, trial count, optional seed, and a live Qiskit circuit diagram.

2. **Results:** Numerical-only metrics organized into four groups (*Teleportation Performance*, *Entanglement Performance*, *Security and Eavesdropping*, and *Simulation and Statistics*), plus session-isolated history with **Open** and **Delete** actions.

3. **Graphs & Analytics:** Manual selection of a single saved experiment to display four interactive Plotly charts: Fidelity vs. Noise Probability, Ideal vs. Noisy vs. Eavesdropping Fidelity, Attack Detection Rate vs. Attack Parameter, and CHSH Value vs. Classical Bound.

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
│   └── backends.py                     # AerSimulator & FakeManilaV2 wrapper
├── simulation/
│   ├── monte_carlo.py                  # Batched Monte Carlo runner & parameter sweeps
│   └── metrics.py                      # Tomography, fidelity, CHSH & 95% confidence intervals
├── database/
│   ├── supabase_client.py              # Server-side Supabase client (.env / st.secrets)
│   └── history_repo.py                 # Session-isolated CRUD with ownership checks
├── ui/
│   ├── styles.py                       # Custom light-theme CSS & KPI cards
│   ├── experiment_lab.py               # Controls, validation & live circuit visualization
│   ├── results_page.py                 # 4-group numerical dashboard & session history
│   └── analytics_page.py               # Manual selector & 4 Plotly analytics graphs
└── tests/
    ├── test_stage2_teleportation.py    # Ideal teleportation across all 4 states
    ├── test_stage3_noise_and_backends.py # Sequential noise physics & FakeManilaV2
    ├── test_stage4_attacks.py          # Intercept-and-Resend & Entangling attacks
    └── test_stage5_statistics.py       # CHSH, Bell fidelity, TPR/FPR & sweeps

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

## Public Deployment (Streamlit Community Cloud)

1. Push this repository to a public GitHub repository (`.env` and `.streamlit/secrets.toml` are excluded via `.gitignore`).

2. Go to [share.streamlit.io](https://share.streamlit.io), select the repository, branch `main`, and main file `app.py` (Python `3.12`).

3. Under **Advanced settings \-\> Secrets**, add:

```
SUPABASE_URL = "https://your-project-id.supabase.co"
SUPABASE_KEY = "your-secret-key"

```

4. Click **Deploy** to publish the app at a public URL with no visitor login required.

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