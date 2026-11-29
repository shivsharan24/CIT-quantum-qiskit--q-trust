"""Simulator vs Real Quantum Device page.

Flow: connect to IBM (key typed here or read from .env) -> configure -> run the simulators
and/or submit ONE job to a real IBM quantum computer -> compare all three side by side.
Finished runs are written to ``saved_runs/`` so they can be re-opened without the queue.
"""

import json
import math
import time
import uuid
from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import ATTACK_MODELS, INPUT_STATES
from quantum.attacks import ENTANGLING_PRESETS, INTERCEPT_PRESETS
from quantum.ibm_runtime import (
    IBM_INSTANCE_ENV,
    IBM_TOKEN_ENV,
    HardwareUnavailableError,
    RuntimeExecutor,
    connect,
    list_real_backends,
    make_local_backend,
    pick_backend,
    resolve_credentials,
)
from simulation.hardware_runner import (
    MAX_SHOTS,
    MIN_SHOTS,
    RunConfig,
    build_circuits,
    build_plan,
    finish_pending,
    list_saved_records,
    new_pending_record,
    run_blocking,
    save_record,
)

PLOTLY_CONFIG = {"displayModeBar": False}
LABEL_AER = "Aer (ideal simulator)"
LABEL_FAKE = "FakeManilaV2 (device-noise simulator)"
LABEL_REAL = "Real IBM quantum computer"
COLORS = {LABEL_AER: "#1D4ED8", LABEL_FAKE: "#D97706", LABEL_REAL: "#7C3AED"}
NO_EVE = "No Eve"
LEAST_BUSY = "Least busy device (recommended)"
DONE_STATES = {"DONE"}
FAILED_STATES = {"ERROR", "CANCELLED", "FAILED"}


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def _secret(key: str) -> Optional[str]:
    try:
        val = st.secrets.get(key)
        return str(val) if val else None
    except Exception:
        return None


@st.cache_data(show_spinner=False, max_entries=64)
def _run_sim_cached(cfg_json: str, kind: str) -> dict:
    cfg = RunConfig.from_dict(json.loads(cfg_json))
    label = LABEL_AER if kind == "aer" else LABEL_FAKE
    executor = RuntimeExecutor(make_local_backend(kind), label, is_real=False)
    return run_blocking(cfg, executor)


def _save_to_history(record: dict, save_callback) -> None:
    """Add a finished real-device run to the Results / Analytics history (once)."""
    key = record.get("job_id") or record["submitted_at"]
    saved = st.session_state.setdefault("hw_saved_ids", set())
    if key in saved or not record.get("result"):
        return
    result = record["result"]
    cfg = RunConfig.from_dict(record["cfg"])
    save_callback(
        {
            "id": str(uuid.uuid4()),
            "label": f"{result['timestamp']} | {result['condition']} | {cfg.state_label} | "
            f"{record['backend_label']} | {cfg.shots} shots",
            "data": result,
        }
    )
    saved.add(key)


def _status_pill(status: str) -> str:
    if status in DONE_STATES:
        return '<span class="pill pill-green">DONE</span>'
    if status in FAILED_STATES:
        return f'<span class="pill pill-red">{status}</span>'
    if status == "RUNNING":
        return '<span class="pill pill-blue">RUNNING</span>'
    return f'<span class="pill pill-amber">{status}</span>'


# --------------------------------------------------------------------------- #
# Step 1: IBM connection
# --------------------------------------------------------------------------- #
def _try_connect(tok, inst) -> None:
    with st.spinner("Contacting IBM Quantum..."):
        try:
            service = connect(tok, inst)
            infos = list_real_backends(service)
            if not infos:
                raise HardwareUnavailableError(
                    "Connected, but no operational real device with >= 5 qubits is "
                    "available to this account right now."
                )
            st.session_state.hw_service = service
            st.session_state.hw_infos = infos
        except HardwareUnavailableError as exc:
            st.session_state.pop("hw_service", None)
            st.session_state.pop("hw_infos", None)
            st.error(str(exc))


