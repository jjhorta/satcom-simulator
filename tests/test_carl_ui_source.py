"""
Source-level guards for the CARL overlay UI (no browser/JS runtime on the host).

They pin the two things manual testing found wrong, so they cannot silently
come back:
  * assistant answers were printed raw (whitespace-pre-wrap) instead of being
    rendered as Markdown;
  * the overlay could only sit on the right and covered the data being read.
What they do NOT prove is how it looks: that still needs eyes on the portal.
"""
import json
from pathlib import Path

FE = Path(__file__).resolve().parents[1] / "web/frontend"
SRC = FE / "src"


def test_assistant_messages_go_through_the_markdown_renderer():
    chat = (SRC / "components/CopilotChat.tsx").read_text()
    assert "import Markdown from './Markdown'" in chat
    assert "<Markdown>{msg.content}</Markdown>" in chat
    # the raw dump must only remain for the user's own text
    assert chat.count("{msg.content}") == 2, "assistant content must not be printed raw"
    raw = chat.split("<Markdown>{msg.content}</Markdown>")[1].split("{msg.content}")[0]
    assert "whitespace-pre-wrap" in raw, "user text keeps its line breaks"


def test_markdown_renderer_does_not_allow_raw_html_or_empty_links():
    md = (SRC / "components/Markdown.tsx").read_text()
    assert "remarkGfm" in md                      # tables, strikethrough
    imports = [ln for ln in md.splitlines() if ln.startswith("import ")]
    assert not any("rehype" in ln for ln in imports), "LLM text must never inject HTML"
    assert "!href ? <span>" in md, "a stripped javascript: link must not become href=''"
    assert 'rel="noopener noreferrer"' in md


def test_markdown_dependencies_are_declared():
    deps = json.loads((FE / "package.json").read_text())["dependencies"]
    assert "react-markdown" in deps and "remark-gfm" in deps


def test_overlay_can_sit_on_either_side_and_remembers_it():
    ui = (SRC / "store/carlUiStore.ts").read_text()
    assert "export type CarlSide = 'left' | 'right'" in ui
    assert "toggleSide" in ui and "side: s.side" in ui, "side must be persisted"

    ov = (SRC / "components/CarlOverlay.tsx").read_text()
    for needle in ("Move CARL to the left", "Move CARL to the right", "left-4", "right-4",
                   "left-0", "right-0", "md:border-r", "md:border-l"):
        assert needle in ov, needle
    # full screen has no side, so the toggle is hidden there
    assert "size !== 'full' &&" in ov
