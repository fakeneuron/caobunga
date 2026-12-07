"""Evidence and presentation regressions from the 26-project CBN-480 survey."""

from dataclasses import replace
from io import StringIO
from pathlib import Path

import click
import pytest
from rich.console import Console

from caobunga.fleet import FleetLeg, fleet_exit
from caobunga.fleet_output import fleet_line, next_action, receipt_table
from caobunga.models import (
    ExecutionTier,
    InvocationDenial,
    InvocationPark,
    InvocationResult,
    InvocationStatus,
    Outcome,
    RunRecord,
    StopReason,
    WorktreeRun,
    utc_now,
)
from caobunga.store import Store


def _receipt(**updates: object) -> InvocationResult:
    now = utc_now()
    return InvocationResult.model_validate(
        {
            "invocation_id": "20261109T132824882Z",
            "receipt_id": "20261109T132824882Z-abc",
            "project": "app",
            "started_at": now,
            "finished_at": now,
            "status": InvocationStatus.COMPLETE,
            "stop_reason": StopReason.INCOMPLETE,
            "successful": True,
            "approved_scope_finished": True,
            "legacy_exit_code": 0,
            "tier": ExecutionTier.PROCEED_ON_GREEN,
            **updates,
        }
    )


def _render(legs: list[FleetLeg], store: Store, width: int = 180) -> str:
    out = StringIO()
    Console(file=out, width=width).print(receipt_table(legs, store, styled=False, width=width))
    return out.getvalue()


@pytest.mark.parametrize(
    "body",
    [
        "eligibility: APP-1 deny: parked — resume attended",
        "recovery: Review remaining tasks and each denial: resolve dependencies",
        "no next task for app; 1 task(s) denied",
    ],
)
def test_compact_hides_only_known_skip_chatter_verbose_restores_it(body: str) -> None:
    line = f"[app] {body}"
    assert fleet_line(line, styled=False, verbose=False) is None
    assert fleet_line(line, styled=False, verbose=True) == line


@pytest.mark.parametrize(
    "body",
    [
        "eligibility: APP-1 allow withdrawn: baseline-red — not launching",
        "baseline: red — lint 1 13.3s",
        "suite: waiting for suite.lock",
        "recovery: The invocation finished and no worker ran.",
        "invocation-record: /var/invocations/example.yaml",
        "run:",
        "summary: a result",
        "park: APP-1 input-needed — Keep [v1] or v2?",
        "unexpected child error",
    ],
)
def test_compact_preserves_operational_evidence_and_unknown_lines(body: str) -> None:
    assert fleet_line(f"[app] {body}", styled=False, verbose=False) == f"[app] {body}"


def test_parent_styles_body_without_changing_slug_or_plain_stream() -> None:
    line = "[app] launch: APP-1"
    styled = fleet_line(line, styled=True, verbose=False)
    assert styled == "[app] 🚀 " + click.style("launch:", fg="green", bold=True) + " APP-1"
    assert fleet_line(line, styled=False, verbose=False) == line
    assert fleet_line("fleet: 2 projects", styled=True, verbose=False) == "fleet: 2 projects"
    assert fleet_line("[app] suite:", styled=True, verbose=False) == "[app] suite:"


def test_receipt_counts_every_close_but_no_earlier_or_unreferenced_run(tmp_path: Path) -> None:
    store = Store(tmp_path)
    receipt = _receipt()
    paths = []
    for task, invocation in [
        ("APP-0", "earlier"),
        ("APP-1", receipt.invocation_id),
        ("APP-2", receipt.invocation_id),
        ("APP-3", receipt.invocation_id),
    ]:
        path = store.write_run(
            RunRecord(
                schema_version=1,
                project="app",
                task_id=task,
                invocation_id=invocation,
                outcome=Outcome.CLOSED,
                commit_sha="a" * 40,
                closed_at=utc_now(),
                summary="done",
            )
        )
        if task in {"APP-1", "APP-2"}:
            paths.append(str(path))
    receipt = receipt.model_copy(update={"run_records": paths, "task_id": "APP-99"})
    leg = FleetLeg("app", 0, 12, receipt=receipt)
    table = receipt_table([leg], store, styled=False)
    assert [str(cell) for cell in table.columns[3]._cells] == ["APP-1\nAPP-2"]
    assert [str(cell) for cell in table.columns[4]._cells] == ["2"]
    output = _render([leg], store)
    assert "proceed-on-green" in output
    assert "APP-99" not in output and "APP-0" not in output and "APP-3" not in output