def _render_connection() -> None:
    tok, inst = resolve_credentials(None, None)
    # Auto-connect once per browser session using the key from .env
    if tok and "hw_infos" not in st.session_state and not st.session_state.get("hw_auto_tried"):
        st.session_state.hw_auto_tried = True
        _try_connect(tok, inst)

    with st.container(border=True):
        if not tok:
            st.error("No IBM Quantum API key found. Put IBM_QUANTUM_TOKEN in the .env file and restart the app.")
        if st.session_state.get("hw_infos"):
            st.markdown('<span class="pill pill-green">Connected to IBM Quantum</span>', unsafe_allow_html=True)
            st.caption("Jobs go to the least busy real IBM quantum computer automatically.")
        else:
            st.markdown('<span class="pill pill-amber">Not connected: simulators still work</span>', unsafe_allow_html=True)
            if tok and st.button("Retry connection"):
                _try_connect(tok, inst)
                st.rerun()


def _selected_real_executor() -> Optional[RuntimeExecutor]:
    service = st.session_state.get("hw_service")
    infos = st.session_state.get("hw_infos")
    if service is None or not infos:
        return None
    choice = st.session_state.get("hw_backend_choice", LEAST_BUSY)
    name = None if choice == LEAST_BUSY else choice.split("|")[0].strip()
    backend = pick_backend(service, name)
    return RuntimeExecutor(backend, f"IBM Quantum: {backend.name}", is_real=True)


# --------------------------------------------------------------------------- #
# Step 2: experiment setup
# --------------------------------------------------------------------------- #
def _render_setup() -> RunConfig:
    with st.container(border=True):
        st.markdown("**Step 1. Experiment setup (same settings for every backend)**")
        c1, c2 = st.columns(2)
        state_label = c1.segmented_control("Input quantum state", INPUT_STATES, default="|+>", key="hw_state")
        eve_choice = c2.segmented_control(
            "Eavesdropper", (NO_EVE,) + tuple(ATTACK_MODELS), default=NO_EVE, key="hw_eve"
        )
        state_label = state_label or "|+>"
        eve_choice = eve_choice or NO_EVE

        attack_model, p, theta = None, 0.0, 0.0
        if eve_choice == "Intercept-and-Resend":
            attack_model = eve_choice
            preset = st.selectbox("Attack preset", list(INTERCEPT_PRESETS), index=2, key="hw_ir_preset")
            default_p = INTERCEPT_PRESETS[preset] if INTERCEPT_PRESETS[preset] is not None else 0.5
            p = st.slider("Interception probability (p)", 0.0, 1.0, float(default_p), 0.05,
                          disabled=(preset != "Custom"), key="hw_ir_p")
        elif eve_choice == "Entangling Interaction":
            attack_model = eve_choice
            preset = st.selectbox("Attack preset", list(ENTANGLING_PRESETS), index=2, key="hw_ent_preset")
            default_t = ENTANGLING_PRESETS[preset] if ENTANGLING_PRESETS[preset] is not None else math.pi / 2
            theta = st.slider("Interaction angle theta (rad)", 0.0, float(math.pi), float(default_t), 0.05,
                              disabled=(preset != "Custom"), key="hw_ent_theta")

        shots = st.number_input(
            f"Shots per circuit ({MIN_SHOTS} - {MAX_SHOTS})",
            min_value=MIN_SHOTS, max_value=MAX_SHOTS, value=2000, step=200, key="hw_shots",
            help="Each circuit is measured this many times. More shots = tighter error bars.",
        )

        cfg = RunConfig(state_label, attack_model, float(p), float(theta), int(shots))
        try:
            plan = build_plan(cfg)
            st.caption(
                f"This builds **{len(plan)} circuits** ({sum(e['shots'] for e in plan):,} shots in total), "
                "sent to the real device as a single job. Most of this is tomography (3 bases), "
                "Bell-pair verification (XX/YY/ZZ) and the 4 CHSH settings"
                + (" with a matched no-Eve baseline." if cfg.eve_active else ".")
            )
        except ValueError as exc:
            st.error(str(exc))
    return cfg


