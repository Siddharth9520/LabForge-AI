"""
utils.py — LabForge AI
Helper functions for:
  • Session state initialisation and management
  • Chat history formatting and export
  • PDF generation of lab manuals
  • Markdown/text utilities
  • Clipboard copy helper
  • prepare_assistant_content — LaTeX/HTML normalisation for assistant output
"""
# v1.1 — added prepare_assistant_content (LaTeX→Unicode, HTML tag normalisation)

from __future__ import annotations

import io
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st

from api import new_thread_id
from config import APP_SETTINGS

logger = logging.getLogger("labforge.utils")


# ── Session State Keys ────────────────────────────────────────────────────────

SESSION_MESSAGES = "messages"           # list[dict]  {"role", "content", "timestamp"}
SESSION_THREAD_ID = "thread_id"         # str UUID
SESSION_THEME = "theme"                 # "light" | "dark"
SESSION_PAGE = "page"                   # active nav page name


# ── Session initialisation ────────────────────────────────────────────────────

def init_session() -> None:
    """
    Initialise all required Streamlit session_state keys.
    Safe to call on every rerun — only sets keys that don't yet exist.
    """
    if SESSION_MESSAGES not in st.session_state:
        st.session_state[SESSION_MESSAGES] = []

    if SESSION_THREAD_ID not in st.session_state:
        st.session_state[SESSION_THREAD_ID] = new_thread_id()
        logger.info("New thread_id created: %s", st.session_state[SESSION_THREAD_ID])

    if SESSION_THEME not in st.session_state:
        st.session_state[SESSION_THEME] = "light"

    if SESSION_PAGE not in st.session_state:
        st.session_state[SESSION_PAGE] = "AI Assistant"


def reset_conversation() -> None:
    """Clear chat history and create a new Orchestrate thread_id."""
    st.session_state[SESSION_MESSAGES] = []
    old_thread = st.session_state.get(SESSION_THREAD_ID, "—")
    st.session_state[SESSION_THREAD_ID] = new_thread_id()
    logger.info("Conversation reset. Old thread: %s → New: %s", old_thread, st.session_state[SESSION_THREAD_ID])


def add_message(role: str, content: str) -> None:
    """Append a message dict to session state, capped at APP_SETTINGS.max_chat_history."""
    messages: list[dict[str, Any]] = st.session_state[SESSION_MESSAGES]
    messages.append({
        "role": role,
        "content": content,
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    })
    if len(messages) > APP_SETTINGS.max_chat_history:
        # Drop oldest messages but keep them in pairs to preserve context
        st.session_state[SESSION_MESSAGES] = messages[-APP_SETTINGS.max_chat_history:]


def get_messages() -> list[dict[str, Any]]:
    """Return current session chat messages."""
    return st.session_state.get(SESSION_MESSAGES, [])


def get_thread_id() -> str:
    """Return the current Orchestrate thread_id."""
    return st.session_state.get(SESSION_THREAD_ID, new_thread_id())


def build_api_history() -> list[dict[str, str]]:
    """
    Convert session messages to the minimal {"role", "content"} format
    expected by the Orchestrate API — strips timestamps and other UI-only fields.
    Excludes the very last user message (it is passed separately by the caller).
    """
    raw = get_messages()
    return [{"role": m["role"], "content": m["content"]} for m in raw]


# ── Text / Markdown utilities ─────────────────────────────────────────────────

