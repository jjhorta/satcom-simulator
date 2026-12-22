"""
CARL chat export (web/backend/app/ai_copilot/chat_export.py).

Loaded by path: the module only needs reportlab for the PDF, which the host
venv may lack, so the PDF test skips itself; the Markdown tests always run.
The endpoint (owner-only, 404 for someone else's chat) is covered inside the
api image by web/backend/tests/test_api_sim.py.
"""
import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "web/backend/app/ai_copilot/chat_export.py"
_spec = importlib.util.spec_from_file_location("chat_export", PATH)
ce = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ce)

CHAT = {
    "id": "3d981fc5-48f8-402c-924b-b576aeb1b046",
    "name": "Design a VDES constellation / Panama: coverage?",
    "created_at": "2026-12-22T10:00:00+00:00",
    "messages": [
        {"role": "user", "content": "Run a throughput simulation", "ts": "2026-12-22T10:00:05+00:00"},
        {"role": "assistant", "ts": "2026-12-22T10:00:40+00:00",
         "tools": [{"name": "submit_simulation", "arguments": '{"mode": "throughput"}'}],
         "content": "## Result\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```\ncode\n```\n\u03bb = 8.45\u00b0 \u2705"},
        {"role": "system", "content": "SECRET SYSTEM PROMPT"},
        {"role": "tool", "content": "RAW TOOL JSON"},
    ],
}


def test_markdown_has_branding_metadata_and_every_turn():
    md = ce.chat_to_markdown(CHAT, "joao")
    assert md.startswith("![ConstellaSim logo](data:image/svg+xml;base64,")
    assert "# ConstellaSim" in md and "constellasim.com" in md
    assert "**Chat:** Design a VDES constellation" in md and "**User:** joao" in md
    assert "## joao \u2014 2026-12-22 10:00 UTC" in md
    assert "## CARL \u2014 2026-12-22 10:00 UTC" in md
    assert "Run a throughput simulation" in md and "| 1 | 2 |" in md
    assert "Tool: `submit_simulation" in md


def test_markdown_never_leaks_system_or_tool_messages():
    md = ce.chat_to_markdown(CHAT, "joao")
    assert "SECRET SYSTEM PROMPT" not in md and "RAW TOOL JSON" not in md


def test_filename_is_safe_and_unique_per_chat():
    name = ce.export_filename(CHAT, "pdf")
    assert name == "carl-design-a-vdes-constellation-panama-cover-3d981fc5.pdf"
    assert name.startswith("carl-") and name.endswith("-3d981fc5.pdf")
    assert all(c.isalnum() or c in "-." for c in name)
    assert ce.export_filename({"id": "abc", "name": "\u00e7\u00e3o!!!"}, "md").endswith(".md")
    assert ce.export_filename({"id": "x", "name": ""}, "md") == "carl-chat-x.md"


def test_markdown_survives_empty_chat():
    md = ce.chat_to_markdown({"id": "e", "name": "Empty", "messages": []}, "u")
    assert "# ConstellaSim" in md


def test_pdf_is_a_real_pdf_with_text():
    pytest.importorskip("reportlab")
    pypdf = pytest.importorskip("pypdf")
    import io
    data = ce.chat_to_pdf(CHAT, "joao")
    assert data[:5] == b"%PDF-"
    text = "".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(data)).pages)
    assert "ConstellaSim" in text and "Run a throughput simulation" in text
    assert "SECRET SYSTEM PROMPT" not in text
    assert "|---|" not in text and "```" not in text   # markdown was rendered, not dumped
