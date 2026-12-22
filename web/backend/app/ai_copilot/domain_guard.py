"""Domain guardrail for CARL — hard enforcement before the LLM."""
from __future__ import annotations

import re

# ── Off-topic patterns (blocked BEFORE reaching the LLM) ──────────────────
# If the user message matches any of these, reject with a canned response.

OFF_TOPIC_PATTERNS: list[tuple[str, str]] = [
    # Code generation
    (r"\b(write|create|generate|show me|give me)\b.*\b(python|javascript|java|c\+\+|code|script|program)\b",
     "code request"),
    (r"\b(hanoi|tower of hanoi|binary tree|sorting algorithm|fibonacci|factorial|hello world)\b",
     "programming exercise"),
    (r"\b(def |import |function |class \w+:|print\(|console\.log)\b",
     "code snippet"),
    # Off-topic domains
    (r"\b(recipe|cook|baking|cake|food|meal|dinner)\b", "cooking"),
    (r"\b(sex|sexual|explicit|nsfw|erotic)\b", "adult content"),
    (r"\b(joke|funny|humor|laugh|comedy)\b", "entertainment"),
    (r"\b(politics|election|president|government policy)\b", "politics"),
    (r"\b(weather forecast|rain tomorrow|temperature today)\b", "weather forecast"),
    (r"\b(sports|football|soccer|basketball|nba|nfl)\b", "sports"),
    (r"\b(girlfriend|boyfriend|dating|marriage advice)\b", "personal advice"),
    (r"\b(do my homework|essay|paper writing|literature review)\b", "homework"),
]

# ── Hard blocks: rejected even when the message names satellites ───────────
# The domain-keyword short-circuit below used to run FIRST, so "write a poem
# about satellites" or "write a python script to compute satellite coverage"
# sailed through because they contained "satellites"/"coverage". These
# patterns are explicit requests for something CARL does not do, so they win
# over any domain word.

HARD_BLOCK_PATTERNS: list[tuple[str, str]] = [
    # Code generation
    (r"\b(write|create|generate|show me|give me|send me)\b.*\b(python|javascript|java|c\+\+|code|script|program|sql|bash)\b",
     "code request"),
    (r"\b(def |import |function |class \w+:|print\(|console\.log)", "code snippet"),
    # Creative writing
    (r"\b(poem|poetry|haiku|sonnet|limerick|ballad|lyrics|song|verse)\b",
     "creative writing"),
    (r"\b(write|tell|create|generate)\b[^\n]{0,40}\b(story|tale|joke|rhyme|rap|novel|fiction|essay)\b",
     "creative writing"),
]

# ── Domain keywords (if ANY present, topic is valid) ──────────────────────
DOMAIN_KEYWORDS = [
    "satellite", "constellation", "orbit", "orbital", "inclination", "altitude",
    "coverage", "heatmap", "link budget", "snr", "rf", "frequency", "ghz", "mhz",
    "latency", "simulation", "walker", "sso", "leo", "geo", "megaconstellation",
    "vdes", "ais", "5g", "lte", "starlink", "ku", "band", "elevation",
    "isotropic", "path loss", "fspl", "rain", "attenuation", "antenna",
    "ground station", "gateway", "feeder", "uplink", "downlink", "bandwidth",
    "throughput", "dbw", "dbm", "watt", "transmitter", "receiver", "modulation",
    "constellasim", "satsim", "galileo", "iridium", "oneweb", "telesat",
    "emission", "doppler", "azimuth", "sky", "horizon", "visible",
    "sweep", "batch", "parametric", "geometric", "phasing", "planes",
    # Added with the newer modes — without these a maritime/demand question
    # only passes the guard by luck (ambiguous messages are allowed).
    "maritime", "vessel", "ship", "fleet", "sailing", "demand", "terminals",
    "animation", "animate", "revisit", "handover", "availability", "gap",
    "isl", "bentpipe", "bent-pipe", "regenerative", "store-and-forward",
    "footprint", "dual-hop", "dual hop",
]

DOMAIN_RE = re.compile("|".join(re.escape(k) for k in DOMAIN_KEYWORDS), re.I)


def check_domain(message: str) -> str | None:
    """
    Returns None if the message is on-domain or ambiguous (allow through),
    or a reason string if it should be blocked.
    """
    msg_lower = message.lower()

    # Explicit "write me code / a poem" requests are blocked even when the
    # sentence mentions satellites: the domain word is not a free pass.
    for pattern, reason in HARD_BLOCK_PATTERNS:
        if re.search(pattern, msg_lower):
            return reason

    # If it contains domain keywords, allow (even if it also matches off-topic)
    if DOMAIN_RE.search(msg_lower):
        return None

    # Check off-topic patterns
    for pattern, reason in OFF_TOPIC_PATTERNS:
        if re.search(pattern, msg_lower):
            return reason

    # No domain keywords and no off-topic match → ambiguous, allow through
    # (the LLM persona will guide it back)
    return None


REFUSAL_TEMPLATE = (
    "I'm CARL — a constellation engineering specialist. I can't help with {reason}.\n\n"
    "I *can* design constellations, run coverage and RF link-budget heatmaps, "
    "compute revisit times and throughput with demand overlays, model maritime "
    "fleet connectivity, animate coverage over time, sweep parameters, and "
    "compare latencies. "
    "Try: *\"Design a VDES constellation for Panama Canal coverage\"*"
)