# --------------------------------------------------------------------------- #
# Step 3/4: real-device submit + job monitor
# --------------------------------------------------------------------------- #
def _submit_real(cfg: RunConfig, executor: RuntimeExecutor) -> None:
    plan = build_plan(cfg)
    job, stats = executor.submit(build_circuits(cfg, plan), [e["shots"] for e in plan])
    record = new_pending_record(cfg, plan, executor, executor.job_id(job), stats)
    save_record(record)  # so the job can be recovered by ID even after a refresh
    st.session_state.hw_job = job
    st.session_state.hw_record = record


def _finish_if_done(job, record: dict, save_callback) -> str:
    """Poll once; if the job finished, analyse + save. Returns the normalised status."""
    status = RuntimeExecutor.status(job)
    if status in DONE_STATES and record.get("result") is None:
        raw, qpu = RuntimeExecutor.collect(job, len(record["plan"]))
        finish_pending(record, raw, qpu)
        save_record(record)
        _save_to_history(record, save_callback)
    return status


def _render_run_buttons(cfg: RunConfig, save_callback) -> None:
    with st.container(border=True):
        st.markdown("**Step 2. Real device**")
        st.caption("Pick which simulators to compare. The ticked ones run automatically with the "
                   "settings above and appear in Step 4; the real device is added after you submit.")
        k1, k2 = st.columns(2)
        k1.checkbox("Aer (ideal simulator)", value=True, key="hw_use_aer")
        k2.checkbox("FakeManilaV2 (device-noise simulator)", value=True, key="hw_use_fake")
        has_conn = st.session_state.get("hw_service") is not None
        if st.button("Submit to real IBM quantum computer", type="primary", width="stretch", disabled=not has_conn):
            try:
                executor = _selected_real_executor()
                with st.spinner(f"Compiling and submitting to {executor.backend.name}..."):
                    _submit_real(cfg, executor)
                st.session_state.hw_sim_cfg = cfg.to_dict()
                st.rerun()
            except HardwareUnavailableError as exc:
                st.error(str(exc))
        if not has_conn:
            st.caption("No IBM connection: check your .env key.")


def _render_job_monitor(save_callback) -> None:
    record = st.session_state.get("hw_record")
    job = st.session_state.get("hw_job")
    if record is None or record.get("result") is not None or job is None:
        return

    def monitor() -> None:
        try:
            status = _finish_if_done(job, record, save_callback)
        except Exception as exc:  # network blip etc.: keep the page alive
            st.warning(f"Could not read job status yet ({exc}). Retrying automatically.")
            return
        with st.container(border=True):
            st.markdown("**Step 3. Real-device job**")
            st.markdown(
                f"{_status_pill(status)} &nbsp; **{record['backend_label']}** &nbsp; "
                f"job ID `{record.get('job_id')}`",
                unsafe_allow_html=True,
            )
            if status in FAILED_STATES:
                st.error("IBM reports that this job did not complete. Check the IBM Quantum dashboard.")
            elif status in DONE_STATES:
                st.success("Finished. Results are in the comparison below.")
                st.rerun()
            else:
                st.caption("Queued jobs on the free plan can take a while. This checks every 10 s; "
                           "the job ID is saved, so you can close the page and fetch it later.")

    st.fragment(run_every=10)(monitor)()