# ── LaTeX → Unicode symbol map ─────────────────────────────────────────────
# Maps common LaTeX-style notation that LLMs produce in lab-manual content to
# their Unicode equivalents so they render as readable text instead of raw markup.
_LATEX_SYMBOL_MAP: list[tuple[re.Pattern[str], str]] = [
    # ── Uppercase Greek FIRST so they are not swallowed by the case-insensitive
    #    lowercase patterns that follow (e.g. \Delta must match before \delta).
    (re.compile(r"\\Delta"),   "Δ"),
    (re.compile(r"\\Theta"),   "Θ"),
    (re.compile(r"\\Sigma"),   "Σ"),
    (re.compile(r"\\Phi"),     "Φ"),
    (re.compile(r"\\Omega"),   "Ω"),
    (re.compile(r"\\Gamma"),   "Γ"),
    (re.compile(r"\\Lambda"),  "Λ"),
    (re.compile(r"\\Pi"),      "Π"),
    (re.compile(r"\\Psi"),     "Ψ"),
    (re.compile(r"\\Xi"),      "Ξ"),
    # ── Lowercase Greek (case-insensitive so \Alpha also maps) ───────────────
    (re.compile(r"\\alpha",    re.I), "α"),
    (re.compile(r"\\beta",     re.I), "β"),
    (re.compile(r"\\gamma",    re.I), "γ"),
    (re.compile(r"\\delta",    re.I), "δ"),
    (re.compile(r"\\epsilon",  re.I), "ε"),
    (re.compile(r"\\zeta",     re.I), "ζ"),
    (re.compile(r"\\eta",      re.I), "η"),
    (re.compile(r"\\theta",    re.I), "θ"),
    (re.compile(r"\\lambda",   re.I), "λ"),
    (re.compile(r"\\mu",       re.I), "μ"),
    (re.compile(r"\\nu",       re.I), "ν"),
    (re.compile(r"\\xi",       re.I), "ξ"),
    (re.compile(r"\\pi",       re.I), "π"),
    (re.compile(r"\\rho",      re.I), "ρ"),
    (re.compile(r"\\sigma",    re.I), "σ"),
    (re.compile(r"\\tau",      re.I), "τ"),
    (re.compile(r"\\phi",      re.I), "φ"),
    (re.compile(r"\\psi",      re.I), "ψ"),
    (re.compile(r"\\omega",    re.I), "ω"),
    # Operators / symbols
    (re.compile(r"\\pm"),            "±"),
    (re.compile(r"\\times"),         "×"),
    (re.compile(r"\\div"),           "÷"),
    (re.compile(r"\\leq"),           "≤"),
    (re.compile(r"\\geq"),           "≥"),
    (re.compile(r"\\neq"),           "≠"),
    (re.compile(r"\\approx"),        "≈"),
    (re.compile(r"\\infty"),         "∞"),
    (re.compile(r"\\sqrt"),          "√"),
    (re.compile(r"\\circ"),          "°"),
    (re.compile(r"\\cdot"),          "·"),
    (re.compile(r"\\ldots"),         "…"),
    (re.compile(r"\\rightarrow"),    "→"),
    (re.compile(r"\\leftarrow"),     "←"),
    (re.compile(r"\\Rightarrow"),    "⇒"),
    # Degree shorthand: 30^\circ or 30^{\circ}
    (re.compile(r"\^\\circ"),        "°"),
    (re.compile(r"\^\{\\circ\}"),    "°"),
    # \text{...} — strip the wrapper, keep inner text
    (re.compile(r"\\text\{([^}]*)\}"), r"\1"),
    # \mathrm{...} — same
    (re.compile(r"\\mathrm\{([^}]*)\}"), r"\1"),
    # \mathbf{...}
    (re.compile(r"\\mathbf\{([^}]*)\}"), r"\1"),
    # Subscripts: _{word} or _word → Unicode subscript digits where possible,
    # otherwise a plain underscore followed by the text.
    # e.g. R_{\text{graphical}} → R_graphical (already handled by \text above)
    # Simple subscript: x_{abc} → x_abc  (strip braces only)
    (re.compile(r"_\{([^}]*)\}"),    r"_\1"),
    # Superscripts: ^{2} or ^2 → superscript digits
    (re.compile(r"\^\{2\}"),         "²"),
    (re.compile(r"\^2\b"),           "²"),
    (re.compile(r"\^\{3\}"),         "³"),
    (re.compile(r"\^3\b"),           "³"),
    # Strip remaining lone braces left by partial LaTeX wrapping
    (re.compile(r"\{([^{}]*)\}"),    r"\1"),
    # Strip remaining backslash commands that weren't matched above
    (re.compile(r"\\[a-zA-Z]+"),     ""),
]

# ── HTML tag → Unicode map for table cells ─────────────────────────────────
# Handles the most common HTML tags emitted by LLMs inside Markdown table cells.
_HTML_SUB_RE   = re.compile(r"<sub>(.*?)</sub>",   re.I | re.S)
_HTML_SUP_RE   = re.compile(r"<sup>(.*?)</sup>",   re.I | re.S)
_HTML_B_RE     = re.compile(r"<b>(.*?)</b>",       re.I | re.S)
_HTML_STRONG_RE= re.compile(r"<strong>(.*?)</strong>", re.I | re.S)
_HTML_I_RE     = re.compile(r"<i>(.*?)</i>",       re.I | re.S)
_HTML_EM_RE    = re.compile(r"<em>(.*?)</em>",     re.I | re.S)
_HTML_STRIP_RE = re.compile(r"<[^>]+>")            # catch-all for remaining tags

