"""
test_pdf_unicode.py — LabForge AI
Verifies that generate_pdf_bytes() correctly handles Unicode characters that
previously caused FPDFUnicodeEncodingException with the Latin-1 Helvetica font.

Test coverage:
  1. No exception is raised when the content contains em dash, °, ±, Δ, μ.
  2. The PDF bytes produced are a valid PDF (starts with %PDF-).
  3. The Unicode characters are actually present in the extracted text — not
     silently dropped or replaced (requires DejaVu fonts to be present).
  4. Fallback mode: when fonts are patched as missing, _sanitize_for_latin1()
     replaces characters with ASCII equivalents and no exception is raised.

Run:
    python test_pdf_unicode.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

# ── Make sure the project root is on sys.path so imports resolve ───────────────
sys.path.insert(0, str(Path(__file__).parent))

# Stub out streamlit before importing utils (utils imports st at module level)
import types

_st_stub = types.ModuleType("streamlit")
_st_stub.session_state = {}  # type: ignore[attr-defined]
sys.modules.setdefault("streamlit", _st_stub)

# Stub api module (utils imports new_thread_id from api)
_api_stub = types.ModuleType("api")
_api_stub.new_thread_id = lambda: "test-thread-id"  # type: ignore[attr-defined]
sys.modules.setdefault("api", _api_stub)

from utils import (  # noqa: E402  (import after path setup)
    _sanitize_for_latin1,
    _unicode_fonts_available,
    generate_pdf_bytes,
)

# ── Test content containing the target Unicode characters ──────────────────────
UNICODE_TITLE   = "Lab Manual — Verification of Lami\u2019s Theorem (\u0394 forces)"
UNICODE_CONTENT = """\
Aim:
To verify Lami\u2019s theorem for a system of three concurrent coplanar forces.

Theory:
Temperature difference: \u0394T = T\u2082 \u2212 T\u2081
Tolerance: \u00b115%
Angle of inclination: 30\u00b0
Coefficient of friction \u03bc = 0.35
Force ratio expressed using \u0394 = change in quantity

Common symbols used in this experiment:
  \u2014 em dash separator
  \u00b1 plus-minus
  \u00b0 degree
  \u0394  Delta (change)
  \u03bc  mu (micro / coefficient)
  \u00b2 superscript-2  (e.g. m/s\u00b2)
  \u221a  square root
  \u2248  approximately equal

Observation Table:
| S.No | Weight (N) | Angle (\u00b0) | Force (\u03bcN) |
|------|-----------|------------|------------|
| 1    | 9.81      | 30\u00b0        | 100 \u00b5N    |
| 2    | 19.62     | 60\u00b0        | 200 \u00b5N    |

