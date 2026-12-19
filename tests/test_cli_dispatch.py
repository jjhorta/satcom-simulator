"""Every CLI subparser must have a dispatch branch in main().

A parser without `elif args.mode == '<name>'` silently exits 0 and runs nothing
(happened for heatmap-time and throughput).
"""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "satsim_radio.py").read_text()


def test_every_subparser_is_dispatched():
    parsers = set(re.findall(r"subparsers\.add_parser\(\s*'([^']+)'", SRC))
    dispatched = set(re.findall(r"args\.mode == '([^']+)'", SRC))
    assert parsers, "no subparsers found"
    assert parsers - dispatched == set(), f"parsers without dispatch: {parsers - dispatched}"
