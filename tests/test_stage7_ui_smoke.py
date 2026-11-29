"""Stage 7: headless UI smoke tests (Streamlit AppTest) for every page and both run types."""

import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from quantum.ibm_runtime import BackendInfo, make_local_backend

HW_PAGE = "Simulator vs Real Device"
APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


class _StubService:
    """Stands in for QiskitRuntimeService; the 'real' device is a local fake chip."""

    def least_busy(self, **kwargs):
        return make_local_backend("fake")

    def backend(self, name):
        return make_local_backend("fake")


def _app(page: str, connected: bool = False) -> AppTest:
    at = AppTest.from_file(APP_PATH, default_timeout=240)
    at.session_state["selected_page"] = page
    if connected:
        at.session_state["hw_service"] = _StubService()
        at.session_state["hw_infos"] = [BackendInfo("fake_manila", 5, 0)]
    return at.run()


def _button(at: AppTest, prefix: str):
    return next(b for b in at.button if b.label.startswith(prefix))


@pytest.fixture(autouse=True)
def _isolated_saved_runs(tmp_path, monkeypatch):
    """Never write test runs into the real saved_runs/ folder."""
    import simulation.hardware_runner as hr
    import ui.hardware_page as hp

    monkeypatch.setattr(hr, "SAVED_RUNS_DIR", tmp_path)
    # the directory is a default argument, so patch the defaults (monkeypatch restores them)
    monkeypatch.setattr(hr.save_record, "__defaults__", (tmp_path,))
    monkeypatch.setattr(hr.list_saved_records, "__defaults__", (tmp_path,))
    assert hp.save_record is hr.save_record and hp.list_saved_records is hr.list_saved_records


def test_every_page_renders_without_exceptions() -> None:
    for page in ("Experiment Lab", HW_PAGE, "Results", "Graphs & Analytics"):
        assert not _app(page).exception, page


def test_missing_key_shows_clear_message_and_blocks_submit() -> None:
    at = _app(HW_PAGE)
    assert _button(at, "Submit").disabled
    assert any("No IBM Quantum API key" in e.value for e in at.error)
    assert not at.exception


def test_simulator_comparison_without_hardware() -> None:
    at = _app(HW_PAGE)  # simulators run automatically, no button needed
    assert not at.exception
    assert list(at.dataframe[0].value.columns) == [
        "Aer (ideal simulator)", "FakeManilaV2 (device-noise simulator)",
    ]


def test_full_hardware_flow_then_results_and_analytics() -> None:
    at = _app(HW_PAGE, connected=True)
    _button(at, "Submit").click().run()
    for _ in range(15):
        if at.session_state["hw_record"].get("result"):
            break
        time.sleep(1)
        at.run()
    record = at.session_state["hw_record"]
    assert record["result"] is not None and record["job_id"]
    assert not at.exception
    assert "Real IBM quantum computer" in at.dataframe[0].value.columns
    assert len(at.session_state["local_history"]) == 1

    at.sidebar.radio[0].set_value("Results").run()
    assert not at.exception
    at.sidebar.radio[0].set_value("Graphs & Analytics").run()
    at.selectbox[0].select(0).run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 3


def test_classic_experiment_lab_still_works_and_graphs_render() -> None:
    at = _app("Experiment Lab")
    at.number_input[0].set_value(100)
    _button(at, "Run Experiment").click().run()
    assert not at.exception
    at.sidebar.radio[0].set_value("Graphs & Analytics").run()
    at.selectbox[0].select(0).run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 4


@pytest.fixture(autouse=True)
def _isolated_credentials(monkeypatch):
    """Tests must not depend on (or write to) the developer's real .env / IBM / Supabase accounts.

    Without this, a real IBM key in .env auto-connects the page and a real Supabase key sends
    test runs to the live database instead of ``local_history``.
    """
    import dotenv
    from quantum.ibm_runtime import IBM_INSTANCE_ALIASES, IBM_TOKEN_ALIASES
    from database.supabase_client import get_supabase_client

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)  # do not re-read .env
    for name in (*IBM_TOKEN_ALIASES, *IBM_INSTANCE_ALIASES, "SUPABASE_URL", "SUPABASE_KEY"):
        monkeypatch.delenv(name, raising=False)
    get_supabase_client.clear()  # drop any client cached by an earlier test
    yield
    get_supabase_client.clear()
