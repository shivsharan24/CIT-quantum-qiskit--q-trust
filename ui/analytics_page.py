"""Graphs & Analytics page: manual experiment selection and 4 approved data-driven graphs."""

import plotly.graph_objects as go
import streamlit as st

PLOTLY_CONFIG = {"displayModeBar": False}


def render_analytics_page(history: list[dict]) -> None:
    """Render the 4 approved graphs only after manual selection of a saved experiment."""
    st.markdown(
        """
        <div class="page-banner">
            <h1>Graphs & Analytics</h1>
            <p>Manually select a saved experiment to inspect noise sweeps, controlled comparisons, attack detection, and CHSH bounds.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not history:
        st.info("Run and save an experiment in the Experiment Lab first.")
        return

    with st.container(border=True):
        # Select by position, not label: two runs in the same second share a label.
        selected_idx = st.selectbox(
            "Select Saved Experiment",
            options=[-1] + list(range(len(history))),
            format_func=lambda i: "-- Select an experiment --" if i < 0 else history[i]["label"],
            index=0,
        )

    if selected_idx < 0:
        st.info("Select an experiment above to display its graphs.")
        return

    data = history[selected_idx]["data"]
    analytics = data["analytics"]

    # Compact summary strip for selected experiment
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Input State", data["group_a"]["input_state"])
    m2.metric("Teleportation Fidelity", f"{data['group_a']['teleportation_fidelity']:.4f}")
    m3.metric("CHSH Value (S)", f"{analytics['chsh_value']:.4f}")
    m4.metric("Completed Trials", str(data["group_d"]["completed_trials"]))

    if analytics.get("hardware_mode"):
        _render_hardware_run_graphs(data, analytics)
        return

    col1, col2 = st.columns(2, gap="medium")

    with col1:
        with st.container(border=True):
            fig1 = go.Figure()
            fig1.add_trace(
                go.Scatter(
                    x=analytics["noise_grid"],
                    y=analytics["noise_sweep_fidelities"],
                    mode="lines+markers",
                    line=dict(color="#1D4ED8", width=3),
                    marker=dict(size=7),
                    fill="tozeroy",
                    fillcolor="rgba(29, 78, 216, 0.08)",
                    name="Fidelity",
                )
            )
            fig1.update_layout(
                title="1. Teleportation Fidelity vs. Noise Probability",
                xaxis_title="Noise Probability (p)",
                yaxis_title="Teleportation Fidelity",
                yaxis_range=[0, 1.05],
                template="plotly_white",
                font=dict(family="Inter, sans-serif", size=12),
                margin=dict(l=45, r=20, t=50, b=45),
                height=340,
            )
            st.plotly_chart(fig1, width="stretch", config=PLOTLY_CONFIG)

    with col2:
        with st.container(border=True):
            comp = analytics["condition_comparison"]
            fig2 = go.Figure(
                data=[
                    go.Bar(
                        x=list(comp.keys()),
                        y=list(comp.values()),
                        marker_color=["#1D4ED8", "#D97706", "#DC2626"],
                        text=[f"{v:.3f}" for v in comp.values()],
                        textposition="auto",
                        width=0.5,
                    )
                ]
            )
            fig2.update_layout(
                title="2. Ideal vs. Noisy vs. Eavesdropping (Controlled Scenarios)",
                xaxis_title="Condition",
                yaxis_title="Teleportation Fidelity",
                yaxis_range=[0, 1.08],
                template="plotly_white",
                font=dict(family="Inter, sans-serif", size=12),
                margin=dict(l=45, r=20, t=50, b=45),
                height=340,
            )
            st.plotly_chart(fig2, width="stretch", config=PLOTLY_CONFIG)

    col3, col4 = st.columns(2, gap="medium")

    with col3:
        with st.container(border=True):
            fig3 = go.Figure()
            fig3.add_trace(
                go.Scatter(
                    x=analytics["eve_param_grid"],
                    y=analytics["eve_sweep_detection"],
                    mode="lines+markers",
                    line=dict(color="#DC2626", width=3),
                    marker=dict(size=7),
                    fill="tozeroy",
                    fillcolor="rgba(220, 38, 38, 0.08)",
                    name="Detection Rate",
                )
            )
            fig3.update_layout(
                title="3. Attack Detection Rate vs. Attack Parameter",
                xaxis_title=analytics["eve_param_label"],
                yaxis_title="Attack Detection Rate",
                yaxis_range=[0, 1.05],
                template="plotly_white",
                font=dict(family="Inter, sans-serif", size=12),
                margin=dict(l=45, r=20, t=50, b=45),
                height=340,
            )
            st.plotly_chart(fig3, width="stretch", config=PLOTLY_CONFIG)

    with col4:
        with st.container(border=True):
            chsh_val = analytics["chsh_value"]
            fig4 = go.Figure(
                data=[
                    go.Bar(
                        x=["Measured CHSH (S)"],
                        y=[chsh_val],
                        marker_color=["#1D4ED8" if chsh_val > 2.0 else "#DC2626"],
                        text=[f"{chsh_val:.4f}"],
                        textposition="auto",
                        width=[0.42],
                    )
                ]
            )
            fig4.add_hline(
                y=2.0,
                line_dash="dash",
                line_color="#0F172A",
                annotation_text="Classical Bound (S = 2.0)",
            )
            fig4.update_layout(
                title="4. CHSH Value vs. Classical Bound",
                yaxis_title="CHSH Value (S)",
                yaxis_range=[0, 3.1],
                template="plotly_white",
                font=dict(family="Inter, sans-serif", size=12),
                margin=dict(l=45, r=20, t=50, b=45),
                height=340,
            )
            st.plotly_chart(fig4, width="stretch", config=PLOTLY_CONFIG)


def _render_hardware_run_graphs(data: dict, analytics: dict) -> None:
    """Graphs for a run made on the Simulator vs Real Device page (no parameter sweeps there)."""
    st.info(
        "This run came from the Simulator vs Real Device page. Parameter sweeps are simulator-only "
        "(too many circuits for a real device), so the graphs below show this run's own statistics. "
        "Use the comparison page for the side-by-side view."
    )
    col1, col2 = st.columns(2, gap="medium")
    idx = list(range(1, len(analytics["subbatch_fidelities"]) + 1))
    with col1:
        with st.container(border=True):
            fig = go.Figure(go.Scatter(
                x=idx, y=analytics["subbatch_fidelities"], mode="lines+markers",
                line=dict(color="#7C3AED", width=3), name="Fidelity",
            ))
            fig.update_layout(
                title="1. Teleportation Fidelity per Sub-batch", xaxis_title="Sub-batch",
                yaxis_title="Fidelity", yaxis_range=[0, 1.05], template="plotly_white",
                margin=dict(l=45, r=20, t=50, b=45), height=340,
            )
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with col2:
        with st.container(border=True):
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=idx, y=analytics["subbatch_chsh"], mode="lines+markers",
                                     line=dict(color="#1D4ED8", width=3), name="With current setup"))
            if data["group_c"]["eve_status"] == "Enabled":
                fig.add_trace(go.Scatter(x=idx, y=analytics["subbatch_chsh_baseline"], mode="lines+markers",
                                         line=dict(color="#059669", width=2, dash="dot"), name="No-Eve baseline"))
            fig.add_hline(y=2.0, line_dash="dash", line_color="#0F172A", annotation_text="Classical bound 2.0")
            fig.update_layout(
                title="2. CHSH Value per Sub-batch", xaxis_title="Sub-batch", yaxis_title="S",
                yaxis_range=[0, 3.2], template="plotly_white",
                margin=dict(l=45, r=20, t=50, b=45), height=340,
            )
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with st.container(border=True):
        chsh_val = analytics["chsh_value"]
        fig = go.Figure(go.Bar(
            x=["Measured CHSH (S)"], y=[chsh_val], width=[0.3], text=[f"{chsh_val:.4f}"], textposition="auto",
            marker_color=["#1D4ED8" if chsh_val > 2.0 else "#DC2626"],
        ))
        fig.add_hline(y=2.0, line_dash="dash", line_color="#0F172A", annotation_text="Classical Bound (S = 2.0)")
        fig.update_layout(title="3. CHSH Value vs. Classical Bound", yaxis_range=[0, 3.1],
                          template="plotly_white", margin=dict(l=45, r=20, t=50, b=45), height=320)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