# Unicode subscript/superscript digit maps
_SUB_DIGITS  = str.maketrans("0123456789+-=()aeinoruvxm",
                              "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢₙₒᵣᵤᵥₓₘ")
_SUP_DIGITS  = str.maketrans("0123456789+-=()ni",
                              "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")


def _html_sub_replace(m: re.Match[str]) -> str:
    """Convert <sub>text</sub> to Unicode subscripts where possible."""
    inner = m.group(1).strip()
    translated = inner.translate(_SUB_DIGITS)
    # If all chars translated cleanly return them, else fall back to _text
    return translated if translated != inner else f"_{inner}"


def _html_sup_replace(m: re.Match[str]) -> str:
    """Convert <sup>text</sup> to Unicode superscripts where possible."""
    inner = m.group(1).strip()
    translated = inner.translate(_SUP_DIGITS)
    return translated if translated != inner else f"^{inner}"


def _normalise_cell(cell: str) -> str:
    """
    Clean up a single Markdown table cell value:
    1. Convert <sub>/<sup> HTML tags to Unicode sub/superscripts.
    2. Strip remaining HTML tags (render bold/italic inline as plain text).
    3. Convert LaTeX symbol notation to Unicode.
    """
    # HTML sub/superscripts first
    cell = _HTML_SUB_RE.sub(_html_sub_replace, cell)
    cell = _HTML_SUP_RE.sub(_html_sup_replace, cell)
    # Inline bold/italic — keep text, drop tags
    cell = _HTML_B_RE.sub(r"**\1**", cell)
    cell = _HTML_STRONG_RE.sub(r"**\1**", cell)
    cell = _HTML_I_RE.sub(r"*\1*", cell)
    cell = _HTML_EM_RE.sub(r"*\1*", cell)
    # Strip any remaining HTML
    cell = _HTML_STRIP_RE.sub("", cell)
    # LaTeX symbol substitution
    for pattern, replacement in _LATEX_SYMBOL_MAP:
        cell = pattern.sub(replacement, cell)
    return cell.strip()


def _process_markdown_tables(text: str) -> str:
    """
    Walk every Markdown table in *text* and normalise each cell using
    _normalise_cell() so that HTML tags and LaTeX notation are resolved
    before Streamlit renders the Markdown.

    Non-table lines are passed through unchanged.
    """
    lines = text.split("\n")
    result: list[str] = []
    for line in lines:
        # Markdown table rows contain at least one pipe character
        stripped = line.strip()
        if "|" in stripped and stripped.startswith("|"):
            # Separator rows (| --- | --- |) are left untouched
            if re.match(r"^\|[\s|:-]+\|$", stripped):
                result.append(line)
                continue
            # Split on pipes, normalise each cell, re-join with a single space of
            # padding so Streamlit's Markdown parser gets well-formed table rows.
            parts = stripped.split("|")
            # parts[0] and parts[-1] are empty strings from the boundary pipes.
            normalised = []
            for i, p in enumerate(parts):
                if i == 0 or i == len(parts) - 1:
                    # Boundary empties — preserve as-is so the leading/trailing | is kept
                    normalised.append(p)
                else:
                    cleaned = _normalise_cell(p)
                    # Restore a single space of padding on each side
                    normalised.append(f" {cleaned} ")
            result.append("|".join(normalised))
        else:
            # Non-table line: still apply LaTeX substitution for inline text
            processed = line
            for pattern, replacement in _LATEX_SYMBOL_MAP:
                processed = pattern.sub(replacement, processed)
            result.append(processed)
    return "\n".join(result)


def sanitise_markdown(text: str) -> str:
    """
    Sanitise user-message text for display inside an HTML chat bubble.
    Strips HTML tags that Streamlit does not support in unsafe_allow_html
    contexts, while preserving code fences and plain text.
    (User messages are displayed as plain text in a <div>, not rendered
    through st.markdown, so full LaTeX processing is not needed here.)
    """
    cleaned = re.sub(r"<(?!/?(?:b|i|u|strong|em|code|pre|br|hr)\b)[^>]+>", "", text)
    return cleaned.strip()


