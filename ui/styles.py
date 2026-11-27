"""Custom CSS styling for Q-TRUST hackathon-grade light-theme UI."""

import streamlit as st


def inject_custom_css() -> None:
    """Inject modern typography, card shadows, pill badges, and clean app chrome."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }
        .stApp {
            background-color: #F4F7FB;
        }
        .block-container {
            padding-top: 1.2rem;
            padding-bottom: 2.5rem;
            max-width: 1380px;
        }

        /* Hide default Streamlit footer for cleaner product feel */
        footer {visibility: hidden;}

        /* Sidebar */
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #E2E8F0;
        }
        .qtrust-brand {
            padding: 0.9rem 1rem;
            border-radius: 12px;
            background: linear-gradient(135deg, #1E40AF 0%, #0F172A 100%);
            color: #FFFFFF;
            margin-bottom: 1.1rem;
            box-shadow: 0 4px 12px rgba(30, 64, 175, 0.18);
        }
        .qtrust-brand h2 {
            margin: 0;
            font-size: 1.3rem;
            font-weight: 700;
            letter-spacing: 0.05em;
            color: #FFFFFF;
        }
        .qtrust-brand p {
            margin: 0.25rem 0 0 0;
            font-size: 0.76rem;
            color: #BFDBFE;
        }

        /* Hero Page Banner */
        .page-banner {
            background: linear-gradient(90deg, #FFFFFF 0%, #F8FAFC 100%);
            border: 1px solid #E2E8F0;
            border-left: 5px solid #1D4ED8;
            border-radius: 12px;
            padding: 1.05rem 1.35rem;
            margin-bottom: 1.25rem;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
        }
        .page-banner h1 {
            margin: 0;
            font-size: 1.55rem;
            font-weight: 700;
            color: #0F172A;
            letter-spacing: -0.01em;
        }
        .page-banner p {
            margin: 0.25rem 0 0 0;
            font-size: 0.88rem;
            color: #475569;
        }

        /* Bordered Streamlit containers */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #FFFFFF;
            border-radius: 12px !important;
            border: 1px solid #E2E8F0 !important;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
        }

        /* KPI Cards with top accent bar */
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 3px solid #1D4ED8;
            border-radius: 10px;
            padding: 0.85rem 1rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
            height: 100%;
        }
        .kpi-accent-indigo { border-top-color: #4F46E5; }
        .kpi-accent-emerald { border-top-color: #059669; }
        .kpi-accent-rose { border-top-color: #DC2626; }
        .kpi-accent-slate { border-top-color: #475569; }

        .kpi-label {
            font-size: 0.72rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748B;
            margin-bottom: 0.35rem;
        }
        .kpi-value {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1.32rem;
            font-weight: 600;
            color: #0F172A;
            font-variant-numeric: tabular-nums;
            line-height: 1.25;
            word-break: break-word;
        }
        .kpi-value-sm {
            font-size: 0.98rem;
            font-weight: 600;
            color: #0F172A;
            line-height: 1.35;
            word-break: break-word;
        }

        /* Status Pills */
        .pill {
            display: inline-block;
            padding: 0.22rem 0.65rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 600;
            margin-right: 0.35rem;
        }
        .pill-blue { background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; }
        .pill-green { background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; }
        .pill-amber { background: #FFFBEB; color: #B45309; border: 1px solid #FDE68A; }
        .pill-red { background: #FEF2F2; color: #B91C1C; border: 1px solid #FECACA; }
        .pill-slate { background: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; }

        /* Section headers */
        .section-title {
            font-size: 1.02rem;
            font-weight: 700;
            color: #0F172A;
            margin: 1.25rem 0 0.65rem 0;
            padding-bottom: 0.35rem;
            border-bottom: 2px solid #E2E8F0;
            letter-spacing: -0.01em;
        }

        /* Primary Button Polish */
        button[kind="primary"] {
            border-radius: 8px !important;
            font-weight: 600 !important;
            box-shadow: 0 2px 6px rgba(29, 78, 216, 0.22) !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )