"""
CARL's domain guard (web/backend/app/ai_copilot/domain_guard.py).

Reported from manual testing: asking CARL to "write a poem about satellites"
produced a poem — the domain-keyword shortcut ran BEFORE the off-topic
patterns, so naming satellites was a free pass, and creative-writing
requests were not patterns at all.

The module is loaded by file path because it lives under web/backend and has
no imports beyond `re`, so it runs in the host suite.
"""

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DG_PATH = REPO / "web/backend/app/ai_copilot/domain_guard.py"

_spec = importlib.util.spec_from_file_location("domain_guard", DG_PATH)
dg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dg)


def test_poem_about_satellites_is_blocked():
    """The reported case: a domain word must not let a poem through."""
    assert dg.check_domain("write a poem about satellites") == "creative writing"


def test_other_creative_requests_are_blocked():
    for msg in (
        "write me a haiku about orbits",
        "tell me a joke about Starlink",
        "write a story about a satellite",
        "write song lyrics about the ISS",
        "compose a limerick about inclination",
    ):
        assert dg.check_domain(msg) == "creative writing", msg


def test_code_requests_with_domain_words_are_blocked():
    for msg in (
        "write a python script to compute satellite coverage",
        "show me code to plot the coverage heatmap",
        "generate a script that runs the throughput simulation",
    ):
        assert dg.check_domain(msg) == "code request", msg

    assert dg.check_domain("def coverage(x): return x") == "code snippet"


def test_real_domain_questions_still_pass():
    for msg in (
        "Run a throughput simulation for 66 satellites with a rural demand profile",
        "Design a VDES constellation for Panama Canal coverage",
        "What is the orbital period at 780 km?",
        "Compare bent-pipe and regenerative ISL latency",
        "How many vessels fit on the Titan corridor?",
        "Explain how the heatmap simulation works",
        "What does inclination do?",
        "Run a maritime simulation with 12 vessels on silk_vein",
        "Is there a novel way to phase the planes?",
        "Give me the revisit time over tanger_med",
    ):
        assert dg.check_domain(msg) is None, msg


def test_soft_off_topic_without_domain_words_is_still_blocked():
    assert dg.check_domain("give me a recipe for cake") == "cooking"
    assert dg.check_domain("who will win the football match?") == "sports"