def prepare_assistant_content(text: str) -> str:
    """
    Pre-process assistant response text before passing to st.markdown.

    Applies:
    1. Markdown table cell normalisation (HTML tag → Unicode, LaTeX → Unicode).
    2. Inline LaTeX symbol substitution in non-table lines.

    This ensures generated lab manual content (Greek letters, subscripts,
    degree symbols, ± signs) renders as readable Unicode rather than raw
    markup, without breaking Markdown structure (tables, code blocks, headers).
    """
    return _process_markdown_tables(text)


def truncate(text: str, max_chars: int = 120) -> str:
    """Truncate text to max_chars with an ellipsis."""
    return text if len(text) <= max_chars else text[:max_chars].rstrip() + "…"


# ── Export utilities ──────────────────────────────────────────────────────────

def export_chat_as_text(messages: list[dict[str, Any]]) -> str:
    """
    Render the full chat history as plain text suitable for download.
    """
    lines: list[str] = [
        f"{'=' * 60}",
        f"  {APP_SETTINGS.app_name} — Chat Export",
        f"  Exported: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"{'=' * 60}",
        "",
    ]
    for msg in messages:
        role_label = "You" if msg["role"] == "user" else "LabForge AI"
        ts = msg.get("timestamp", "")
        lines.append(f"[{ts}] {role_label}:")
        lines.append(msg["content"])
        lines.append("")
    return "\n".join(lines)


def export_chat_as_markdown(messages: list[dict[str, Any]]) -> str:
    """
    Render the full chat history as Markdown suitable for download.
    """
    lines: list[str] = [
        f"# {APP_SETTINGS.app_name} — Chat Export",
        f"*Exported: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
        "",
        "---",
        "",
    ]
    for msg in messages:
        role_label = "**You**" if msg["role"] == "user" else "**LabForge AI 🔬**"
        ts = msg.get("timestamp", "")
        lines.append(f"{role_label} _{ts}_")
        lines.append("")
        lines.append(msg["content"])
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


# ── PDF font paths ────────────────────────────────────────────────────────────

_FONTS_DIR = Path(__file__).parent / "assets" / "fonts"
_FONT_REGULAR = _FONTS_DIR / "DejaVuSans.ttf"
_FONT_BOLD    = _FONTS_DIR / "DejaVuSans-Bold.ttf"
_FONT_ITALIC  = _FONTS_DIR / "DejaVuSans-Oblique.ttf"

# Internal font name registered with fpdf2 — referenced in set_font() calls.
_UNICODE_FONT = "DejaVu"


def _unicode_fonts_available() -> bool:
    """Return True if all three DejaVu font files exist on disk."""
    return _FONT_REGULAR.is_file() and _FONT_BOLD.is_file() and _FONT_ITALIC.is_file()


def _sanitize_for_latin1(text: str) -> str:
    """
    Replace common Unicode typographic / scientific characters with safe ASCII
    equivalents.

    This sanitizer is ONLY used in the Latin-1 fallback path (when DejaVu font
    files are missing).  When the Unicode font is active this function must NOT
    be called — the font renders these characters natively and correctly.
    """
    replacements: list[tuple[str, str]] = [
        # Dashes
        ("\u2014", "--"),   # em dash —
        ("\u2013", "-"),    # en dash –
        ("\u2012", "-"),    # figure dash
        ("\u2015", "--"),   # horizontal bar
        # Quotes
        ("\u2018", "'"),    # left single quotation mark
        ("\u2019", "'"),    # right single quotation mark / apostrophe
        ("\u201c", '"'),    # left double quotation mark
        ("\u201d", '"'),    # right double quotation mark
        ("\u201a", ","),    # single low-9 quotation mark
        ("\u201e", ",,"),   # double low-9 quotation mark
        ("\u2032", "'"),    # prime
        ("\u2033", "''"),   # double prime
        # Ellipsis
        ("\u2026", "..."),  # horizontal ellipsis
        # Scientific / mathematical
        ("\u00b0", " deg"), # degree sign °
        ("\u00b1", "+/-"),  # plus-minus ±
        ("\u00d7", "x"),    # multiplication sign ×
        ("\u00f7", "/"),    # division sign ÷
        ("\u00b2", "^2"),   # superscript 2
        ("\u00b3", "^3"),   # superscript 3
        ("\u00b5", "u"),    # micro sign µ (U+00B5)
        ("\u03bc", "mu"),   # Greek small letter mu μ (U+03BC)
        ("\u0394", "Delta"),# Greek capital letter delta Δ
        ("\u03b1", "alpha"),# α
        ("\u03b2", "beta"), # β
        ("\u03b3", "gamma"),# γ
        ("\u03c9", "omega"),# ω
        ("\u03c3", "sigma"),# σ
        ("\u03b8", "theta"),# θ
        ("\u03c0", "pi"),   # π
        # Arrows
        ("\u2192", "->"),   # →
        ("\u2190", "<-"),   # ←
        ("\u2191", "^"),    # ↑
        ("\u2193", "v"),    # ↓
        ("\u21d2", "=>"),   # ⇒
        # Misc
        ("\u2022", "*"),    # bullet •
        ("\u2212", "-"),    # minus sign
        ("\u221a", "sqrt"), # √
        ("\u221e", "inf"),  # ∞
        ("\u2248", "~="),   # ≈
        ("\u2260", "!="),   # ≠
        ("\u2264", "<="),   # ≤
        ("\u2265", ">="),   # ≥
        ("\u00ae", "(R)"),  # ®
        ("\u00a9", "(C)"),  # ©
        ("\u2122", "(TM)"), # ™
        ("\u00a0", " "),    # non-breaking space
    ]
    for uni_char, ascii_sub in replacements:
        text = text.replace(uni_char, ascii_sub)
    # Final safety net: encode to latin-1, replacing anything still unmapped.
    return text.encode("latin-1", errors="replace").decode("latin-1")


