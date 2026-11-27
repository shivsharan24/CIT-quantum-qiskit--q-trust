# Q-TRUST — Quantum Teleportation Research Lab

**Q-TRUST** is an interactive quantum information research simulator built with **Python**, **Qiskit**, **Qiskit Aer**, **IBM Fake-Backend Noise Profiles**, **Streamlit**, and **Supabase PostgreSQL**. It investigates the reliability of quantum teleportation under realistic channel noise and active eavesdropping attacks, and evaluates whether eavesdropping disturbances can be statistically detected through entanglement verification.

> **Research Question:**  
> *"Can quantum teleportation remain reliable under realistic quantum channel noise, and can eavesdropping attempts be detected through disturbances in shared entanglement?"*

> **Scientific Scope & Disclaimers:**
> - Q-TRUST is an **educational and experimental simulation platform**, not a formal proof of quantum cryptographic security.
> - A high CHSH value or detection rate does **not** guarantee complete security.
> - **IBM Fake Backend (`FakeManilaV2`)** simulations use device-inspired software noise profiles via `AerSimulator.from_backend(...)` and do **not** represent execution on real quantum hardware.
> - Quantum teleportation does **not** transmit Alice's original unknown qubit directly through the channel; instead, one half of a shared Bell pair is distributed through the channel while two classical bits are communicated to reconstruct the state at Bob's side.

---

## Key Capabilities

### 1. Standard 3-Qubit Quantum Teleportation Protocol
- **Registers:**
  - `q[0]`: Alice's unknown input state ($\vert{}0\rangle, \vert{}1\rangle, \vert{}+\rangle,$ or $\vert{}-\rangle$).
  - `q[1]`: Alice's half of the shared $\vert{}\Phi^+\rangle$ Bell pair.
  - `q[2]`: Bob's half of the shared $\vert{}\Phi^+\rangle$ Bell pair (the travelling qubit exposed to channel noise or eavesdropping).
- **Execution:** Bell-pair generation (`H` + `CNOT`), optional channel interaction on `q[2]`, Alice's Bell-state measurement into two classical bits (`c_alice[0..1]`), and Bob's conditional `X` and `Z` feed-forward corrections (`qc.if_test`).
- **State Reconstruction & Fidelity:** Single-qubit **quantum state tomography** ($X$, $Y$, and $Z$ basis measurements across Monte Carlo trials) reconstructs Bob's density matrix $\rho_{\text{Bob}}$ and computes state fidelity $F = \text{Tr}(\rho_{\text{target}}\rho_{\text{Bob}})$ and reconstruction error $1 - F$.

### 2. Sequential Quantum Channel Noise Models
Three basic single-qubit noise channels are implemented and applied **strictly sequentially** to the travelling Bell qubit (`q[2]`) with the same configured probability $p$:
1. **Bit-Flip Noise** (`pauli_error([("X", p), ("I", 1 - p)])`)
2. **Phase-Flip Noise** (`pauli_error([("Z", p), ("I", 1 - p)])`)
3. **Depolarizing Noise** (`depolarizing_error(p, 1)`)

When multiple noise models are selected, each channel is appended as a separate sequential Kraus instruction in the documented order (`bit_flip -> phase_flip -> depolarizing`) rather than collapsing them mathematically. Custom basic noise is automatically disabled when `FakeManilaV2` is selected to prevent double-applying noise.

### 3. Eavesdropping Attack Models
- **Intercept-and-Resend:** Eve intercepts `q[2]` with probability $p_{\text{int}} \in [0, 1]$, measures it in a randomly chosen $X$ or $Z$ basis, resets/prepares a replacement qubit in the measured outcome, and forwards it to Bob—breaking shared entanglement.
- **Entangling Interaction:** Eve couples an ancilla probe qubit `q[3]` ($\vert{}0\rangle_E$) to `q[2]` via a controlled-$R_y(\theta)$ interaction ($\theta \in [0, \pi]$), where $\theta = 0$ corresponds to no interaction and $\theta = \pi$ produces maximal computational-basis entanglement.

### 4. Sacrificial Bell-Pair Verification, CHSH & Detection Statistics
- **Non-Destructive Protocol Separation:** Separate sacrificial $\vert{}\Phi^+\rangle$ Bell pairs (never the teleportation Bell pair) are used to measure Bell correlations ($\langle XX\rangle, \langle YY\rangle, \langle ZZ\rangle$), Bell-state fidelity $F(\Phi^+) = \frac{1}{4}(1 + \langle XX\rangle - \langle YY\rangle + \langle ZZ\rangle)$, and the CHSH parameter $S = E(A_0, B_0) + E(A_0, B_1) + E(A_1, B_0) - E(A_1, B_1)$.
- **Monte Carlo Statistics:** Trials (default `1,000`, maximum `10,000`, optional seed) are evaluated across 20 statistical sub-batches to compute mean fidelity, standard deviation, and 95% confidence intervals.
- **Attack Detection Rule:** Sub-batches falling below the classical CHSH bound ($S < 2.0$) trigger an attack detection flag. True-Positive Rate (TPR) and False-Positive Rate (FPR) are measured against a matched unattacked baseline under the active backend and noise settings.

---

## Application Pages & Analytics

