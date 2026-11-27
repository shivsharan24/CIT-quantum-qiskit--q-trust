"""Session-isolated experiment history CRUD operations."""

import streamlit as st
from database.supabase_client import get_supabase_client

TABLE_NAME = "experiments"


def is_database_connected() -> bool:
    """Return True when Supabase credentials are configured and client is initialized."""
    return get_supabase_client() is not None


def save_experiment(session_id: str, record: dict) -> None:
    """Save an experiment record scoped to the current session_id."""
    client = get_supabase_client()
    if client is None:
        st.session_state.local_history.insert(0, record)
        return

    row = {
        "id": record["id"],
        "session_id": session_id,
        "label": record["label"],
        "payload": record["data"],
    }
    client.table(TABLE_NAME).insert(row).execute()


def list_experiments(session_id: str) -> list[dict]:
    """Fetch experiments belonging strictly to session_id, newest first."""
    client = get_supabase_client()
    if client is None:
        return list(st.session_state.local_history)

    resp = (
        client.table(TABLE_NAME)
        .select("id, label, payload")
        .eq("session_id", session_id)
        .order("created_at", desc=True)
        .execute()
    )
    return [{"id": r["id"], "label": r["label"], "data": r["payload"]} for r in (resp.data or [])]


def delete_experiment(session_id: str, record_id: str) -> None:
    """Delete an experiment only if both id and session_id match (server-side ownership check)."""
    client = get_supabase_client()
    if client is None:
        st.session_state.local_history = [
            item for item in st.session_state.local_history if item["id"] != record_id
        ]
        return

    (
        client.table(TABLE_NAME)
        .delete()
        .eq("id", record_id)
        .eq("session_id", session_id)
        .execute()
    )