def test_missing_record_is_unknown_and_never_opens_receipt_paths(tmp_path: Path) -> None:
    outside = tmp_path / "outside.yaml"
    outside.write_text("not a record")
    receipt = _receipt(run_records=[str(outside)])
    output = _render([FleetLeg("app", 0, 0, receipt=receipt)], Store(tmp_path / "home"))
    assert "record unavailable" in output and "unknown" in output


@pytest.mark.parametrize("corrupt", [False, True])
def test_missing_exact_reference_cannot_be_replaced_by_same_task_record(
    tmp_path: Path, corrupt: bool
) -> None:
    store = Store(tmp_path)
    receipt = _receipt()
    store.write_run(
        RunRecord(
            schema_version=1,
            project="app",
            task_id="APP-1",
            invocation_id=receipt.invocation_id,
            outcome=Outcome.CLOSED,
            commit_sha="a" * 40,
            closed_at=utc_now(),
            summary="different file",
        )
    )
    missing = store.runs_dir("app") / "20260101T000000000Z-APP-1.yaml"
    if corrupt:
        missing.write_text("not: [valid")
    receipt = receipt.model_copy(update={"run_records": [str(missing)]})
    output = _render([FleetLeg("app", 0, 0, receipt=receipt)], store)
    assert "record unavailable" in output and "unknown" in output
    assert store.load_run("app", "../outside.yaml") is None
    assert store.load_run("app", "bad\0.yaml") is None


@pytest.mark.parametrize("reason", [StopReason.SUITE, StopReason.OUTCOME])
def test_park_followed_by_failure_keeps_both_recoveries(reason: StopReason) -> None:
    receipt = _receipt(
        status=InvocationStatus.INCOMPLETE,
        successful=False,
        approved_scope_finished=False,
        stop_reason=reason,
        remaining_tasks=["APP-2"],
        recovery=["Inspect the terminal failure before rerunning."],
        parked=[InvocationPark(task_id="APP-1", park_reason="drift", continued_with=["APP-2"])],
    )
    action = next_action(FleetLeg("app", 0, 0, receipt=receipt))
    assert "/ft-task APP-1" in action and "continued with APP-2" in action
    assert "Inspect the terminal failure" in action


def test_refused_baseline_names_recovery_without_claiming_the_selected_task_ran(
    tmp_path: Path,
) -> None:
    receipt = _receipt(
        status=InvocationStatus.REFUSED,
        stop_reason=StopReason.BASELINE,
        successful=False,
        approved_scope_finished=False,
        legacy_exit_code=2,
        task_id="APP-99",
    )
    leg = FleetLeg("app", 2, 842, receipt=receipt)
    assert next_action(leg) == "Fix baseline; inspect suite log in receipt"
    output = _render([leg], Store(tmp_path))
    assert "APP-99" not in output
    assert fleet_exit([leg]) == 0  # refused still skips; presentation is not policy


def test_mid_drain_baseline_names_the_task_before_it() -> None:
    """CBN-512: a baseline stop after a recorded run says a worker did run."""
    receipt = _receipt(
        status=InvocationStatus.INCOMPLETE,
        stop_reason=StopReason.BASELINE,
        successful=False,
        approved_scope_finished=False,
        legacy_exit_code=2,
        task_id="APP-2",
        remaining_tasks=["APP-2"],
        run_records=["/runs/app/20261109T132824882Z-APP-1.yaml"],
        suite_log="/suites/app/20261109T132824882Z-APP-2-baseline.log",
    )
    leg = FleetLeg("app", 2, 842, receipt=receipt)
    assert next_action(leg) == (
        "Fix baseline after APP-1; keep its commit; inspect suite log in receipt"
    )
    unsaved = replace(leg, receipt=receipt.model_copy(update={"suite_log": None}))
    assert next_action(unsaved) == "Fix baseline after APP-1; keep its commit; suite log not saved"
    # A missing `just` is the machine's state, mid-drain or not.
    machine = replace(leg, receipt=receipt.model_copy(update={"legacy_exit_code": 5}))
    assert next_action(machine) == "Fix baseline; inspect suite log in receipt"


