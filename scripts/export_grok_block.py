#!/usr/bin/env python3
"""Replace a snapshot Grok block with the selected public variant.

Long tokens from the pre-swap marker span must not remain anywhere in the
snapshot tree. Messages name the file and never the token.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

START = "<!-- grok-tasknotes:start -->"
END = "<!-- grok-tasknotes:end -->"
TOKEN = re.compile(r"\b[A-Za-z0-9_-]{25,}\b")


def marker_span(text: str) -> str:
    """Return the single ordered marker span, including both markers."""
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError("missing or duplicate grok-tasknotes markers")
    start = text.index(START)
    end = text.index(END)
    if start >= end:
        raise ValueError("reversed grok-tasknotes markers")
    return text[start : end + len(END)]


def apply_variant(agents_text: str, variant_text: str) -> tuple[str, list[str]]:
    """Swap the marker span for the variant. Return the text and pre-swap tokens."""
    span = marker_span(agents_text)
    expected = variant_text.rstrip("\n")
    if marker_span(expected) != expected:
        raise ValueError("selected variant is not one grok-tasknotes block")
    start = agents_text.index(START)
    end = agents_text.index(END) + len(END)
    updated = agents_text[:start] + expected + agents_text[end:]
    if marker_span(updated) != expected:
        raise ValueError("snapshot grok block does not match the selected variant")
    return updated, TOKEN.findall(span)


def leaking_file(snapshot: Path, tokens: list[str]) -> Path | None:
    """First regular file under snapshot, outside .git, that still holds a token."""
    if not tokens:
        return None
    encoded = [token.encode("ascii") for token in tokens]
    for path in snapshot.rglob("*"):
        if not path.is_file() or path.is_symlink() or ".git" in path.parts:
            continue
        data = path.read_bytes()
        if any(token in data for token in encoded):
            return path
    return None


def swap(agents: Path, variant: Path, snapshot: Path) -> None:
    """Write the public block, then refuse a snapshot that still holds a token."""
    if not agents.is_file():
        raise ValueError(f"missing {agents}")
    if not variant.is_file():
        raise ValueError(f"missing selected variant {variant}")
    updated, tokens = apply_variant(agents.read_text(), variant.read_text())
    agents.write_text(updated)
    leak = leaking_file(snapshot, tokens)
    if leak is not None:
        raise ValueError(f"private grok identifier remains in {leak}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agents", type=Path)
    parser.add_argument("variant", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args(argv)
    try:
        swap(args.agents, args.variant, args.snapshot)
    except ValueError as exc:
        print(f"export grok block: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
