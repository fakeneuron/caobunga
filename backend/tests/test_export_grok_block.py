"""The public-export Grok splice keeps private tokens out of a snapshot."""

from __future__ import annotations

import importlib.util
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "export_grok_block.py"
START = "<!-- grok-tasknotes:start -->"
END = "<!-- grok-tasknotes:end -->"
FIXTURE_ID = "privatedriveidentifiervalue1"

_spec = importlib.util.spec_from_file_location("export_grok_block", SCRIPT)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)


def _block(body: str) -> str:
    return f"{START}\n{body}\n{END}"


def _run(agents: Path, variant: Path, snapshot: Path) -> tuple[int, str, str]:
    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = _module.main([str(agents), str(variant), str(snapshot)])
    return code, stdout.getvalue(), stderr.getvalue()


def test_replaces_the_span_and_keeps_surrounding_text(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text(f"# Local\n\n{_block('secret ' + FIXTURE_ID)}\n\n## After\n")
    variant = tmp_path / "public.md"
    public = _block("public safe")
    variant.write_text(public + "\n")
    code, stdout, stderr = _run(agents, variant, tmp_path)
    assert code == 0, stderr
    assert agents.read_text() == f"# Local\n\n{public}\n\n## After\n"
    assert FIXTURE_ID not in stderr
    assert FIXTURE_ID not in stdout


def test_malformed_blocks_do_not_write(tmp_path: Path) -> None:
    variant = tmp_path / "public.md"
    variant.write_text(_block("public safe") + "\n")
    cases = ("no markers\n", _block("one") + _block("two"), f"{END}\n{START}\n")
    for text in cases:
        agents = tmp_path / "AGENTS.md"
        agents.write_text(text)
        before = agents.read_bytes()
        code, _stdout, _stderr = _run(agents, variant, tmp_path)
        assert code == 1
        assert agents.read_bytes() == before


def test_leftover_token_fails_without_echoing_it(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text(_block("secret " + FIXTURE_ID) + "\n")
    (tmp_path / "notes.md").write_text(f"copied {FIXTURE_ID}\n")
    variant = tmp_path / "public.md"
    variant.write_text(_block("public safe") + "\n")
    code, stdout, stderr = _run(agents, variant, tmp_path)
    assert code == 1
    assert "notes.md" in stderr
    assert FIXTURE_ID not in stderr
    assert FIXTURE_ID not in stdout


def test_variant_must_itself_be_one_block(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text(_block("secret " + FIXTURE_ID) + "\n")
    before = agents.read_bytes()
    variant = tmp_path / "public.md"
    variant.write_text("not a block\n")
    code, _stdout, _stderr = _run(agents, variant, tmp_path)
    assert code == 1
    assert agents.read_bytes() == before