1. **Welcome Screen:** Project overview, scientific scope disclaimer, and **Start Experiment** entry.
2. **Experiment Lab:** Input state selector, backend selector (`AerSimulator` / `FakeManilaV2`), mutually exclusive condition selector (*Ideal Teleportation*, *Noisy Teleportation*, *Teleportation with Eve*), sequential noise controls, attack model/preset/parameter controls, trial count & optional seed, **Run Experiment** button, and an **always-visible live Qiskit circuit diagram**.
3. **Results:** Displays numerical-only metrics across four structured groups (**A. Teleportation Performance**, **B. Entanglement Performance**, **C. Security and Eavesdropping**, **D. Simulation and Statistics**) alongside a session-isolated experiment history list with **Open** and **Delete** controls.
4. **Graphs & Analytics:** Requires manual selection of a saved experiment before displaying four data-driven Plotly graphs:
   1. Teleportation Fidelity vs. Noise Probability
   2. Ideal vs. Noisy vs. Eavesdropping Fidelity (within-experiment controlled scenarios)
   3. Attack Detection Rate vs. Attack Parameter
   4. CHSH Value vs. Classical Bound ($S = 2.0$)

---

## Project Architecture

```text
q-trust/
├── app.py                              # Streamlit entry point, session init & sidebar navigation
├── requirements.txt                    # Python package dependencies
├── .env.example                        # Environment variable template
├── .gitignore                          # Excludes .env, .venv, __pycache__, secrets.toml
├── README.md                           # Project documentation & deployment guide
├── .streamlit/
│   └── config.toml                     # Light theme configuration
├── config/
│   └── settings.py                     # Project constants, input states, noise order, presets
├── quantum/
│   ├── teleportation.py                # 3-qubit teleportation circuit & ideal state helpers
│   ├── noise.py                        # Sequential Bit-flip, Phase-flip, Depolarizing builder
│   ├── attacks.py                      # Intercept-and-Resend & Entangling CR_y(theta) attacks
│   ├── backends.py                     # AerSimulator & FakeManilaV2 execution wrapper
│   └── verification.py                 # Sacrificial Bell-pair correlation & CHSH circuits
├── simulation/
│   ├── metrics.py                      # Tomography, fidelity, CHSH, 95% CI, matrix formatting
│   └── monte_carlo.py                  # Batched Monte Carlo runner & parameter sweeps
├── database/
│   ├── supabase_client.py              # Server-side Supabase client (.env / st.secrets)
│   └── history_repo.py                 # Session-isolated CRUD with server-side ownership checks
├── ui/
│   ├── welcome.py                      # Welcome screen
│   ├── experiment_lab.py               # Controls, validation & live circuit visualization
│   ├── results_page.py                 # 4-group numerical results & session history list
│   └── analytics_page.py               # Manual selector & 4 Plotly analytics graphs
└── tests/
    ├── test_stage2_teleportation.py    # Ideal teleportation validation across all 4 states
    ├── test_stage3_noise_and_backends.py # Sequential noise physics & FakeManilaV2 validation
    ├── test_stage4_attacks.py          # Intercept-and-Resend & Entangling attack validation
    └── test_stage5_statistics.py       # CHSH, Bell fidelity, TPR/FPR & sweep validation
```

---

## Windows Local Setup Guide

### 1. Install Prerequisites
- **Python 3.11 or 3.12 (64-bit):** Download from [python.org](https://www.python.org/downloads/windows/) and check **"Add python.exe to PATH"**.
- **Visual Studio Code:** Download from [code.visualstudio.com](https://code.visualstudio.com/) with the Microsoft **Python** extension.
- **Git for Windows:** Download from [git-scm.com](https://git-scm.com/download/win).

### 2. Create Virtual Environment & Install Dependencies
Open `q-trust` in VS Code and run in PowerShell (`Ctrl + ~`):
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Verify Qiskit & Qiskit Aer
```powershell
python -c "import qiskit, qiskit_aer, qiskit_ibm_runtime; print('Qiskit:', qiskit.__version__, 'Aer:', qiskit_aer.__version__)"
```

### 4. Configure Supabase PostgreSQL (Session-Isolated History & 30-Day Retention)
1. Create a free project at [supabase.com](https://supabase.com).
2. Open **SQL Editor -> New query** and execute:
   ```sql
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
3. Copy `.env.example` to `.env` in `q-trust/` and fill in your **Project URL** and **`service_role` / Secret key** from **Project Settings -> API Keys**:
   ```env
   SUPABASE_URL=[https://your-project-id.supabase.co](https://your-project-id.supabase.co)
   SUPABASE_KEY=your-secret-key
   ```

### 5. Run Scientific Validation Tests & Launch Application
```powershell
pytest -v
streamlit run app.py
```

---

## Security & Public Deployment

- **Secret Management:** `.env` and `.streamlit/secrets.toml` are excluded via `.gitignore`. Database credentials remain strictly server-side and are never exposed to client browsers.
- **Session Isolation:** Each browser session generates an ephemeral UUID4 `session_id`; all database queries and deletions enforce `session_id` ownership on the server.
- **GitHub & Streamlit Community Cloud:**
  1. Push the repository to a public GitHub repository (`git init`, `git add .`, `git commit`, `git push -u origin main`).
  2. Deploy via [share.streamlit.io](https://share.streamlit.io) targeting `app.py`.
  3. Add `SUPABASE_URL` and `SUPABASE_KEY` under **Advanced settings -> Secrets** in TOML format:
     ```toml
     SUPABASE_URL = "[https://your-project-id.supabase.co](https://your-project-id.supabase.co)"
     SUPABASE_KEY = "your-secret-key"
     ```



    