"""Main Streamlit entry point for Q-TRUST."""

import uuid
import streamlit as st
from config.settings import PROJECT_NAME, SHORT_NAME
from database.history_repo import (
    delete_experiment,
    is_database_connected,
    list_experiments,
    save_experiment,
)
from ui.analytics_page import render_analytics_page
from ui.experiment_lab import render_experiment_lab
from ui.results_page import render_results_page
from ui.styles import inject_custom_css


def init_session_state() -> None:
    """Initialize per-browser-session state variables."""
    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())
    if "selected_page" not in st.session_state:
        st.session_state.selected_page = "Experiment Lab"
    if "active_experiment" not in st.session_state:
        st.session_state.active_experiment = None
    if "local_history" not in st.session_state:
        st.session_state.local_history = []


def render_sidebar() -> str:
    """Render branded sidebar navigation for the three approved pages."""
    st.sidebar.markdown(
        f"""
        <div class="qtrust-brand">
            <h2>{SHORT_NAME}</h2>
            <p>{PROJECT_NAME}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    pages = ["Experiment Lab", "Results", "Graphs & Analytics"]
    current_index = pages.index(st.session_state.selected_page)
    choice = st.sidebar.radio("Navigation", pages, index=current_index)
    st.session_state.selected_page = choice

    st.sidebar.divider()
    if is_database_connected():
        st.sidebar.markdown('<span class="pill pill-green">Supabase Connected</span>', unsafe_allow_html=True)
    else:
        st.sidebar.markdown('<span class="pill pill-amber">In-Session Fallback</span>', unsafe_allow_html=True)

    st.sidebar.caption("Educational simulator — fake backends model device noise in software.")
    return choice


def main() -> None:
    st.set_page_config(page_title=f"{SHORT_NAME} | {PROJECT_NAME}", layout="wide")
    inject_custom_css()
    init_session_state()

    page = render_sidebar()
    session_id = st.session_state.session_id

    if page == "Experiment Lab":
        render_experiment_lab(save_callback=lambda rec: save_experiment(session_id, rec))
    elif page == "Results":
        history = list_experiments(session_id)
        render_results_page(
            history=history,
            delete_callback=lambda rec_id: delete_experiment(session_id, rec_id),
        )
    elif page == "Graphs & Analytics":
        history = list_experiments(session_id)
        render_analytics_page(history=history)


if __name__ == "__main__":
    main()