# --------------------------------------------------------------------------- #
# Saved runs
# --------------------------------------------------------------------------- #
def _render_saved_runs(save_callback) -> None:
    saved = list_saved_records()
    with st.container(border=True):
        st.markdown("**Saved runs (use these if the queue is slow during the demo)**")
        if not saved:
            st.caption("No saved runs yet. Every submitted job is stored in the `saved_runs/` folder.")
            return
        for idx, (path, rec) in enumerate(saved[:12]):
            cfg = RunConfig.from_dict(rec["cfg"])
            done = rec.get("result") is not None
            c1, c2 = st.columns([6, 1.4])
            eve = cfg.attack_model or NO_EVE
            c1.markdown(
                f"{_status_pill('DONE' if done else 'PENDING')} `{rec['submitted_at']}` | "
                f"{rec['backend_label']} | {cfg.state_label} | {eve} | {cfg.shots} shots",
                unsafe_allow_html=True,
            )
            if done:
                if c2.button("Load", key=f"load_saved_{idx}", width="stretch"):
                    st.session_state.hw_record = rec
                    st.session_state.hw_job = None
                    st.session_state.hw_sim_cfg = rec["cfg"]
                    _save_to_history(rec, save_callback)
                    st.rerun()
            else:
                service = st.session_state.get("hw_service")
                if c2.button("Fetch", key=f"fetch_saved_{idx}", width="stretch", disabled=service is None,
                             help="Retrieve this job's results from IBM (needs the .env key)."):
                    try:
                        job = service.job(rec["job_id"])
                        status = _finish_if_done(job, rec, save_callback)
                        if rec.get("result") is not None:
                            st.session_state.hw_record = rec
                            st.session_state.hw_job = None
                            st.session_state.hw_sim_cfg = rec["cfg"]
                        else:
                            st.session_state.hw_record = rec
                            st.session_state.hw_job = job
                            st.info(f"Job is {status}.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not fetch job: {exc}")


# --------------------------------------------------------------------------- #
# Step 5: comparison
# --------------------------------------------------------------------------- #
def _fmt_ci(res: dict) -> str:
    lo, hi = res["group_d"]["confidence_interval_95"]
    return f"[{lo:.3f}, {hi:.3f}]"


def _build_table(results: dict[str, dict]) -> pd.DataFrame:
    rows = {
        "Teleportation fidelity": lambda r: f"{r['group_a']['teleportation_fidelity']:.4f}",
        "95% CI (fidelity)": _fmt_ci,
        "Reconstruction error": lambda r: f"{r['group_a']['reconstruction_error']:.4f}",
        "Bell-state fidelity": lambda r: f"{r['group_b']['bell_state_fidelity']:.4f}",
        "CHSH value S": lambda r: f"{r['group_b']['chsh_value']:.4f}",
        "Bell inequality (S > 2)": lambda r: "Violated" if r["group_b"]["chsh_value"] > 2.0 else "Not violated",
        "Attack detection rate (S < 2)": lambda r: f"{r['group_c']['attack_detection_rate']:.2f}",
        "False-positive rate": lambda r: f"{r['group_c']['false_positive_rate']:.2f}",
        "<X> / <Y> / <Z> of Bob": lambda r: " / ".join(
            f"{r['analytics']['bloch_expectations'][k]:+.3f}" for k in "XYZ"
        ),
        "Circuits / total shots": lambda r: f"{r['group_d']['num_circuits']} / {r['group_d']['total_shots']:,}",
        "Compiled depth (max)": lambda r: str(r["group_d"].get("compiled_max_depth", "-")),
        "Compiled 2-qubit gates (max)": lambda r: str(r["group_d"].get("compiled_max_two_qubit_gates", "-")),
        "Wall time (s)": lambda r: f"{r['group_d']['execution_time_sec']:.1f}",
    }
    data = {metric: [fn(res) for res in results.values()] for metric, fn in rows.items()}
    df = pd.DataFrame(data, index=list(results.keys())).T
    if LABEL_REAL in results and results[LABEL_REAL]["group_d"].get("qpu_seconds") is not None:
        df.loc["QPU time billed (s)"] = ["-"] * (len(df.columns) - 1) + [
            f"{results[LABEL_REAL]['group_d']['qpu_seconds']:.1f}"
        ]
    return df


def _layout(fig: go.Figure, title: str, height: int = 340) -> None:
    fig.update_layout(
        title=title, template="plotly_white", height=height,
        font=dict(family="Inter, sans-serif", size=12),
        margin=dict(l=45, r=20, t=50, b=45), legend=dict(orientation="h", y=-0.2),
    )


