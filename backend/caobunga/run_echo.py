"""The text one invocation prints: observe, eligibility, and exit-detail lines.

`caobunga.run_echo` owns the formatters `loop.py` composes into terminal output
and stop details: the observe-tier dump (`echo_observe`, the one helper that
reads — `store.last_run` and the `probe_fitness` subprocess), the per-pick
`eligibility:` and `unparsed:` echoes (`echo_eligibility`, `echo_unparsed`), the
exit-3 message (`no_task_message`), the denial list both share (`denial_codes`),
and the stop details (`unpinned_exit_detail`, `outcome_exit_detail`,
`suite_exit_detail` and its `non_green_verbs`, `run_tally`,
`baseline_refusal_message`). None of them decides anything: the stop
classifiers and every `drain:` reason literal stay in `loop.py`, where
`test_contract`'s drain guard source-reads them. A leaf module: the flaitron
façade, `models`, `store`, and `suite_verbs` cross in, and nothing calls back
into `loop.py`. Split out of `loop.py` at CBN-EPIC-363.5.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Sequence
from pathlib import Path

from caobunga.flaitron import (
    LAUNCH_BUCKETS,
    Denial,
    NextTask,
    ProjectRead,
    UnparsedRow,
    completed_task_ids,
    eligibility,
    open_task_ids,
    split_park_reason,
)
from caobunga.models import RegistryRecord, RunRecord, Suite, SuiteVerb
from caobunga.store import Store
from caobunga.suite_verbs import probe_fitness


def echo_observe(
    record: RegistryRecord,
    project: ProjectRead,
    store: Store,
    echo: Callable[[str], None] | None,
    retained: Collection[str] = (),
) -> None:
    """`retained` is the drain's `wt-<ID>` denial set (CBN-EPIC-450.6), already in
    `project`'s pick, so the per-task echo agrees with the `next:` line."""
    if echo is None:
        return
    last = store.last_run(record.id)
    next_id = project.candidate.task_id if project.candidate else "(none)"
    last_task = last.task_id if last else "(none)"
    echo(f"id: {record.id}")
    echo(f"tier: {record.tier.value}")
    echo(f"enabled: {str(record.enabled).lower()}")
    echo(f"last: {last_task}")
    echo(f"next: {next_id}")
    echo(probe_fitness(Path(record.path)).render())
    # Per-task as-if-unattended eligibility over the open queue (CBN-EPIC-17.2):
    # what a launching tier would decide, reported without launching.
    # Routine exclusions (completed rows, non-launch buckets) are omitted — the
    # queue, not the whole PLAN.
    done = completed_task_ids(project.tasks)
    still_open = open_task_ids(project.tasks)
    notes = {note.task_id: note for note in project.open_tasknotes}
    for task in project.tasks:
        if task.completed or task.priority.value not in LAUNCH_BUCKETS:
            continue
        allow, reason = eligibility(
            task,
            unattended=True,
            completed_ids=done,
            note=notes.get(task.task_id),
            open_ids=still_open,
            retained=retained,
        )
        verdict = "allow" if allow else "deny"
        echo(f"eligibility: {task.task_id} {verdict}: {reason}")


def echo_eligibility(read: ProjectRead, echo: Callable[[str], None] | None) -> None:
    """One line per headless pick decision — allow and deny alike (CBN-EPIC-17.2).

    Fires on every launching tier since CBN-118, `gated` included, so a refusal
    the operator did not expect always names the row and the reason.
    """
    if echo is None:
        return
    for denial in read.denied:
        echo(f"eligibility: {denial.task_id} deny: {denial.reason}")
    candidate = read.candidate
    if candidate is not None and candidate.eligibility_reason is not None:
        echo(f"eligibility: {candidate.task_id} allow: {candidate.eligibility_reason}")