def test_unsettled_baseline_shows_its_own_recovery() -> None:
    """CBN-512: the re-measure cap is not a red suite, so "Fix baseline" would mislead."""
    receipt = _receipt(
        status=InvocationStatus.REFUSED,
        stop_reason=StopReason.BASELINE,
        successful=False,
        approved_scope_finished=False,
        legacy_exit_code=2,
        detail="app: invocation finished — no worker ran. HEAD moved during 4 baselines in a row",
        recovery=["Stop the committer, then rerun."],
    )
    assert next_action(FleetLeg("app", 2, 842, receipt=receipt)) == (
        "Stop the committer, then rerun."
    )


def test_attention_order_is_stable_and_does_not_reorder_input(tmp_path: Path) -> None:
    legs = [
        FleetLeg("idle", 3, 0),
        FleetLeg("ok", 0, 1),
        FleetLeg("refused", 2, 0),
        FleetLeg("failed", 4, 1),
        FleetLeg("failed2", 1, 1),
    ]
    table = receipt_table(legs, Store(tmp_path), styled=False)
    assert [str(cell) for cell in table.columns[0]._cells] == [
        "failed",
        "failed2",
        "refused",
        "ok",
        "idle",
    ]
    assert legs[0].slug == "idle" and fleet_exit(legs) == 4


def test_denial_summary_and_park_question_remain_literal(tmp_path: Path) -> None:
    receipt = _receipt(
        denials=[InvocationDenial(task_id="APP-1", line=1, reason="unmarked — no marker")]
    )
    leg = FleetLeg("app", 0, 0, receipt=receipt)
    assert next_action(leg) == "Review denied rows: 1 unmarked"
    question = "Keep [v1] or move to [v2]?"
    parked = receipt.model_copy(
        update={
            "parked": [
                InvocationPark(
                    task_id="APP-1",
                    park_reason="input-needed",
                    park_prose=question,
                )
            ]
        }
    )
    output = _render([replace(leg, receipt=parked)], Store(tmp_path), width=240)
    assert question in output and "/ft-task APP-1" in output


def test_no_receipt_is_explicitly_unknown_and_empty_scope_needs_no_action() -> None:
    leg = FleetLeg("app", 0, 0)
    assert "receipt unavailable" in next_action(leg)
    assert next_action(replace(leg, receipt=_receipt())) == "None — approved scope finished"


def test_narrow_receipt_preserves_full_names_and_all_evidence(tmp_path: Path) -> None:
    leg = FleetLeg("long-repo-name-for-narrow-width", 0, 664, receipt=_receipt())
    output = _render([leg], Store(tmp_path), width=80)
    for value in [
        "long-repo-name-for-narrow-width",
        "exit 0",
        "tasks run:",
        "commits: 0",
        "tier: proceed-on-green",
        "664s",
        "approved scope finished",
    ]:
        assert value in output
    assert "…" not in output


@pytest.mark.parametrize("landing,expected", [("landed", "1"), ("retained", "0")])
def test_only_landed_worktree_commits_count(tmp_path: Path, landing: str, expected: str) -> None:
    store = Store(tmp_path)
    receipt = _receipt()
    worktree = WorktreeRun.model_validate(
        {
            "branch": "wt-APP-1",
            "worker_root": "/wt",
            "execution_root": "/wt",
            "landing_root": "/main",
            "base_sha": "b" * 40,
            "landing": landing,
        }
    )
    path = store.write_run(
        RunRecord(
            schema_version=1,
            project="app",
            task_id="APP-1",
            invocation_id=receipt.invocation_id,
            outcome=Outcome.CLOSED,
            commit_sha="a" * 40,
            closed_at=utc_now(),
            summary="done",
            worktree=worktree,
        )
    )
    receipt = receipt.model_copy(update={"run_records": [str(path)]})
    table = receipt_table([FleetLeg("app", 0, 0, receipt=receipt)], store, styled=False)
    assert str(table.columns[4]._cells[0]) == expected