def generate_pdf_bytes(title: str, content: str) -> bytes:
    """
    Generate a PDF from a title and markdown-ish content string.

    Font strategy:
    - PRIMARY: Registers DejaVu Sans (Unicode TrueType) from assets/fonts/.
      When active, ALL Unicode characters — em dashes, °, ±, Δ, μ, Greek
      letters, curly quotes — render correctly without any text substitution.
    - FALLBACK: If font files are missing, falls back to fpdf2's built-in
      Helvetica (Latin-1 only) and applies _sanitize_for_latin1() to replace
      unmappable characters with ASCII equivalents before writing to the PDF.
      This ensures export never hard-crashes due to missing font assets.

    The function signature is unchanged — returns raw PDF bytes for
    st.download_button.
    """
    try:
        from fpdf import FPDF  # type: ignore

        use_unicode = _unicode_fonts_available()

        if not use_unicode:
            logger.warning(
                "DejaVu font files not found in %s — falling back to Helvetica (Latin-1). "
                "Unicode characters will be substituted with ASCII equivalents.",
                _FONTS_DIR,
            )

        # ── Helper: set font using DejaVu when available, Helvetica otherwise ──
        # style: "" | "B" | "I"
        def _sf(pdf_obj: "FPDF", style: str, size: int) -> None:  # noqa: ANN001
            if use_unicode:
                pdf_obj.set_font(_UNICODE_FONT, style, size)
            else:
                pdf_obj.set_font("Helvetica", style, size)

        # ── Helper: sanitize text only in the Latin-1 fallback path ────────────
        def _txt(raw: str) -> str:
            return raw if use_unicode else _sanitize_for_latin1(raw)

        class LabForgePDF(FPDF):
            def header(self) -> None:
                _sf(self, "B", 14)
                self.set_text_color(30, 80, 200)
                self.cell(0, 10, _txt(APP_SETTINGS.app_name), align="L", new_x="LMARGIN", new_y="NEXT")
                _sf(self, "", 9)
                self.set_text_color(100, 100, 100)
                self.cell(0, 6, _txt(APP_SETTINGS.app_tagline), new_x="LMARGIN", new_y="NEXT")
                self.ln(2)
                self.set_draw_color(200, 200, 200)
                self.line(10, self.get_y(), 200, self.get_y())
                self.ln(4)

            def footer(self) -> None:
                self.set_y(-15)
                _sf(self, "I", 8)
                self.set_text_color(150, 150, 150)
                footer_text = _txt(
                    f"Page {self.page_no()} | Generated by {APP_SETTINGS.app_name} v{APP_SETTINGS.version}"
                )
                self.cell(0, 10, footer_text, align="C")

        pdf = LabForgePDF()

        # Register Unicode font BEFORE add_page() so header() can use it.
        if use_unicode:
            pdf.add_font(_UNICODE_FONT, style="",  fname=str(_FONT_REGULAR), uni=True)
            pdf.add_font(_UNICODE_FONT, style="B", fname=str(_FONT_BOLD),    uni=True)
            pdf.add_font(_UNICODE_FONT, style="I", fname=str(_FONT_ITALIC),  uni=True)
            logger.debug("DejaVu Unicode fonts registered successfully.")

        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        # ── Title block ─────────────────────────────────────────────────────────
        _sf(pdf, "B", 16)
        pdf.set_text_color(20, 20, 20)
        pdf.multi_cell(0, 10, _txt(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(120, 120, 120)
        _sf(pdf, "I", 9)
        pdf.cell(
            0, 6,
            _txt(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"),
            new_x="LMARGIN", new_y="NEXT",
        )
        pdf.ln(4)

        # ── Body — strip Markdown symbols, then render paragraph by paragraph ──
        body = _markdown_to_plain(content)
        _sf(pdf, "", 11)
        pdf.set_text_color(30, 30, 30)
        for para in body.split("\n"):
            para = para.strip()
            if not para:
                pdf.ln(3)
                continue
            # Section headers: short lines ending with a colon
            if para.endswith(":") and len(para) < 80:
                _sf(pdf, "B", 12)
                pdf.multi_cell(0, 7, _txt(para), new_x="LMARGIN", new_y="NEXT")
                _sf(pdf, "", 11)
            else:
                pdf.multi_cell(0, 6, _txt(para), new_x="LMARGIN", new_y="NEXT")

        buf = io.BytesIO()
        pdf.output(buf)
        return buf.getvalue()

    except ImportError:
        logger.warning("fpdf2 not installed — returning plain text PDF fallback.")
        return _plain_text_pdf_fallback(title, content)


def _markdown_to_plain(md: str) -> str:
    """Strip common Markdown syntax for plain-text contexts (PDF body)."""
    text = re.sub(r"#{1,6}\s+", "", md)               # headings
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)      # bold
    text = re.sub(r"\*(.+?)\*", r"\1", text)           # italic
    text = re.sub(r"`{1,3}[^`]*`{1,3}", lambda m: m.group(0).strip("`"), text)  # code
    text = re.sub(r"^\s*[-*+]\s+", "• ", text, flags=re.MULTILINE)              # lists
    text = re.sub(r"^\s*\d+\.\s+", lambda m: m.group(0).strip(), text, flags=re.MULTILINE)
    text = re.sub(r"\[(.+?)\]\(.+?\)", r"\1", text)   # links
    text = re.sub(r"\|", " | ", text)                  # tables — keep separators
    return text


def _plain_text_pdf_fallback(title: str, content: str) -> bytes:
    """
    Minimal PDF constructed from raw bytes when fpdf2 is unavailable.
    Returns a valid (though basic) PDF containing the title and content as text.
    """
    body = f"{title}\n\n{content}"
    encoded = body.encode("latin-1", errors="replace")
    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        + b"4 0 obj\n<< /Length " + str(len(encoded) + 50).encode() + b" >>\nstream\nBT\n/F1 12 Tf\n50 750 Td\n"
        + encoded[:2000]
        + b"\nET\nendstream\nendobj\n"
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
        b"xref\n0 6\n"
        b"trailer\n<< /Size 6 /Root 1 0 R >>\n"
        b"startxref\n0\n%%EOF\n"
    )
    return pdf


# ── Quick-action prompt templates ─────────────────────────────────────────────

QUICK_PROMPTS: list[dict[str, str]] = [
    {
        "label": "📋 Lab Manual",
        "prompt": "Generate a complete lab manual for an Engineering Mechanics experiment on verification of the parallelogram law of forces, including aim, apparatus, theory, procedure, observations, calculations, result, and precautions.",
    },
    {
        "label": "❓ Viva Questions",
        "prompt": "Generate 15 viva voce questions with detailed answers for the Engineering Mechanics experiment on simple harmonic motion of a simple pendulum.",
    },
    {
        "label": "📊 Observation Table",
        "prompt": "Create a formatted observation table template for a friction experiment measuring the coefficient of friction on an inclined plane, with appropriate columns and sample readings.",
    },
    {
        "label": "⚠️ Safety Precautions",
        "prompt": "List all important safety precautions to follow during Engineering Mechanics lab experiments involving pulleys, inclined planes, and force measurement.",
    },
    {
        "label": "📝 Evaluation Rubric",
        "prompt": "Generate a detailed evaluation rubric for assessing students in an Engineering Mechanics lab experiment, covering procedure, observation, calculation, result, and viva sections.",
    },
    {
        "label": "🖥️ Virtual Experiment",
        "prompt": "Describe a virtual simulation setup for the Engineering Mechanics experiment on Lami's theorem, including step-by-step virtual procedure, expected observations, and how to analyse results digitally.",
    },
]
