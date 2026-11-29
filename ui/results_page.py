"""Results page: numerical-only KPI dashboard in 4 groups + session history."""

import pandas as pd
import streamlit as st


def _kpi_card(label: str, value: str, accent_class: str = "", small_text: bool = False) -> str:
    val_class = "kpi-value-sm" if small_text else "kpi-value"
    return f"""
    <div class="kpi-card {accent_class}">
        <div class="kpi-label">{label}</div>
        <div class="{val_class}">{value}</div>
    </div>
    """


def render_results_page(history: list[dict], delete_callback) -> None:
    """Render numerical results for the active experiment and session history controls."""
    st.markdown(
        """
        <div class="page-banner">
            <h1>Results</h1>
            <p>Numerical telemetry across teleportation, entanglement, eavesdropping detection, and simulation statistics.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        st.markdown("**Session Experiment History**")
        if not history:
            st.info("No experiments recorded in this session yet.")
        else:
            for idx, item in enumerate(history):
                c1, c2, c3 = st.columns([6.8, 0.9, 0.9])
                c1.markdown(f"`{item['label']}`")
                if c2.button("Open", key=f"open_res_{idx}_{item['id']}", width="stretch"):
                    st.session_state.active_experiment = item
                    st.rerun()
                if c3.button("Delete", key=f"del_res_{idx}_{item['id']}", width="stretch"):
                    delete_callback(item["id"])
                    if (
                        st.session_state.active_experiment is not None
                        and st.session_state.active_experiment["id"] == item["id"]
                    ):
                        st.session_state.active_experiment = None
                    st.rerun()

    active = st.session_state.active_experiment
    if active is None:
        return

    data = active["data"]
    ga = data["group_a"]
    gb = data["group_b"]
    gc = data["group_c"]
    gd = data["group_d"]

    # Group A
    st.markdown('<div class="section-title">A. Teleportation Performance</div>', unsafe_allow_html=True)
    a1, a2, a3, a4, a5 = st.columns(5)
    a1.markdown(_kpi_card("Input State", ga["input_state"]), unsafe_allow_html=True)
    a2.markdown(_kpi_card("Teleportation Fidelity", f"{ga['teleportation_fidelity']:.4f}"), unsafe_allow_html=True)
    a3.markdown(_kpi_card("Reconstruction Error", f"{ga['reconstruction_error']:.4f}"), unsafe_allow_html=True)
    a4.markdown(_kpi_card("Mean Fidelity", f"{ga['mean_fidelity']:.4f}"), unsafe_allow_html=True)
    a5.markdown(_kpi_card("Fidelity Std Dev", f"{ga['fidelity_std_dev']:.4f}"), unsafe_allow_html=True)

    with st.container(border=True):
        st.caption("Bob Reconstructed Output State (rho_Bob)")
        rho_df = pd.DataFrame(ga["reconstructed_matrix"], columns=["|0>", "|1>"], index=["<0|", "<1|"])
        st.dataframe(rho_df, width="content")

    # Group B
    st.markdown('<div class="section-title">B. Entanglement Performance</div>', unsafe_allow_html=True)
    b1, b2, b3 = st.columns([1, 1, 1.8])
    b1.markdown(_kpi_card("Bell-State Fidelity", f"{gb['bell_state_fidelity']:.4f}", "kpi-accent-indigo"), unsafe_allow_html=True)
    b2.markdown(_kpi_card("CHSH Value (S)", f"{gb['chsh_value']:.4f}", "kpi-accent-indigo"), unsafe_allow_html=True)
    b3.markdown(_kpi_card("Entanglement Verification", gb["entanglement_verification"], "kpi-accent-indigo", small_text=True), unsafe_allow_html=True)

    with st.container(border=True):
        st.caption("Bell Correlation Measurements")
        st.dataframe(pd.DataFrame([gb["bell_correlations"]]), hide_index=True, width="content")

    # Group C
    st.markdown('<div class="section-title">C. Security and Eavesdropping</div>', unsafe_allow_html=True)
    sec_accent = "kpi-accent-rose" if gc["eve_status"] == "Enabled" else "kpi-accent-emerald"
    c1, c2, c3, c4, c5 = st.columns([0.9, 1.5, 1, 1, 1])
    c1.markdown(_kpi_card("Eve Status", gc["eve_status"], sec_accent, small_text=True), unsafe_allow_html=True)
    c2.markdown(_kpi_card("Attack Model", gc["attack_model"], sec_accent, small_text=True), unsafe_allow_html=True)
    c3.markdown(_kpi_card("Attack Detection Rate", f"{gc['attack_detection_rate']:.4f}", sec_accent), unsafe_allow_html=True)
    c4.markdown(_kpi_card("False-Positive Rate", f"{gc['false_positive_rate']:.4f}", sec_accent), unsafe_allow_html=True)
    c5.markdown(_kpi_card("True-Positive Rate", f"{gc['true_positive_rate']:.4f}", sec_accent), unsafe_allow_html=True)

    # Group D
    st.markdown('<div class="section-title">D. Simulation and Statistics</div>', unsafe_allow_html=True)
    with st.container(border=True):
        d_table = pd.DataFrame(
            [
                {"Metric": "Selected Backend", "Value": gd["backend"]},
                {"Metric": "Noise Configuration", "Value": gd["noise_configuration"]},
                {"Metric": "Noise Probability", "Value": f"{gd['noise_probability']:.4f}"},
                {"Metric": "Completed Trials", "Value": str(gd["completed_trials"])},
                {"Metric": "Execution Time", "Value": f"{gd['execution_time_sec']:.3f} s"},
                {
                    "Metric": "95% Confidence Interval",
                    "Value": f"[{gd['confidence_interval_95'][0]:.4f}, {gd['confidence_interval_95'][1]:.4f}]",
                },
                {"Metric": "Experiment Timestamp", "Value": data["timestamp"]},
            ]
            + [
                {"Metric": label, "Value": str(gd[key])}
                for key, label in (
                    ("job_id", "IBM / Runtime Job ID"),
                    ("num_circuits", "Circuits Submitted"),
                    ("total_shots", "Total Shots"),
                    ("qpu_seconds", "QPU Time Billed (s)"),
                    ("compiled_max_two_qubit_gates", "Compiled 2-Qubit Gates (max)"),
                )
                if key in gd
            ]
        )
        st.dataframe(d_table, hide_index=True, width="stretch")