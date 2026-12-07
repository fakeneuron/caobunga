"""Parent-only fleet presentation; children and dispatch policy stay unchanged."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from rich.table import Table
from rich.text import Text

from caobunga.echo_style import style_line
from caobunga.fleet import FleetLeg
from caobunga.models import InvocationResult, StopReason
from caobunga.recovery import baseline_unsettled
from caobunga.store import Store

_PREFIX = re.compile(r"^(\[[^\]]+\] )(.*)$")
_DENIAL = re.compile(r"^eligibility: \S+ deny: ")
_DENIED_RECOVERY = "recovery: Review remaining tasks and each denial:"
_JUST_MISSING_EXIT = 5


def fleet_line(line: str, *, styled: bool, verbose: bool) -> str | None:
    """Keep operational lines and receipt pointers; compact only known skip chatter."""
    match = _PREFIX.match(line)
    if match is None:
        return line
    prefix, body = match.groups()
    if not verbose and (
        _DENIAL.match(body)
        or body.startswith(_DENIED_RECOVERY)
        or body.startswith("no next task for ")
    ):
        return None
    # Bare keys inside the YAML dump (notably `suite:`) stay plain, as in run.
    style_body = styled and (not body.endswith(":") or body == "run:")
    return prefix + (style_line(body) if style_body else body)


def _denials(receipt: InvocationResult) -> str:
    counts = Counter(item.reason.partition(" — ")[0] for item in receipt.denials)
    return ", ".join(f"{count} {reason}" for reason, count in counts.items())


def _baseline_action(receipt: InvocationResult, fixed: str) -> str:
    """A mid-drain baseline stop names the task before it; the cap keeps its own step (CBN-512)."""
    if baseline_unsettled(receipt.detail) and receipt.recovery:
        return receipt.recovery[0]
    # A missing `just` (exit 5) is the machine's state, as in `recovery._baseline_recovery`.
    if not receipt.run_records or receipt.legacy_exit_code == _JUST_MISSING_EXIT:
        return fixed
    # Run records are named `{stamp}-{task}.yaml` (`Store.run_file`).
    task = Path(receipt.run_records[-1]).stem.partition("-")[2]
    log = "; inspect suite log in receipt" if receipt.suite_log else "; suite log not saved"
    return f"Fix baseline after {task}; keep its commit{log}"


def next_action(leg: FleetLeg) -> str:
    """A compact recovery with full park questions; no inference that a task ran."""
    receipt = leg.receipt
    if receipt is None:
        return "Inspect child output; receipt unavailable"
    parks = "\n".join(park.handoff() for park in receipt.parked)
    if not receipt.successful:
        actions = {
            "active-run": "Wait for active run; inspect its receipt",
            "baseline": "Fix baseline; inspect suite log in receipt",
            "dirty-tree": "Review tree; commit, stash or discard attended",
        }
        recovery = actions.get(
            receipt.stop_reason,
            receipt.recovery[0] if receipt.recovery else receipt.detail,
        )
        if receipt.stop_reason is StopReason.BASELINE:
            recovery = _baseline_action(receipt, recovery)
        if parks:
            return f"{parks}\n{recovery}"
        return parks or recovery
    if parks:
        return parks
    if receipt.denials:
        return f"Review denied rows: {_denials(receipt)}"
    return "None — approved scope finished"


def _run_cells(leg: FleetLeg, store: Store) -> tuple[str, str]:
    receipt = leg.receipt
    if receipt is None:
        return "—", "—"
    if not receipt.run_records:
        return "—", "0"
    # Resolve exact basenames in this store, never arbitrary receipt paths or
    # another record for the same task. Keep missing/corrupt evidence unknown.
    runs = [store.load_run(leg.slug, Path(path).name) for path in receipt.run_records]
    runs = [
        run
        if run is not None
        and run.invocation_id == receipt.invocation_id
        and run.project == leg.slug
        else None
        for run in runs
    ]
    tasks = "\n".join(run.task_id if run is not None else "record unavailable" for run in runs)
    commits = str(
        sum(
            run.commit_sha is not None
            and (run.worktree is None or run.worktree.landing == "landed")
            for run in runs
            if run is not None
        )
    )
    if any(run is None for run in runs):
        commits = "unknown"
    return tasks, commits


def _attention(leg: FleetLeg) -> int:
    if not leg.passes_fold:
        return 0
    if leg.exit_code == 2:
        return 1
    return 3 if leg.exit_code == 3 else 2


def receipt_table(
    legs: Sequence[FleetLeg], store: Store, *, styled: bool, width: int = 140
) -> Table:
    """Attention-first display only; stable within groups, dispatch order unchanged."""
    table = Table(title="fleet", show_lines=True)
    columns = (
        (
            "id",
            "exit",
            "meaning",
            "tasks run",
            "commits",
            "tier",
            "duration",
            "next action",
        )
        if width >= 120
        else ("id", "result / next action")
    )
    for name in columns:
        table.add_column(name)
    for leg in sorted(legs, key=_attention):
        tasks, commits = _run_cells(leg, store)
        tone = "red" if not leg.passes_fold else "yellow" if leg.exit_code == 2 else "green"
        meaning = Text(leg.meaning, style=tone if styled else "")
        tier = leg.receipt.tier.value if leg.receipt and leg.receipt.tier else "—"
        if width < 120:
            detail = Text.assemble(
                Text(f"exit {leg.exit_code} · "),
                meaning,
                f" · {leg.seconds:.0f}s\n",
                f"tasks run: {tasks.replace(chr(10), ', ')} · commits: {commits}\n",
                f"tier: {tier}\n{next_action(leg)}",
            )
            table.add_row(Text(leg.slug), detail)
            continue
        # Text objects keep receipt-controlled brackets literal (Rich markup is
        # not a report format and must not eat task IDs or recovery questions).
        table.add_row(
            Text(leg.slug),
            Text(str(leg.exit_code)),
            meaning,
            Text(tasks),
            Text(commits),
            Text(tier),
            Text(f"{leg.seconds:.0f}s"),
            Text(next_action(leg)),
        )
    return table
