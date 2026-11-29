"""Primary Experiment Lab page with segmented controls, cards, and live circuit canvas."""

import math
import uuid
import matplotlib.pyplot as plt
import streamlit as st

from config.settings import (
    ATTACK_MODELS,
    BACKENDS,
    DEFAULT_TRIALS,
    EXPERIMENT_CONDITIONS,
    INPUT_STATES,
    MAX_TRIALS,
    MIN_TRIALS,
    NOISE_LABELS,
    NOISE_ORDER,
)
from quantum.attacks import (
    ENTANGLING_PRESETS,
    INTERCEPT_PRESETS,
    apply_entangling_attack,
    apply_intercept_and_resend,
)
from quantum.noise import apply_sequential_channel_noise
from quantum.teleportation import build_teleportation_circuit
from simulation.monte_carlo import run_experiment


def _build_preview_circuit(
    state_label: str,
    condition: str,
    is_fake_backend: bool,
    noise_models: list[str],
    noise_prob: float,
    attack_model: str,
    theta: float,
):
    extra_q = 0
    extra_c = 0
    hook = None

    if condition == "Noisy Teleportation" and not is_fake_backend and noise_models and noise_prob > 0.0:
        hook = lambda qc, q: apply_sequential_channel_noise(qc, q, noise_models, noise_prob)
    elif condition == "Teleportation with Eve":
        if attack_model == "Intercept-and-Resend":
            extra_c = 1
            hook = lambda qc, q: apply_intercept_and_resend(qc, q, "Z")
        elif attack_model == "Entangling Interaction":
            extra_q = 1
            hook = lambda qc, q: apply_entangling_attack(qc, q, 3, theta)

    return build_teleportation_circuit(
        state_label=state_label,
        measurement_basis="Z",
        channel_hook=hook,
        extra_qubits=extra_q,
        extra_clbits=extra_c,
    )


