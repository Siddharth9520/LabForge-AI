"""
app.py — LabForge AI  v2.0
Enterprise IBM watsonx / Carbon Design-inspired SaaS dashboard.

Navigation pages:
  • Dashboard    — hero, KPI cards, quick-action cards
  • AI Assistant — professional chat interface
  • About        — architecture, tech stack, project info, resources
  • Help         — help center, FAQ, prompts, shortcuts, config

Run:
    streamlit run app.py
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import streamlit as st

from api import OrchestrateAPIError, OrchestrateTimeoutError, chat
from config import APP_SETTINGS, get_orchestrate_settings
from utils import (
    QUICK_PROMPTS,
    SESSION_PAGE,
    SESSION_THEME,
    add_message,
    build_api_history,
    export_chat_as_markdown,
    export_chat_as_text,
    generate_pdf_bytes,
    get_messages,
    get_thread_id,
    init_session,
    prepare_assistant_content,
    reset_conversation,
    sanitise_markdown,
    truncate,
)

logger = logging.getLogger("labforge.app")

st.set_page_config(
    page_title=APP_SETTINGS.app_name,
    page_icon=APP_SETTINGS.page_icon,
    layout=APP_SETTINGS.layout,
    initial_sidebar_state="expanded",
    menu_items={
        "Get Help": None,
        "Report a bug": None,
        "About": f"**{APP_SETTINGS.app_name}** v{APP_SETTINGS.version} — {APP_SETTINGS.problem_statement}",
    },
)

_LAST_SENT_KEY = "_last_sent_message"

_PAGE_KEYS = {
    "Dashboard":    "Dashboard",
    "AI Assistant": "AI Assistant",
    "About":        "About",
    "Help":         "Help",
}


# ─────────────────────────────────────────────────────────────────────────────
# CSS / THEME
# ─────────────────────────────────────────────────────────────────────────────

def _load_css() -> None:
    # Load IBM Plex Sans via <link> (not @import which Streamlit strips)
    st.markdown(
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans'
        ':wght@300;400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">',
        unsafe_allow_html=True,
    )
    css_path = Path(__file__).parent / "assets" / "css" / "style.css"
    if css_path.exists():
        with css_path.open(encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

    # Page-fade-in animation on every navigation
    st.markdown("""
    <style>
    @keyframes pageFadeIn {
      from { opacity: 0; transform: translateY(6px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    .block-container { animation: pageFadeIn 0.28s ease-out both; }
    </style>
    """, unsafe_allow_html=True)


def _inject_theme_css(theme: str) -> None:
    if theme == "dark":
        st.markdown("""<style>
        :root {
            --bg-app:         #0B1120;
            --bg-surface:     #111827;
            --bg-card:        #111827;
            --bg-card-hover:  #1A2744;
            --bg-sidebar:     #0D1526;
            --bg-input:       #1A2744;
            --bg-user-msg:    #1A2744;
            --bg-code:        #060D1E;
            --text-primary:   #F0F4FF;
            --text-secondary: #94A3B8;
            --text-muted:     #64748B;
            --text-placeholder: #4B5563;
            --border:         #1E2D4A;
            --border-subtle:  #152038;
            --border-input:   #2A3F5F;
            --accent:         #4D8EFF;
            --accent-hover:   #1A5CFF;
            --accent-2:       #9D66FF;
            --accent-green:   #22C55E;
            --accent-red:     #F87171;
            --accent-grad:    linear-gradient(135deg, #2563EB 0%, #1E40AF 100%);
            --accent-grad-soft: linear-gradient(135deg, rgba(37,99,235,0.14) 0%, rgba(30,64,175,0.10) 100%);
            --hero-grad:      linear-gradient(135deg, #0B1120 0%, #0f1f3d 50%, #1a0a2e 100%);
            --shadow-xs:      0 1px 3px rgba(0,0,0,0.5);
            --shadow-sm:      0 2px 8px rgba(0,0,0,0.55);
            --shadow-md:      0 4px 24px rgba(0,0,0,0.65);
            --shadow-lg:      0 8px 40px rgba(0,0,0,0.75);
            --glow-blue:      0 0 24px rgba(37,99,235,0.35);

            /* Override Streamlit's native theme properties */
            --st-background-color: #0B1120;
            --st-secondary-background-color: #111827;
            --st-text-color: #F0F4FF;
            --st-primary-color: #4D8EFF;
            --st-border-color: #1E2D4A;
            --st-widget-border-color: #2A3F5F;
            --st-code-background-color: #060D1E;
            --st-code-text-color: #F0F4FF;
        }
        .stApp                { background-color: #0B1120 !important; }
        [data-testid="stSidebar"] { background-color: #0D1526 !important; }
        .topnav               { background: #111827 !important; border-bottom-color: #1E2D4A !important; }
        /* Dark mode code blocks */
        .msg-md-content pre, .content-page pre { border-color: #1E2D4A !important; background: #060D1E !important; }
        .msg-md-content :not(pre) > code, .content-page :not(pre) > code {
            background: #1A2744 !important; color: #7CB9FF !important; border-color: #1E2D4A !important;
        }
        /* Dark scrollbar */
        ::-webkit-scrollbar-thumb { background: #2A3F5F; }
        ::-webkit-scrollbar-thumb:hover { background: #3B5A8A; }
        /* Dark table rows */
        .msg-md-content tbody tr:nth-child(even), .content-page tbody tr:nth-child(even) { background: #152038 !important; }
        .msg-md-content tbody tr:nth-child(odd),  .content-page tbody tr:nth-child(odd)  { background: #111827 !important; }
        /* Dark input focus */
        .chat-input-area .stTextArea textarea:focus { box-shadow: 0 0 0 3px rgba(77,142,255,0.2) !important; }
        /* Dark hero gradient text */
        .hero-title-grad { background: linear-gradient(135deg, #4D8EFF 0%, #9D66FF 100%);
            -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; }
        </style>""", unsafe_allow_html=True)

        # Set data-theme attribute so CSS :root selectors and body selectors work
        st.markdown("""<script>
        document.documentElement.setAttribute('data-theme','dark');
        document.body.setAttribute('data-theme','dark');
        </script>""", unsafe_allow_html=True)
    else:
        st.markdown("""<style>
        :root {
            --bg-app:         #F8FAFC;
            --bg-surface:     #FFFFFF;
            --bg-card:        #FFFFFF;
            --bg-card-hover:  #F1F5F9;
            --bg-sidebar:     #FAFBFD;
            --bg-input:       #FFFFFF;
            --bg-user-msg:    #EBF3FF;
            --bg-code:        #0F1729;
            --text-primary:   #0F172A;
            --text-secondary: #475569;
            --text-muted:     #64748B;
            --text-placeholder: #94A3B8;
            --border:         #E2E8F0;
            --border-subtle:  #F1F5F9;
            --border-input:   #CBD5E1;
            --accent:         #1A56DB;
            --accent-hover:   #1040B0;
            --accent-2:       #7C3AED;
            --accent-green:   #0F9D58;
            --accent-red:     #DA1E28;
            --accent-grad:    linear-gradient(135deg, #1A56DB 0%, #0F40A0 100%);
            --accent-grad-soft: linear-gradient(135deg, rgba(26,86,219,0.08) 0%, rgba(15,64,160,0.05) 100%);
            --hero-grad:      linear-gradient(135deg, #EBF3FF 0%, #F0ECFF 60%, #E8F4FF 100%);
            --shadow-xs:      0 1px 2px rgba(15,23,42,0.05);
            --shadow-sm:      0 1px 4px rgba(15,23,42,0.07), 0 1px 2px rgba(15,23,42,0.04);
            --shadow-md:      0 4px 16px rgba(15,23,42,0.09), 0 2px 6px rgba(15,23,42,0.05);
            --shadow-lg:      0 8px 32px rgba(15,23,42,0.11), 0 4px 12px rgba(15,23,42,0.07);

            /* Override Streamlit's native theme properties */
            --st-background-color: #F8FAFC;
            --st-secondary-background-color: #FFFFFF;
            --st-text-color: #0F172A;
            --st-primary-color: #1A56DB;
            --st-border-color: #E2E8F0;
            --st-widget-border-color: #CBD5E1;
            --st-code-background-color: #F1F5F9;
            --st-code-text-color: #0F172A;
        }
        .stApp { background-color: #F8FAFC !important; }
        </style>""", unsafe_allow_html=True)

        st.markdown("""<script>
        document.documentElement.setAttribute('data-theme','light');
        document.body.setAttribute('data-theme','light');
        </script>""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────

def _render_sidebar() -> None:
    current_page = st.session_state.get(SESSION_PAGE, "AI Assistant")

    with st.sidebar:
        st.markdown("""
        <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 30px;">
            <div style="font-size: 32px;">🔬</div>
            <div>
                <div style="font-weight: bold; font-size: 18px; color: var(--text-primary);">LabForge AI</div>
                <div style="font-size: 12px; opacity: 0.7; color: var(--text-secondary);">AI Lab Manual Generator</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        st.caption("**NAVIGATION**")

        nav_items = [
            ("AI Assistant", "💬 Chat"),
            ("About", "📖 About"),
            ("Help", "❓ Help"),
            ("Contact", "📬 Contact")
        ]

        for page_name, label in nav_items:
            btn_type = "primary" if current_page == page_name else "secondary"
            if st.button(label, key=f"sb_{page_name.lower().replace(' ', '_')}", use_container_width=True, type=btn_type):
                st.session_state[SESSION_PAGE] = page_name
                st.rerun()

        st.markdown("<br><br>", unsafe_allow_html=True)
        st.caption("**ABOUT**")
        st.markdown("""
        <div style="font-size: 14px; color: var(--text-secondary);">
        LabForge AI generates curriculum-aligned <b>Engineering Mechanics</b> lab manuals, viva 
        questions, and observation tables — powered by <b>IBM watsonx Orchestrate</b> with RAG.
        </div>
        """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# TOP NAVBAR
# ─────────────────────────────────────────────────────────────────────────────

def _render_topnav(page_title: str) -> None:
    current_theme = st.session_state.get(SESSION_THEME, "light")
    theme_icon = ":material/light_mode:" if current_theme == "dark" else ":material/dark_mode:"

    with st.container(key="topnav_container"):
        col_left, col_right = st.columns([1, 1], vertical_alignment="center")

        with col_left:
            st.markdown(
                f'<div class="topnav-left">'
                f'<span class="topnav-breadcrumb">LabForge AI</span>'
                f'<span class="topnav-chevron" style="margin:0 4px;opacity:0.4;">/</span>'
                f'<span class="topnav-page">{page_title}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

        with col_right:
            # Use columns inside right col for right-alignment of controls
            _pad, _c_notif, _c_theme, _c_user = st.columns([6, 1, 1, 1])

            with _c_notif:
                # Notifications popover
                with st.popover("", icon=":material/notifications:", help="Notifications", key="notif_popover"):
                    st.markdown("""
                    <div style="min-width:240px;">
                        <div class="dropdown-header">Notifications</div>
                        <div class="notif-item">
                            <span class="notif-dot"></span>
                            <div class="notif-body">
                                <p class="notif-text">IBM Granite connected successfully</p>
                                <span class="notif-time">Just now</span>
                            </div>
                        </div>
                        <div class="notif-item">
                            <span class="notif-dot"></span>
                            <div class="notif-body">
                                <p class="notif-text">Knowledge base sync complete</p>
                                <span class="notif-time">2 mins ago</span>
                            </div>
                        </div>
                        <div class="notif-item">
                            <span class="notif-dot"></span>
                            <div class="notif-body">
                                <p class="notif-text">RAG pipeline ready</p>
                                <span class="notif-time">5 mins ago</span>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with _c_theme:
                # Theme Toggle button
                if st.button("", icon=theme_icon, key="theme_toggle", help="Toggle Theme"):
                    new_theme = "dark" if current_theme == "light" else "light"
                    st.session_state[SESSION_THEME] = new_theme
                    st.toast(f"Switched to {new_theme.capitalize()} Mode", icon="🌓")
                    st.rerun()

            with _c_user:
                # User avatar popover
                with st.popover("S", help="Account", key="user_popover"):
                    st.markdown("""
                    <div style="min-width:190px;">
                        <div class="dropdown-header">Student / Faculty</div>
                    </div>
                    """, unsafe_allow_html=True)
                    nav_col1, nav_col2 = st.columns(2)
                    with nav_col1:
                        if st.button("👤 Profile", key="dp_profile", use_container_width=True):
                            st.toast("Profile — coming soon", icon="👤")
                    with nav_col2:
                        if st.button("⚙️ Settings", key="dp_settings", use_container_width=True):
                            st.toast("Settings — coming soon", icon="⚙️")
                    if st.button("📄 Documentation", key="dp_docs", use_container_width=True):
                        st.session_state[SESSION_PAGE] = "Help"
                        st.rerun()
                    st.markdown('<div class="dropdown-divider"></div>', unsafe_allow_html=True)
                    if st.button("🚪 Sign Out", key="logout_btn", use_container_width=True):
                        st.toast("Session ended. Refresh to start over.", icon="🚪")



# ─────────────────────────────────────────────────────────────────────────────
# DASHBOARD PAGE
# ─────────────────────────────────────────────────────────────────────────────

def _render_dashboard() -> None:
    # ── Hero ─────────────────────────────────────────────────────────────────
    st.markdown("""
    <div class="hero-section">
        <div class="hero-left">
            <div class="hero-badge">
                <span class="hero-badge-dot"></span>
                IBM watsonx Orchestrate · PS-11
            </div>
            <h1 class="hero-title">
                AI Lab Manual &amp;<br>
                <span class="hero-title-grad">Experiment Generator</span>
            </h1>
            <p class="hero-subtitle">
                Generate curriculum-aligned Engineering Lab Manuals, Viva Questions,
                Observation Tables, Evaluation Rubrics, and Virtual Experiments using
                <strong>IBM Granite AI</strong> and Retrieval-Augmented Generation.
            </p>
            <div class="hero-actions">
                <span class="hero-btn-primary">⚗️ Generate Lab Manual</span>
                <span class="hero-btn-secondary">💬 Start Chat</span>
            </div>
            <div class="hero-stats-row">
                <div class="hero-stat">
                    <span class="hero-stat-val">250+</span>
                    <span class="hero-stat-label">Documents</span>
                </div>
                <div class="hero-stat-sep"></div>
                <div class="hero-stat">
                    <span class="hero-stat-val">6</span>
                    <span class="hero-stat-label">Experiment Types</span>
                </div>
                <div class="hero-stat-sep"></div>
                <div class="hero-stat">
                    <span class="hero-stat-val">RAG</span>
                    <span class="hero-stat-label">Architecture</span>
                </div>
            </div>
        </div>
        <div class="hero-right">
            <div class="hero-illustration">
                <div class="hero-orbit hero-orbit-1"><div class="hero-orbit-dot"></div></div>
                <div class="hero-orbit hero-orbit-2"><div class="hero-orbit-dot"></div></div>
                <div class="hero-orbit hero-orbit-3"><div class="hero-orbit-dot"></div></div>
                <div class="hero-center-icon">
                    <svg width="56" height="56" viewBox="0 0 32 32" fill="none">
                        <rect width="32" height="32" rx="10" fill="url(#heroGrad)"/>
                        <path d="M8 16a8 8 0 018-8v4a4 4 0 00-4 4H8zm16 0a8 8 0 01-8 8v-4a4 4 0 004-4h4zm-8-8a8 8 0 018 8h-4a4 4 0 00-4-4V8zm0 16a8 8 0 01-8-8h4a4 4 0 004 4v4z" fill="white" opacity="0.9"/>
                        <circle cx="16" cy="16" r="3" fill="white"/>
                        <defs>
                            <linearGradient id="heroGrad" x1="0" y1="0" x2="32" y2="32">
                                <stop offset="0%" stop-color="#1D4ED8"/>
                                <stop offset="100%" stop-color="#7C3AED"/>
                            </linearGradient>
                        </defs>
                    </svg>
                </div>
                <div class="hero-float-chip hero-chip-1">IBM Granite</div>
                <div class="hero-float-chip hero-chip-2">RAG · KB</div>
                <div class="hero-float-chip hero-chip-3">PDF Export</div>
                <div class="hero-float-chip hero-chip-4">watsonx</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Functional hero CTA buttons
    _hc1, _hc2, _hc3 = st.columns([1, 1, 4])
    with _hc1:
        if st.button("⚗️ Generate Lab Manual", key="hero_lab_manual",
                     use_container_width=True, type="primary"):
            st.session_state[SESSION_PAGE] = "AI Assistant"
            st.session_state["_chat_text"] = (
                "Generate a complete lab manual for Engineering Mechanics experiment on "
                "verification of the parallelogram law of forces."
            )
            st.rerun()
    with _hc2:
        if st.button("💬 Start Chat", key="hero_chat", use_container_width=True):
            st.session_state[SESSION_PAGE] = "AI Assistant"
            st.rerun()
    # Negative margin so CTA buttons sit tight below hero section
    st.markdown("""<style>
    .st-key-hero_lab_manual, .st-key-hero_chat {
        margin-top: -6px !important;
    }
    </style>""", unsafe_allow_html=True)

    st.markdown('<div class="section-gap-lg"></div>', unsafe_allow_html=True)

    # ── KPI Metric Cards ─────────────────────────────────────────────────────
    st.markdown('<p class="section-eyebrow">Platform Overview</p>', unsafe_allow_html=True)
    st.markdown('<h2 class="section-title">Built on IBM Enterprise AI</h2>', unsafe_allow_html=True)
    st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)

    metrics = [
        ("#3B82F6",
         "M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z",
         "Knowledge Base", "250+ Documents",
         "Engineering Mechanics Lab PDFs indexed via watsonx embeddings"),
        ("#8B5CF6",
         "M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z",
         "IBM Granite", "LLM Ready",
         "Foundation model powering intelligent, context-aware responses"),
        ("#06B6D4",
         "M13 10V3L4 14h7v7l9-11h-7z",
         "AI Powered", "24/7 Assistant",
         "Always available for curriculum-aligned lab documentation"),
        ("#10B981",
         "M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z",
         "PDF Export", "PDF & Markdown",
         "Download any response as formatted PDF, Markdown, or plain text"),
    ]

    mc1, mc2, mc3, mc4 = st.columns(4)
    for col, (color, icon_path, title, value, desc) in zip([mc1, mc2, mc3, mc4], metrics):
        with col:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-icon-wrap" style="background:{color}18; border-color:{color}30;">
                    <svg viewBox="0 0 24 24" fill="none" stroke="{color}"
                         stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="{icon_path}"/>
                    </svg>
                </div>
                <div class="metric-value">{value}</div>
                <div class="metric-title">{title}</div>
                <div class="metric-desc">{desc}</div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown('<div class="section-gap-lg"></div>', unsafe_allow_html=True)

    # ── Quick Action Cards ────────────────────────────────────────────────────
    st.markdown('<p class="section-eyebrow">Quick Actions</p>', unsafe_allow_html=True)
    st.markdown('<h2 class="section-title">What would you like to generate?</h2>',
                unsafe_allow_html=True)
    st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)

    qa_data = [
        ("qa0", "#3B82F6",
         "M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z",
         "Generate Lab Manual",
         "Complete lab manuals with aim, apparatus, theory, procedure & results",
         QUICK_PROMPTS[0]["prompt"]),
        ("qa1", "#8B5CF6",
         "M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z",
         "Viva Questions",
         "Curated viva voce Q&A sets for oral examination preparation",
         QUICK_PROMPTS[1]["prompt"]),
        ("qa2", "#06B6D4",
         "M3 10h18M3 14h18m-9-4v8m-7 0h14a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z",
         "Observation Table",
         "Structured data-collection tables with measurement columns",
         QUICK_PROMPTS[2]["prompt"]),
        ("qa3", "#F59E0B",
         "M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z",
         "Safety Precautions",
         "Comprehensive safety guidelines for lab experiments",
         QUICK_PROMPTS[3]["prompt"]),
        ("qa4", "#10B981",
         "M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-3 7h3m-3 4h3m-6-4h.01M9 16h.01",
         "Evaluation Rubric",
         "Detailed scoring rubrics for lab assessment & grading",
         QUICK_PROMPTS[4]["prompt"]),
        ("qa5", "#EC4899",
         "M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17H4a2 2 0 01-2-2V5a2 2 0 012-2h16a2 2 0 012 2v10a2 2 0 01-2 2h-1m-3 3v-2a1 1 0 00-1-1H9a1 1 0 00-1 1v2m6 0H9",
         "Virtual Experiment",
         "Step-by-step digital simulation of physical lab experiments",
         QUICK_PROMPTS[5]["prompt"]),
    ]

    qa_r1 = st.columns(3)
    qa_r2 = st.columns(3)
    all_qa_cols = qa_r1 + qa_r2

    for col, (qid, color, icon_path, title, desc, prompt) in zip(all_qa_cols, qa_data):
        with col:
            st.markdown(f"""
            <div class="qa-card" style="--qa-color:{color};">
                <div class="qa-card-icon-wrap" style="background:{color}18; border-color:{color}30;">
                    <svg viewBox="0 0 24 24" fill="none" stroke="{color}"
                         stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="{icon_path}"/>
                    </svg>
                </div>
                <div class="qa-card-title">{title}</div>
                <div class="qa-card-desc">{desc}</div>
                <div class="qa-card-footer">
                    <span class="qa-card-cta">Generate</span>
                    <span class="qa-card-arrow">→</span>
                </div>
            </div>
            """, unsafe_allow_html=True)
            if st.button(f"→ {title}", key=f"dash_{qid}", use_container_width=True):
                st.session_state[SESSION_PAGE] = "AI Assistant"
                st.session_state["_chat_text"] = prompt
                st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# AI ASSISTANT PAGE
# ─────────────────────────────────────────────────────────────────────────────

def _render_chat_page() -> None:
    messages  = get_messages()
    thread_id = get_thread_id()
    # _chat_text is the single source of truth for the textarea value.
    # It is set by prefill buttons, file upload, recent prompts, etc.
    if "_chat_text" not in st.session_state:
        st.session_state["_chat_text"] = ""

    # Show/hide file uploader panel
    if "_show_upload" not in st.session_state:
        st.session_state["_show_upload"] = False

    left_col, right_col = st.columns([1, 2.6])

    # ── Left Panel ────────────────────────────────────────────────────────────
    with left_col:
        # AI identity card
        st.markdown("""
        <div class="chat-left-panel">
            <div class="ai-card">
                <div class="ai-card-header">
                    <div class="ai-card-avatar">
                        <svg width="24" height="24" viewBox="0 0 32 32" fill="none">
                            <rect width="32" height="32" rx="8" fill="url(#aiGrad)"/>
                            <path d="M8 16a8 8 0 018-8v4a4 4 0 00-4 4H8zm16 0a8 8 0 01-8 8v-4a4 4 0 004-4h4zm-8-8a8 8 0 018 8h-4a4 4 0 00-4-4V8zm0 16a8 8 0 01-8-8h4a4 4 0 004 4v4z" fill="white" opacity="0.9"/>
                            <circle cx="16" cy="16" r="3" fill="white"/>
                            <defs>
                                <linearGradient id="aiGrad" x1="0" y1="0" x2="32" y2="32">
                                    <stop offset="0%" stop-color="#1D4ED8"/>
                                    <stop offset="100%" stop-color="#7C3AED"/>
                                </linearGradient>
                            </defs>
                        </svg>
                    </div>
                    <div>
                        <div class="ai-card-name">LabForge AI</div>
                        <div class="ai-card-status">
                            <span class="ai-status-dot"></span>Online
                        </div>
                    </div>
                </div>
                <div class="ai-card-desc">
                    Powered by IBM Granite via watsonx Orchestrate with Engineering Mechanics RAG knowledge base.
                </div>
                <div class="ai-capabilities">
                    <div class="ai-cap-item">⚗️ Lab Manuals</div>
                    <div class="ai-cap-item">❓ Viva Q&amp;A</div>
                    <div class="ai-cap-item">📊 Obs. Tables</div>
                    <div class="ai-cap-item">📄 PDF Export</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Quick templates
        st.markdown('<p class="chat-left-label">Quick Templates</p>', unsafe_allow_html=True)
        for idx, qp in enumerate(QUICK_PROMPTS):
            if st.button(f"  {qp['label']}", key=f"lp_qa_{idx}", use_container_width=True):
                _handle_send(qp["prompt"])
                st.rerun()

        # Recent prompts list
        recent_prompts = []
        for msg in reversed(messages):
            if msg["role"] == "user" and msg["content"] not in recent_prompts:
                recent_prompts.append(msg["content"])
                if len(recent_prompts) >= 4:
                     break

        if recent_prompts:
            st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)
            st.markdown('<p class="chat-left-label">Recent Prompts</p>', unsafe_allow_html=True)
            for idx, prompt_text in enumerate(recent_prompts):
                truncated_prompt = prompt_text[:28] + "..." if len(prompt_text) > 28 else prompt_text
                if st.button(f"🕒  {truncated_prompt}", key=f"lp_recent_{idx}", use_container_width=True):
                    st.session_state["_chat_text"] = prompt_text
                    st.rerun()

        st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)

        # Thread info
        st.markdown(
            f'<div class="chat-thread-info">🔗 Thread <code>{thread_id[:10]}…</code></div>',
            unsafe_allow_html=True,
        )

        if st.button("🗑️ Clear Conversation", key="chat_clear_lp", use_container_width=True):
            reset_conversation()
            st.toast("Conversation cleared", icon="🗑️")
            st.rerun()

        # Export buttons
        if messages:
            st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)
            col_dl1, col_dl2 = st.columns(2)
            with col_dl1:
                st.download_button(
                    "⬇️ .txt", data=export_chat_as_text(messages),
                    file_name=f"labforge_{thread_id[:8]}.txt",
                    mime="text/plain", use_container_width=True, key="lp_dl_txt",
                )
            with col_dl2:
                st.download_button(
                    "⬇️ .md", data=export_chat_as_markdown(messages),
                    file_name=f"labforge_{thread_id[:8]}.md",
                    mime="text/markdown", use_container_width=True, key="lp_dl_md",
                )

    # ── Right Panel ───────────────────────────────────────────────────────────
    with right_col:
        # Chat feed container with fixed height and custom class key
        with st.container(height=560, key="chat_feed_container"):
            if not messages:
                _render_empty_chat()
            else:
                _render_messages(messages)

    # ── Input area (pinned to bottom of the viewport) ────────────────────────
    with st.bottom:

        # ── File uploader panel (toggled by 📎 button) ────────────────────────
        if st.session_state.get("_show_upload", False):
            uploaded_file = st.file_uploader(
                "📎 Attach a document — its text will be added to your message",
                type=["txt", "pdf", "md", "csv", "docx"],
                key="file_uploader_widget",
                label_visibility="visible",
            )
            if uploaded_file is not None:
                # Read file content and pre-fill the textarea
                try:
                    raw = uploaded_file.read()
                    if uploaded_file.type == "application/pdf":
                        # Basic PDF text extraction via pypdf if available
                        try:
                            import io
                            from pypdf import PdfReader
                            reader = PdfReader(io.BytesIO(raw))
                            file_text = "\n".join(
                                page.extract_text() or "" for page in reader.pages
                            ).strip()
                        except Exception:
                            file_text = raw.decode("utf-8", errors="replace")
                    else:
                        file_text = raw.decode("utf-8", errors="replace")

                    snippet = file_text[:3000].strip()
                    current = st.session_state.get("_chat_text", "")
                    separator = "\n\n--- Attached: " + uploaded_file.name + " ---\n"
                    st.session_state["_chat_text"] = (
                        current + separator + snippet if current.strip()
                        else separator.lstrip() + snippet
                    )
                    st.session_state["_show_upload"] = False
                    st.toast(f"✅ '{uploaded_file.name}' added to your message.", icon="📎")
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not read file: {e}")

        # ── Suggested prompt chips (only when chat is empty) ──────────────────
        if not messages:
            sc1, sc2, sc3 = st.columns(3)
            with sc1:
                if st.button("💡 Parallelogram Law", key="sug_1", use_container_width=True):
                    st.session_state["_chat_text"] = "Generate a complete lab manual for verification of parallelogram law of forces."
                    st.rerun()
            with sc2:
                if st.button("💡 Simple Pendulum Qs", key="sug_2", use_container_width=True):
                    st.session_state["_chat_text"] = "Generate 15 viva voce questions with detailed answers for the simple pendulum experiment."
                    st.rerun()
            with sc3:
                if st.button("💡 Safety Precautions", key="sug_3", use_container_width=True):
                    st.session_state["_chat_text"] = "List important safety precautions to follow during experiments involving pulleys."
                    st.rerun()

        # ── Main input row ─────────────────────────────────────────────────────
        # No st.form — use plain st.text_area bound to session state key "_chat_text"
        # and a regular st.button for Send. This is the only approach that lets
        # Upload + Mic + Textarea + Send all sit in one aligned row in Streamlit.
        #
        #  col_up  col_mic  col_text (textarea)          col_send (Send btn)
        #  [📎]    [🎤]     [___________________________] [Send ➤]

        col_up, col_mic, col_text, col_send = st.columns(
            [0.055, 0.055, 0.72, 0.17], vertical_alignment="bottom"
        )

        with col_up:
            upload_active = st.session_state.get("_show_upload", False)
            up_help = "Hide file uploader" if upload_active else "Attach a file (.txt, .pdf, .md, .csv)"
            if st.button("📎", key="btn_upload", help=up_help, use_container_width=True):
                st.session_state["_show_upload"] = not upload_active
                st.rerun()

        with col_mic:
            mic_active = st.session_state.get("_mic_active", False)
            mic_icon  = "🔴" if mic_active else "🎤"
            mic_help  = "Stop recording" if mic_active else "Voice input (coming soon)"
            if st.button(mic_icon, key="btn_mic", help=mic_help, use_container_width=True):
                st.session_state["_mic_active"] = not mic_active
                msg = "🎤 Mic on — voice-to-text coming soon." if not mic_active else "🎤 Mic off."
                st.toast(msg, icon="🎤")
                st.rerun()

        with col_text:
            user_input = st.text_area(
                label="chat_input_label",
                value=st.session_state.get("_chat_text", ""),
                placeholder="Ask LabForge AI — e.g. 'Generate a lab manual for Lami's theorem'…",
                height=56,
                key="chat_textarea",
                label_visibility="collapsed",
            )
            # Keep state in sync so prefill and file content persist
            st.session_state["_chat_text"] = user_input

        with col_send:
            send_clicked = st.button(
                "Send ➤",
                key="btn_send",
                type="primary",
                use_container_width=True,
            )

        st.markdown(
            '<p class="chat-input-hint">Shift+Enter for new line · Powered by IBM watsonx Orchestrate</p>',
            unsafe_allow_html=True,
        )

    # ── Handle send ──────────────────────────────────────────────────────────
    msg_to_send = st.session_state.get("_chat_text", "").strip()
    if send_clicked and msg_to_send:
        last = st.session_state.get(_LAST_SENT_KEY, "")
        if msg_to_send != last:
            st.session_state[_LAST_SENT_KEY] = msg_to_send
            st.session_state["_chat_text"] = ""   # clear textarea
            _handle_send(msg_to_send)
            st.rerun()


def _render_empty_chat() -> None:
    st.markdown("""
    <div class="empty-chat">
        <div class="empty-chat-icon">
            <svg width="52" height="52" viewBox="0 0 32 32" fill="none">
                <rect width="32" height="32" rx="10" fill="url(#emptyGrad)"/>
                <path d="M8 16a8 8 0 018-8v4a4 4 0 00-4 4H8zm16 0a8 8 0 01-8 8v-4a4 4 0 004-4h4zm-8-8a8 8 0 018 8h-4a4 4 0 00-4-4V8zm0 16a8 8 0 01-8-8h4a4 4 0 004 4v4z" fill="white" opacity="0.9"/>
                <circle cx="16" cy="16" r="3" fill="white"/>
                <defs>
                    <linearGradient id="emptyGrad" x1="0" y1="0" x2="32" y2="32">
                        <stop offset="0%" stop-color="#1D4ED8"/>
                        <stop offset="100%" stop-color="#7C3AED"/>
                    </linearGradient>
                </defs>
            </svg>
        </div>
        <h3 class="empty-chat-title">Start a Conversation</h3>
        <p class="empty-chat-sub">
            Ask LabForge AI to generate lab manuals, viva questions, observation tables,
            and more — all grounded in your Engineering Mechanics knowledge base.
        </p>
        <div class="empty-chat-examples">
            <div class="empty-example">"Generate a lab manual for verification of Lami's theorem"</div>
            <div class="empty-example">"Create 15 viva questions for simple pendulum experiment"</div>
            <div class="empty-example">"Write safety precautions for a pulley system lab"</div>
        </div>
    </div>
    """, unsafe_allow_html=True)


def _render_messages(messages: list) -> None:
    for idx, msg in enumerate(messages):
        role    = msg["role"]
        content = msg["content"]
        ts      = msg.get("timestamp", "")

        avatar = "👤" if role == "user" else "⚗️"
        with st.chat_message(role, avatar=avatar):
            # Metadata row — use safe f-string to avoid raw HTML appearing in content
            label_class = "msg-label-user" if role == "user" else "msg-label-ai"
            name = "You" if role == "user" else "LabForge AI"
            st.markdown(
                f'<div class="msg-meta-row">'
                f'<span class="{label_class}">{name}</span>'
                f'<span class="msg-ts">{ts}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

            # Content — always use Streamlit markdown for both user and assistant
            st.markdown(prepare_assistant_content(content))

            # Action buttons for assistant responses only
            if role == "assistant":
                st.markdown('<div class="msg-action-row">', unsafe_allow_html=True)
                a1, a2, a3, _sp = st.columns([1, 1, 1, 5])
                with a1:
                    st.download_button(
                        "📋 Copy",
                        data=content,
                        file_name=f"labforge_response_{idx}.txt",
                        mime="text/plain",
                        key=f"copy_{idx}",
                        use_container_width=True,
                        help="Download as plain text",
                    )
                with a2:
                    st.download_button(
                        "📄 PDF",
                        data=generate_pdf_bytes(
                            title=f"LabForge AI — Response #{idx + 1}",
                            content=content,
                        ),
                        file_name=f"labforge_manual_{idx}.pdf",
                        mime="application/pdf",
                        key=f"pdf_{idx}",
                        use_container_width=True,
                        help="Download as PDF",
                    )
                with a3:
                    st.download_button(
                        "📝 MD",
                        data=content,
                        file_name=f"labforge_response_{idx}.md",
                        mime="text/markdown",
                        key=f"md_{idx}",
                        use_container_width=True,
                        help="Download as Markdown",
                    )
                st.markdown("</div>", unsafe_allow_html=True)
                st.markdown('<hr class="msg-separator">', unsafe_allow_html=True)


def _handle_send(user_message: str) -> None:
    add_message("user", user_message)
    try:
        settings = get_orchestrate_settings()
    except RuntimeError as exc:
        st.error(f"⚠️ **Configuration Error** — {exc}")
        return

    history   = build_api_history()
    thread_id = get_thread_id()

    # Show loading skeleton while awaiting response
    with st.chat_message("assistant", avatar="⚗️"):
        st.markdown(
            '<div class="msg-meta-row">'
            '<span class="msg-label-ai">LabForge AI</span>'
            '<span class="msg-ts" style="margin-left:auto;font-size:0.7rem;opacity:0.6;">Generating…</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        _sk1 = st.empty()
        _sk2 = st.empty()
        _sk3 = st.empty()
        with _sk1:
            st.markdown("""<style>
            @keyframes typing-pulse {
              0%,100% { opacity: 0.5; }
              50%      { opacity: 1;   }
            }
            .typing-dots { display:flex; gap:5px; padding:6px 0; align-items:center; }
            .typing-dot  { width:8px; height:8px; border-radius:50%; background:var(--accent); }
            .typing-dot:nth-child(1) { animation: typing-pulse 1.2s 0.0s ease-in-out infinite; }
            .typing-dot:nth-child(2) { animation: typing-pulse 1.2s 0.2s ease-in-out infinite; }
            .typing-dot:nth-child(3) { animation: typing-pulse 1.2s 0.4s ease-in-out infinite; }
            </style>
            <div class="typing-dots">
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
            </div>""", unsafe_allow_html=True)
        with _sk2:
            st.skeleton(height=22)
        with _sk3:
            st.skeleton(height=48)

        try:
            result = chat(
                user_message=user_message,
                thread_id=thread_id,
                conversation_history=history[:-1],
                settings=settings,
            )
            add_message("assistant", result["assistant_message"])
            st.toast("Response received!", icon="🔬")
        except OrchestrateTimeoutError:
            add_message("assistant",
                "⚠️ **Request Timed Out** — The agent is cold-starting or overloaded. "
                "Please wait 30 seconds and retry.")
            logger.warning("Timeout on thread %s", thread_id)
        except OrchestrateAPIError as exc:
            add_message("assistant",
                f"⚠️ **API Error (HTTP {exc.status_code})** — `{truncate(exc.message, 200)}`\n\n"
                f"Check your `.env` configuration and ensure the agent is active.")
            logger.error("OrchestrateAPIError: %s", exc)
        except Exception as exc:  # noqa: BLE001
            add_message("assistant",
                f"⚠️ **Unexpected Error** — `{truncate(str(exc), 200)}`")
            logger.exception("Unexpected error: %s", exc)



# ─────────────────────────────────────────────────────────────────────────────
# ABOUT PAGE  (merged About + About Project)
# ─────────────────────────────────────────────────────────────────────────────

def _render_about_page() -> None:
    st.markdown("""
    <div class="page-header-block">
        <p class="section-eyebrow">Architecture · Technology · Project</p>
        <h1 class="page-heading">About LabForge AI</h1>
        <p class="page-subheading">
            How IBM watsonx Orchestrate, IBM Granite, and Retrieval-Augmented Generation
            power curriculum-aligned Engineering lab documentation.
        </p>
    </div>
    """, unsafe_allow_html=True)

    # Hero problem statement
    st.markdown("""
    <div class="about-hero-card">
        <div class="about-hero-badge">PS-11 · AICTE Problem Statement · IBM Call for Code</div>
        <h2 class="about-hero-title">AI Lab Manual &amp; Experiment Generator using RAG</h2>
        <p class="about-hero-body">
            LabForge AI addresses the time-intensive task of writing, updating, and maintaining
            Engineering Mechanics lab manuals. A curated knowledge base combined with IBM Granite
            via the RAG pattern enables instant generation of accurate, curriculum-aligned lab
            documentation at scale — saving faculty hours per experiment.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown('<div class="section-gap-md"></div>', unsafe_allow_html=True)

    # ── Objective + Features ──────────────────────────────────────────────────
    col_obj, col_feat = st.columns(2)
    with col_obj:
        st.markdown("""
        <div class="project-card">
            <div class="project-card-icon" style="background:#3B82F618; border-color:#3B82F630;">
                <svg viewBox="0 0 24 24" fill="none" stroke="#3B82F6" stroke-width="1.8">
                    <path d="M13 10V3L4 14h7v7l9-11h-7z"/>
                </svg>
            </div>
            <h3 class="project-card-title">Project Objective</h3>
            <p class="project-card-body">
                Automate the creation of curriculum-aligned Engineering Mechanics lab documentation
                using IBM's enterprise AI stack — eliminating hours of manual preparation per
                experiment and enabling faculty to focus on teaching rather than documentation.
            </p>
            <div class="project-tag-row">
                <span class="project-tag">AICTE PS-11</span>
                <span class="project-tag">IBM Call for Code</span>
                <span class="project-tag">watsonx Orchestrate</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

    with col_feat:
        st.markdown("""
        <div class="project-card">
            <div class="project-card-icon" style="background:#8B5CF618; border-color:#8B5CF630;">
                <svg viewBox="0 0 24 24" fill="none" stroke="#8B5CF6" stroke-width="1.8">
                    <path d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z"/>
                </svg>
            </div>
            <h3 class="project-card-title">Key Features</h3>
            <ul class="project-feature-list">
                <li>Complete lab manual generation with full academic structure</li>
                <li>Viva voce Q&amp;A sets grounded in the knowledge base</li>
                <li>Structured observation table templates</li>
                <li>Safety precautions &amp; evaluation rubrics</li>
                <li>Virtual experiment step-by-step descriptions</li>
                <li>PDF, Markdown &amp; plain-text export</li>
                <li>Multi-turn conversational AI with thread management</li>
            </ul>
        </div>
        """, unsafe_allow_html=True)

    st.markdown('<div class="section-gap-md"></div>', unsafe_allow_html=True)

    # ── Architecture + RAG Workflow ───────────────────────────────────────────
    st.markdown('<p class="section-eyebrow">Architecture</p>', unsafe_allow_html=True)
    col_arch, col_rag = st.columns(2)
    with col_arch:
        st.markdown("""
        <div class="about-card">
            <div class="about-card-header">
                <div class="about-card-icon" style="background:#3B82F618; border-color:#3B82F630;">
                    <svg viewBox="0 0 24 24" fill="none" stroke="#3B82F6" stroke-width="1.8">
                        <path d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"/>
                    </svg>
                </div>
                <h3 class="about-card-title">System Architecture</h3>
            </div>
            <div class="arch-flow">
                <div class="arch-node arch-node-blue">Streamlit Frontend</div>
                <div class="arch-arrow">↓ HTTPS · Bearer IAM Token</div>
                <div class="arch-node arch-node-purple">IBM watsonx Orchestrate</div>
                <div class="arch-arrow">↓ RAG Vector Search</div>
                <div class="arch-node arch-node-cyan">Knowledge Base · watsonx.ai Embeddings</div>
                <div class="arch-arrow">↓ Grounded Context</div>
                <div class="arch-node arch-node-blue">IBM Granite LLM → Structured Response</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    with col_rag:
        st.markdown("""
        <div class="about-card">
            <div class="about-card-header">
                <div class="about-card-icon" style="background:#8B5CF618; border-color:#8B5CF630;">
                    <svg viewBox="0 0 24 24" fill="none" stroke="#8B5CF6" stroke-width="1.8">
                        <path d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                    </svg>
                </div>
                <h3 class="about-card-title">RAG Workflow</h3>
            </div>
            <div class="rag-steps">
                <div class="rag-step"><span class="rag-step-num">01</span><div><strong>Ingest</strong> — PDFs chunked, embedded &amp; indexed via watsonx.ai</div></div>
                <div class="rag-step"><span class="rag-step-num">02</span><div><strong>Retrieve</strong> — Semantic vector search on the user query</div></div>
                <div class="rag-step"><span class="rag-step-num">03</span><div><strong>Augment</strong> — Top-k chunks injected as LLM context</div></div>
                <div class="rag-step"><span class="rag-step-num">04</span><div><strong>Generate</strong> — IBM Granite synthesises structured output</div></div>
                <div class="rag-step"><span class="rag-step-num">05</span><div><strong>Deliver</strong> — Formatted result via Orchestrate REST API</div></div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown('<div class="section-gap-md"></div>', unsafe_allow_html=True)

    # ── IBM Technologies ──────────────────────────────────────────────────────
    st.markdown('<p class="section-eyebrow">IBM Technologies Used</p>', unsafe_allow_html=True)
    ibm_cols = st.columns(3)
    ibm_tech = [
        ("#1A56DB", "IBM watsonx Orchestrate",
         "Multi-turn agent orchestration, tool routing, and the live REST API endpoint powering all AI responses."),
        ("#7C3AED", "IBM Granite LLM",
         "IBM's enterprise foundation model — provides the language understanding and generation backbone of LabForge AI."),
        ("#0891B2", "IBM Cloud Lite",
         "Infrastructure, IAM identity management, and automatic token refresh for secure API authentication."),
    ]
    for col, (color, title, desc) in zip(ibm_cols, ibm_tech):
        with col:
            st.markdown(f"""
            <div class="ibm-card" style="border-top-color:{color};">
                <div class="ibm-card-title" style="color:{color};">{title}</div>
                <p class="ibm-card-desc">{desc}</p>
            </div>
            """, unsafe_allow_html=True)

    st.markdown('<div class="section-gap-md"></div>', unsafe_allow_html=True)

    # ── Technology Stack ──────────────────────────────────────────────────────
    st.markdown('<p class="section-eyebrow">Full Technology Stack</p>', unsafe_allow_html=True)
    tech_stack = [
        ("#3B82F6", "M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z",
         "IBM Cloud Lite", "Hosting, IAM identity & token management"),
        ("#8B5CF6", "M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z",
         "IBM Granite LLM", "Foundation model for intelligent response generation"),
        ("#06B6D4", "M13 10V3L4 14h7v7l9-11h-7z",
         "watsonx Orchestrate", "Agent orchestration, tool routing, multi-turn chat"),
        ("#10B981", "M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0",
         "RAG Pipeline", "Vectorised Engineering Mechanics knowledge base"),
        ("#F59E0B", "M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4",
         "Python + Streamlit", "Reactive web frontend & application logic"),
        ("#EC4899", "M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z",
         "IAM Token Exchange", "Automatic credential refresh — no manual token management"),
    ]
    tc1, tc2, tc3 = st.columns(3)
    for i, (color, icon_path, title, desc) in enumerate(tech_stack):
        with [tc1, tc2, tc3][i % 3]:
            st.markdown(f"""
            <div class="tech-card">
                <div class="tech-card-icon" style="background:{color}18; border-color:{color}30;">
                    <svg viewBox="0 0 24 24" fill="none" stroke="{color}"
                         stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="{icon_path}"/>
                    </svg>
                </div>
                <div class="tech-card-title">{title}</div>
                <div class="tech-card-desc">{desc}</div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown('<div class="section-gap-md"></div>', unsafe_allow_html=True)

    # ── Future Scope + Resources ──────────────────────────────────────────────
    col_fut, col_links = st.columns([1.3, 1])
    with col_fut:
        st.markdown("""
        <div class="project-card">
            <div class="project-card-icon" style="background:#10B98118; border-color:#10B98130;">
                <svg viewBox="0 0 24 24" fill="none" stroke="#10B981" stroke-width="1.8">
                    <path d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
                </svg>
            </div>
            <h3 class="project-card-title">Future Scope</h3>
            <ul class="project-feature-list">
                <li>Multi-department knowledge base expansion</li>
                <li>Student-facing portal with personalised lab guides</li>
                <li>Automated rubric grading via AI evaluation</li>
                <li>Integration with LMS platforms (Moodle, Canvas)</li>
                <li>Voice-to-lab-manual dictation pipeline</li>
                <li>Real-time collaborative editing of generated content</li>
            </ul>
        </div>
        """, unsafe_allow_html=True)

    with col_links:
        st.markdown("""
        <div class="project-card">
            <div class="project-card-icon" style="background:#F59E0B18; border-color:#F59E0B30;">
                <svg viewBox="0 0 24 24" fill="none" stroke="#F59E0B" stroke-width="1.8">
                    <path d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1"/>
                </svg>
            </div>
            <h3 class="project-card-title">Project Resources</h3>
            <div class="resource-list">
                <a href="https://www.ibm.com/products/watsonx-orchestrate" target="_blank" class="resource-link">
                    🤖 IBM watsonx Orchestrate ↗
                </a>
                <a href="https://www.ibm.com/granite" target="_blank" class="resource-link">
                    🧠 IBM Granite Models ↗
                </a>
                <a href="https://streamlit.io/cloud" target="_blank" class="resource-link">
                    🚀 Streamlit Community Cloud ↗
                </a>
                <a href="https://developer.ibm.com" target="_blank" class="resource-link">
                    💻 IBM Developer Ecosystem ↗
                </a>
            </div>
        </div>
        """, unsafe_allow_html=True)

    # Footer callout
    st.markdown(f"""
    <div class="project-footer-callout">
        <div class="pfc-left">
            <div class="pfc-title">🏆 IBM watsonx Orchestrate Hackathon</div>
            <div class="pfc-sub">Problem Statement PS-11 · Call for Code · Engineering Education AI</div>
        </div>
        <div class="pfc-right">
            <span class="pfc-badge">v{APP_SETTINGS.version}</span>
            <span class="pfc-badge pfc-badge-blue">IBM Granite</span>
            <span class="pfc-badge pfc-badge-purple">watsonx</span>
        </div>
    </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# HELP PAGE
# ─────────────────────────────────────────────────────────────────────────────

def _render_help_page() -> None:
    st.markdown("""
    <div class="page-header-block">
        <p class="section-eyebrow">Documentation &amp; Support</p>
        <h1 class="page-heading">Help Center</h1>
        <p class="page-subheading">Everything you need to get the most from LabForge AI.</p>
    </div>
    """, unsafe_allow_html=True)

    # Help Search Bar
    search_query = st.text_input(
        label="Search Help Center",
        value="",
        placeholder="🔍 Search FAQs, prompt shortcuts, keyboard keys, troubleshooting, configuration parameters...",
        label_visibility="collapsed",
        key="help_search_query",
    )
    st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)

    search_clean = search_query.strip().lower() if search_query else ""

    # Getting started steps (shown only when search is empty)
    if not search_clean:
        st.markdown('<p class="section-eyebrow">Getting Started</p>', unsafe_allow_html=True)
        steps = [
            ("#3B82F6",
             "M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z",
             "1. Open AI Assistant",
             "Navigate to AI Assistant in the sidebar or click 'Start Chat' on the Dashboard."),
            ("#8B5CF6",
             "M13 10V3L4 14h7v7l9-11h-7z",
             "2. Use Quick Actions",
             "Click any Quick Action card on the Dashboard or use the template buttons in the chat panel."),
            ("#06B6D4",
             "M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z",
             "3. Get AI Response",
             "LabForge AI searches the Engineering Mechanics knowledge base and generates a structured response."),
            ("#10B981",
             "M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z",
             "4. Export Content",
             "Download any response as PDF, Markdown, or plain text using the action buttons below each AI message."),
        ]

        sc1, sc2, sc3, sc4 = st.columns(4)
        for col, (color, icon_path, title, desc) in zip([sc1, sc2, sc3, sc4], steps):
            with col:
                st.markdown(f"""
                <div class="help-step-card">
                    <div class="help-step-icon" style="background:{color}18; border-color:{color}30;">
                        <svg viewBox="0 0 24 24" fill="none" stroke="{color}"
                             stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                            <path d="{icon_path}"/>
                        </svg>
                    </div>
                    <div class="help-step-title">{title}</div>
                    <div class="help-step-desc">{desc}</div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown('<div class="section-gap-md"></div>', unsafe_allow_html=True)

    col_faq, col_ex = st.columns([1.2, 1])

    with col_faq:
        st.markdown('<p class="section-eyebrow">FAQ</p>', unsafe_allow_html=True)
        faqs = [
            ("What is LabForge AI?",
             "LabForge AI is an IBM watsonx Orchestrate-powered assistant that generates "
             "curriculum-aligned Engineering Mechanics lab documentation using RAG."),
            ("What can I generate?",
             "Lab manuals, viva questions, observation tables, safety precautions, "
             "evaluation rubrics, and virtual experiment descriptions."),
            ("How does RAG work here?",
             "Your query is embedded into a vector, matched against indexed Engineering "
             "Mechanics PDFs, and the top chunks are injected into the IBM Granite LLM prompt."),
            ("How do I export a response as PDF?",
             "Click the 📄 PDF button that appears below any assistant response in the AI Assistant page."),
            ("Why is the response timing out?",
             "The watsonx Orchestrate agent may be cold-starting. Wait 30s and retry. "
             "Verify the agent is active in your IBM Cloud dashboard."),
            ("What environment variables are needed?",
             "ORCHESTRATE_URL, ORCHESTRATE_API_KEY, AGENT_ID, LIVE_ENVIRONMENT_ID — "
             "copy .env.example to .env and fill them in."),
        ]
        
        filtered_faqs = [(q, a) for q, a in faqs if not search_clean or search_clean in q.lower() or search_clean in a.lower()]
        
        if filtered_faqs:
            for q, a in filtered_faqs:
                with st.expander(q):
                    st.markdown(f'<p class="faq-answer">{a}</p>', unsafe_allow_html=True)
        else:
            st.info("No FAQs matched your search query.")

    with col_ex:
        st.markdown('<p class="section-eyebrow">Example Prompts</p>', unsafe_allow_html=True)
        prompts = [
            "Generate a lab manual for Lami's theorem",
            "20 viva questions for simple pendulum",
            "Observation table for friction on inclined plane",
            "Safety precautions for pulley system lab",
            "Evaluation rubric for 25-mark lab exam",
            "Virtual experiment for Newton's second law",
            "Lab manual for Worm and Worm Wheel",
            "Apparatus list for verification of parallelogram law",
        ]
        
        filtered_prompts = [p for p in prompts if not search_clean or search_clean in p.lower()]
        
        if filtered_prompts:
            for p in filtered_prompts:
                if st.button(f'💡 "{p}"', key=f"help_prompt_{p.replace(' ', '_')}", use_container_width=True):
                    st.session_state[SESSION_PAGE] = "AI Assistant"
                    st.session_state["_chat_text"] = p
                    st.rerun()
        else:
            st.info("No example prompts matched your search query.")

        st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)
        st.markdown('<p class="section-eyebrow">Keyboard Shortcuts</p>', unsafe_allow_html=True)
        
        shortcuts = [
            ("Submit message", "Ctrl + Enter"),
            ("New line in message", "Shift + Enter"),
            ("Navigate sidebar", "Click nav item"),
            ("Toggle theme", "🌙 / ☀️ button"),
        ]
        
        filtered_shortcuts = [(lbl, key) for lbl, key in shortcuts if not search_clean or search_clean in lbl.lower() or search_clean in key.lower()]
        
        if filtered_shortcuts:
            st.markdown('<div class="help-config-card" style="padding:12px 16px;">', unsafe_allow_html=True)
            for lbl, key in filtered_shortcuts:
                st.markdown(f"""
                <div class="kbd-row">
                    <span class="kbd-label">{lbl}</span>
                    <span class="kbd-key">{key}</span>
                </div>
                """, unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.info("No keyboard shortcuts matched your search query.")

        st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)
        st.markdown('<p class="section-eyebrow">Troubleshooting</p>', unsafe_allow_html=True)
        
        trouble = [
            ("Configuration Error", "Check .env has all 4 variables"),
            ("Request Timed Out",   "Wait 30s, retry; agent may be cold-starting"),
            ("HTTP 401",            "Invalid/expired ORCHESTRATE_API_KEY"),
            ("HTTP 404",            "Wrong AGENT_ID or LIVE_ENVIRONMENT_ID"),
            ("Empty response",      "Verify knowledge base is populated"),
            ("PDF blank",           "Ensure fpdf2 installed: pip install fpdf2"),
        ]
        
        filtered_trouble = [(issue, fix) for issue, fix in trouble if not search_clean or search_clean in issue.lower() or search_clean in fix.lower()]
        
        if filtered_trouble:
            for issue, fix in filtered_trouble:
                st.markdown(f"""
                <div class="trouble-row">
                    <span class="trouble-issue">{issue}</span>
                    <span class="trouble-fix">{fix}</span>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.info("No troubleshooting issues matched your search query.")

    st.markdown('<div class="section-gap-md"></div>', unsafe_allow_html=True)

    configs = [
        ("ORCHESTRATE_URL", "Base URL of your watsonx Orchestrate instance"),
        ("ORCHESTRATE_API_KEY", "IBM Cloud API key for IAM token exchange"),
        ("AGENT_ID", "ID of your deployed Orchestrate agent"),
        ("LIVE_ENVIRONMENT_ID", "Live environment ID (not the draft environment)"),
    ]
    
    filtered_configs = [(c_name, c_desc) for c_name, c_desc in configs if not search_clean or search_clean in c_name.lower() or search_clean in c_desc.lower()]
    
    if filtered_configs:
        st.markdown("""
        <div class="help-config-card">
            <p class="section-eyebrow" style="margin-bottom:12px;">Configuration Reference</p>
            <div class="config-table">
        """, unsafe_allow_html=True)
        for c_name, c_desc in filtered_configs:
            st.markdown(f"""
                <div class="config-row">
                    <code>{c_name}</code>
                    <span>{c_desc}</span>
                </div>
            """, unsafe_allow_html=True)
        st.markdown("""
            </div>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.info("No configuration parameters matched your search query.")


# ─────────────────────────────────────────────────────────────────────────────
# BACK TO TOP
# ─────────────────────────────────────────────────────────────────────────────

def _render_back_to_top() -> None:
    """Render a fixed back-to-top button via HTML (CSS-positioned, JS scroll)."""
    st.markdown("""
    <a href="#" class="back-to-top" title="Back to top" onclick="window.scrollTo({top:0,behavior:'smooth'});return false;">↑</a>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ROUTER
# ─────────────────────────────────────────────────────────────────────────────

def _render_contact_page() -> None:
    st.markdown('<h2 class="section-title">Contact Support</h2>', unsafe_allow_html=True)
    st.markdown('<div class="section-gap-sm"></div>', unsafe_allow_html=True)
    st.info("For any issues, feedback, or support requests, please contact the LabForge AI team.")
    st.markdown("""
    **Email**: support@labforge.ai  
    **Phone**: +1 (800) 555-0198  
    **Hours**: Monday - Friday, 9am - 5pm EST
    """)

def main() -> None:
    init_session()

    _load_css()
    _inject_theme_css(st.session_state.get(SESSION_THEME, "light"))

    _render_sidebar()

    page = st.session_state.get(SESSION_PAGE, "AI Assistant")
    page_titles = {
        "Dashboard":    "Dashboard",
        "AI Assistant": "AI Assistant",
        "About":        "About",
        "Help":         "Help Center",
        "Contact":      "Contact Support",
    }
    _render_topnav(page_titles.get(page, page))

    if page == "Dashboard":
        _render_dashboard()
    elif page == "AI Assistant":
        _render_chat_page()
    elif page == "About":
        _render_about_page()
    elif page == "Help":
        _render_help_page()
    elif page == "Contact":
        _render_contact_page()
    else:
        _render_chat_page()

    # Back-to-top button on all pages
    _render_back_to_top()


main()