def _gap_analysis(results: dict[str, dict]) -> list[str]:
    notes: list[str] = []
    ideal = results.get(LABEL_AER)
    fake = results.get(LABEL_FAKE)
    f_i = ideal["group_a"]["teleportation_fidelity"] if ideal else None
    f_f = fake["group_a"]["teleportation_fidelity"] if fake else None
    if ideal and fake:
        s_i, s_f = ideal["group_b"]["chsh_value"], fake["group_b"]["chsh_value"]
        notes.append(
            f"Ideal simulator: fidelity {f_i:.3f}, CHSH S = {s_i:.3f} (theory maximum 2.828). "
            f"Adding the FakeManilaV2 noise model lowers these to {f_f:.3f} and {s_f:.3f}."
        )
    elif ideal:
        notes.append(f"Ideal simulator: fidelity {f_i:.3f}, CHSH S = {ideal['group_b']['chsh_value']:.3f} "
                     "(theory maximum 2.828).")
    elif fake:
        notes.append(f"FakeManilaV2 noise model: fidelity {f_f:.3f}, CHSH S = {fake['group_b']['chsh_value']:.3f}.")
    real = results.get(LABEL_REAL)
    if real is None:
        notes.append("Submit a job in Step 2 (or load a saved run) to add the real-device column.")
        return notes
    f_r, s_r = real["group_a"]["teleportation_fidelity"], real["group_b"]["chsh_value"]
    notes.append(
        f"Real quantum computer ({real['group_d']['backend'].replace('IBM Quantum: ', '')}): "
        f"fidelity {f_r:.3f}" + (f" (loss of {f_i - f_r:.3f} vs ideal)" if f_i is not None else "")
        + f" and CHSH S = {s_r:.3f}."
    )
    if s_r > 2.0:
        notes.append("Entanglement survives on the real device: S is still above the classical bound of 2.0.")
    else:
        notes.append("On the real device S fell to or below 2.0: hardware noise alone has destroyed the Bell violation.")
    gap = (f_f - f_r) if f_f is not None else None
    if gap is None:
        pass
    elif abs(gap) < 0.03:
        notes.append("The FakeManilaV2 noise model predicted the real-device fidelity closely (within 0.03).")
    elif gap > 0:
        notes.append(f"The real device did worse than the FakeManilaV2 model predicted by {gap:.3f} fidelity "
                     "(different chip, calibration drift, and routing overhead are typical causes).")
    else:
        notes.append(f"The real device did better than the FakeManilaV2 model predicted by {-gap:.3f} fidelity "
                     "(newer processors have lower error rates than the older 5-qubit Manila chip).")
    gates = real["group_d"].get("compiled_max_two_qubit_gates")
    if gates:
        notes.append(f"After compilation the longest circuit uses {gates} two-qubit gates; "
                     "each one adds error, which is the main reason hardware fidelity is lower.")
    if real["group_c"]["false_positive_rate"] > 0:
        notes.append("False-positive rate > 0 on hardware: device noise alone sometimes pushes a sub-batch "
                     "below S = 2, so the fixed S < 2 rule is less reliable than in simulation.")
    return notes


def _render_comparison(cfg_for_sims: RunConfig) -> None:
    record = st.session_state.get("hw_record")
    real_result = record.get("result") if record else None
    sim_cfg = RunConfig.from_dict(record["cfg"]) if (record and real_result) else cfg_for_sims

    st.markdown('<div class="section-title">Step 4. Simulator vs Real Device</div>', unsafe_allow_html=True)
    cfg_json = json.dumps(sim_cfg.to_dict())
    results = {}
    if st.session_state.get("hw_use_aer", True) or st.session_state.get("hw_use_fake", True):
        with st.spinner("Preparing simulator results..."):
            if st.session_state.get("hw_use_aer", True):
                results[LABEL_AER] = _run_sim_cached(cfg_json, "aer")
            if st.session_state.get("hw_use_fake", True):
                results[LABEL_FAKE] = _run_sim_cached(cfg_json, "fake")
    if real_result is not None:
        results[LABEL_REAL] = real_result
        cfg = sim_cfg
        eve = cfg.attack_model if cfg.eve_active else NO_EVE
        st.caption(f"Comparing for: input {cfg.state_label} | Eve: {eve} | {cfg.shots} shots per circuit | "
                   f"real device: {record['backend_label']}")
    else:
        st.caption("Real-device column appears here once a job finishes.")
    if not results:
        st.info("Tick at least one simulator in Step 2, or submit / load a real-device run.")
        return

    names = list(results.keys())
    colors = [COLORS[n] for n in names]

    with st.container(border=True):
        st.dataframe(_build_table(results), width="stretch")

    g1, g2 = st.columns(2, gap="medium")
    with g1:
        with st.container(border=True):
            fig = go.Figure()
            for n in names:
                fig.add_trace(go.Bar(
                    name=n, x=["Teleportation fidelity", "Bell-state fidelity"],
                    y=[results[n]["group_a"]["teleportation_fidelity"], results[n]["group_b"]["bell_state_fidelity"]],
                    marker_color=COLORS[n],
                    text=[f"{results[n]['group_a']['teleportation_fidelity']:.3f}",
                          f"{results[n]['group_b']['bell_state_fidelity']:.3f}"],
                    textposition="auto",
                ))
            fig.update_layout(barmode="group", yaxis_range=[0, 1.08], yaxis_title="Fidelity")
            _layout(fig, "Fidelity: ideal vs device-noise model vs real hardware")
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with g2:
        with st.container(border=True):
            fig = go.Figure()
            for n in names:
                sb = results[n]["analytics"]["subbatch_chsh"]
                fig.add_trace(go.Bar(
                    x=[n], y=[results[n]["group_b"]["chsh_value"]], marker_color=COLORS[n],
                    error_y=dict(type="data", array=[float(np.std(sb, ddof=1))]),
                    text=[f"{results[n]['group_b']['chsh_value']:.3f}"], textposition="auto",
                    name=n, showlegend=False,
                ))
            fig.add_hline(y=2.0, line_dash="dash", line_color="#0F172A", annotation_text="Classical bound 2.0")
            fig.add_hline(y=2 * math.sqrt(2), line_dash="dot", line_color="#059669",
                          annotation_text="Quantum maximum 2.828", annotation_position="bottom right")
            fig.update_layout(yaxis_range=[0, 3.2], yaxis_title="CHSH value S")
            _layout(fig, "CHSH value S (error bars = std-dev of 20 sub-batches)")
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    with st.container(border=True):
        fig = go.Figure()
        for n in names:
            fig.add_trace(go.Box(y=results[n]["analytics"]["subbatch_fidelities"], name=n,
                                 marker_color=COLORS[n], boxpoints="all", jitter=0.4, pointpos=0))
        fig.update_layout(yaxis_title="Fidelity per sub-batch", showlegend=False)
        _layout(fig, "Spread of teleportation fidelity across the 20 sub-batches", height=320)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    with st.container(border=True):
        st.markdown("**What the comparison shows**")
        for note in _gap_analysis(results):
            st.markdown(f"- {note}")

    csv = _build_table(results).to_csv().encode("utf-8")
    st.download_button("Download comparison table (CSV)", csv, "q_trust_sim_vs_real.csv", "text/csv")


# --------------------------------------------------------------------------- #
# Page entry point
# --------------------------------------------------------------------------- #
def render_hardware_page(save_callback) -> None:
    st.markdown(
        """
        <div class="page-banner">
            <h1>Simulator vs Real Quantum Device</h1>
            <p>Run the same teleportation + Bell/CHSH experiment on an ideal simulator, a device-noise
            simulator and a real IBM quantum computer, then compare the three.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(
        "On the real device nothing is injected: all noise is the hardware's own. Teleportation uses "
        "deferred measurement (no mid-circuit measurement) and Eve is built from ordinary gates on an "
        "ancilla qubit, so the exact same circuits run on every backend."
    )

    _render_connection()
    cfg = _render_setup()
    _render_run_buttons(cfg, save_callback)
    _render_job_monitor(save_callback)
    _render_saved_runs(save_callback)
    _render_comparison(cfg)