Result:
Lami\u2019s theorem is verified. \u0394 < 2\u00b0. \u00b5 \u2248 0.35 \u00b1 0.02.
"""

# Characters we expect to find somewhere in the extracted PDF text
EXPECTED_UNICODE_CHARS = [
    "\u2014",  # em dash —
    "\u00b0",  # degree °
    "\u00b1",  # plus-minus ±
    "\u0394",  # Delta Δ
    "\u03bc",  # mu μ
]

# ASCII equivalents used by _sanitize_for_latin1() when the font is unavailable
EXPECTED_ASCII_SUBS = {
    "\u2014": "--",
    "\u00b0": " deg",
    "\u00b1": "+/-",
    "\u0394": "Delta",
    "\u03bc": "mu",
}


class TestGeneratePdfBytes(unittest.TestCase):
    """Tests for generate_pdf_bytes() in utils.py."""

    # ── 1. No exception — Unicode font active ─────────────────────────────────
    def test_no_exception_unicode_font(self) -> None:
        """generate_pdf_bytes() must not raise any exception with Unicode content."""
        try:
            pdf_bytes = generate_pdf_bytes(UNICODE_TITLE, UNICODE_CONTENT)
        except Exception as exc:  # noqa: BLE001
            self.fail(
                f"generate_pdf_bytes() raised {type(exc).__name__}: {exc}\n"
                "This is the Unicode encoding crash — the fix did not work."
            )
        self.assertIsInstance(pdf_bytes, bytes, "Return value must be bytes.")
        self.assertGreater(len(pdf_bytes), 100, "PDF bytes are suspiciously small.")

    # ── 2. Valid PDF header ────────────────────────────────────────────────────
    def test_valid_pdf_header(self) -> None:
        """Output bytes must start with the %PDF- magic header."""
        pdf_bytes = generate_pdf_bytes(UNICODE_TITLE, UNICODE_CONTENT)
        self.assertTrue(
            pdf_bytes.startswith(b"%PDF-"),
            f"PDF bytes do not start with %PDF-. Got: {pdf_bytes[:20]!r}",
        )

    # ── 3. Unicode characters present in extracted text ───────────────────────
    def test_unicode_chars_in_extracted_text(self) -> None:
        """
        When DejaVu fonts are present, the Unicode characters must survive into
        the extracted PDF text — they must NOT be silently dropped or replaced.
        Skips gracefully if pypdf is not installed.
        """
        if not _unicode_fonts_available():
            self.skipTest(
                "DejaVu font files not found — skipping extraction test. "
                "Unicode font path not active."
            )

        try:
            import pypdf  # noqa: F401
        except ImportError:
            self.skipTest("pypdf not installed — skipping text extraction test.")

        import io
        import pypdf as _pypdf

        pdf_bytes = generate_pdf_bytes(UNICODE_TITLE, UNICODE_CONTENT)
        reader = _pypdf.PdfReader(io.BytesIO(pdf_bytes))

        extracted = ""
        for page in reader.pages:
            extracted += page.extract_text() or ""

        missing = [ch for ch in EXPECTED_UNICODE_CHARS if ch not in extracted]

        if missing:
            char_names = {
                "\u2014": "em dash (U+2014 —)",
                "\u00b0": "degree (U+00B0 °)",
                "\u00b1": "plus-minus (U+00B1 ±)",
                "\u0394": "Delta (U+0394 Δ)",
                "\u03bc": "mu (U+03BC μ)",
            }
            desc = ", ".join(char_names.get(c, repr(c)) for c in missing)
            self.fail(
                f"Unicode characters missing from extracted PDF text: {desc}\n"
                f"Extracted text sample (first 600 chars):\n{extracted[:600]}"
            )

    # ── 4. Fallback: fonts missing → ASCII substitution, no crash ─────────────
    def test_fallback_ascii_substitution_no_crash(self) -> None:
        """
        When font files are patched as missing, _sanitize_for_latin1() must
        replace Unicode characters with ASCII equivalents — no exception raised.
        """
        with patch("utils._unicode_fonts_available", return_value=False):
            try:
                pdf_bytes = generate_pdf_bytes(UNICODE_TITLE, UNICODE_CONTENT)
            except Exception as exc:  # noqa: BLE001
                self.fail(
                    f"Fallback path raised {type(exc).__name__}: {exc}\n"
                    "PDF export must not crash even without Unicode fonts."
                )
        self.assertTrue(
            pdf_bytes.startswith(b"%PDF-"),
            "Fallback PDF must still produce valid PDF bytes.",
        )

    # ── 5. _sanitize_for_latin1 unit tests ────────────────────────────────────
    def test_sanitize_em_dash(self) -> None:
        self.assertEqual(_sanitize_for_latin1("a\u2014b"), "a--b")

    def test_sanitize_degree(self) -> None:
        self.assertEqual(_sanitize_for_latin1("30\u00b0"), "30 deg")

    def test_sanitize_plusminus(self) -> None:
        self.assertEqual(_sanitize_for_latin1("\u00b1 5%"), "+/- 5%")

    def test_sanitize_delta(self) -> None:
        self.assertEqual(_sanitize_for_latin1("\u0394T"), "DeltaT")

    def test_sanitize_mu(self) -> None:
        # U+03BC (Greek mu) — used for engineering coefficients
        self.assertEqual(_sanitize_for_latin1("\u03bc = 0.35"), "mu = 0.35")

    def test_sanitize_micro_sign(self) -> None:
        # U+00B5 (micro sign) — distinct code point from Greek mu
        self.assertEqual(_sanitize_for_latin1("100 \u00b5N"), "100 uN")

    def test_sanitize_all_together(self) -> None:
        """All five target chars replaced in one string."""
        raw = "T\u2014\u0394T = 5\u00b0 \u00b1 0.1, \u03bc = 0.35"
        result = _sanitize_for_latin1(raw)
        self.assertNotIn("\u2014", result)
        self.assertNotIn("\u0394",  result)
        self.assertNotIn("\u00b0",  result)
        self.assertNotIn("\u00b1",  result)
        self.assertNotIn("\u03bc",  result)

    def test_sanitize_latin1_passthrough(self) -> None:
        """ASCII and standard Latin-1 text must pass through unchanged."""
        plain = "The quick brown fox (1.23 m/s)"
        self.assertEqual(_sanitize_for_latin1(plain), plain)

    # ── 6. Font availability check ────────────────────────────────────────────
    def test_font_files_present(self) -> None:
        """
        The three DejaVu font files must exist in assets/fonts/.
        Failure here means the font download step was skipped.
        """
        fonts_dir = Path(__file__).parent / "assets" / "fonts"
        for fname in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf"):
            fpath = fonts_dir / fname
            self.assertTrue(
                fpath.is_file(),
                f"Font file missing: {fpath}\nRun the download step first.",
            )


# ── Runner ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    loader  = unittest.TestLoader()
    suite   = loader.loadTestsFromTestCase(TestGeneratePdfBytes)
    runner  = unittest.TextTestRunner(verbosity=2)
    result  = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
