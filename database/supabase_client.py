"""Server-side Supabase client loader (reads .env locally or st.secrets in cloud)."""

import os
from typing import Optional
from dotenv import load_dotenv
import streamlit as st
from supabase import Client, create_client

load_dotenv()


def _get_secret(key: str) -> Optional[str]:
    """Read secret from environment variables first, then Streamlit secrets."""
    val = os.getenv(key)
    if val:
        return val
    try:
        return st.secrets.get(key)
    except Exception:
        return None


@st.cache_resource(show_spinner=False)
def get_supabase_client() -> Optional[Client]:
    """Return a cached server-side Supabase client, or None if not configured."""
    url = _get_secret("SUPABASE_URL")
    key = _get_secret("SUPABASE_KEY")
    if not url or not key:
        return None
    return create_client(url, key)