def render_experiment_lab(save_callback) -> None:
    """Render the Experiment Lab cockpit."""
    st.markdown(
        """
        <div class="page-banner">
            <h1>Experiment Lab</h1>
            <p>Configure Alice's input state, channel noise, and eavesdropping parameters with live Qiskit circuit synthesis.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_left, col_right = st.columns([1.02, 1.38], gap="large")

    with col_left:
        with st.container(border=True):
            st.markdown("**1. Protocol & Simulation Backend**")
            state_label = st.segmented_control(
                "Input Quantum State",
                INPUT_STATES,
                default="|+>",
            )
            if state_label is None:
                state_label = "|+>"

            backend_name = st.selectbox("Simulation Backend", BACKENDS, index=0)
            is_fake = backend_name != "Qiskit AerSimulator"
            if is_fake:
                st.caption(
                    "FakeManilaV2 simulates IBM device-inspired noise in software (not real hardware). "
                    "For a real quantum computer use the 'Simulator vs Real Device' page."
                )

            condition = st.segmented_control(
                "Experiment Condition",
                EXPERIMENT_CONDITIONS,
                default="Ideal Teleportation",
            )
            if condition is None:
                condition = "Ideal Teleportation"

        noise_enabled = condition == "Noisy Teleportation"
        eve_enabled = condition == "Teleportation with Eve"

        with st.container(border=True):
            st.markdown("**2. Channel Noise & Eavesdropping**")
            selected_noise: list[str] = []
            noise_prob = 0.0
            attack_model = ATTACK_MODELS[0]
            intercept_prob = 0.0
            theta = 0.0

            if noise_enabled:
                if is_fake:
                    st.warning("Custom noise is disabled when FakeManilaV2 is active to prevent double noise.")
                else:
                    st.caption("Sequential order: Bit-Flip -> Phase-Flip -> Depolarizing")
                    n_cols = st.columns(3)
                    for idx, key in enumerate(NOISE_ORDER):
                        with n_cols[idx]:
                            if st.checkbox(NOISE_LABELS[key].replace(" Noise", ""), value=(key == "depolarizing"), key=f"noise_{key}"):
                                selected_noise.append(key)
                    noise_prob = st.slider("Common Noise Probability (p)", 0.0, 0.50, 0.15, 0.01)
            elif eve_enabled:
                attack_model = st.segmented_control("Attack Model", ATTACK_MODELS, default="Intercept-and-Resend")
                if attack_model is None:
                    attack_model = ATTACK_MODELS[0]

                if attack_model == "Intercept-and-Resend":
                    preset = st.selectbox("Attack Preset", list(INTERCEPT_PRESETS.keys()), index=1)
                    default_p = INTERCEPT_PRESETS[preset] if INTERCEPT_PRESETS[preset] is not None else 0.50
                    intercept_prob = st.slider(
                        "Interception Probability (p)",
                        0.0,
                        1.0,
                        float(default_p),
                        0.05,
                        disabled=(preset != "Custom"),
                    )
                else:
                    preset = st.selectbox("Attack Preset", list(ENTANGLING_PRESETS.keys()), index=1)
                    default_t = ENTANGLING_PRESETS[preset] if ENTANGLING_PRESETS[preset] is not None else math.pi / 2
                    theta = st.slider(
                        "Interaction Angle theta (rad)",
                        0.0,
                        float(math.pi),
                        float(default_t),
                        0.05,
                        disabled=(preset != "Custom"),
                    )
            else:
                st.caption("Ideal Teleportation active — noise and Eve are disabled.")

        with st.container(border=True):
            st.markdown("**3. Monte Carlo Execution**")
            m1, m2 = st.columns(2)
            with m1:
                trials = st.number_input(
                    "Trials (100 – 10,000)",
                    min_value=MIN_TRIALS,
                    max_value=MAX_TRIALS,
                    value=DEFAULT_TRIALS,
                    step=100,
                )
            with m2:
                seed_text = st.text_input("Random Seed (optional)", value="", placeholder="Random")

            seed = None
            seed_valid = True
            if seed_text.strip():
                try:
                    seed = int(seed_text.strip())
                except ValueError:
                    st.error("Random seed must be an integer.")
                    seed_valid = False

            run_clicked = st.button("Run Experiment", type="primary", disabled=not seed_valid, width="stretch")

    with col_right:
        with st.container(border=True):
            st.markdown("**Live Quantum Circuit Architecture**")
            cond_pill = "pill-green" if condition == "Ideal Teleportation" else ("pill-amber" if noise_enabled else "pill-red")
            qubits_count = 4 if (eve_enabled and attack_model == "Entangling Interaction") else 3
            st.markdown(
                f"""
                <div style="margin-bottom: 0.75rem;">
                    <span class="pill pill-blue">Input: {state_label}</span>
                    <span class="pill {cond_pill}">{condition}</span>
                    <span class="pill pill-slate">{qubits_count} Qubits</span>
                    <span class="pill pill-slate">{trials} Trials</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            preview_qc = _build_preview_circuit(
                state_label, condition, is_fake, selected_noise, noise_prob, attack_model, theta
            )
            fig = preview_qc.draw(output="mpl", fold=-1)
            fig.set_dpi(180)
            st.pyplot(fig, width="stretch")
            plt.close(fig)

        if st.session_state.active_experiment is not None:
            latest = st.session_state.active_experiment["data"]
            with st.container(border=True):
                st.markdown("**Latest Run Snapshot**")
                s1, s2, s3 = st.columns(3)
                s1.metric("Teleportation Fidelity", f"{latest['group_a']['teleportation_fidelity']:.4f}")
                s2.metric("CHSH Value (S)", f"{latest['group_b']['chsh_value']:.4f}")
                s3.metric("Attack Detection Rate", f"{latest['group_c']['attack_detection_rate']:.4f}")

    if run_clicked:
        if noise_enabled and not is_fake and not selected_noise:
            st.error("Select at least one noise model when running Noisy Teleportation on AerSimulator.")
            return

        with st.spinner("Running quantum simulation..."):
            result = run_experiment(
                state_label=state_label,
                backend_name=backend_name,
                condition=condition,
                noise_models=selected_noise,
                noise_prob=float(noise_prob),
                attack_model=attack_model if eve_enabled else None,
                intercept_prob=float(intercept_prob),
                theta=float(theta),
                trials=int(trials),
                seed=seed,
            )
            record = {
                "id": str(uuid.uuid4()),
                "label": f"{result['timestamp']} | {condition} | {state_label} | {trials} trials",
                "data": result,
            }
            save_callback(record)
            st.session_state.active_experiment = record
            st.rerun()