def echo_unparsed(read: ProjectRead, echo: Callable[[str], None] | None) -> None:
    """One line per PLAN row the grammar dropped — report-only (CBN-119.2).

    Its own helper rather than a branch of `echo_eligibility`: that one prints
    per *pick decision*, and an unparsed row never became a `PlanTask`, so it is
    not a decision at all. It is the queue member the reader could not see.

    **Nothing refuses over a nonzero count**, and `CBN-119.2` re-decided that
    deliberately rather than inheriting it (`docs/CONTRACT.md` §"Marker
    coverage"). A dropped row causes *under*-dispatch, never an unsafe one, so
    the bias-to-refuse `eligibility` applies to the marker does not transfer;
    the row carries no id by definition, so a refusal could not be row-scoped
    the way every other denial here is; and `CHECKBOX_ROW` is loose enough that
    a stray prose checkbox would wedge a whole repo's drain, clearable only by
    committing in someone else's tree.

    What it *does* fix is that `loop.py` never read `coverage` at all: an
    operator who seeded a marker into a shape the grammar still rejects (e.g.
    `[!unattended]`) and ran straight into a drain got no signal that the seed
    had deleted the row. Fires on every launching tier, beside the eligibility
    echoes, so the two halves of "what this dispatch could see" are read
    together.
    """
    if echo is None:
        return
    for row in read.coverage.unparsed_rows:
        echo(f"unparsed: line {row.line} — {row.text}")


def denial_codes(denials: Sequence[Denial]) -> str:
    """`id (code)` list. Shared by the exit-3 message and the drain-exit echo.

    Both answer the same operator question — which rows the headless pick refused
    — so they render it the same way rather than drifting into two formats.
    """
    return ", ".join(
        f"{denial.task_id} ({split_park_reason(denial.reason)[0]})" for denial in denials
    )


def unpinned_exit_detail(candidate: NextTask) -> str:
    return (
        f"{candidate.task_id} not dispatchable on the drain's first read; "
        "not dispatched — check who changed it before re-running"
    )


def outcome_exit_detail(last: RunRecord) -> str:
    """`<id> outcome <value>`, plus the park code when the stop was a park."""
    detail = f"{last.task_id} outcome {last.outcome.value}"
    return f"{detail} ({last.park_reason})" if last.park_reason else detail


def run_tally(runs: Sequence[RunRecord]) -> str:
    """`<id> <outcome>[ <sha8>][ (<park reason>)]` per task the invocation ran, in order."""
    return ", ".join(
        " ".join(
            part
            for part in (
                run.task_id,
                run.outcome.value,
                run.commit_sha[:8] if run.commit_sha else None,
                f"({run.park_reason})" if run.park_reason else None,
            )
            if part
        )
        for run in runs
    )


def suite_exit_detail(last: RunRecord) -> str:
    """`<id> suite <verdict> — <verb> exit <n>[, …]`: every verb that was not green."""
    assert last.suite is not None  # noqa: S101 — `suite_stops` gated this call
    return f"{last.task_id} suite {last.suite.verdict.value} — {non_green_verbs(last.suite)}"


def non_green_verbs(suite: Suite) -> str:
    """`test exit 1, lint timeout`: every verb that was not green, comma-separated.

    Shared by the `suite` drain detail and the pre-launch baseline refusal (CBN-420).
    """
    return ", ".join(_verb_word(verb) for verb in suite.verbs if not _verb_green(verb))


def _verb_green(verb: SuiteVerb) -> bool:
    return verb.exit_code == 0


def _verb_word(verb: SuiteVerb) -> str:
    if verb.exit_code is not None:
        return f"{verb.verb} exit {verb.exit_code}"
    if verb.timed_out:
        return f"{verb.verb} timeout"
    return f"{verb.verb} refused: {verb.refused}"


# A pass prefix on the timed-out verb's last line. The rest of the line is the
# test title, so a word like "error" there is not a failure (CBN-470).
_PASS_TAIL = re.compile(r"^(?:ok\b|PASS(?:ED)?\b|[✓✔])")
_FAIL_PREFIX = re.compile(r"^(?:not ok\b|FAIL(?:ED)?\b|ERROR\b)", re.IGNORECASE)


def passing_tail(detail: str | None) -> bool:
    """The verb's last line is a pass prefix, not a failure prefix (CBN-470)."""
    if not detail:
        return False
    if _FAIL_PREFIX.match(detail):
        return False
    return _PASS_TAIL.match(detail) is not None


def _seconds(duration: float) -> str:
    whole = round(duration)
    if abs(duration - whole) < 0.05:
        return str(whole)
    return f"{duration:.1f}"


def _ceiling_pass_clause(suite: Suite) -> str | None:
    """Name each timed-out verb whose captured tail was still printing passes.

    Only when those verbs are the whole non-green set. A red or refused verb
    beside them keeps the fix-it sentence (CBN-470 review).
    """
    hits = [verb for verb in suite.verbs if verb.timed_out and passing_tail(verb.detail)]
    if not hits:
        return None
    if any(not _verb_green(verb) and verb not in hits for verb in suite.verbs):
        return None
    parts = [f"`just {verb.verb}` hit its {_seconds(verb.duration)}s ceiling" for verb in hits]
    if len(parts) == 1:
        joined = parts[0]
        finish = "rerun once that verb finishes under its ceiling"
    else:
        joined = ", ".join(parts[:-1]) + " and " + parts[-1]
        finish = "rerun once those verbs finish under their ceilings"
    return f"{joined} while the captured tail was still printing passes — {finish}"


def baseline_refusal_message(
    project_id: str, task_id: str, suite: Suite, where: str, *, after: RunRecord | None = None
) -> str:
    """The baseline `UserError`: the invocation finished, and no (further) worker ran (CBN-470).

    A timed-out verb whose last line is still a pass says the ceiling killed it,
    unless another verb is red, refused, or a timeout with no pass tail.
    Every other non-green baseline keeps the fix-it-to-green sentence.

    `after` is this invocation's previous record, on a mid-drain re-baseline
    (CBN-510). A worker did run then, and the red may be its own stacked
    commit's, so the message names that record and blames no one.
    """
    verbs = non_green_verbs(suite)
    if after is None:
        head = (
            f"{project_id}: invocation finished — no worker ran. "
            f"The suite baseline is {suite.verdict.value} on the clean tree before launch "
            f"({verbs}); not dispatching {task_id}"
        )
        fix = " onto a failure it did not cause — fix it to green, then re-run"
    else:
        head = (
            f"{project_id}: invocation finished — {_no_further_worker(after)}. "
            f"The suite baseline is {suite.verdict.value} on the clean tree before the next "
            f"launch ({verbs}); not dispatching {task_id}"
        )
        fix = (
            ". HEAD moved off the last green suite, so the failure is in a commit made "
            "since — fix it to green, then re-run"
        )
    ceiling = _ceiling_pass_clause(suite)
    if ceiling is not None:
        return f"{head}. {ceiling}. {where}"
    return f"{head}{fix}. {where}"


def _no_further_worker(after: RunRecord) -> str:
    commit = f"commit {after.commit_sha[:12]}" if after.commit_sha else "no commit recorded"
    return f"no further worker ran after {after.task_id} ({commit})"


def baseline_unsettled_message(
    project_id: str, task_id: str, moves: int, head: str, *, after: RunRecord | None = None
) -> str:
    """The baseline re-measure cap's `UserError` (CBN-512).

    `HEAD` moved during every baseline, so no suite measured the one a worker
    would launch on. `after` is this invocation's previous record, as in
    `baseline_refusal_message`.
    """
    ran = "no worker ran" if after is None else _no_further_worker(after)
    return (
        f"{project_id}: invocation finished — {ran}. HEAD moved during {moves} baselines "
        f"in a row (now {head[:12]}); not dispatching {task_id}. Something keeps "
        "committing while the suite runs — a suite verb that commits, or another "
        "session — stop it, then re-run."
    )


def no_task_message(project_id: str, denied: list[Denial], unparsed: list[UnparsedRow]) -> str:
    """Exit-3 message; names every safety denial so an empty drain is legible.

    `unparsed` rides on the same line (CBN-119.2). "Nothing to run" is exactly
    where a dropped row misleads most: without it the message names the rows
    that *survived* an operator's botched seed and stays silent about the one
    they were trying to seed. Line numbers, not ids — an unparsed row has no
    parsed id, which is what makes it unparsed.
    """
    base = f"no next task for {project_id}"
    if denied:
        base = (
            f"{base}; {len(denied)} task(s) denied under headless dispatch: {denial_codes(denied)}"
        )
    if unparsed:
        lines = ", ".join(str(row.line) for row in unparsed)
        base = f"{base}; {len(unparsed)} unparsed row(s) — see line {lines}"
    return base
