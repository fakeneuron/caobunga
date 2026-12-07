# Caobunga — v1 product contract

**Status:** Stable. Implement against this file; do not re-open field names in later epics without a `schema_version` bump. Field/feature provenance is in `git log -- docs/CONTRACT.md`. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Contract — status-line provenance (CBN-460)".

This is the typed *surface* (fields, enums, verbs) plus the on-disk tree under `~/.caobunga/` (CBN-010). The Hermes brief and review (CBN-004 / CBN-030) retired at CBN-258. Last-run card is CBN-033 (caller-side since CBN-188.2). Status API is CBN-040.

See [VISION.md](../VISION.md) for purpose and non-goals.

**Size budget (CBN-271.N).** This file states the rules; the measurement, incident history, and rejected options behind them live in `docs/decisions/*.md`, reached by a one-line pointer beside the rule they back. `backend/tests/test_contract.py` fails once this file passes **30,000 words** (28,746 after CBN-EPIC-271's split, down from 35,636). When an edit trips it, move the argument to a decisions file rather than raising the ceiling.

## Non-negotiables

- Explicit registration only. No auto-scan of `~/code`.
- One task, one fresh worker session. Worker transcripts are disposable and never stored on a report surface. A usage/session-limit refusal that left a clean tree at an unmoved HEAD is a picker signal, not a session that ran the task (CBN-213); the eventual launch is still one worker session per close.
- v1 dashboard is read-only (no start / stop / approve).
- v1 failure policy: escalate to the operator. No automatic retries. Carve-out (CBN-213): on a clean-tree, HEAD-unchanged (CBN-260) `worker-error` / `worker-exited` whose stdout/stderr tail (CBN-282) carries a usage/session-limit refusal, treat that provider as `leftover=exhausted` **for this invocation**, re-pick the next allow-list member, and only then escalate. A hard `register --provider` pin does not pivot. Same-worker relaunch on a dirty tree stays forbidden (CBN-212). Leftover-dump wiring (`usage.DUMP_ARGV`) is a different seam and is not this overlay. A drain going on past a clean, committed park to *other* rows the park does not gate is not a retry; the parked row is never relaunched headless (CBN-443).
- First-ship tiers that must work: `observe` and `gated`. `proceed-on-green` runs as of CBN-050; `plow` ran from CBN-050 to CBN-134, which retired it (§"Execution tiers").
- Flaitron stays the work SSOT. Caobunga does not grow a second task system.

## Execution tiers

| Value | Meaning | v1 |
|---|---|---|
| `observe` | Read plan + last run record; do not launch workers | yes |
| `gated` | One next task → write run record → stop for the operator | yes |
| `proceed-on-green` | Continue while outcomes are `closed` **and** each close's suite is `green` (CBN-EPIC-202.4), or past a clean park (CBN-443) | yes (CBN-050) |

Default on `register`: `gated`.

**Every launching tier requires the `[unattended]` marker (CBN-118).** `gated` and `proceed-on-green` both launch headless with `--unattended` / `--fast` (§"Run loop") and consult the marker (§"Flaitron reader"); `gated` stops after closure. `observe` launches nothing and requires no marker. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Execution tiers — headless launch rationale (CBN-411)".

A freshly registered repo with no markers therefore dispatches nothing at any tier and exits 3 naming every denial; `caobunga status <id>`'s coverage block (§"Marker coverage") names exactly the rows to seed. That refusal is the intended first-contact experience (bias-to-refuse). The default stays `gated` — the fix for the *pick* is seeding, not a different default. Why, what CBN-EPIC-18.4 measured, and the two rejected alternatives: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Execution tiers — marker on every launching tier".

The enum is closed. Unknown values are a user error. Failures escalate to the operator; no automatic retries (CBN-213's in-invocation usage-limit re-pick is the one carve-out §"Non-negotiables" names).

**`plow` was retired (CBN-134).** What it was, and what was lost: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Execution tiers — `plow` retirement (CBN-134)". **Migration:** a registry record still carrying `tier: plow` fails to load (registry reads are deliberately strict, §"On-disk layout"); re-register it with `caobunga register <path> --tier proceed-on-green`, which updates `tier` in place and keeps pins and `registered_at` (§"Registry"). Scoping a drain to one cohort is done by marking only that cohort's rows.

## Registry

One record per registered project. Identity is a slug `id`, not the path.

### Fields

| Field | Type | Required | Notes |
|---|---|---|---|
| `schema_version` | int | yes | `1` |
| `id` | string | yes | `[a-z][a-z0-9-]*`. From the directory basename, lowercased, unless `--id` is passed. |
| `path` | string | yes | Absolute filesystem path at register time. Must exist and be a directory. |
| `tier` | enum | yes | See tiers. Default `gated`. |
| `provider` | string or omit | no | Provider-token pin (`register --provider`; §"Usage adapters" for the vocabulary). Omit = picker decides. |
| `model` | string or omit | no | Runtime CLI name pin (`register --model`, requires provider). Omit = taskmap. |
| `providers` | list of string or omit | no | Allow-list the picker may choose from, best-first (`register --providers`). Omit = the global default (§"Global config"), else every installed worker is eligible. Conflicts with `provider`. |
| `registered_at` | ISO-8601 UTC | yes | Set at register. |
| `enabled` | bool | yes | Default `true`. Disabled projects are listed but never launched. |
| `bootstrap` | list of string or omit | no | Argv a fresh worktree runs before its baseline (`register --bootstrap`, shlex-split, no shell). Omit = none (§"Run loop" → "Isolated dispatch"). |
| `bootstrap_timeout` | number or omit | no | Bootstrap ceiling in seconds, above 0. Omit = 600. |
| `isolate` | bool or omit | no | Dispatch in a `wt-<ID>` worktree, landing by fast-forward (`register --isolate` / `--no-isolate`). Omit = off. |

`id` is unique across the registry. Re-registering the same `id` with a different `path` is a user error unless `--replace` is passed. Re-registering the same `path` under a new `id` is allowed. Same `id` and same `path` updates `tier`, `provider`, `model`, and `providers` only when those flags are passed (CBN-414 for `tier`), without `--replace`, and keeps `registered_at`. A `--tier`-only re-register does not wipe existing pins or an existing allow-list. `--clear-providers` drops the stored allow-list (the pin stays) so the record falls back to the global default; with `--providers` it is a usage error. `--model` without `--provider` is a usage error, and so is `--provider` together with `--providers` (CBN-091): a pin beats even an exhausted worker, an allow-list is a preference inside an eligibility filter, and ranking one over the other would be a guess.

`providers` tokens are validated against the v1 provider set at register time; an unknown token is a usage error. The stored list is stripped, blank-free, and deduped keeping first position — declared order is semantic. An empty declaration normalizes to omitted, so a blank flag value cannot brick a project into "no eligible worker".

That validation set is **worker-mode-neutral by design** (CBN-097): `register` never narrows the allow-list to what one adapter happens to support. A declared token with no `RECIPES` row (§Worker interface → `local`) registers cleanly and then fails at launch with a `UserError` (exit 2) naming the providers the adapter can run. Why: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Registry — worker-mode-neutral provider validation (CBN-097)".

### Register identity

```text
caobunga register ~/code/webapp              →  id: webapp
caobunga register ~/code/webapp --id charts  →  id: charts
caobunga register ~/code/webapp-v2 --id webapp --replace
```

Basename is taken after resolving symlinks. If the basename is not a legal `id`, `--id` is required.

Re-registering the same path merges into the existing record: `--tier` applies only when passed, `registered_at` is preserved, and the provider pin / allow-list follow the mutual-exclusion rule in §Picker — each clears the other. **"Same path" is compared case-insensitively**, the rule §"Entry points" already states for the in-repo skill ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"Registry — case-insensitive path match (CBN-131)"). The stored spelling is the one first registered; a case-only re-register updates the record, it does not rewrite the path. `--replace` is only for taking an `id` that is registered at a *genuinely different* path — it rewrites `registered_at` and drops the pins, and the tier is `gated` unless `--tier` is passed, so it is never the remedy for a case difference.

### Global config

`config.yaml` (CBN-414) holds fleet-wide defaults: `schema_version: 1` and an optional `providers` list, normalized like the record field. Absent file = no defaults. It loads strictly like a registry record (a non-mapping is a `UserError`). `caobunga providers` writes it. A record with neither `provider` nor `providers` runs with this list as its allow-list; the run loop resolves it per invocation and never writes it back into the record.

### On-disk layout

Default home is `~/.caobunga/`. Override with `CAOBUNGA_HOME` (tests and alternate roots). The directory is created on first write. Do not auto-scan `~/code`.

```text
$CAOBUNGA_HOME/
  lock
  run-locks/{repo_key}.lock
  suite.lock
  config.yaml
  projects/{id}.yaml
  invocations/{YYYYMMDDTHHMMSSmmmZ}-{random}.yaml
  runs/{id}/{YYYYMMDDTHHMMSSmmmZ}-{task_id}.yaml
  suites/{id}/{YYYYMMDDTHHMMSSmmmZ}-{task_id}.log
  rollups/{id}/{YYYYMMDDTHHMMSSmmmZ}-{epic_key}.md
  status/{id}.md
  logs/{id}/{invocation_id}-{task_id}.log[.1]
```

`lock` is an `fcntl.flock` exclusive lock covering registry, run, suite-log, rollup, and status writes. `run-locks/{repo_key}.lock` is its per-repo sibling — `repo_key` is the sha256 hex of a resolved, case-folded path (case-folded per the `_same_repo` rule, CBN-131). The path hashed is the record path's main checkout (`--show-toplevel`, or a linked worktree's first `git worktree list` entry), or the record path itself when git cannot name one, so ids registered at one repo, its nested paths, or its linked worktrees share it (CBN-EPIC-313.2, CBN-EPIC-450.2). Registration identity still compares record paths. The run lock is a **non-blocking** `flock` held across one whole `run` invocation (see Run loop), so contention fails fast instead of queuing behind an hours-long worker session; a crashed run leaves no stale lock because `flock` dies with the process. `suite.lock` is the third: **blocking** and global like `lock`, but held around each verb's spawn in one close's deterministic suite (§"Run loop" → "Deterministic suite", CBN-308, CBN-310), so its minutes never stall a write. Each `projects/{id}.yaml` is one registry record. Run-record filenames use UTC-compact `closed_at` so they sort by time. Epic rollup artifacts (CBN-031) land under `rollups/` when a PLAN epic cohort completes. A home that predates CBN-258 may still hold `briefs/{id}/` and `reviews/{id}/` — the retired Hermes brief and the reviewer's stdout, paired by the run's stamp (CBN-148). Nothing writes or reads them now, and Caobunga does not delete its own history; they are the operator's to remove. `status/{id}.md` is the one-per-project last-run card (§"Last-run card") — no timestamp in the name, since each gated close overwrites it rather than appending.

`logs/{id}/{invocation_id}-{task_id}.log` (CBN-162) is a `local` worker's stdout/stderr tee, written only by `LocalWorker`. Not one of `os.replace`'s temp-then-swap writes like the rest of this tree: it is appended to live, by a background thread, while the worker runs, and capped at `worker_log.LOG_MAX_BYTES` with a single `.1` rotation on overflow rather than replaced atomically. Diagnostics only — a `worker-error`, `worker-exited`, or `timeout` escalation's `summary` already carries the last stderr and stdout lines (§"Escalation reasons"; stdout added CBN-200) that matter from it, and no reader (digest, dashboard) opens the file itself; the run record's `log_path` (when set) is a pointer for an operator, not a second report surface.

`suites/{id}/{YYYYMMDDTHHMMSSmmmZ}-{task_id}.log` (CBN-EPIC-202.3) is the loop-side deterministic suite's full rendered output for one close — each fleet verb's argv, exit, duration, tree delta, and output tail, rendered by `SuiteResult.render` — under the run's own `closed_at` stamp and name, so `runs/` and `suites/` pair by filename on the CBN-148 rule with no pointer field. The record's `suite` field (§"Suite") carries the fold and one clipped line per verb; this file carries the rest, and no reader (digest, dashboard) opens it ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"Suite — log-file rationale (CBN-498)"). Written after the record, since the stamp is minted there; it exists only when a suite ran, which is exactly when the record carries `suite`.

Writers use a temp file plus `os.replace`. Run records and the last-run card stay out of the worker repo: `Store.save_status` (CBN-033; caller-side since CBN-188.2) overwrites `status/{id}.md` (last-run markdown, not the YAML ledger) beside `runs/`. No git step and nothing lands in the target repo.

## Run record

Written by the orchestrator at Flaitron 🏁 (after the closure commit exists). The archived tasknote is the narrative; this record is the machine ingest (CBN-003).

One YAML file per closed run. Do not append to a ledger in v1. Do not commit run-record YAML into the worker repo — nothing of caobunga's lands there (§"Last-run card").

Path: `$CAOBUNGA_HOME/runs/{project}/{YYYYMMDDTHHMMSSmmmZ}-{task_id}.yaml` (see On-disk layout).

**Reading is skip-not-fail.** A file under `runs/{project}/` that cannot be read as a record — unparseable YAML, valid YAML that is not a mapping, a mapping that fails the schema, or bytes that are not UTF-8 or cannot be opened (CBN-EPIC-314.3) — is treated as *absent* rather than raised (CBN-106). One unreadable file degrades a read by one row; it does not fail it. Same policy the Flaitron reader applies to malformed tasknote frontmatter (CBN-EPIC-7.4).

The skip is silent: nothing reports which file was dropped. Registry reads are deliberately **not** lenient in the same way — a corrupt registry file still raises ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"Run record — skip-not-fail, and why the registry is strict (CBN-106)").

### Fields

| Field | Type | Required | Source | Why |
|---|---|---|---|---|
| `schema_version` | int | yes | orchestrator | `2` since CBN-EPIC-202.2 (`suite` required on every closure outcome); `1` on records written before it, which load unchanged. See §"Compatibility" |
| `project` | string | yes | registry `id` | Project identity is not in the tasknote |
| `task_id` | string | yes | PLAN / worker close | Flaitron ID (`CBN-003`, `CORE-034`, …) |
| `invocation_id` | string | no | orchestrator | Groups every record one `caobunga run` wrote. See Invocation below |
| `outcome` | enum | yes | orchestrator | See outcomes below |
| `commit_sha` | string | if `outcome` is `closed` | 🏁 | SHA does not exist at archive time |
| `started_at` | ISO-8601 UTC | no | orchestrator | Clock when the run began. Duration is `closed_at - started_at`, derived by readers rather than stored — storing both endpoints keeps the start queryable and cannot disagree with itself |
| `closed_at` | ISO-8601 UTC | yes | orchestrator | Clock at write |
| `escalation_reason` | enum | if `outcome` is `failed` / `blocked` | orchestrator | Which stop site ended the run. See escalation reasons below |
| `park_reason` | string | no | parked tasknote frontmatter | *Why the task parked*, when the worker said. The code half of Flaitron's `park-reason:`. See park reason below |
| `park_prose` | string | no | parked tasknote frontmatter | The prose half of the same `park-reason:`, verbatim and unclipped (CBN-448). Display text only. See park reason below |
| `eligibility_reason` | string | no | orchestrator | *Why the picked task was eligible* for this run, `<code> — <prose>`. See eligibility reason below |
| `hermes_review` | enum | no | orchestrator | **Legacy (CBN-258)**, read only. See Hermes review below |
| `hermes_verdict` | string | no | Hermes stdout | **Legacy (CBN-258).** See Hermes review below |
| `hermes_verdict_code` | enum | no | Hermes stdout, parsed | **Legacy (CBN-258).** See Hermes review below |
| `hermes_missing_servers` | list of string | no | Hermes stdout, parsed | **Legacy (CBN-258).** See Hermes review below |
| `provider` | string | if a worker launched | orchestrator | What the worker launched |
| `model` | string | if a worker launched | orchestrator | Runtime model, not PLAN `[model]` |
| `effort` | string | no | orchestrator | Launch rung, `taskmap.EFFORT` (CBN-453) |
| `plan_model` | string | no | PLAN.md `[model]` token | Routing stats; omit if the line had none |
| `next_task` | string | no | validated `**Suggested next task:**`, else the candidate | Read at *this run's* dispatch posture (CBN-117). Omit when that posture has nothing eligible left |
| `tasknote_path` | string | no | repo-relative | Omit when `outcome` is `no-tasknote` |
| `summary` | string | yes | Final Summary lede, or PLAN stub | Operator-readable one-liner (a leading `Doc-drift…` paragraph is skipped); never a transcript. Capped at 500 chars, truncated on a word boundary with a trailing `…` |
| `follow_ups` | list of strings | no | archived tasknote `### Follow-up…` section | *What this run proposed doing next that nobody filed.* See follow-up capture below. Omit when the note proposed none |
| `marked_tasks` | list of strings | no | orchestrator | *Which rows were armed when this run was dispatched* — the `[unattended]`-marked set the run's pre-flight read saw. The baseline `caobunga status` diffs a later read against. See marked-set baseline below |
| `new_rows` | list of `{task_id, unattended}` | no | orchestrator | *Which PLAN rows appeared while this run was in flight* — the ids at close minus the ids its pre-flight read saw, each with its literal `[unattended]` marker state. See new-row detection below. Omit when nothing appeared or no baseline was passed |
| `unattended_candidates` | string | no | closed or parked tasknote's Final Summary `unattended-candidates:` line | *Which rows the worker's filing predicate admitted for `[unattended]`* — the value verbatim (ids, `none`, or `none (…)`), clipped like `summary`. The line opens a Final Summary line, bare, as a list item, bolded, or in a code span; the first unfenced one wins, and a mid-paragraph mention is not read. Report-only: printed by `caobunga status` beside `new rows:` (CBN-519); nothing seeds or marks on it. Omit when the note wrote none |
| `log_path` | string | no | orchestrator | Where this run's worker stdout/stderr was teed (§Worker interface → `local`). A pointer, not a transcript — omit when no `local` worker ever reached `send` |
| `foreign_commits` | list of `{sha, author, subject}` | no | orchestrator | *Which commits landed in `start_sha..HEAD` this run does not itself account for* — everything but the closure/park commit. See foreign-commit detection below. Omit when nothing else landed in the window |
| `suite` | `{verdict, verbs}` | if `outcome` is `closed` / `de-scoped` / `no-tasknote` (at `schema_version` 2) | orchestrator | *What the deterministic suite said about this close* — `just test` / `lint` / `typecheck`, folded to one `verdict`. See Suite below. Forbidden on `blocked` / `failed`; absent on v1 records, where absence is unknown rather than green |
| `external_review` | enum | no | archived tasknote `**External review**` box | *Whether this close ran the in-run External review* — `ticked` / `na` / `missing`. See External review below. Omit when no archived note was read |
| `exhausted_providers` | list of string | no | orchestrator | *Providers a usage-limit refusal ruled out* (CBN-286), sorted — the record half of the CBN-213 re-pick. Report-only. Omit when no re-pick ran |
| `worktree` | `WorktreeRun` | no | orchestrator | Isolated runs (CBN-EPIC-450.6): branch, roots, base, `landing` (`landed` / `unlanded` / `retained`), `landed_sha`, `detail`. `unlanded`: a closure main lacks. Omit when not isolated |

### Follow-up capture

`follow_ups` surfaces work a worker proposed in its own archived tasknote, which no other surface reads ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"Follow-up capture — why the field exists (CBN-120.2)").

**Read at close, from the archived note — and, under a drain, from a parked one (CBN-138.4).** `close.inspect_close` already opens the archived tasknote for the `summary` lede; the follow-up read rides that same open, on the same path. `drain` decides the parked case: `read_parked_follow_ups` reads the **open** note in place when the dispatch posture was a drain, and an attended close is unchanged. An unreadable note — missing, unopenable, or not UTF-8 — degrades to `None` rather than raising. Why a drain differs from `gated`: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Follow-up capture — parked notes under a drain (CBN-138.4)".

**Heading match is a prefix family, not one spelling.** Any `###` heading whose text begins with `Follow-up` / `Follow-ups`, case-insensitive, opens a section; the next `#`/`##`/`###` closes it. **`### Follow-ups proposed` is the canonical spelling to write**, but not the only one read: requiring one spelling would be caobunga defining a producer's format (§"Fleet boundary"). The spellings measured in the archive: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Follow-up capture — heading family, not one spelling". The heading must be section-initial, so `### The cross-repo follow-up could not be filed from here` is prose about a follow-up rather than a section of them.

**The unit is a list item** (`-` / `*` / `+` / `N.`), each collapsed to one line and clipped at the same 500 chars `summary` gets. Items **inside fenced blocks count** — the load-bearing case, not an edge one ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"Follow-up capture — heading family, not one spelling"). Fence state is tracked only so a `###` inside a fence cannot open a section and a delimiter cannot close one; `flaitron.fence_mask` applies the PLAN reader's fence rule; only the reader also masks comments (CBN-408). Whole list capped at 10.

**Table rows are a documented non-target.** Why, and its measured cost: same decisions section as above.

**A prose-only section correctly reports nothing.** A `**None.**` body reports zero; the section body is never captured.

**Narrative only.** No dispatch, denial, routing or refusal uses `follow_ups`; Caobunga never files into PLAN. Filing stays the operator’s act. Normalize empty proposals to `null`, omitted by `exclude_none`; optional at schema 1, so older records load unchanged. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Follow-up capture — narrative-field rationale (CBN-460)".

`worker_message` cues every prompt shape to file follow-ups via `/ft-file-task --unattended`; the read side still accepts the tolerant heading family and never requires `### Follow-ups proposed` of a producer. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Follow-up capture — prompt and producer boundary (CBN-460)".

### Marked-set baseline

The `[unattended]`-marked set the run's **pre-flight** read saw — the queue state this dispatch was decided from, the same read that produced the candidate and its `eligibility_reason`. It is `Coverage.marked_tasks` (§"Marker coverage") copied onto the record, and it exists for exactly one consumer: `caobunga status`'s marker-drift diff (CBN-125). Under `proceed-on-green` each close writes its own record, so "the last run's marked set" is the most recent iteration's, not the invocation's first.

Current coverage remains derived per read; this baseline records only one past run’s observation. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Marked-set baseline — observation rationale (CBN-460)".

`null` rather than `[]` when nothing was recorded, so `exclude_none` keeps the key off records with nothing to say and a reader cannot confuse "recorded an empty marked set" with "recorded none" — only one of those is a state the diff can act on. It shares `follow_ups`' normalizer for that reason. Optional at `schema_version` 1 per §"Compatibility"; records written before it load unchanged and simply have no baseline.

### New-row detection

`close.inspect_close` records as `new_rows` (CBN-138.3) the close-side `read_project` task ids minus `baseline`, the pre-flight task-id set. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"New-row detection — filed discovery rationale (CBN-460)".

**The baseline is passed in, never re-read.** It comes off the same `read_project` call that produced the candidate, its `eligibility_reason`, and `marked_tasks`, so the diff is against the queue this dispatch was actually decided from rather than a second read that could disagree with it. `null` for an absent or empty baseline — *not measured*, which is a different state from *measured and empty*, the same distinction §"Marked-set baseline" draws.

**Every parsed row counts**, including `## Future Opportunities`. Report only; never refuse. Preserve `parse_plan` document order rather than dispatch order. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"New-row detection — row-order rationale (CBN-460)".

**`unattended` is the literal marker, not the `eligibility` predicate.** The live dispatch question about the same rows is answered by `coverage` on the next read. Why both choices differ from `marker_drift` / `coverage`: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"New-row detection — scope and marker choice (CBN-138.3)".

**Expect `unmarked` to equal the count** — a worker-filed row is unmarked by construction, unless the worker wrote the marker itself, which the drain pin (CBN-246) refuses to dispatch in the same invocation ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"New-row detection — why `unmarked` equals the count (CBN-138.3, CBN-246)").

**`status` re-checks existence, nothing else (CBN-482).** The `new rows:` block is read off the last run record, but it takes the current plan's tasks and labels a recorded id that is `completed` there `closed`, and one absent from the plan (renamed, or rotated into `PLAN-ARCHIVE.md`) `not in the plan` — neither carries the seed hint, and neither counts toward the headline `unmarked`, so on `status` that count can read below the "expect `unmarked` to equal the count" figure above, which describes the record at filing time. An id still open prints its observed `marked` / `unmarked` state, as before. An unreadable plan skips the check.

**Carried on a park too.** A worker that filed a row and then parked still filed it, so the `worker-parked` snapshot carries the same diff.

**Carried on an escalation too (CBN-436).** `launch._failed_from_worker` — `worker-exited`, `timeout`, `worker-error`, and the `worker-launch` failure that shares that builder — diffs the working tree against the same launch baseline. When a session exists, `finish.refresh_tree` diffs again after the worker is stopped, the same moment the `tree:` line is re-read, so a row filed during the settle grace still counts. An unreadable PLAN leaves the field unset on the first measure (a later one keeps it); the failure record is still written. An absent or empty baseline stays *not measured*.

**Narrative, not a decision.** Nothing dispatches, denies, routes, refuses, or seeds on this field, and Caobunga still files nothing into a PLAN. Optional at `schema_version` 1 per §"Compatibility"; records written before it load unchanged. `NewRow` lives in `models.py` rather than `flaitron/` on the boundary `park_reason` already draws — the record layer mirrors a producer's vocabulary instead of importing the producer reader.

### Foreign-commit detection

`loop.py` takes `start_sha` before launch and `close.py` compares `HEAD` against it to find the run's own closure or park commit. At the same point `inspect_close` resolves `commit_sha` (the closure commit on a completed run, the commit that moved `HEAD` on a park), `git.list_foreign_commits` lists every other commit in `start_sha..HEAD`, and the difference rides the record as `foreign_commits` (CBN-172). Motivating incident: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Foreign-commit detection — motivating incident (CBN-172)".

**Two exclusions (CBN-299).** The commit this run already attributes to itself is excluded by SHA. A *filing* is excluded by shape: a window commit that changes only `.flaitron/PLAN.md` and adds only task rows, every one in `new_rows` (§"New-row detection"), is already accounted for. It leaves `foreign_commits` and is echoed `filed: <sha> <author> <subject>` (`close.split_window_commits`, `finish._echo_filed_commits`) — snapshot-only, not a record field. Anything the match cannot place, or any window with no baseline, stays foreign. Neither exclusion inspects *who* committed.

**Report-only, the same posture as `tree` (`git.tree_after`) and `unparsed` (§"Marker coverage").** State it, refuse nothing — a foreign commit is evidence for the operator's post-mortem, not a reason to discard the worker's work. Echoed one `foreign: <sha> <author> <subject>` line per commit (`finish._echo_foreign_commits`), the same shape `unparsed` rides.

**`null` for an empty range or an unreadable one.** No foreign commits are reported when `HEAD` never moved off `start_sha`, or when `git log` itself failed — the same "not measured" shape §"New-row detection" draws for an absent baseline. `ForeignCommit` lives in `models.py` beside `NewRow` on the same boundary.

### Invocation

An **invocation** is one `caobunga run <project>` — one `execute_run` call. `gated` writes one record; `proceed-on-green` writes one per drained task. Why: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Invocation — why the grouping key (CBN-EPIC-12.6)".

`invocation_id` is a `compact_utc` stamp (`YYYYMMDDTHHMMSSmmmZ`) minted once at invocation start — the same vocabulary as the run / suite / rollup filenames, so it reads as a clock and sorts before every record it groups. It is a grouping key, not a uniqueness constraint. `observe` writes no record and mints nothing. Every record a single invocation writes carries the same value.

Optional at `schema_version` 1 per §"Compatibility": records written before it load unchanged, and `exclude_none` keeps the key invisible until populated. Readers must treat an absent key as *unknown*, never as its own group.

No field stores a worker transcript, a session dump, or a usage payload. Usage stays in the adapters (CBN-020, landed).

### Outcomes

| Value | When |
|---|---|
| `closed` | Flaitron closed the task and a closure commit landed |
| `de-scoped` | Relevance was De-scope and Phase 4 closed without the original work |
| `blocked` | Tasknote parked (`status: blocked`) |
| `failed` | Worker or orchestrator failed; escalate |
| `no-tasknote` | PLAN row closed with no tasknote (CBN-001 shape) |

`commit_sha` is required only for `closed`. Other outcomes may include a SHA if one exists; omit rather than invent.

### Escalation reasons

Set when — and only when — `outcome` is `failed` or `blocked`. `summary` keeps the human-readable detail; this field is the machine-readable half.

| Reason | When |
|---|---|
| `note-blocked` | The candidate's open tasknote was already `status: blocked`; nothing launched. **No longer written since CBN-252** — the headless pick denies a parked row as `parked` (§"Flaitron reader") — kept so historical records still load and `/stats` still counts them |
| `worker-parked` | The worker flipped the tasknote to `status: blocked` mid-run |
| `worker-launch` | `Worker.launch` or `Worker.send` failed |
| `worker-error` | The worker reported `error` (also the fallback for an unclassified orchestrator failure) |
| `waiting-user` | The worker is waiting for a user answer. **No longer written since CBN-265** — the retired `cao` adapter was the only source of the underlying worker status; kept so historical records still load |
| `worker-exited` | The worker exited without closing the task |
| `timeout` | `CAOBUNGA_RUN_TIMEOUT` elapsed while waiting for the close |
| `registry-changed` | A `projects/*.yaml` or `config.yaml` under the store home was added, removed, or re-hashed between just before the worker launched and after it stopped (CBN-424). Overrides whatever the close read: `outcome` becomes `failed`, `commit_sha` is kept, `suite` is dropped, and `summary` is prefixed `registry changed during run: <files>` (home-relative, sorted). It cannot tell a worker's write from the operator's own `register` in another terminal |

The record model asserts only that the field is **absent** unless the run stopped. The mirror rule — present whenever it stopped — is enforced at the write sites, deliberately not by the model: run records written before this field existed carry `failed` / `blocked` with no reason, and rejecting them at load would break `Store.list_runs`.

**Tree snapshot in `summary` (CBN-171/184).** `git.tree_after` appends `tree: N file(s) left (…)`, using `git status --porcelain -uall`, `DIRT_SAMPLE`, and whether the candidate note remains open. Dirt outside the worker's footprint goes to `K outside worker footprint: …` (CBN-452). Applies to `worker-exited`, `timeout`, `closed` and `de-scoped`; others carry none. Re-read after shutdown, settle and suite, before writing (CBN-352). Report-only. A `worker-exited` note with `park-reason:` but status other than `blocked` prepends `park-reason present but status in-progress, not blocked` before the tree line (CBN-328); outcome remains `failed` / `worker-exited`. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Escalation reasons — final-tree and mismatch reporting rationale (CBN-411)".

### Park reason

Flaitron's `--unattended` posture parks a tasknote instead of firing a gate into
an empty session (§"Run loop"), writing `park-reason: <code> — <prose>` into the
note's frontmatter. `park_reason` records the **code** half of that value; the
prose folds into `summary`, the same division §"Escalation reasons" draws.

`park_prose` (CBN-448) carries the prose half verbatim and unclipped: display text,
never branched on. The receipt's `parked[]` entry carries it too (§"Invocation
fields"), and the `parked:` handoff line prints `({code} — {prose})`. Why:
[decisions/registry-run-record.md](decisions/registry-run-record.md) §"Park reason — prose on its own field (CBN-448)".

The two fields answer different questions and neither replaces the other.
`escalation_reason` is Caobunga's answer to *what stopped this run* — still
`worker-parked` (or, on records written before CBN-252, `note-blocked`), unchanged by this field. `park_reason` is
Flaitron's answer to *why the task parked*, quoted rather than reinterpreted.

The type is **string, not enum, deliberately**. Flaitron's codes at the pinned
SPEC version (v8.6.0) are `drift`, `destructive`, `prerequisite`, `model-mismatch`,
`input-needed`, `visual-confirm`, `dependency`, `out-of-scope`, and `interrupted`,
but that set is Flaitron's to
change ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"Park reason — why a string, and the one park site"). Readers must not assume the set above is exhaustive, and an unknown code is data,
not an error.

Set on the mid-run classification of a note that came back `blocked`; records from before CBN-252 may also carry it from the retired pre-launch refusal. Reading is
skip-not-fail like the rest of the frontmatter (§"Flaitron reader") — a missing
or non-string value costs the reason, never the candidate, and prose that breaks
the note's YAML (a `: ` in an unquoted scalar) is read line-wise rather than
costing the park (CBN-186). A value with no separator is a bare code.

```yaml
schema_version: 1
project: caobunga
task_id: CBN-042
invocation_id: 20260826T094500000Z
outcome: blocked
started_at: 2026-08-26T09:45:00Z
closed_at: 2026-08-26T09:58:12Z
escalation_reason: worker-parked
park_reason: destructive
tasknote_path: .flaitron/tasknote/CBN-042.md
summary: >-
  tasknote parked (status: blocked): needs a `git push` to the public remote
  before the tag can be verified
```

### Eligibility reason

Why the task this record covers was eligible for the pick that dispatched it
(CBN-EPIC-17.2). Same `<code> — <prose>` shape as `park_reason`, split the same
way. Codes at this version: `marked` (carried the `[unattended]` marker under an
unattended-tier pick) and `attended` (the tier does not consult the marker —
`gated`). The selection preference (`in-progress-override` / `spec-selection`)
is deliberately not folded in: that is the reader candidate's `reason` field,
which stays off the record unchanged.

**Denies never reach a run record** — a denied task never launches, so it has no
record to carry one. Deny reasons are echoed at each pick (`eligibility: {id}
deny: unmarked — …`) and enumerated in the exit-3 message when a drain has
nothing eligible to start (§"Run loop"). Every decision therefore lands on
exactly one surface: allows on the record they produced, denies on the
invocation output that skipped them.

This is **not** the picker why-log, which stays off every report surface
(§"Picker"; [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Eligibility reason — not the picker why-log"). Optional at
`schema_version` 1 per §"Compatibility"; records written before it load
unchanged.

### Hermes review

**Retired (CBN-258, 2026-09-24).** The loop writes none of the four `hermes_*` fields; they stay on the model as optional legacy keys so old records still load, and the digest (§"Daily fleet digest") and status UI render them where present. No schema bump (§"Compatibility"). The Hermes review was replaced by §"External review"; for the verdict and its measurement, see [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Hermes review — retire verdict (CBN-242, CBN-258)".

What the legacy values meant, for reading old records:

| Review | When |
|---|---|
| `reviewed` | The Hermes review launched for this close and returned, with every reviewer MCP server registered |
| `skipped` | The later-tier observation window was not due (`CAOBUNGA_HERMES_EVERY_N` / `CAOBUNGA_HERMES_EVERY_SECONDS`); a drain-end flush could later upgrade it to `reviewed` |
| `degraded` | The review launched and returned, but the launch profile lacked one or more reviewer MCP servers; `hermes_missing_servers` names which (CBN-180) |

`hermes_verdict` is the reviewer's stdout, clipped like `summary` (CBN-148); the full stdout sat under `reviews/`. `hermes_verdict_code` is its fixed first line `VERDICT: accept | reject | inconclusive — <one sentence>`, parsed (CBN-160):

| Verdict code | Meaning |
|---|---|
| `accept` | The reviewer's first line named `accept` |
| `reject` | The reviewer's first line named `reject` |
| `inconclusive` | The reviewer's first line named `inconclusive`, **or** did not match the fixed shape at all — skip-not-fail |

None of the four ever gated dispatch.

### Suite

The loop-side deterministic suite's result on one close (CBN-EPIC-202.2). The fleet verbs — `just test`, `just lint`, `just typecheck`, the three `suite_verbs.VERBS`, under `suite_verbs.TIMEOUTS` — are run against the committed close and folded to one `verdict`. Filled by `suite.run_suite` (§"Run loop" → "Deterministic suite"), it is the first record field a dispatch decision reads (§"Run loop" → "Suite gate"). Why structured, and its rollout: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Suite — why a structured field (CBN-EPIC-202.2)".

**Required exactly when a closure commit exists, forbidden otherwise.** At `schema_version` 2, `models.CLOSURE_OUTCOMES` (`closed` / `de-scoped` / `no-tasknote`) requires both `commit_sha` and `suite`; `blocked` / `failed` forbids `suite`. `close.inspect_close` sets the closure SHA unconditionally. A missing v2 suite is invalid, never unmeasured. V1 records load unchanged; absent suite is *unknown*, never `green`. Suite runs after settle, before the single record write; no later rewrite adds it. Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Suite — closure predicate and single-write rationale (CBN-411)".

| Verdict | When |
|---|---|
| `green` | Every verb returned exit `0` |
| `red` | At least one verb returned a nonzero exit — named in `verbs`. The fold stops here even if another verb timed out or was refused |
| `timeout` | No verb was red, and at least one hit its `suite_verbs.TIMEOUTS` ceiling |
| `refused` | No verb was red or timed out, and at least one could not run — no `justfile`, `just` off `PATH`, a path outside the registry, or a justfile present but missing that verb's recipe (CBN-211: `just` exits 1 with `justfile does not contain recipe`, and `run_verb` reclassifies that one exit as `refused` — a fleet-layer gap, not a code failure; see [decisions/registry-run-record.md](decisions/registry-run-record.md) §"Suite — missing recipe reclassified as `refused` (CBN-211)"). Only just's own error naming the verb's recipe reclassifies; a recipe that exists and fails by calling a missing sub-recipe stays `red`. A drain that cannot measure its suite stops on this like a red one (CBN-EPIC-202.1 D5) |

Precedence is `red` → `timeout` → `refused` → `green`. `Suite.fold` is the one fold, `Suite.from_verbs` the constructor a runner uses, and the model rejects a stored `verdict` that does not match its `verbs` — a runner bug cannot write `green` over a red verb. All three verbs always run, no short-circuit on a red `test`, so the record names every red verb; the extra cost is bounded by the `lint` + `typecheck` ceilings.

`verbs` carries one entry per fleet verb, in the fixed order `test` → `lint` → `typecheck`. `exclude_none` keeps `exit_code`, `refused`, and `detail` off the record when they have nothing to say, the rule every optional field follows:

| Verb field | Type | Required | Why |
|---|---|---|---|
| `verb` | string | yes | The fleet verb (`test` / `lint` / `typecheck` — Fleet HQ's `STACK-TENDENCIES.md` §"Command interface"), not the MCP tool name. A string, not an enum: the verb set is the fleet's to change (§"Fleet boundary") |
| `exit_code` | int | if the verb returned one | Omitted exactly when `timed_out` or `refused`. The model rejects a verb with neither a code nor a reason, so nothing folds to `green` by silence |
| `duration` | float | yes | Seconds, wall clock |
| `timed_out` | bool | yes | The verb hit its ceiling and was killed |
| `refused` | string | if refused | Why the verb could not run, verbatim from the runner. Omitted otherwise; a blank string is omitted too |
| `tree_changed` | bool | yes | The porcelain differed before and after the verb. Report-only: the next launch's dirty-tree refusal is the enforcement |
| `detail` | string | no | The last non-blank output line that is not a `>` / `›` script echo (npm's `> tsc --noEmit`, a recipe's `› frontend: tsc`), clipped like `summary` — pytest's and ruff's summaries trail. A swift-testing `Test run with 0 tests …` trailer yields to the last XCTest `Executed N tests` line above it, and stands only when there is none (CBN-354); a trailer with a non-zero count is a result and stays. Omitted when every line is blank or an echo. Never the tail: the full rendered output is the `suites/` log's job (CBN-EPIC-202.3), and the deny-list forbids raw CLI stdout on every report surface |

### Suite fitness preflight (CBN-215)

`register` and `observe` (§"CLI verbs", §"Run loop") each print one `suite-fitness: …` line — echo-only, like `eligibility:` / `next:`, never a run-record field and never a refusal. `suite_verbs.probe_fitness` checks the same two structural facts `run_verb`'s `_refusal` checks (a justfile among `JUSTFILE_NAMES`, `just` on `PATH`) and, when both hold, runs `just --summary` (read-only, `SUMMARY_TIMEOUT` 10s — never `just test` / `lint` / `typecheck` themselves) to list recipe names and check `FLEET_VERBS` (`test`, `lint`, `typecheck`, derived from `suite_verbs.VERBS`) against them by exact name, no aliases:

| Line | When |
|---|---|
| `suite-fitness: refused — no justfile at {path}` | No `justfile` / `Justfile` / `.justfile` at the repo root |
| `suite-fitness: refused — \`just\` is not on PATH` | No `justfile` check passed, but `just` is not installed |
| `suite-fitness: refused — \`just --summary\` exited {n}: {detail}` | A justfile exists, `just` is installed, but `--summary` itself failed (a syntax error, for instance) |
| `suite-fitness: unreachable — missing recipe(s): {names} (has: {names})` | `--summary` succeeded but one or more of `test` / `lint` / `typecheck` is absent |
| `suite-fitness: fit — test/lint/typecheck recipes present` | All three recipes are present; whether they pass is a different question the actual suite run answers |

This is a structural snapshot at register/observe time, not a guarantee — a `fit` repo can still close `red` ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"Suite fitness preflight — why (CBN-205, CBN-211, CBN-215)").

### External review

Flaitron's Phase 3 `**External review**` box (`CORE-656`) is where a runner records that a context other than the author graded the diff. `external_review` records how the box closed (CBN-257), so a runner that skips the review shows up as a value rather than as silence. Why the field exists: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"External review — why the field exists (CBN-257)".

**Read at close, from the archived note**, on the same `git show` that `summary` and `follow_ups` ride (§"Follow-up capture"). `flaitron.external_review_box` classifies it:

| External review | When |
|---|---|
| `ticked` | The box is ticked and its disposition does not lead with `N/A`, nor does the first `External review:` line below the box in its section — a review ran, whatever it found — or a micro-tasknote's `**External review:**` line carries a filled disposition that does not lead with `N/A` |
| `na` | The box is ticked and its disposition leads with `N/A`, after the label or before it (`- [x] N/A (De-scope) — **External review** …`; bold or italic `N/A` counts) (the SPEC's "diff too small to grade"), **or** the box is ticked and the first unfenced `External review:` line below the box, in the same `##` section (Testing Notes), leads with `N/A` (CBN-337) — `External review: N/A — …` opening a line (list item or bold label) or a sentence, never quoted in inline code, **or** a full note with no box has, as its first unfenced `External review:` line inside a `## … Phase 3` section, one that leads with `N/A` (CBN-341), **or** a micro-tasknote's `**External review:**` line (flaitron v7, CBN-330) leads with `N/A`, **or** the note is a micro-tasknote (`## ⚡ Notes`, no phase headings) with no such line — pre-v7 micro and retired `/ft-micro-task` `## ✅ Recap` notes, or a v8.3.0 micro note that folded the review into its `**N/A:**` line — which carries no box by design |
| `missing` | The box is unticked, or a full-shape note carries no box at all and no boxless Phase 3 `N/A` line (CBN-341), or a micro-tasknote's `**External review:**` line is empty or still the template's `<…>` placeholder |

`na` keys on the disposition's *leading* token, after the label and its separator (`— N/A: …`, with or without backticks around the `N/A`) ([decisions/registry-run-record.md](decisions/registry-run-record.md) §"External review — classification choices (CBN-257)"). The first box outside a code fence wins. A box whose text *opens* with an unbolded `External review` label (`- [x] External review — N/A: …`) counts as the box only inside a `## … Phase 3` section, so a Subtasks checklist line is never the box (CBN-341). A `de-scoped` close whose box reads `missing` records `na` instead. An archived note that `git show` cannot read records nothing. Set only on `closed` / `de-scoped`; a park, a failure, and a `no-tasknote` close have no archived note, and absence there is "not read", never `missing`.

**Dispatch never starts a micro note (CBN-338).** No prompt shape sends `--micro`, and no PLAN tag maps to it. A micro note reaches the reader through operator opt-in: a hand run or continue prompt on an operator-started `in-progress` note. A parked note denies at pick (`parked`, CBN-252). Background: [decisions/registry-run-record.md](decisions/registry-run-record.md) §"External review — operator micro opt-in rationale (CBN-411)".

**Narrative, not a decision.** Nothing dispatches, denies, or routes on it. Optional at `schema_version` 2 per §"Compatibility" — added without a bump, so records written before it load unchanged and read as not measured. Surfaces: a `review` column on the `status` fleet table (§"CLI verbs"), a `[review: missing]` digest tag (§"Daily fleet digest"), and the key on `/api/projects/{id}`'s `last_run` / `runs` (§"Status API"), and on the status UI an `External review` Last-run row plus a `review: missing` run-history chip, on the digest's missing-only rule (§"Status UI", CBN-439).

### Example

```yaml
schema_version: 2
project: caobunga
task_id: CBN-003
invocation_id: 20260818T234107000Z
outcome: closed
commit_sha: 0123456789abcdef0123456789abcdef01234567
started_at: 2026-08-18T23:41:07Z
closed_at: 2026-08-19T00:00:00Z
provider: grok_cli
model: grok-4.7
plan_model: heavy
next_task: CBN-002
tasknote_path: .flaitron/tasknote/archive/cbn/CBN-003.md
summary: >-
  The archived Flaitron tasknote is the narrative report, not the machine ingest.
suite:
  verdict: green
  verbs:
    - verb: test
      exit_code: 0
      duration: 98.4
      timed_out: false
      tree_changed: false
      detail: 769 passed in 95.9s
    - verb: lint
      exit_code: 0
      duration: 3.1
      timed_out: false
      tree_changed: false
      detail: All checks passed!
    - verb: typecheck
      exit_code: 0
      duration: 6.6
      timed_out: false
      tree_changed: false
      detail: 0 errors, 0 warnings, 0 informations
```

## Entry points

Caobunga has two entry points. They differ in **how a project is named**, and
in nothing else — both run one project at a time, both honor that project's
registry `tier`, and both drive the same run loop (§"Run loop").

| Entry point | Project addressed by | Invoked from | Surface |
|---|---|---|---|
| Registry CLI | a registry slug — `caobunga run webapp` | anywhere | `caobunga` on `PATH` once installed, else `uv run --project <caobunga>/backend caobunga` (§"CLI verbs", and below) |
| In-repo skill | the current working directory | inside the repo | `/caobunga` (CBN-EPIC-12.5) |

**`caobunga` reaches `PATH` by an install step, not by checkout (CBN-132).**
`[project.scripts]` in `backend/pyproject.toml` puts the console script in that
project's venv; `uv tool install --editable <caobunga>/backend` is what puts it
on `PATH`, and `README.md` §"Entry points" carries the command. Until that is
run, every verb in §"CLI verbs" is reached as `uv run --project
<caobunga>/backend caobunga <verb>` — the same fallback `/caobunga` Step 0
takes, and the invocation to prefer over the raw `backend/.venv/bin/` path. `--editable` is
part of the step ([decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Entry points — install step and the in-repo skill's refusal (CBN-132, CBN-EPIC-12.5)").

The in-repo skill resolves the current git root against `projects/{id}.yaml`
(§"On-disk layout"), read-only, comparing resolved real paths
case-insensitively (CBN-131). The slug
comes from the matched filename, never from the directory basename, because
`--id` may differ from it (§"Register identity"). On a hit the skill reports
the tier, confirms with the operator for any tier other than `observe`, and
shells out to `caobunga run <slug>`.

**On a miss it refuses.** It reports the repo as unregistered, prints the
`caobunga register` command, and stops. It does not register, and does not
offer to — "explicit registration only" (§"Non-negotiables") governs the write.

**No verb was added for this.** The skill calls the existing `run`, so the
closed v1 verb set below is unchanged.

"Entry point" is not a tier (either entry point honors any tier), a worker mode (`CAOBUNGA_WORKER`), or a Surface: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Entry points — what an entry point is not".

The batch entry point is `caobunga fleet` (CBN-312), a verb of the registry CLI,
not a widened `run`: `run` still requires exactly one `<project>`, as §"CLI
verbs" states. `fleet` spawns one child `caobunga run <slug>` per **enabled**
registered project, in registry (id) order, at most `--jobs` (default 4) alive at
once. Each child is an ordinary `run` — its own per-repo lock, tier, drain, and
exit code — so `fleet` reads no PLAN, dispatches nothing itself, and derives no
scope over the `[unattended]` marker. Serial within a repo is `run`'s own drain.
One child's exit never halts or skips another; there is no resume state — a
re-run spawns again and `run`'s exit 3 skips a repo with nothing eligible. Child
stdin is closed. Parent output is prefixed `[slug] ` and uses `run`'s TTY styling
rule. Default output omits eligibility denials, generic denied-row recovery and
no-next-task detail; `--verbose` restores all child lines. Receipt pointers and
operational warnings remain visible. After every child exits, one receipt —
failures first, then refusals, successes and idle rows, stable within each group —
shows `id`, `exit`, `meaning`, `tasks run`, `commits`, `tier`, `duration`, `next action`,
plus the tally and fold in §"Exit codes". Narrow terminals stack the same fields.
Tasks and landed-commit counts come from
this invocation's referenced run records; missing evidence is unknown. Parks keep
their full questions/resume text. Refused legs' receipts supply recovery too; their
exit fold is unchanged. A `baseline` stop after a recorded run (other than a missing `just`) reads `Fix baseline
after {previous task}; keep its commit; inspect suite log in receipt`, and the re-measure
cap's refusal shows the receipt's own recovery step (CBN-512).
A child that exits `0` or `3` is checked against the last invocation receipt it
names on its `invocation-record:` line (§"Invocation results"), loaded by id
from this home's store. When that receipt reads `successful: false`, the row's
meaning is the receipt's `<status> (<stop_reason>)` (CBN-372, CBN-468). A receipt that will not load reads `receipt
unreadable`. A child that names no receipt (`observe`), or whose receipt is
successful, keeps its exit-code meaning. A child that
exits `4` after printing `invocation-record-unwritten:` reads `receipt unwritten (<OS reason>)`, and
the queued projects still start (CBN-442).
Ctrl-C cancels the projects not yet started, never spawning them, and waits for
the running children; no receipt prints. SIGINT, SIGHUP or SIGTERM to the fleet
first forwards SIGTERM once to each running child (CBN-430, CBN-508). A repeat
SIGHUP or SIGTERM is absorbed; a repeat SIGINT escapes the wait.
A leg whose read of its child's output raises kills and reaps that child before
the error becomes the leg's `unexpected` row (CBN-EPIC-314.4). Examples and signal rationale: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Entry points — fleet receipt examples (CBN-498)".

**Reopened (CBN-312).** CBN-124’s batch reopen condition was met. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Entry points — batch reopen evidence (CBN-460)".

### Self-drive

Caobunga's own repository requires explicit `caobunga register` like any other project. Resolution, the run loop and entry points treat it as an ordinary record. There is no `--self`, bootstrap hook or first-run auto-registration. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Self-drive — registration rationale (CBN-411)".

**Caobunga’s own record must use `gated`.** Registry existence is per-machine operator state, not contractual. This tier constraint is recorded, not enforced; `register` has no path-specific check. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Self-drive — tier and enforcement rationale (CBN-460)".

## CLI verbs

v1 verb set is closed. New verbs are a contract change — `fleet` is one (CBN-312).

| Verb | Args | Effect |
|---|---|---|
| `register` | `<path> [--id SLUG] [--tier TIER] [--replace] [--provider NAME] [--model ID] [--providers LIST] [--clear-providers] [--bootstrap CMD] [--bootstrap-timeout S] [--clear-bootstrap] [--isolate \| --no-isolate]` | Write a registry record. Default tier `gated`; a re-register without `--tier` keeps the stored one. `--replace` overwrites the same `id` at a new `path`. `--provider` / `--model` pin the picker; omit = picker decides. `--providers` is a comma-separated allow-list, best-first, and conflicts with `--provider`. Same id+path keeps existing pins and allow-list unless these flags are passed. `--clear-providers` drops the allow-list. `--bootstrap-timeout` requires `--bootstrap`; `--clear-bootstrap` drops both, and a re-register without them keeps both; likewise `isolate`. Always prints one `suite-fitness: …` line after (§"Suite fitness preflight"), then any park-commit warning. |
| `providers` | `[LIST] [--clear]` | Show (no arg), set, or clear the global provider allow-list in `config.yaml` (§"Global config", CBN-414). Tokens validated like `register --providers`; an empty list or a list with `--clear` is a usage error. Prints `providers: <list>` or `providers: none`. |
| `projects` | (none) | List registered projects (`id`, `path`, `tier`, `enabled`). |
| `status` | `[project]` `[--seed]` | One project: last run record + tier + enabled + a `pins:` block flagging stale `taskmap.MODELS` ids per installed provider (§"Task-class → model map" → "Stale-pin guard (CBN-166)") + marker coverage (§"Marker coverage"), the denied rows named with their PLAN line and correctly-placed marker, in seeding order, one `drift:` line diffing the current marked set against the last run's baseline, one `new rows:` block naming the PLAN rows the last run filed and their marker state (§"New-row detection"), and one `tree:` block carrying the operator-presence verdict (§"Target-tree report"), and one `receipts:` block — `none running`, or each `running` receipt as `live` / `stale` / `unknown` by its `pid` (§"Invocation results", CBN-421), a `stale` one followed by a `landed since start:` line naming the commits on HEAD since its `started_at` (CBN-444). No arg: one `source:` line (§"Install provenance", CBN-169) — path plus `hook: present` / `hook: missing` (CBN-216) — above the fleet table, then one row per project with a `marked/open` coverage column, affixed with unparsed and drifted counts when nonzero, a `tree` column (`clean` / `dirty (N)` / `unreadable`), a `suite` column — the last run's deterministic suite verdict (`green` / `red` / `timeout` / `refused`, dash idiom when absent, §"Suite", CBN-EPIC-202.5) — and a `review` column — how the last run's External review box closed (`ticked` / `na` / `missing`, dash idiom when absent, §"External review", CBN-257). Its `last_outcome` cell appends the park code (`blocked (<code>)`, CBN-187) and, when that parked row is now `[x]` in the same PLAN read, `→ closed` (CBN-491; no tasknote read, so a row rotated into `PLAN-ARCHIVE.md` keeps the park); `status <id>` prints that cell as a `last outcome:` line above `last run:`, only in that case. The fleet table carries no pins column; below it, one `stale:` line per registered project's receipt whose `pid` is gone, none otherwise, ending with its landed-commit count (CBN-444), then one `{id}: baseline red since {time} ({N} refusals)` line per project on a baseline-refusal streak (§"Daily fleet digest", CBN-472); a CBN-512 re-measure-cap refusal does not count toward it (CBN-514). `status <id>` prints the same `baseline red since …` line after its `receipts:` block, omitted when there is no streak. `status --seed` (fleet form only; with a project arg it is a usage error, exit 2) prints the `source:` line and then, in place of the table, the fleet seeding worklist (§"Marker coverage", CBN-348). Read-only. |
| `run` | `<project>` | Honor that project's `tier`. `observe`: refresh status, do not launch. `gated`: one next task in a fresh worker session, write a run record, last-run card, stop. `proceed-on-green`: same per-task runner in a loop (see Run loop). |
| `fleet` | `[--jobs N] [--verbose]` | `run` every enabled project as a child process, at most N (default 4) at once, output prefixed `[slug]`; one receipt after (§"Entry points", CBN-312). |
| `digest` | `[--days N]` | Daily fleet rollup over run records for the current local calendar day, or the last `N` with `--days` (§"Window"), plus a `**stale receipt**` bullet per pid-gone `running` receipt (CBN-444) and a `**baseline red since …**` bullet per project on a baseline-refusal streak (CBN-472), then a `## Model pins` footer carrying the stale-pin guard's `pins:` lines (CBN-256). Print-only markdown. |

`run` requires `<project>`; the batch form is `fleet`, which runs every enabled project rather than picking one. Fleet-wide “pick any project with leftover usage” is out of v1.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success (including `observe` status-only and `gated` after a written run record) |
| `2` | Usage / validation (bad id, unknown project, unknown tier, missing `--id`, a concurrent run on the same repo, a dirty target repo, a suite already non-green before launch — `baseline`, CBN-420, a `HEAD` lost after the worker launched — `head-lost`, CBN-322, `run` / `fleet` inside a caobunga worker — CBN-524) |
| `3` | No next task (PLAN exhausted or nothing eligible) |
| `4` | Worker or orchestrator failure — escalate (including a receipt that could not be written, e.g. a full disk — `receipt unwritten`, CBN-442) |
| `5` | Unlaunchable — this machine cannot launch a worker: no installed or pickable provider, a target whose `git` hung or is missing (CBN-EPIC-313.5), or no `just` for the pre-launch baseline (CBN-420) |
| `130` | Interrupted — `^C`, SIGHUP or SIGTERM unwound the run, and the receipt records `interrupted` with `legacy_exit_code` `130` (CBN-500). A force-quit (the third `^C`) exits `130` too, but its receipt may still read `running` until the next run reconciles it. A receipt that could not be written still exits `4` over it |
| `1` | Unexpected |

`fleet` folds its children's codes: `4` when any child exited `4`, `5`, `1`, or anything else outside {`0`, `2`, `3`}, or exited `0` or `3` over an unsuccessful or unreadable receipt (§"Entry points", CBN-372, CBN-468); otherwise `0`. A child's `2` (dirty tree, red baseline, held lock, disabled) is a skip, and so is a `3` whose receipt is successful or absent (`nothing eligible`). An unsuccessful exit `3` is not a skip: the row shows the receipt meaning and the fleet fails on it. A child's `5` is not: the receipt names it `unlaunchable`, because a missing provider or `git` is the machine's state, not the repo's, and would otherwise read as a green fleet ([decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Entry points — environment failures are not skips (CBN-EPIC-313.5)"). A child's `130` is outside {`0`, `2`, `3`}, so the same fold maps it to `4`, and its row reads `interrupted` rather than `unexpected` (CBN-501). A bad `--jobs` is `fleet`'s own `2`.

### Output

Human-readable on a TTY (rich tables are fine). `--json` is not required in v1. After a gated `run`, print the written run record as YAML (`exclude_none`). `digest` prints the fleet rollup, not a worker log.

### Install provenance (CBN-169)

`caobunga --version` prints the version, then one `source:` line naming where the running package resolves from: `editable <path>` when the package directory sits under a git checkout at its expected `backend/caobunga` layout, else `snapshot <path>` — the classification `install_provenance()` (`caobunga/__init__.py`) makes by walking up from the package directory for a `.git` entry whose relative layout matches. The incident and the CBN-173 false positive: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Install provenance — why the `source:` line exists (CBN-169)". `status` with no arg prints the same line above the fleet table, affixes `hook: present` or `hook: missing` after the path (whether this install can run CBN-212's `python -m caobunga.hooks` PreToolUse command — CBN-216), and on `snapshot` appends the one-line fix: `reinstall: uv tool install --editable backend --force (from the caobunga repo root)`. `--version` omits both the hook affix and the reinstall hint.

## Surfaces

| Surface | Reads | Must not see |
|---|---|---|
| CLI | run record + registry | worker transcript |
| Last-run card (CBN-033, caller-side since CBN-188.2) | last-run markdown card at `$CAOBUNGA_HOME/status/{project}.md` | worker transcript; run-record YAML |
| Dashboard (CBN-040 / CBN-041) | projects, current/last run, last reports | start/stop/approve; transcripts |

Ingest split (CBN-003): parse `**Final Summary:**` … `**Archived:**` from the archived note when a recap is needed. Do not treat `git log --grep` as a SHA index.

## Fleet boundary

Fleet HQ inventories repositories; Caobunga records runs. Fleet HQ’s `docs/FLEET-ARCHITECTURE.md` assigns Caobunga the **Actuator** tier. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Fleet boundary — vocabulary context (CBN-460)".

**Caobunga reads producers directly and reads no Fleet HQ surface.** Each registered project's own `.flaitron/PLAN.md`, its archived tasknotes, and one skill directory — `/ft-task` (the posture probe, CBN-108) — under `.flaitron/core/` when the submodule exists, or under `claude/skills/` when it does not (CBN-156, flaitron-self) — and nothing else (§"Flaitron reader"). Not Fleet HQ's catalog, not its stats, not its pulse, not a key in an emitted `data/fleet-*.json`. No adapter or reader here may join on a Fleet HQ shape, and the registry (§"Registry") may disagree with Fleet HQ's inventory without that being drift ([decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Fleet boundary — reads no Fleet HQ surface").

Caobunga's own code writes nothing into a producer; the one write that lands there is the task commits its worker session makes — work, not a fleet-level claim, which the actuator carve-out in Fleet HQ's `FLEET-ARCHITECTURE.md` §"One-way fact flow" sanctions. Fleet HQ's rule that it never writes back into a producer is unchanged, and the carve-out is not transferable: it licenses no fleet-level fact written into a producer. The last-run card is not a second sanctioned write: it is a caller-side file (§"Last-run card"), never committed into the worker repository. The retired commit that once carried it: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Fleet boundary — the retired write outward (CBN-033 → CBN-188)".

**Fleet HQ reads this store (NAT-293).** `scripts/fleet-runs.sh` consumes `$CAOBUNGA_HOME/runs/{project}/*.yaml` into `docs/FLEET-RUNS.md` and `data/fleet-runs.json`, using `outcome`, `closed_at`, `task_id`, `provider`, legacy `hermes_verdict_code`, `suite.verdict` and `len(marked_tasks)`. Key/type/path changes affect that reader. How that reader behaves: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Fleet boundary — Fleet HQ reader and provenance notes (CBN-498)". Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Fleet boundary — ledger consumer provenance (CBN-411)".

**Fleet HQ may drive `register`, and this paragraph is the owner's half of that record (Fleet HQ `NAT-326`).** On one operator confirm of the repo list, Fleet HQ may call `caobunga register <path>` once per repo. It is not a batch `register` verb (none is added — `fleet`, CBN-312, batches `run` only); `register` stays the only writer and validator of the registry (§"Register identity"), the operator's confirm is the opt-in, and "Do not auto-scan `~/code`" still binds this side. Why this fits CBN-124: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Fleet boundary — Fleet HQ drives `register` (NAT-326)".

**Caobunga reads flaitron's tasknote template (CBN-235).** `phase_progress()` reads the four `## <emoji> Phase N: <Name>` headings (optional leading token, literal `Phase N:`, name's first word echoed), column-0 `- [x]` / `- [ ]` boxes outside fences up to the next unfenced `## `, and micro `## ⚡ Notes`. `external_review_box()` reads the literal bolded Phase 3 `**External review**` box and disposition, then the first section-local `External review:` line; an unbolded opening box label or boxless `N/A` line counts only in Phase 3 (CBN-337/341). Changes to these stable surfaces or the micro shape require re-verifying the parse. Never widen the producer format to suit this reader. `test_contract.py` guards the full and micro headings against the vendored templates. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Fleet boundary — template-read provenance and guard rationale (CBN-411)".

### Name collisions

Caobunga's facts are about **runs it performed**. Fleet HQ's are about **repositories as they exist on disk**. Never merge a pair.

| Term | Here (`caobunga`) | Fleet HQ |
|---|---|---|
| **rollup** | `rollups/{project}/…` — one per-project epic rollup, folded from this orchestrator's run records when a PLAN cohort completes (§"Epic rollup") | `FLEET-ROLLUP.md` — what closed across every discovered repository in a rolling 30-day window, read from archived tasknote `**Final Summary:**` ledes |
| **digest** | `caobunga digest` / `GET /api/digest` — one local calendar day of run records, across registered projects (§"Daily fleet digest") | `PROJECT-CATALOG.md` §"Fleet digest" — a four-column view over the catalog's own entries |
| **stats** | `GET /api/stats` and the `/stats` page — outcomes, throughput, routing, durations, escalations, folded over run records (§"Status API") | `FLEET-STATS.md` — per-repository code metrics: size, language mix, comment density, activity, test ratio |
| **fleet-wide** | every project registered with `caobunga register` | every repository Fleet HQ's `discover-fleet.sh` finds on disk |

**Nothing is renamed, on either side.** This table is the reciprocal of Fleet HQ's record, not a rename, and goes stale only if a sense itself changes. Why: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Name collisions — why nothing is renamed".

## Status API

Read-only HTTP surface for the v1 dashboard (CBN-040). The UI is CBN-041. No start / stop / approve. Not a CLI verb — serve with `just api` / `python backend/main.py`. The Status API adds no registry or run-record field and bumps no `schema_version`.

Bind: `127.0.0.1:8013`. GET-only CORS allows `http://127.0.0.1:5195` and `http://localhost:5195` (`UI_ORIGINS`, `caobunga/api.py`, CBN-EPIC-7.3). The UI uses the same-origin Vite proxy; direct browser access uses CORS and non-browser requests without Origin are unaffected. `TrustedHostMiddleware` allows only `127.0.0.1` / `localhost` Host headers (`ALLOWED_HOSTS`, CBN-248). Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Status API — loopback origin and host rationale (CBN-460)".

`uvicorn --reload` is opt-in via `CAOBUNGA_API_RELOAD` (default off; `1`/`true`/`yes`/`on` enables it) — a dev convenience, not something an unattended launch of `backend/main.py` should pick up unasked.

| Method | Path | Returns |
|---|---|---|
| `GET` | `/health` | `{ "status": "ok" }` |
| `GET` | `/api/projects` | `{ "projects": [ … ] }` — registry fields plus `last_run` summary, `current`, counts-only `coverage`, and verdict-only `tree` |
| `GET` | `/api/projects/{id}` | One project: registry fields, `current`, `coverage` with `denials`, `tree` with `blocking_lines`, full `last_run` (`exclude_none`), `runs` + `run_counts`, `reports`, `stale_receipts` (CBN-444: each pid-gone `running` receipt as `receipt_id`, `task_id`, `pid`, `started_at`, `last_stage`, `landed` — `<short sha> <subject>` lines, `null` when git could not say; `[]` when none), `retained_worktrees` (CBN-EPIC-450.6: each `wt-<ID>` leftover with `landing` and `recovery`; `null` when git could not say) |
| `GET` | `/api/digest` | `{ "markdown": "…" }` — same local-day fleet body as `caobunga digest`, without the CLI's `## Model pins` footer (CBN-256) |
| `GET` | `/api/stats` | Fleet-wide fold over every project's run records — outcome rollup, local-day throughput, routing, duration / escalation aggregates |

Unknown `{id}` → `404` `{ "detail": "unknown project: {id}" }`, mapped from the typed `UnknownProjectError` `Store.get` raises (CBN-263), never from the message text; any other `UserError` → `400`. Other methods on these paths → `405`.

Each route declares a pydantic `response_model=` in `caobunga/api.py` (CBN-263) — `ProjectsResponse`, `ProjectDetail`, `DigestResponse`, `FleetStats` — describing the shape below rather than changing it. Every route serializes with `response_model_exclude_unset=True`: a key the handler omits stays absent and an explicit `null` stays `null`, so the `exclude_none` run-record objects and the list-vs-detail `coverage` / `tree` split survive unchanged. `backend/tests/test_api_payload_keys.py` pins that: each live body equals the dict its handler builds.

`current` is the in-progress Flaitron task, read from `read_project`'s **`in_flight`** field (§"Flaitron reader"): `task_id`, `status`, `reason`, plus `plan_model` / `shortname` when set. Otherwise `null`. A missing or unreadable worker path is `null`, not an error.

It reads `in_flight` rather than the chosen `candidate` (CBN-EPIC-17.3). Why: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Status API — why `current` reads `in_flight` (CBN-EPIC-17.3)".

`coverage` is the project's `[unattended]` marker coverage (CBN-EPIC-18.3), read off `read_project`'s **`coverage`** field (§"Marker coverage"): `open`, `marked`, `denied`, and `unparsed` (CBN-115 — grammar-dropped rows, counted beside the tally, never inside `open`) on both endpoints, plus the detail-only lists — `denials` (per denied task: `task_id`, `<code> — <prose>` `reason`, the PLAN `line` + raw `text`, a `seeded_line` when a marker is the fix — CBN-119.3, in dispatch order — and, on an `unmarked` denial only, `triage` (`obvious` / `needs-judgment`) plus a `triage_reason` when the latter — CBN-157; `null`/absent on every other denial code), `unparsed_rows` (`line` + raw `text` per dropped row; the id never parsed, so the line is the only handle), and `marked_tasks` (CBN-125 — the ids behind the `marked` count, same dispatch order). Marker *drift* is not served here: it needs a baseline from run records, and §"Marker coverage" records why that join stays on the CLI. Same aggregate-vs-detail split as `run_counts` / `runs`: the fleet view answers "which repos need seeding", the project view answers "which lines". A missing or unreadable worker path is `null`, not an error — the same degradation `current` makes, and for the same reason.

`tree` is the operator-presence verdict (CBN-130), read off `presence.read_tree` (§"Target-tree report"): `readable`, `clean`, and the `blocking` count on both endpoints, plus the detail-only `candidate`, `exempt_task`, `clean_for`, and `blocking_lines` (per line: the raw porcelain `text`, the `path` it names or `null`, and the `task_id` when that path is an open tasknote). Same aggregate-vs-detail split `coverage` uses: the fleet view answers "which repos are ready", the project view answers "why not". `null` on an unreadable path, exactly as `current` and `coverage` degrade — distinct from `readable: false`, which means the path parsed as a Flaitron project but git could not report on it.

`current`, `coverage` and `tree` share one `flaitron.try_read_project` / `ProjectRead` per project per request. `tree` adds one `git status --porcelain -uall`. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Status API — shared-read rationale (CBN-460)".

List `last_run` is a summary: `task_id`, `outcome`, `closed_at`, `summary`. Detail `last_run` is the run-record object with CONTRACT field names. No last run → `null`.

Detail `runs` contains every readable record under `runs/{id}/`, explicitly sorted newest-first by `closed_at`, each serialized like detail `last_run` with `exclude_none`. Unbounded, no pagination or cap. `runs[0]` is detail `last_run`; the latter stays for list/detail symmetry. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Status API — history representation rationale (CBN-460)".

Detail `run_counts` tallies those runs by outcome. **All five** §"Outcomes" values are always present, zero when unseen, so a consumer renders a fixed chip set without guarding for missing keys. `sum(run_counts.values())` equals `len(runs)`.

No runs → `runs: []` and an all-zero `run_counts` — never `null`. Both fields are detail-only: `GET /api/projects` keeps its `last_run` summary and adds neither. Neither field bumps `schema_version`.

`reports.last_rollup` is the latest markdown body under `rollups/{id}/`, or `null` — none written, or the latest one unreadable or not UTF-8 (CBN-318). `reports.last_brief` left with the Hermes brief (CBN-258).

`/api/stats` (CBN-EPIC-12.7) folds **every** registered project's run records into one read — run records only, never tasknote phase logs or worker transcripts. Unbounded in v1 like detail `runs`: no pagination, no cap, no window parameter. Body:

```json
{
  "projects": 2,
  "runs": 5,
  "invocations": 2,
  "outcomes": { "closed": 2, "de-scoped": 0, "blocked": 1, "failed": 2, "no-tasknote": 0 },
  "success_rate": 0.4,
  "duration": { "counted": 3, "median_seconds": 600, "max_seconds": 3600 },
  "escalations": { "note-blocked": 1, "worker-parked": 0, "…": 0, "timeout": 1 },
  "throughput": [ { "day": "2026-08-21", "runs": 3, "outcomes": { … } } ],
  "routing": {
    "provider":   [ { "key": "grok_cli", "runs": 3, "outcomes": { … }, "duration": { … } } ],
    "model":      [ … ],
    "plan_model": [ … ]
  }
}
```

Field rules:

- `invocations` counts **distinct `(project, invocation_id)` pairs** (CBN-EPIC-313.4). A bare id is not enough: parallel fleet legs can share a millisecond stamp, and one project's drain under one id still counts as one. Records predating the field carry none and are not counted — this is "invocations we can name", not a claim about fleet history.
- `success_rate` is strictly `outcomes.closed / runs`, rounded to 3 places, and `null` when `runs` is `0`. `de-scoped` is a legitimate Flaitron closure but not work landed, so it counts against the rate; the raw tallies are there for any other reading.
- `duration` (fleet-level and per routing row) derives each span as `closed_at - started_at` per §"Run record". Records with no `started_at`, and any negative span, are **excluded** rather than counted as zero. `counted` names the contributing sample; `median_seconds` / `max_seconds` are `null` — never `0` — when nothing counted.
- `escalations` seeds all eight §"Escalation reasons" keys. `sum()` may fall **short** of `outcomes.failed + outcomes.blocked`: records written before the field stopped without a reason.
- `throughput` buckets on the **local** calendar day of `closed_at` — the same boundary as §"Daily fleet digest" §Window, not a second one. One row per day that saw runs; days with none are absent, not zero-filled.
- `routing` breaks the same records out by `provider`, `model`, and PLAN `plan_model`. Runs whose field is unset group under `"key": null` rather than being dropped, so `sum(row.runs)` equals `runs` for **every** dimension.
- Every outcome tally on this endpoint — fleet, per day, per routing row — carries all five §"Outcomes" keys, zero when unseen, matching detail `run_counts`.

Ordering is an explicit sort on this endpoint, never inherited from filesystem order: `throughput` newest-day-first; `routing` rows by `runs` descending, then `key` ascending, with `null` last.

An empty registry or a fleet with no runs returns the same shape zeroed — `runs: 0`, all-zero tallies, empty lists, `null` rate and durations. Never `null` for the body, never an error. `/api/stats` adds no field to any record and does not change `schema_version`.

**Payload keys and enums are guarded on both stacks (CBN-EPIC-231.3, CBN-234/263).** `fixtures/api-payload-keys.json` covers sixteen shapes and `enum_values`. Backend `test_api_payload_keys.py` compares endpoint/model keys and `StrEnum` members; frontend `api-payload-keys.test.ts` compares `types.ts` keys via `Record<keyof T, true>`, string unions and `OUTCOMES` / `ESCALATIONS`. Add fields to model, fixture and TypeScript together. Nested element keys use backend `model_fields`, not live payloads. Background: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Status API — payload-guard mechanics and rationale (CBN-411)".

Must not appear: worker transcripts, worker session dumps, tasknote phase logs, start/stop/approve actions, usage payloads, secrets.

## Status UI

Read-only Vite dashboard (CBN-041). Consumes the Status API above; no start / stop / approve. Not a CLI verb — serve with `just dev` in `frontend/` (pair with `just api`).

Bind: `127.0.0.1:5195` (`strictPort`). Dev proxy: `/api` and `/health` → `http://127.0.0.1:8013`.

| Route | Surface |
|---|---|
| `/` | Fleet table — registered projects with tier, enabled, `marked/open` marker coverage, current task, last-run summary |
| `/projects/{id}` | Project detail — registry fields, `current`, marker coverage with every denied id, full `last_run`, run history grouped by `invocation_id`, `reports.last_rollup` |
| `/stats` | Fleet stats — the `GET /api/stats` fold as chips and tables: totals, outcome rollup, closed rate, duration, escalations, per-day throughput, and one table per routing dimension |
| `/digest` | Fleet digest — the `GET /api/digest` markdown body (same as `caobunga digest`, without the `## Model pins` footer) rendered through `MarkdownPanel` (CBN-441) |

Unknown `{id}` shows a not-found message (API `404`). Empty registry, missing run, or missing reports render null states — not errors.

Run history (CBN-EPIC-12.8) groups by `invocation_id`, newest invocation first as served, each section headed by the stamp, its run count, and its own outcome tally — so the page answers "how did *that run* go?", not only "how did task X go?". Records predating the field carry no key and render in a trailing **ungrouped** section; they are never dropped, so the rendered rows still sum to `runs`. The project-wide five-chip tally above the sections stays `run_counts` and is unchanged.

The Last run panel renders a record's `follow_ups` and `new_rows` when it carries them (CBN-138.4) — proposals first, their result second, on the digest's ordering and its reason (§"Body shape"; [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Daily fleet digest — bullet ordering and tag rules"). Each new row states its own marker state. Both rows are omitted whole when the record carries neither (the backend normalizes an empty list to `null`); this is not the phase-log leak the must-not-appear list rules out ([decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Status UI — Last run panel and coverage cell rationale (CBN-138.4, CBN-EPIC-202.5)"). The panel also renders the legacy Hermes fields when a pre-CBN-258 record carries them — all four rows only when the record carries `hermes_review` (CBN-439), each dash-idiom within that group: `hermes_verdict` as a `Hermes verdict` row beneath `Hermes review` (CBN-148). The parsed code and the degraded-launch list follow the same rule (CBN-181): `hermes_verdict_code` renders as a `Hermes verdict code` row between the two, `hermes_missing_servers` as a `Hermes missing servers` row (names joined, dash when absent), and the run-history `review:` chip carries the code as a `[code]` tag on the digest's idiom, omitted when none. The deterministic suite (§"Suite", CBN-EPIC-202.5) gets the same two surfaces, unconditionally: a `Suite verdict` row (dash idiom when the record carries no `suite`) and a `suite: <verdict>` chip on the run-history row, beside the `review:` chip, tinted for a non-`green` verdict.

The rest of the served record renders too (CBN-439), each row **omitted when the record lacks the field** rather than dashed: `Eligibility` (`eligibility_reason`), `External review` (§"External review"), `Exhausted providers` (§"Run loop", joined), `Log` (`log_path`), a `Foreign commits` list (short SHA, author, subject), and a `Suite verbs` table under the verdict, one row per verb with its exit code, `timed out` or `refused: <reason>`, its duration and its `detail`. The four legacy Hermes rows render only when the record carries `hermes_review`. On the run-history row, a non-`green` `suite:` chip names its failing verbs (`suite: red (test)`), a `review: missing` chip appears only on `missing`, as in the digest, and the summary expands in place on click instead of only through a hover `title`.

Marker coverage renders as `marked/open` on the fleet table. Detail lists every denied id with its reason, its PLAN line number, the row as it reads, and — when seeding is the fix — the row with `[unattended]` correctly placed (CBN-119.3), in the order to seed them. Denials group as `caobunga status <id>` groups them (CBN-440; §"Marker coverage" triage bullet): an `obvious (N)` heading first, then `needs judgment (M)` for every other denial whatever its code, each `needs-judgment` row carrying a `triage:` line with its `triage_reason`; with no `obvious` row the list stays flat. Above the denials, `marked_tasks` renders as the armed queue in dispatch order (`None armed.` when empty). A `null` coverage (unreadable path) renders the dash idiom on the table and a null state on detail, never `0`.

`/stats` renders **chips and tables only — no charting dependency**. Every tally the API seeds renders its full key set including zeros (five outcomes, eight escalation reasons). The contract's nulls render as the dash idiom, never `0`: `success_rate` on an empty fleet, `median_seconds` / `max_seconds` when `counted` is `0`, and the `null` routing key. Derived spans carry second precision below the hour (`2m 52s`). Rendering rationale: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Status UI — rendering rationale (CBN-498)".

Must not appear: start/stop/approve controls, worker transcripts, tasknote phase logs, usage payloads, secrets.

## Hermes brief

**Retired (CBN-258, 2026-09-24; verdict CBN-242, §"Hermes review").** Removed: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Hermes brief — what the retirement removed (CBN-258)". The deny-list it carried now lives at §"Report-surface deny-list".

## Report-surface deny-list

The digest, last-run card, and status API honor the same rows and cite it.

### Deny-list (closed)

| Must not appear | Why |
|---|---|
| Worker transcripts, worker session dumps, tmux scrollback, raw CLI stdout | Disposable worker context. Non-negotiable. |
| Tasknote phase logs (`## 📝` / `## 🛠️` / `## 🧪`), Discovery / Implementation / Testing notes, Acceptance checklists | Phase logs are how the work was done, not the report. |
| Full archived tasknote, prior tasknote dumps | One close, one excerpt. |
| Usage payloads (CBN-020, landed) | Not a report field. |
| Picker why-log beyond run-record `provider` / `model` / `plan_model` | Internals stay in the picker (CBN-022). |
| Git diffs, patches, `git log` | SHA lives on the run record. `git log --grep` is not an index. |
| Secrets, env files, auth material | Not a report surface. |

Three boundary fields are not leaks: a proposed follow-up (a run-record field extracted once at close, never an excerpt of the note), the run record's `log_path` (CBN-162, a filesystem pointer), and its `foreign_commits` (CBN-172; rendered by CBN-439). That last field is the orchestrator's one-time attribution of `start_sha..HEAD` and carries only SHA, author and subject, so it is not the `git log` the deny-list rules out: there is no diff, no body, and no commit outside the run's window. The arguments: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Report-surface deny-list — why proposed follow-ups are not a phase-log leak" and §"Report-surface deny-list — why `log_path` is not a first-row leak (CBN-162)".

## Epic rollup

Per-project artifact written when a PLAN epic cohort completes (CBN-031). Folds **run records only** — never tasknote phase logs or worker transcripts.

### Cohort detection

1. **Explicit ID ranges** in unfenced PLAN HTML comments only (CBN-402) — `CBN-010-014` or `DOC-1 – 5`; only en dashes may be spaced (CBN-408). The start is one whole `TASK_ID_BODY` id and must be plain `AREA-N` (`CBN-EPIC-16–18` declares nothing). Members use the PLAN spelling; every one must be checked before the rollup writes.
2. **Flaitron epic parents** — `AREA-EPIC-N` rows with `.sub` children. Children match by canonical parent, not literal id prefix, so both filing forms count: `DOC-20.1` (the `SPEC/epic.md` shape) and `DOC-EPIC-20.1` alike belong to `DOC-EPIC-20` (CBN-EPIC-9.5). Complete when every child is checked (parent row may stay open until `/ft-close-epic`).

Write once per cohort key; never rewrite an existing rollup.

A PLAN missing or unreadable at report time (unopenable, not UTF-8) writes no rollup rather than failing the close; the run record already exists (CBN-318).

### On-disk path

`$CAOBUNGA_HOME/rollups/{project}/{YYYYMMDDTHHMMSSmmmZ}-{epic_key}.md`

`epic_key` is the range form (`CBN-010-014`) or the parent id with hyphens replaced (`CBN_EPIC_1`).

### Body shape

Markdown. Fixed headings:

````markdown
# Epic rollup — {project} — {epic_key}

{title from PLAN comment or parent id}

## Runs

- **{task_id}** (`{outcome}`) [{run.hermes_verdict_code}] [suite: {run.suite.verdict}] [review: missing] [not landed] (park: {run.park_reason}) — {run.summary}
````

Bullets are `digest.run_bullet` (CBN-402): the digest's tag omit rules, none of its sub-blocks. Filename order (UTC `closed_at`); a task with no run record is omitted, never invented.

## Daily fleet digest

Operator-facing CLI rollup (`caobunga digest`). Folds **run records** — never tasknote phase logs or worker transcripts — with one exception that is not a fold: under each project, a `- **stale receipt** …` bullet for each `running` receipt whose `pid` is gone, with the commits that landed on HEAD since its `started_at` (CBN-444). An isolated project likewise gets a `- **retained** …` bullet per `wt-<ID>` leftover (CBN-EPIC-450.6). A project whose newest receipts are CBN-420 refusals gets one `- **baseline red since {time} ({N} refusals)**` bullet (CBN-472): walking its invocation receipts newest first, each receipt that stopped on a red baseline (`stop_reason: baseline`, exit `2`) counts, and a receipt that dispatched a task (non-empty `run_records`, whatever its status) ends the walk, since the gate passed for that dispatch; a mid-drain red baseline does both. A stop before the gate (empty, denied, dirty-tree, active-run, …), a missing `just` (exit `5`, the machine's state), and a `running` / `abandoned` receipt that dispatched nothing neither count nor clear, since none measured the suite. A CBN-512 re-measure-cap refusal (`HEAD` moved during {n} baselines in a row; `recovery.baseline_unsettled` reads its detail) does not count either, since the baseline was moving rather than red (CBN-514); a mid-drain one that follows a dispatched task still ends the walk, like any receipt with `run_records`. `{time}` is the oldest counted refusal's `started_at`; the threshold is one refusal, because a refusal writes no run record and is otherwise absent from the digest. None of the three is day-bucketed. It is read-only, like `status` (§"Invocation results"), and `GET /api/digest` carries it. The CLI verb then appends a `## Model pins` section, one `- pins: …` bullet per line of the stale-pin guard (§"Task-class → model map", CBN-256); it is a live catalog probe, not a run-record fold, so it lives in the verb and not in `format_digest`, and `GET /api/digest` does not carry it. Epic rollup (CBN-031) is a per-project persisted artifact; this is a fleet snapshot for one local calendar day. Print-only: do not write under `$CAOBUNGA_HOME` (the on-disk tree has no `digests/`).

### Window

**Local** calendar day of `now` (`closed_at` converted to the host's local zone). `--days N` (default `1`, range `1`–`3650`; CLI only, CBN-492) widens it to that day plus the `N − 1` before it: the title becomes `{first} … {last}` and each bullet's `- ` gains a `{YYYY-MM-DD} ` local-day prefix. `GET /api/digest` stays one day. Runs outside the window are omitted. Run records still store UTC `closed_at`; only the bucketing is local. The window was UTC through CBN-032; CBN-EPIC-95.4 made it local deliberately. Why: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Daily fleet digest — why the window is local (CBN-EPIC-95.4)".

### Projects

Every registered project, in `Store.list_projects()` order (`id`). Disabled projects still appear (same as `status` with no arg). A project with no run in the window keeps its heading, with `(no runs)` above its bullets, only when it has a stale-receipt, retained, or baseline-red bullet; the rest fold into one trailing `No runs: {id}, {id}, …` line, in the same order (CBN-492), set off by a `---` rule when a project section precedes it (CBN-505); `GET /api/digest` folds the same way. Empty registry prints `(no registered projects)`. Exit 0 in all of those cases.

### Body shape

Markdown. Fixed headings:

````markdown
# Fleet digest — {YYYY-MM-DD}

## {project}

- **{task_id}** (`{outcome}`) [{run.hermes_verdict_code}] [suite: {run.suite.verdict}] [review: missing] [not landed] (park: {run.park_reason}) — {run.summary}    # omit the [code] tag when none (legacy, pre-CBN-258 records only); omit the [suite: …] tag when green or absent; omit the [review: missing] tag unless external_review is missing; omit the (park: …) affix when none
  - **follow-ups proposed ({n}):**       # omit the whole block when none
    - {line}
  - **new rows ({n}, {m} unmarked):**    # omit the whole block when none
    - {task_id} — unmarked
  - **unattended candidates:** {run.unattended_candidates}    # omit the line when none (CBN-520)
  - **hermes:** {run.hermes_verdict}      # omit the line when none (legacy, pre-CBN-258 records only)
- **baseline red since {time} ({N} refusals)**    # after any stale-receipt / retained bullets; omit when no streak (CBN-472)

---                              # rule before the line below; omit when no project section precedes it (CBN-505)

No runs: {project}, {project}    # projects with no run and no live bullet; omit when none (CBN-492)
````

Runs appear in filename sort order (UTC `closed_at`). Bullet fields are `task_id`, `outcome`, and `summary`, plus the run record's `follow_ups` when it carries any (§"Follow-up capture", CBN-121). The `new_rows` block follows the follow-up block (§"New-row detection", CBN-138.3): proposals print first and their result second, and each row states its marker state. Both blocks are omitted whole when empty, so a quiet run's bullet is byte-identical to before. The `unattended candidates:` line follows the rows (CBN-520): the run record's `unattended_candidates` value verbatim, the same string `status` prints (CBN-519), report-only and omitted when the record carries none. The `hermes:` line closes the bullet (§"Hermes review", CBN-148) and is omitted on the same rule; the `[code]` tag rides the task-id line instead (CBN-160). The `[suite: …]` tag (§"Suite", CBN-EPIC-202.5) rides the same line, right after the `[code]` tag, but only when the verdict is not `green`. The `[review: missing]` tag (§"External review", CBN-257) follows it, only when `external_review` is `missing`, then `[not landed]` when `worktree.landing` is `unlanded`. The `(park: …)` affix (§"Park reason", CBN-187) rides the same line last, omitted when the run carries no `park_reason`. Why each block and tag sits where it does: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Daily fleet digest — bullet ordering and tag rules".

### Example

````markdown
# Fleet digest — 2026-08-19

## app

- **CBN-031** (`closed`) — Epic rollup writer.

---

No runs: charts
````

## Last-run card

Picked: a **caller-side file**, not a GitHub PR comment and, since CBN-188.2, not a target-repo commit either — flaitron's own boundary rules it out: a caller commits nothing of its own into a producer repo (`docs/EXTERNAL-AGENTS.md` step 9). No `gh`, no PR, no GitHub auth, and no git at all. File-native. History: [decisions/cli-fleet-surface.md](decisions/cli-fleet-surface.md) §"Last-run card — why a caller-side file (CBN-033 → CBN-188.2)".

Library, not a CLI verb. After every gated `write_run` (including `failed` / `blocked` / `de-scoped` / `no-tasknote`), `status_card.publish_status` overwrites `$CAOBUNGA_HOME/status/{project}.md` through `Store.save_status` (temp file + `os.replace`, under the store lock — §"On-disk layout"). `observe` does not write. Do not append a ledger; overwrite the last-run card. The run-record YAML itself is never rendered into it.

A write failure is `ReportError` (exit 4), same as before the caller-side move; the CLI still dumps the run YAML. There is nothing to roll back: the write never leaves `$CAOBUNGA_HOME`, so a failed publish cannot leave the target repo dirty the way the old committed snippet could (CBN-EPIC-9.5).

### Body shape

Markdown. Last-run fields, plus this invocation's park handoffs:

````markdown
# Caobunga status

- **project:** {project}
- **task:** {task_id}
- **outcome:** {outcome}
- **commit:** {commit_sha}   # omit when none
- **worktree:** {branch} {landed|not landed|retained} — {detail}   # isolated runs only
- **next:** {next_task}      # omit when none
- **summary:** {summary}
- **parked:** {handoff}       # one per park this invocation (CBN-443); omit when none
````

Never worker transcripts, phase logs, or usage payloads.

## Flaitron reader

Library, not a CLI verb. CBN-013's `run` calls `caobunga.flaitron.read_project(path)` with the registry `path`.

Input: a repo root that contains `.flaitron/PLAN.md`. Open tasknotes are `.flaitron/tasknote/*.md` (not `archive/`, not README).

**`.flaitron/` is the only target-layout root**, centralized in `flaitron/layout.py`; `.flowtron/`-only targets have a missing PLAN (exit 2). Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — layout hard-cut history (CBN-460)".

Selection (unchecked rows only):

1. If an open tasknote is `in-progress` and that id is still an unchecked `## High` / `## Medium` / `## Low` row, that id wins (one task per window) — **attended picks only**, see below.
2. Else follow Flaitron SPEC: within High, `[!critical]` first; then High → Medium → Low; then lowest incomplete id. Skip `## Completed`, `## Future Opportunities`, and parent `AREA-EPIC-N` tracking rows. Children (`AREA-N.sub`) are eligible.

**Two dispatch dimensions, two tier sets (CBN-118).** `read_project(root, *, unattended=False, drain=False)` carries both; they are separate parameters because the two sets do not coincide.

| Parameter | Question | True on |
|---|---|---|
| `unattended` | Does this dispatch launch a **headless** worker, so only rows the operator vetted may run? | `gated`, `proceed-on-green` — every launching tier |
| `drain` | Is nobody watching the **sequence**, so preferring the operator's open note would race them? | `proceed-on-green` |

The sets stand in strict containment, so `drain=True, unattended=False` is **unrepresentable** — it raises rather than silently reinstating the race CBN-EPIC-17.3 closed. Why one parameter became two, and why it raises: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — why two dispatch parameters (CBN-118)".

**The in-progress override is a dispatch preference, dropped only on a drain (CBN-EPIC-17.3, CBN-118).** `drain=True` skips selection step 1; `gated` keeps it. Every dispatch dimension still applies: an unmarked open note is passed over at `gated`. CBN-109 resume remains supported. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — override ownership and resume rationale (CBN-411)".

**`in_flight` is the override's display half**, a separate `ProjectRead` field computed on every read and posture using attended eligibility. It reports open work, independent of dispatch preference, and supplies Status API `current`. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — independent current-task display (CBN-411)".

**`Blocked by` don't-start gate (CBN-116).** A row whose PLAN long description carries flaitron's canonical `Blocked by [[ID]]` clause (`SPEC.md` §"Long-description conventions") is denied at **every** posture — `gated` honors it exactly as a drain does. Parsing is a port of the reference `viz/src/parser.ts` `extractBlockedBy`, tolerance for tolerance — wikilink-only (a bare `Blocked by: CBN-115` does not parse), comma-separated lists in one clause, code spans stripped, deduped in source order — and lands on `PlanTask.blocked_by`, the same list viz exposes as `Task.blockedBy`. Why every posture: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — gate and probe rationale (CBN-498)".

**Clause removal clears `Blocked by`** (`SPEC/blocked.md`). Completed blockers still deny and report `blocked — Blocked by [[CBN-115]] (completed; clause is stale, remove it)`. An id absent from PLAN remains blocking. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — stale blockers require clause removal (CBN-411)".

**The staleness annotation reads `PLAN.md` only (CBN-125, CBN-192)** — the same gap `marker_drift` has (§"Marker coverage"). `completed_task_ids` never opens `.flaitron/PLAN-ARCHIVE.md`, so a blocker whose row `## Completed` rotation moved there denies with the plain `blocked — Blocked by [[ID]]` reason and no stale-clause pointer; the deny verdict itself is unaffected. This is a known gap against flaitron's caller contract, recorded rather than built around: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — stale-clause annotation reads PLAN.md only (CBN-125, CBN-192)".

Two boundaries the gate does not cross. **Tasknote YAML `blocked-by:` is not read as a gate** — flaitron defines the key as a planning claim, not a don't-start gate (`SPEC/blocked.md`, `SPEC.md` §"Tasknote frontmatter"). **`in_flight` is unaffected** — it answers "what is open right now", so a blocked row an operator nonetheless has open still displays; only dispatch refuses.

The gate lives in `eligibility`, the single place a dispatch decision may live (CBN-EPIC-17.2), superseding CBN-011's decision that `Blocked by` is not a reader skip rule. Why, and why the grammar is ported rather than restated: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — `Blocked by` grammar port and the CBN-011 overturn (CBN-116)".

**Headless safety dimension (CBN-EPIC-17.2, retiered at CBN-118).** `read_project(root, unattended=True)` — the caller's declaration that this dispatch launches a headless worker, passed by the run loop for **every launching tier** — adds a further eligibility dimension to both steps above: only tasks carrying the lowercase **`[unattended]`** marker *after* `[model]` on their PLAN line are eligible; an unmarked task is denied (bias-to-refuse: the marker opts a task in, and undecidable denies). Tasks in the open launch queue that this pick refused — for the marker or for the `Blocked by` gate above — are returned on `denied` with `<code> — <prose>` reasons, and the chosen candidate carries `eligibility_reason` (§"Run record"). The attended default is what the **non-launching** readers use (`observe`, the status API, `try_read_project`) and is byte-identical to the pre-marker read; its reason reads `attended — this read does not consult the marker`, since no launching tier is attended any more. A run record therefore never carries the attended reason.

**Exploratory dimension (CBN-114).** A row carrying **`xheavy`**, in the `[model]` slot or anywhere in the trailing token run (CBN-260), is denied outright at every launching tier, ahead of the marker check, with `exploratory — [xheavy] is manual-only (SPEC/model.md); caobunga caps dispatch at [heavy], stricter than flaitron's [frontier]`. The rule is flaitron's `SPEC/model.md`, applied to its addressee ([decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — `[xheavy]` is flaitron's rule (CBN-114)"). Flaitron's own automated-chooser cap has since moved up to `[frontier]` (v6.1.0); the reason names caobunga's stricter cap rather than flaitron's.

Three things this deliberately does *not* do. It is **not** a fourth `TaskClass` — `classify("xheavy")` still answers `HEAVY` (§"Task-class → model map") for the attended reads that legitimately need a tier. It does **not** fire on the attended default: `observe` and the status API still show the row, and only launch refuses. And it is checked **before** the marker, so the reason names a fix that exists. Like the `Blocked by` gate, the denial lands *inside* `open`, so `marked + denied == open` still holds. The rejected fourth class and the pre-dimension history: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — exploratory dimension history (CBN-114)".

**Frontier dimension (CBN-331).** A row carrying **`frontier`**, **`fable`**, **`mythos`**, or **`astra`** (flaitron's chooser-assignable `[frontier]` rung and the concrete frontier names; `astra` since CBN-448), in either slot, is denied at every launching tier with `frontier — [<token>] is operator-authorized; caobunga caps dispatch at [heavy], stricter than flaitron's [frontier]`. `<token>` is the first of `grammar.FRONTIER_TOKENS` the row carries. This is caobunga's own policy and not flaitron's: flaitron lets an automated chooser reach `[frontier]`, while caobunga dispatches `[light]` / `[medium]` / `[heavy]` only and leaves the token-heavy rungs to the operator. Like the exploratory dimension, it is checked ahead of the marker, carries no `seeded_line` or `triage`, and does not fire on attended reads. It sits right after `exploratory` and before `handoff`. The tokens have no `taskmap` alias (§"Task-class → model map"). Why: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — the frontier band is caobunga's cap (CBN-331)".

Marker placement is test-pinned. `[!unattended]` drops the row; `[unattended]` before or without `[model]` is captured as the model, silently losing its safety meaning. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — marker-position rationale (CBN-460)".

**Unattended filing authority (`CORE-551`, flowtron v5.26.0, pinned at CBN-139).** An `--unattended` run's duty to file a deferred hand-off as an unchecked PLAN row is now also its authority to do so. **`--park` and `--unattended` do not compose** (refused terminally, `⏸ --unattended stop — flag-conflict`), so the discharge path is the default flow with `--unattended`; and **a run that parks files nothing**, which is why CBN-138.4 reads parked notes (§"Run record"). Both decisions and the filing's history: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — the two upstream filing decisions (CORE-551)".

`**Suggested next task:** **ID**` is returned as `suggested_next` and is not the selector (the line can go stale). Under an unattended posture it is only ever an *attended* recommendation ([decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — `suggested_next` is an attended recommendation"). `dispatchable(tasks, id, *, unattended=False)` is the id-addressed form of the eligibility predicate for callers holding a name rather than a `PlanTask`; the run record's `next_task` uses it to check the line at the run's own posture before repeating it (§"Run record"). Missing PLAN.md is a user error (exit 2). No eligible row → `candidate is None` (CBN-013 maps to exit 3).

Candidate fields CBN-013 needs: `task_id`, `plan_model` (PLAN `[model]` token), `shortname`, `priority`, `critical`, `reason` (`spec-selection` | `in-progress-override`), and `tasknote` (`path` + `status` + `park_reason`) when an open note exists. `in_flight` carries the same shape when a note is open, always with `reason: in-progress-override`.

### Marker coverage

`read_project` returns a fourth derived field alongside `candidate` / `in_flight` / `denied`: **`coverage`** (CBN-EPIC-18.3), the `[unattended]` marker tally over the project's open launch queue. Why: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — why `coverage` exists (CBN-EPIC-18.3)".

- **`unparsed` counts the rows the grammar dropped (CBN-115), beside the tally, never inside `open`.** A task-shaped line — checkbox, checked or not, in a launch-bucket section — that fails `TASK_LINE` never became a `PlanTask`. The field covers the placements the grammar still rejects (e.g. `[!unattended]`). A modelless `[unattended]` is not one: it parses, with the marker captured as the model, so it reads `unmarked`, not `unparsed`. `unparsed_rows` carries the detail — 1-based PLAN line number plus raw text, because the id is unrecoverable by definition. `## Completed` / `## Future Opportunities`, fenced blocks, and plain prose bullets don't count — including a checkbox row with no `*` anywhere on it (CBN-209). Checked rows *do* count (CBN-210). **Report-only (CBN-119.2).** No dispatch refuses over a nonzero count, but every launching tier's pre-flight prints the dropped rows and the exit-3 message names them (§"Run loop"). Detection shares `parse_plan`'s exact masking walk (`_plan_body_lines`), and `TASK_LINE` itself is untouched. Why no refusal — the three arguments CBN-119.2 kept it on: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — `unparsed` stays report-only (CBN-115, CBN-EPIC-18.4, CBN-119.2)".
- **`open` is the queue-membership set** — the three dimensions the `Blocked by` and safety dimensions are checked *after* (not completed, inside `## High` / `## Medium` / `## Low`, not a parent-epic tracking row). `marked + denied == open` always holds, and a tracking row never appears as something to mark. A blocked row (CBN-116) therefore stays *inside* `open` and reports as a denial with a `blocked — ...` reason. `observe`'s per-task echo is deliberately wider (it echoes `deny: parent-epic` lines). Why both: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — `open` membership".
  - **Narrower than the seed walk, deliberately (CBN-483).** Flaitron's `/ft-seed-unattended` walks every grammar-accepted open row in all four active sections (and a legacy `## Critical`, read as `## High` here too). `open` leaves out `## Future Opportunities` and parent-epic rows, and it reports no count for either. Why, and what the gap leaves unseen: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — seed-walk scope divergence (CBN-483)".
- **Computed as-if-unattended on every read, whatever the tier.** Coverage reports on the *repo*, not on the caller's posture, and `read_project(root)` and `read_project(root, unattended=True)` return the same figure. Why not `denied`, and why not launching tiers only: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — why not `denied`".
- **Derived per read, never persisted.** It reuses `eligibility` rather than re-deriving the marker rule. Why, for this and the bullets below: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — dimension rationale (CBN-498)".
- **Seeding worklist (CBN-119.3).** Each `Denial` has 1-based PLAN `line`, raw `text`, and `seeded_line` when marking fixes it. Emit `[unattended]` after `[model]` and any suggestion glyph (CBN-343); only a glyph after stacked models requires the marker before it. Re-parse the suggestion and require the same id plus marked status; otherwise `None`, as for modelless, `blocked`, `exploratory` and `frontier` rows. `coverage.denials` and posture-dependent `denied` use the same `_denial` constructor and `_selection_key` dispatch order. Detail surfaces show this worklist; fleet keeps `marked/open`. `status <id>` clips `now:`/`seed:` tails at 96 characters. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — worklist invariant rationale (CBN-411)".
- **Unmarked triage — obvious vs needs judgment (CBN-157).** `Denial.triage` (a `TriageClass`: `obvious` / `needs-judgment`) splits the `unmarked` population into rows the mirrored predicate confirmed (`obvious`) and rows it did not (`needs-judgment`). This reader no longer confirms a clause 3 keyword miss, so a real read does not produce `obvious` (CBN-361), and `Denial.triage_reason` names the clause that declined in the same `<code> — <prose>` shape `park_reason` / `eligibility_reason` use. **The predicate is mirrored, not invented** — flaitron's own `[unattended]` candidacy predicate (`SPEC/unattended-candidacy.md` §"Candidacy predicate", `CORE-577.2`). Only the clauses `eligibility` has **not** already cleared by the time a row reaches `unmarked` are checked: the `[model]` tier and `[!critical]` clauses (concrete names tier per upstream clause 1; a heavy row gets a readiness-basis reason — CBN-451), clause 3's free-text keyword screen (backticked spans skipped, CBN-451; the marker form, `[handoff]`, already denies ahead of `unmarked`; a keyword miss is not a semantic pass — CORE-783.2, CBN-361 — the list stays that mechanical screen and gains no visual or raster keywords, and when every other mirrored clause is clean the row is `needs-judgment` with `keyword — a miss is not a semantic pass`, never `obvious`), clause 4's *unparsed* half (the parsed half already denies as `blocked`), and clause 6's epic-child stem rule — checked via `epic_stem`/`epic_parent`'s numeric fallback; a `.1` Discovery row is never obvious, a `.N` audit needs no stem check, and any other `.k` needs its numeric `.{k-1}` predecessor already closed. The `audit` dimension is mirrored too (CBN-353): an audit child (`.N`, or a numbered `.k` whose shortname ends `audit`) with an open epic sibling is `needs-judgment` with eligibility's own `audit — epic siblings still open (<ids>); …` reason, because `eligibility` checks that dimension only on a *marked* row. The check sits ahead of the keyword-miss result so the reason names the siblings (CBN-361). Every clause is conservative by the predicate's own rule: an uncertain read is `needs-judgment`, never `obvious`. **Scoped to `unmarked`, like `seeded_line`** — `blocked`, `exploratory`, `frontier`, and `handoff` denials carry `triage=None`. **Derived per read, never persisted**, computed in the one `_denial` constructor from fields already on the `PlanTask`. `caobunga status <id>` groups `unmarked` denials under an `obvious` heading first, then a `needs judgment` heading for the rest — reordering the *printed* denials from `Coverage.denials`'s own dispatch order, though the underlying list and every other denial code's position are unchanged; a repo with no obvious rows keeps the flat list CBN-EPIC-18.3 shipped. The fleet table's coverage cell still has an `(N obvious)` affix alongside `unparsed` / `drifted` for a row the predicate confirmed. A keyword miss does not confirm, so a real read leaves that affix at zero (CBN-361). Why this was built and why mirrored: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — unmarked triage (CBN-157)".
  - **The paste-ready `sed` block.** `caobunga status <id>` ends its detail output with one block per repo: an id-anchored, whitespace-tolerant `sed -i.bak` line per `obvious` `unmarked` denial that carries a `seeded_line` (CBN-481; a `needs-judgment` row is counted in one trailing note instead), built from `Denial.text` / `Denial.seeded_line` alone. **`-i.bak` (attached suffix), not BSD's `-i ''`** — the block's `rm -f` removes the backup. **Idempotent by construction**: each edit is guarded by a `grep -qF` check for the row's already-seeded text before `sed` ever runs, so pasting the block twice edits the file once. The block's trailing comment reminds the operator to scope their own commit to `.flaitron/PLAN.md`. **Nothing in the block runs, and nothing here writes to a target repo** — the read-only bound below is unchanged; it is text to paste into a shell already rooted at the project's own path. The incidents behind each property: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — paste-ready `sed` block (CBN-157)".
  - **The fleet worklist — `caobunga status --seed` (CBN-348).** It gathers every registered repo's `obvious` unmarked denials into one review list, using the same denial rows. Each repo gets its own block, built by the same idempotent `grep -qF` / `sed -i.bak` builder, but it names the PLAN by **absolute path**, so each repo's block pastes from any shell. The `git -C <path>` comments keep each commit per repo and scoped to `.flaitron/PLAN.md`. **`obvious` only**: a clause 3 keyword miss is `needs-judgment`, so it stays off this list (CBN-361). `needs judgment` rows stay in the per-repo `status <id>` view, where each keeps its `seed:` row but the paste block no longer includes them (CBN-481). A repo with no obvious rows is omitted. An obvious row with no buildable edit is flagged for a hand edit. The headline always prints (`none` when empty) and counts only the repos actually read; an unreadable repo is named, not skipped. Read-only, like the per-repo block.
- **Unparsed blockers — the eligibility signal (CBN-128).** SPEC §"Long-description conventions" parses `Blocked by [[ID]]` only, so prose blockers (`Blocked on [[ID]]`, `Blocked by an external prerequisite …`) parse as unblocked. `flaitron.unparsed_blocked_clause(task)` reports that: the description mentions "blocked" outside a code span and `parse_blocked_by` captured nothing from it. **The test is exact, not heuristic.** It rides the same `_denial` constructor, so all three denial lists carry it and cannot disagree. What CBN-123 measured: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — unparsed blockers (CBN-123, CBN-128)".
  - **The signal is the tail the elision cuts, and the head is untouched.** `unparsed_blocker` is the fragment from the mention to the end of the description. `caobunga status <id>` prints it as a `warn:` row **between `now:` and `seed:`**, and the dashboard renders it in the denial block. `now:` and `seed:` elide exactly as before.
  - **Report-only, and the `seeded_line` is still offered beside it.** Nothing denies, refuses, or re-orders on the signal, and the fix an `unmarked` row genuinely needs is not withheld. `BLOCKED_BY_BLOCK` and `TASK_LINE` are both untouched.
  - **Detection blanks code spans in place rather than deleting them.** Why: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — unparsed blockers (CBN-123, CBN-128)".
- **Declared hand-offs — the `[handoff]` dimension (CBN-136).** `[handoff]` answers: **will this stop mid-run for a human act that is not another task** — a scoped cross-repo filing prompt, a physical-access step, a credential. It is a durable property of the work, known at filing time — neither a dependency nor an absent opt-in. History: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — `[handoff]` dimension (CBN-136)".
  - **Checked ahead of the marker**, so the reason names a fix that exists and a hand-off row is never offered a `seeded_line`; a test pins the suppression.
  - **Position-independent (CBN-260), for both tokens.** `PlanTask.extras` carries the trailing token run verbatim, and `eligibility` asks the model slot and that list together. The regex is unchanged.
  - **It denies even when `[unattended]` is also present.** The counter-argument it overrode: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — `[handoff]` dimension (CBN-136)".
  - **Attended reads never deny on it.** The row stays the candidate and the eligibility reason gains one clause naming what to expect. Order among the dimensions (eleven since CBN-EPIC-450.5): three membership (`queue_denial`), `blocked` (every posture), then `retained` → `parked` → `exploratory` → `frontier` → `handoff` → `marker` → `audit` (launching tiers only).
  - **Read-only, like every other dimension here.** Caobunga never writes a `[handoff]` token into a target repo; marking is an operator act on the same footing as seeding `[unattended]`.
- **Parked rows — the `parked` dimension (CBN-252).** For a row whose open tasknote is `status: blocked`, `eligibility(task, note=…)` denies it on launching tiers as `parked — tasknote is blocked (<park code>); resume attended with /ft-task <ID>`, and the pick falls through to the next eligible row. What re-picking a parked row cost: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — `parked` dimension measurement (CBN-252)".
  - **Checked right after `retained`**, ahead of `exploratory`: resuming attended clears the row whatever else it carries. No `seeded_line`: seeding is not the fix.
  - **Threaded wherever notes are in hand**: `pick_next`, `read_project`'s `denied`, `coverage` (a parked row counts as denied, so `marked + denied == open` holds), `dispatchable` (the run record's `next_task` claim), and `observe`'s echo. `marker_drift` deliberately gets no notes — a parked row is not an evaporated marker.
  - **What it does not do.** It writes nothing into the target — no un-marking, no `Blocked by` clause — and it does not exempt the parked note from the dirt gate. So a skipped *uncommitted* park still ends the invocation with no worker or record; a committed one leaves nothing to refuse (CBN-443, §"Run loop" → "Park and continue"). Why: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — parked note and the dirt gate (CBN-252)". The first park still writes its `worker-parked` record.
- **Retained rows — the `retained` dimension (CBN-EPIC-450.5).** On an isolated project each pick reads `worktree.retained_ids` (any `wt-<ID>` a start would collide with) into `read_project(retained=…)`; those ids deny first on launching tiers as `retained — wt-<ID> … not landed; …`. The row stays open on main, so `blocked` / `audit` still deny its dependents.
  - **Attended reads never deny on it**, for the reason `[handoff]` gives: with an operator present, resuming the row is the work.
- **Early audits — the `audit` dimension (CBN-309).** A *marked* `.N` audit row — or a numbered audit child `.k` whose `| shortname` ends in the word `audit`/`audits` (CBN-350) — whose epic still has an unchecked sibling (same `epic_stem`; the parent row has none) denies on launching tiers as `audit — epic siblings still open (<ids>); the .<suffix> audit runs after they close` (`.N` or `.k`). Every open sibling counts, as at `/ft-close-epic` Step 2, so an epic carrying both audit forms denies both until the operator resolves it. Dispatch-side backstop to flaitron's candidacy screen (CORE-736). Why, and the incident: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — `audit` dimension (CBN-309)".
  - **Checked after the marker**, so an unmarked `.N` keeps its `unmarked` reason and `seeded_line`. `_unmarked_triage` mirrors the dimension for exactly that reason (CBN-353): the unmarked audit child is triaged `needs-judgment`, so the worklist never offers a seed this dimension then denies.
  - **Fed by `open_ids`** (`open_task_ids(tasks)`), threaded beside `completed_ids` on every launching-posture read: `pick_next`, `denied`, `coverage`, `dispatchable`, `observe`'s echo. Siblings are keyed by `epic_parent`, so both child-id forms are one cohort. Omitted `open_ids` denies (bias-to-refuse); an empty set skips the dimension, which the drain pin (`_marked_ids`, CBN-246 — as it empties `Blocked by`) and `marker_drift` (sequencing is not an evaporated marker) pass.
- **Marker drift (CBN-125).** `flaitron.marker_drift(tasks, baseline)` compares current tasks with a past run’s marked set (§"Marked-set baseline"), returning one `Denial` per previously armed row that no longer dispatches, in dispatch order through the shared `_denial` constructor. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — evaporation-guard rationale (CBN-460)".

  - **Scoped to rows still in the open launch queue** (`queue_denial` is `None`): armed then, still here, not armed now. The false positives this drops: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — drift scope (CBN-125)".
  - **The verdict is `eligibility`, not the marker token alone**, so it also catches stale `Blocked by` clauses that arrive in the same rewrite.
  - **The baseline is passed in, never fetched**; the join happens in `cli.py`.
  - **Report-only, and stated even when empty.** Nothing refuses a dispatch over drift and nothing re-arms a row — same posture as `unparsed`, and the read-only bound below is unchanged. `caobunga status <id>` always prints one `drift:` line naming which of three states it is in — rows drifted, nothing drifted, or no run record carries a marked set. The line names the run the baseline came from, so the operator can see how old the comparison is. `caobunga status` (fleet) affixes `(N drifted)` to the coverage cell only when nonzero, sharing one parenthetical with the `unparsed` affix.
  - **CLI-only; the Status API gains no drift field, deliberately.** Why always stated, and why CLI-only: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — drift is always stated, and CLI-only (CBN-125)". `Coverage.marked_tasks` does reach the *detail* endpoint; the counts-only list endpoint excludes it exactly as it excludes `denials`.
- **Read-only in both directions.** Coverage tells the operator which PLAN lines to mark; Caobunga never writes a marker into a target repo. Seeding stays a manual operator act — the same boundary "explicit registration only" draws around the registry. Emitting a paste-ready line does not bend this ([decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — emitting a seed line is still read-only (CBN-119.3)").
- **Seeding practice and cross-repo access.** A mark/no-mark proposal states stem ordering as a reason: don't mark a row whose stem predecessor is open unless it is the intended head. Cross-repo reads run under the operator's standing `~/Code` path-access root; a cross-repo write is a narrow hand-off prompt (exact lines, explicit no-touch list, commit instruction) for a session already rooted there, bounded by the read-only rule above rather than the hook; prefer a direct read over a transcription ([decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — seeding practice and cross-repo access (CBN-120.2, CBN-123, CBN-133)").

`flaitron.try_read_project(root)` is the shared skip-not-fail wrapper the report surfaces use: an unreadable or non-Flaitron path answers `None` rather than raising, so one moved registry path costs one row's figure instead of the whole report. A `PLAN.md` that is not valid UTF-8 is the same refusal as a missing one — `read_project` raises `UserError` (exit 2) rather than a raw `UnicodeDecodeError`, never picking off a lossy read — so the reports answer `None` for it too, and a mid-run `wait.poll` (which deliberately does not catch `UserError`) aborts with that named cause instead of `orchestrator-error` (CBN-323). An `OSError` anywhere in the read (the PLAN's `PermissionError`, the `is_file()`→`read_text` race, an unlistable tasknote directory) also answers `None` here, but `read_project` still raises it raw: `wait.poll` treats it as transient (CBN-168), so mapping it to `UserError` there would turn a transient into an abort (CBN-325).

### Parse contract

The reader parses two producer-owned shapes, and neither is caobunga's to define.

**Task lines.** Grammar is flaitron's `SPEC.md` §"Task-line format" (per-segment semantics as of v5.33.0 live in `SPEC/task-line-segments.md`), **pinned at v8.6.0** via the `.flaitron/core` submodule. `TASK_LINE` in `caobunga/flaitron/grammar.py` additionally accepts the four decorations flaitron's own `viz/src/parser.ts` tolerates — a leading nav-header status glyph, stacked `[model]` tokens, a `🧠`/`🧩`/`🔧`/`💎`/`🔭` suggestion glyph on either side of the trailing-token run (CBN-167, mirroring upstream `CORE-502`), and `[!critical]` on either side of `[model]` — so a hand-decorated board row is read rather than dropped. Both glyph placements parse to identical `PlanTask` fields; `unparsed_plan_rows` still reports the placements the grammar has never tolerated (`[!unattended]`). A modelless `[unattended]` is not one of them: it parses, with the marker captured as the model, so the row reads `unmarked` rather than `unparsed`.

**Every pin move is re-verified by reading, never rubber-stamped.** Outcomes so far: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — pin-move history".

The pin is enforced, not merely declared: `backend/tests/test_contract.py` compares the version named above against the `**Version:**` line the submodule declares. **A flaitron bump must include the reviewed pin move in the same commit** (CBN-412); a mismatch prompts grammar re-verification before committing. Re-read §"Task-line format", diff the submodule's own `viz/src/parser.ts` across the tag range (`git -C .flaitron/core diff <old>..<new> -- viz/src/parser.ts`) since it is `TASK_LINE`'s upstream twin and moves faster than the prose does (CBN-112), confirm `TASK_LINE` in `caobunga/flaitron/grammar.py` still covers both, diff `templates/tasknote-template.md` and `templates/tasknote-micro-template.md` across the same range for the headings §"Fleet boundary" records `phase_progress()` reading (CBN-235 — the template guard in the same test file fails on its own if a heading moved), then move the version here. Record the review outcome in the pin-move history and pass `cd backend && uv run pytest tests/test_contract.py -q` before committing the bump. Why the pin is written and enforced: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — why the pin is enforced".

The pin guard checks local self-consistency only. Currency against upstream is Fleet HQ’s version-pin alignment axis, outside this suite. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — self-consistency rationale (CBN-460)".

**Trailing tokens (CBN-136).** `TASK_LINE` group 5 and `EXTRA_TOKEN.findall` expose the trailing bracket tokens; `unattended` and `handoff` are read by name without changing the regex. **Caobunga reads `[handoff]` permanently unratified ([[CBN-137]])**. Before/without `[model]`, it is captured as the model; `[!handoff]` drops the line here, while upstream `parsePlanWithDiagnostics` reports it as unparsed. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — trailing-token read rationale (CBN-411)".

**Tasknote frontmatter.** Skip-not-fail: missing frontmatter, non-mapping YAML or non-string `status` yields no open status; never raise for those malformed shapes. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — malformed-frontmatter rationale (CBN-460)".

**Unparseable YAML degrades one rung less (CBN-186).** When `yaml.safe_load` fails, the two keys this reader needs — `status:` and `park-reason:` — are re-read **line-wise**, verbatim, off the frontmatter text; only a block with no recoverable `status:` line still drops out. The park is the fact, and a broken sibling value must not cost it. The incident and the upstream fix: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — unparseable-YAML fallback (CBN-186, CORE-599)".

**Vanished files (CBN-168).** A tasknote read race returns no open status for that poll. `wait_for_close` treats `inspect_close`'s `OSError` (including PLAN `is_file()`→`read_text` races) as not closed yet; persistent failures surface as `worker-exited` / `timeout`. `UserError`, including PLAN missing at `is_file()`, propagates. `GitUnreadable` (hung past `GIT_TIMEOUT` or no binary) is the exception: transient inside polling (CBN-269), exit 5 `git unreadable in …` on pre-launch HEAD/dirt reads (CBN-317), distinct from `not a git repository`. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — polling race and unreadable-git rationale (CBN-411)".

Two keys are read: `status`, and `park-reason:` when the producer wrote one (§"Park reason"). The reason is an annotation on a park rather than the park itself, so it degrades one step further — a non-string value costs only the reason and leaves the note's status intact. Its `<code> — <prose>` grammar is Flaitron's (`SPEC.md` §"Tasknote frontmatter", pinned above), split on the first separator by `flaitron.split_park_reason` and nowhere else.

Leniency applies only to malformed producer shapes. Missing `.flaitron/PLAN.md` remains a user error (exit 2). Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Parse contract — leniency boundary rationale (CBN-460)".

### Unattended capability probe

A third producer read, and the only one that is not a parse: `flaitron.supports_unattended(root)` answers whether the target's **pinned** `/ft-task` recognizes `--unattended`, so §"Run loop" can pick the posture flag that pin actually honors.

It reads `<target>/.flaitron/core/claude/skills/ft-task/` when that submodule exists, and is `True` only when **both** hold: `unattended-mode.md` is present, and `--unattended` appears in that same directory's `SKILL.md`. Both halves are required — the module alone would break the skill mid-run, and the token alone would parse into a missing module.

**Second location, only when the pin cannot exist (CBN-156).** If `.flaitron/core` is absent, the same two halves are read from `<target>/claude/skills/ft-task/` — flaitron-self's own skill tree, registered 2026-09-11, which has no submodule to pin. An adopter whose `core` path exists keeps the pinned read even if that tree is also present; an empty core is still "present" so a broken pin cannot silently answer from unpinned files.

Capability is decided by the pinned files, never a version comparison. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Unattended capability probe — file capability rationale (CBN-460)".

Neither the submodule path nor the fallback is the target's `.claude/skills/ft-task` symlink, which is the wired copy of a pin, not the pin ([decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Unattended capability probe — why not the `.claude/skills` symlink").

Reading is **skip-not-fail** like the two parses above, and fails toward the recognized flag: a missing `.flaitron/core`, an unreadable directory, or undecodable text answers `False` rather than raising. Why that direction: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Flaitron reader — gate and probe rationale (CBN-498)".

**The filing probe is retired (CBN-330).** The follow-up cue is static since the flaitron v7 hard cut. Background: [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Unattended capability probe — retired filing-probe history (CBN-460)".

## Worker interface

Library, not a CLI verb. `caobunga.worker.Worker` is the Protocol the run loop calls;
`caobunga.worker.Session` is the handle it passes back in. One adapter ships —
`local` (below); the `cao` HTTP adapter was retired in CBN-204 (history at the end
of this section).

| Op | Contract |
|---|---|
| `launch(cwd, *, provider, model, effort, session_name, log_path)` | Reserve a session rooted at the project cwd. Does not deliver a prompt. Returns a `Session`. `effort` is the rung from `taskmap.resolve_effort` (§Task-class → model map); an adapter that cannot carry it accepts and ignores it. `log_path` (CBN-162) is the file this session's stdout/stderr get teed to; an adapter with no raw subprocess accepts and ignores it the same way. |
| `send(session, message)` | Hand the worker its prompt. Does not wait for completion. |
| `status(session)` | Peek at liveness. Never reads or returns worker output. |
| `exit_code(session)` | Process return code once exited, when the adapter has one. A number, not output — distinct from `status`'s transcript ban. `None` when the adapter has no such concept or the worker hasn't exited. |
| `stderr_tail(session)` / `stdout_tail(session)` | Last `local.TAIL_LINES` non-empty lines per stream, oldest first, in memory (CBN-282) — a multi-line refusal ends in `}`, so the usage-limit match reads these, and `wait._exit_detail` quotes each stream's `_summary_line` pick into a `worker-error` / `worker-exited` / `timeout` `summary`, `clip()`ped like every other fragment (CBN-162 stderr, CBN-200 stdout, CBN-283 informative-line pick; CBN-292 stdout cause pick; the former `last_stderr_line` / `last_stdout_line` ops folded in here). Bounded facts, not a transcript. Empty when the adapter keeps none. |
| `shutdown(session)` | End the session. Already-gone is success (idempotent). |
| `close()` | Release adapter-owned resources. |

The Protocol declares only operations `loop.execute_run` calls. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Worker interface — minimal protocol rationale (CBN-460)".

Statuses the run loop reacts to. Anything else (`idle`, `processing`, …) keeps the
close wait polling:

| Status | Meaning | Loop behavior |
|---|---|---|
| `error` | Worker reached a terminal error | `WorkerError` (exit 4) |
| `exited` | One-shot worker process finished | Re-check close once; if still open, `WorkerError` |

The `exited` status lets a one-shot process trigger the close re-check immediately. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Worker interface — one-shot exit rationale (CBN-460)".

Selection is `CAOBUNGA_WORKER` (`local`, the only value; default `local`), read by
`worker.select_worker(home)` at the `caobunga run` call site. An unknown value —
`cao` included, since CBN-204 — is a `UserError` (exit 2). Library callers that
inject `worker=` bypass selection and own the adapter's lifetime.

**Accept-and-ignore fields.** An adapter accepts every Protocol field (`effort`, `log_path` included) and ignores unsupported ones rather than raising; the Protocol never forks. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Worker interface — protocol-field rationale (CBN-460)".

### `local` — LocalWorker (CBN-EPIC-9.2)

One already-authenticated provider CLI, spawned headless in the project cwd. One task,
one process. The reference adapter, and the only one shipped.

`launch` resolves the cwd and the binary (via `usage.BINARIES`) and reserves the
session; nothing spawns until `send` supplies the prompt, because a one-shot CLI has
nothing to run without one. `status` before the first `send` is `idle`; while the
process runs, `processing`; on exit 0, `exited`; on any non-zero exit, `error`.
`_default_spawn` starts the child in its own process group (`start_new_session=True`);
`shutdown` sends the group `SIGTERM` via `os.killpg`, then `SIGKILL` after a grace
period (`ProcessLookupError` and macOS's all-zombie-group `PermissionError`
suppressed, CBN-349), mirroring `spawn.run_detached` —
so a worker's grandchildren (shells, MCP servers, test runners) don't outlive
the run record (CBN-EPIC-243.2).

`exit_code` returns the subprocess return code once it has exited (`None` before
`send` or while still running). `wait.wait_for_close` folds
`_exit_detail` (exit code plus one picked stderr/stdout line each) into the `WorkerError`
message for `STATUS_ERROR` as well as `WORKER_EXITED` / `TIMEOUT`.
History: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Worker interface — exit code and output tee (CBN-110, CBN-162, CBN-200)".

`stdout`/`stderr` stay `DEVNULL` when the caller passes no `log_path` — the
pre-CBN-162 behavior, unchanged. When `log_path` is given, `send` pipes both
streams instead and tees them line-by-line, on background threads, into a
`worker_log.RotatingLog` at that path (capped at `worker_log.LOG_MAX_BYTES`, one `.1`
rotation on overflow — §"On-disk layout"). `stderr_tail` / `stdout_tail`
(CBN-282/410) each return normalized non-empty lines (terminal escapes removed,
cursor-forward spacing retained, whitespace collapsed); logs retain presentation.
A recipe with `stream_argv` (only `claude_code`) streams JSON events, so the log
fills live; `worker_log.compact_stream_line` logs one line per tool call or message
and tails result text; rejected rate-limit events remain log-only (CBN-377).

Headless argv per provider, verified from each CLI's own `--help`:

| Provider | Binary | Argv |
|---|---|---|
| `grok_cli` | `grok` | `--always-approve -m <model> --reasoning-effort <effort> -p <prompt>` |
| `claude_code` | `claude` | `-p --output-format stream-json --verbose --permission-mode bypassPermissions --settings <guard-settings> --model <model> --effort <effort> <prompt>` |
| `codex` | `codex` | `exec --dangerously-bypass-approvals-and-sandbox -m <model> -c model_reasoning_effort=<effort> <prompt>` |
| `cursor_cli` | `cursor-agent` | `-p --force --trust --model <model> <prompt>` |

`<guard-settings>` is `recipes.CLAUDE_GUARD_SETTINGS` — one inline JSON `--settings` payload registering `python -P -m caobunga.hooks` (this orchestrator's own interpreter, `shlex`-quoted) as a `PreToolUse` command hook matched on `Bash|Write|Edit|MultiEdit|NotebookEdit`; it denies `run_in_background` with `FOREGROUND_ONLY`'s instruction as the reason (CBN-212, below), and denies `caobunga register` or a file write under the store home (CBN-247, below). `build_argv` emits the pair only when `recipes.hooks_available()` is true (`importlib.util.find_spec("caobunga.hooks")`); a snapshot install that predates `hooks.py` omits it, and fleet `status` affixes `hook: present` / `hook: missing` on its `source:` line (CBN-216). The table above is the present-hook form. Only the `claude_code` recipe carries a guard (why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Worker interface — guard hook and effort slot shape"). That leaves a known gap on `grok_cli`, `codex`, and `cursor_cli`: nothing mechanical stops those workers from backgrounding a call or rewriting the registry. The prompt sentence is the only thing that reaches them. `<effort>` is the rung from `taskmap.resolve_effort` (§Task-class → model map),
carried per provider by `Recipe.effort_argv` and emitted only when the loop supplies
one — omit it and the argv is byte-identical to the pre-CBN-EPIC-15.2 form. Cursor
has no fragment (effort rides its model id); Codex's is a tuple because its effort
is a config override (`-c key=value`). Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Worker interface — guard hook and effort slot shape".

Auto-approve is unconditional and deliberate: an unattended worker that stops to ask
has nobody to answer it. The worker can therefore do anything in the target repo —
register only projects whose blast radius you accept. A provider with no row is a
`UserError` (exit 2) naming the supported set, as is a missing cwd; an uninstalled
binary is `Unlaunchable` (exit 5, CBN-EPIC-313.5). Bump a row when a CLI renames a flag; do not add a provider without
checking its `--help` first.

This table is deliberately narrower than the five-token v1 provider set the
registry allow-list validates against (§Registry), so a `providers` entry outside
these four is reachable through a fully valid registration and surfaces here, at
launch, rather than at register time (CBN-097).

**Transcripts stay disposable.** The run loop always passes `log_path`, so stdout
and stderr are piped and teed to the rotating log (`_default_spawn`); stdin is
`DEVNULL`. `_exit_detail` clips one tail line per stream into `summary`: a fact,
not the stream, hence no §"Deny-list" transcript. `close.inspect_close`
(git + PLAN) is the only close signal.

### History — the retired `cao` adapter

CBN-204 retired the `cao` HTTP adapter; its provider tokens stay. History:
[decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Worker interface — the retired `cao` adapter".

## Run loop

`caobunga run <project>` (CBN-013 + CBN-050 + CBN-051). Composes `Store.get` → `read_project` → (if launching) the pre-dispatch baseline suite on the first dispatch, and on a later one whose `HEAD` is off its last green suite (below, CBN-420) → the worker named by `CAOBUNGA_WORKER` → the deterministic suite on a closure outcome (below) → `Store.write_run` → `Store.save_suite` → last-run card (§"Last-run card") → epic rollup when a cohort just completed. Later-tier loops re-read PLAN after each close and reuse that same per-task write + card path. Retired steps: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — Hermes-era steps retired (CBN-258)".

Before review, wait until the worker stops reporting `processing`, up to `SETTLE_GRACE` (30s), then proceed (CBN-EPIC-9.5). After settling, `close.reinspect_settled` re-reads a closure only if its `commit_sha` is unreachable from `HEAD`, adopting its final commit, tasknote and summary; a stacked commit leaves the snapshot unchanged, an amend plus stack attributes the amended close and foreign stack, and a failed git read or non-closure re-read keeps the first snapshot (CBN-275/279). After the suite, shut down the worker before writing the record, re-read the final tree (including suite dirt), and re-read closure even if still reachable (CBN-352/356). This attributes suite-time stacks as `foreign_commits` and adopts amended closes while retaining the measured `suite`. The final pass keeps the first snapshot when git cannot attribute a still-reachable close; a genuinely different closure attribution is adopted (CBN-357). Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — settle and final attribution history (CBN-275, CBN-352, CBN-356, CBN-357)".

**Phase progress echo (CBN-214).** While that close wait is open, each poll reads the candidate's open tasknote (`.flaitron/tasknote/{id}.md`) and prints `phase: {n} {name}` when a new Flaitron phase heading is first reached — `1 discovery`, `2 execution`, `3 testing`, `4 closure`. Phase 1 is reached at its heading; a later phase at a checked box or once the previous is fully ticked. A micro-tasknote (`## ⚡ Notes`, no `Phase N`) prints `phase: notes` once. Echo-only: no run-record field, dashboard line, or worker transcript. An unreadable note is skip-not-fail (CBN-168); no token prints twice. Elapsed rides each `phase:` line; `launch:` (task, provider, model, tier) and a 60s `progress:` heartbeat join it (CBN-EPIC-449.2), staged `settle` / `suite {verb}` after the close (CBN-EPIC-449.5). No stdout is forwarded: `progress:` adds only the log-only trail's tool-call count and last `tool:` line, path-or-program-only (CBN-EPIC-449.3, CBN-455/458). TTY-only emoji and color; `NO_COLOR` and piped output stay plain (CBN-EPIC-449.4). The pre-dispatch baseline carries the same heartbeat, staged `baseline` / `baseline {verb}`, with elapsed counted from the baseline itself (CBN-470).

**Deterministic suite (CBN-EPIC-202.3).** After settle, every launching tier runs `just test`, `just lint`, `just typecheck`, in that order, only for closure-commit outcomes (`closed` / `de-scoped` / `no-tasknote`). `suite_verbs.TIMEOUTS` is 600 / 120 / 300 s. `suite.run_suite` calls `suite_verbs.run_verb` and never raises; refusals, timeouts and spawn errors become `refused` / `timeout` entries folded by `models.Suite.fold`. Missing `just` / justfile refuses. The result rides the single record write as `suite`, with `closed_at` after it; full output is saved under its stamp in `suites/` after the write. Echo `suite: {verdict} — test {exit} {s}s · lint … · typecheck …`. **Serialization (CBN-308/310):** hold global `suite.lock` around each verb spawn; lock wait is outside duration and timeout. If flock is unsupported, run unserialized. Echo `suite: waiting for suite.lock` before blocking. Check refusals before locking, so an unmeasurable target never queues. The worker’s Phase 3 run is not evidence for this suite. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — deterministic-suite composition and serialization rationale (CBN-460)".

**Suite gate (CBN-EPIC-202.4).** `proceed-on-green` continues only when the last close is `closed` **and** its `suite.verdict` is `green`; the suite rule is checked first and covers every closure outcome (`closed` / `de-scoped` / `no-tasknote`, CBN-304), so a red de-scoped close stops `suite`; the outcome rule stops the rest. `red`, `timeout`, and `refused` all stop — `refused` deliberately (no `just`, no `justfile`, an unregistered path, a justfile missing the verb's recipe — CBN-211). The stop echoes the fourth `drain:` reason, `suite` (table below). `gated` writes the field and echoes the line; it stops anyway. **The exit code does not change**: a drain that ended on a closed-but-red run still exits 0; the escalation surfaces are the record and the `suite:` and `drain:` echoes. The predicate is `suite.suite_stops`.

| Tier | Behavior |
|---|---|
| `observe` | Print id / tier / enabled / last run / next candidate / suite fitness (§"Suite fitness preflight"), then one `eligibility: {id} allow\|deny: {reason}` line per open-queue task (as-if-unattended — what any launching tier would decide, reported without launching; CBN-EPIC-17.2). Do not launch. Do not write a run record. Exit 0 even if PLAN is exhausted. |
| `gated` | One next task, one fresh worker session, wait for Flaitron close, write a run record, publish the last-run card, stop. Picks consult the `[unattended]` marker (CBN-118): an unmarked candidate is denied and echoed, and a repo with nothing marked refuses at exit 3 without launching or recording. The in-progress override is **kept** — `gated` is headless but watched (§"Flaitron reader"). |
| `proceed-on-green` | Same per-task runner; continue while each outcome is `closed`, each close's `suite.verdict` is `green` (CBN-EPIC-202.4), and `read_project` still has an eligible High/Medium/Low candidate. Picks consult the `[unattended]` marker (§"Flaitron reader"): unmarked tasks are denied and echoed, each pick echoes its allow, and a drain that cannot start names every denial in the exit-3 message. Stop on `failed` / `de-scoped` / `no-tasknote`, on a `blocked` park that holds the repo ([decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — park and continue (CBN-443)"), and on a `closed` run whose suite is `red` / `timeout` / `refused`. Scope a drain to one cohort by marking only that cohort's rows — the `plow` tier that used to derive that scope from the epic stem was retired at CBN-134 (§"Execution tiers"). |

**Unparsed rows are echoed, never refused (CBN-119.2).** Every launching tier's pre-flight prints one `unparsed: line {n} — {raw text}` line per PLAN row the grammar dropped (§"Marker coverage"), beside the eligibility echoes; a nonzero count also rides on the exit-3 message (`…; {n} unparsed row(s) — see line {n}`). Nothing refuses over it — the rule is in §"Marker coverage"; the three arguments against a refusal are in [decisions/flaitron-reader.md](decisions/flaitron-reader.md) §"Marker coverage — `unparsed` stays report-only (CBN-115, CBN-EPIC-18.4, CBN-119.2)". `observe` is unchanged — it dispatches nothing, and `caobunga status` is its seeding surface.

Disabled projects (`enabled: false`) refuse with exit 2.

**Run mutex (CBN-EPIC-16.2, CBN-EPIC-313.2, CBN-EPIC-450.2).** One `run` per repo at a time: after the registry validation (unknown / disabled keep their own messages), the loop takes the per-repo non-blocking lock (`$CAOBUNGA_HOME/run-locks/{repo_key}.lock`, keyed on the resolved, case-folded main checkout of the record's path (`--show-toplevel`, or a linked worktree's first `git worktree list` entry; the path itself outside a repo or when git cannot answer) rather than its slug) and holds it across the whole invocation — every tier, observe included. A second concurrent `caobunga run` on the same repo — the same slug, or another id registered at the same path or at a nested path or linked worktree of the same checkout, as `fleet` would launch side by side — refuses with exit 2 (`another caobunga run is already active for {id}'s repo {path}; not launching a second`) before reading PLAN, writing any record, or launching a worker; `status` remains the read-only peek at a project mid-run. Different repos run concurrently.

**Operator-presence gate (CBN-EPIC-17.3).** Caobunga does not dispatch into a repo someone is standing in. Before each launch — after the target's git-repo check and before the provider pick — the loop reads `git status --porcelain -uall` in the target — with `--no-optional-locks` (CBN-261), so the read never takes the target's `index.lock` — and refuses with exit 2 (`{id}: target repo has {n} uncommitted change(s); commit, stash, or discard them, then re-run: …`, naming every line, plus a `/ft-task {id}` hint per open tasknote, CBN-287) when it is dirty. Like the run mutex, the refusal writes no record and launches nothing; an echoed `allow` gets `allow withdrawn: dirty-tree` (CBN-288). It covers **every launching tier**, `gated` included. `observe` is unaffected because it never dispatches.

**A filing gets its own message, never its own exemption (CBN-138.4).** If every blocking line is `.flaitron/PLAN.md`, `.flaitron/sidequest/*`, or a tasknote, the refusal names filing artifacts and prints a commit command followed by the re-run instruction. One other line keeps the generic message. **A tasknote or stub must also be the last run's (CBN-434):** its `<ID>.md` stem is that record's `task_id` or one of its `new_rows`. A live session's in-flight note (CBN-429 F1), or any note when no record exists, gets the generic message. **`.flaitron/PLAN.md` counts only when that record carries `new_rows` (CBN-435).** The printed command names the blocking paths on both halves, `git -C {root} add -- {paths} && git -C {root} commit -m "chore: commit worker filing" -- {paths}`, so it never stages the exempt candidate note or commits anything already in the index. Classification reads paths and Caobunga's own record, never file content; unrecoverable C-quoted paths, collapsed directory lines, and rename or copy lines (CBN-435: their source would be stranded by the path-scoped commit) fall back. Caobunga never runs the command. Exit code, gate placement, blocking lines and target-tree report stay unchanged. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — filing-message bounds (CBN-411)".

The read is deliberately **not** skip-not-fail (contrast §"Flaitron reader"): an answer git cannot produce is not "clean", so an unreadable status refuses too — exit 2 (`cannot read git status`) when `git status` exits nonzero, exit 5 (`GitUnreadable`, `git unreadable in …`) when `git` hung past `GIT_TIMEOUT` or is missing, the same code the pre-launch `HEAD` read gives that cause (CBN-317). The status report renders both as `unreadable`. It is a *safety* boundary, not workflow hygiene: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — operator-presence gate scope (CBN-EPIC-17.3)".

**The candidate's own tasknote is the one exemption.** Match its parsed porcelain path using `-uall`, never a git pathspec. Source dirt still refuses; the operator cleans it. A pre-CBN-188.3 `caobunga-status.md` is ordinary dirt. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — exemption rationale and legacy card dirt (CBN-411)".

**The derivation lives in `presence.py`, not in the gate (CBN-130).** `git.git_dirt` reads the tree; `presence.tree_state` applies the open-tasknote exemption. The gate and status report use that result. Unrecoverable porcelain paths (git C-quoting) stay blocking. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — presence derivation boundary (CBN-411)".

**Baseline gate (CBN-420).** After the operator-presence gate and the provider preflight (CBN-513) pass, and before the first dispatch's launch (and before a later dispatch's, when its `HEAD` is off `trace.green_sha` — below), the loop runs the deterministic suite (§"Suite" above: same verbs, runner, `suite.lock` and `run_suite=` injection) on the clean tree and echoes `baseline: {verdict} — test …` in the `suite:` line's shape. A verdict that `suite_stops` would stop on (`red` / `timeout` / `refused`) refuses with exit 2 (`{id}: invocation finished — no worker ran. The suite baseline is {verdict} on the clean tree before launch ({verbs}); not dispatching {task} …`). A refusal that follows a record this invocation wrote (a mid-drain re-baseline, in place or isolated) opens `{id}: invocation finished — no further worker ran after {previous task} (commit {sha12}). The suite baseline is {verdict} on the clean tree before the next launch ({verbs}); not dispatching {task}` and says `HEAD` moved off the last green suite, so the failure is in a commit made since; it does not say whose (CBN-510). The ceiling sentence below replaces that clause, as it replaces the fix-it one. The exception is a verb refused because `just` is not on PATH: that is the machine's state, so it exits 5 `Unlaunchable` (CBN-EPIC-313.5). A green baseline re-reads `HEAD` and re-runs the operator-presence gate before launch, since the suite's minutes can move `start_sha` or leave suite output as dirt. In place, a `HEAD` that moved during the baseline is the one the worker would launch on, and its commit may have changed the pick, so the loop echoes `baseline: HEAD moved to {sha} during the baseline; re-reading the PLAN and re-measuring`, re-reads the PLAN and picks again under the invocation's first pins (a re-picked row outside them stops `unpinned`, a refusal when no worker has run yet), and measures that pick's baseline (CBN-510, CBN-512). After `BASELINE_REMEASURE_CAP` (3) such moves in one dispatch it refuses as a `baseline` stop with exit 2 and no launch: `{id}: invocation finished — no worker ran` (or `no further worker ran after {previous task} (commit {sha12})`) `. HEAD moved during {n} baselines in a row (now {sha12}); not dispatching {task}. Something keeps committing while the suite runs …`; its receipt recovery says to stop what commits during the suite, and `suite_log` is unset (CBN-512). The pick's echoed `allow` is withdrawn as `baseline-{verdict}`, and the full output is saved as `suites/{id}/{invocation_id}-{task}-baseline.log`, which the receipt's `suite_log` points at. Like the dirty-tree refusal, it writes no task record and launches nothing; a green baseline saves no log. A drain's later dispatches skip it only when they start from the `HEAD` a suite last measured green (`trace.green_sha`): the baseline's, an isolated landing's, or in place a green closure's pre-suite `HEAD` that the worker had not moved by the time it was stopped. A park's commit, or a commit the worker stacked or amended during its own suite (CBN-356), moves `HEAD` off it, and the next dispatch re-runs the baseline with `baseline: HEAD moved to {sha} since its last green suite` (CBN-507). `observe` never runs it. While it runs, the same 60s `progress:` heartbeat is staged `baseline` then `baseline {verb}` (CBN-470). That ceiling sentence is added only when every non-green verb is a timeout whose last output line is still a pass prefix (`ok`, `PASS`/`PASSED`, or `✓`/`✔`, and not a `not ok` / `FAIL`/`FAILED` / `ERROR` prefix): `just {verb}` hit its ceiling while the captured tail was still printing passes. A red verb, a refused verb, or a timeout with no such tail — including one of those beside a passing-tail timeout — keeps the fix-it-to-green sentence. The receipt's baseline recovery says the invocation finished and no worker ran, and points at that line; after a record it says no further worker ran after `{previous task} (commit {sha12})` and to keep that record (CBN-510). Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — pre-dispatch suite baseline (CBN-420)".

Worker: `pick(plan_model, provider=record.provider, model=record.model, providers=record.providers)` (registry pins; a record with neither pin nor list takes `config.yaml`'s `providers`, §"Global config"; omit = leftover policy). Close wait: `CAOBUNGA_RUN_TIMEOUT` seconds (default `7200`). Pick `ValueError` is a refusal: no eligible worker or a pinned provider not installed (`ProviderUnavailable`) is `Unlaunchable` (exit 5, CBN-EPIC-313.5); an unknown pin or model-without-provider is `UserError` (exit 2). Either way, no run record and no launch. Why-log / `reason` stay off the run record.

**Isolated dispatch (CBN-EPIC-450).** Opt-in (`isolate`). After main's presence gate and the provider preflight, the loop starts `wt-<ID>` at main's `HEAD`; launch, close wait, settle, suites and the CBN-213 re-pick use its execution root. Nothing ignored is copied. Stage `worktree`: main dirt or detached `HEAD`, start, `bootstrap` (detached, under `bootstrap_timeout`; failure log `…-{task}-bootstrap.log`), strict worktree porcelain; then the baseline there and porcelain again. Failures refuse exit 2. A closure whose `HEAD` moved during its suite is re-measured after the worker stops. Only `closed`, unescalated, green, in a clean worktree lands: main clean, on its branch, at the base; then `merge --ff-only <sha>`, submodule update, worktree and branch removal. Otherwise main is untouched; a green close main lacks stops `landing`. Nothing merges, rebases, retries or discards; leftovers are retained, and the receipt's evidence and recovery name them (`retained`, §"Flaitron reader"). Reports skip retained ids and list each with its recovery (CBN-EPIC-450.6). An isolated park holds the drain only on main dirt (`presence.main_hold`); a main `HEAD` off its last green suite re-runs the baseline. Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md), the §"Run loop" sections for CBN-EPIC-450.2 to .N.

**Usage-limit re-pick (CBN-213).** After a worker session ends in `error` or `exited` without closing, if the stderr/stdout tail (CBN-282) carries a usage/session-limit refusal **and** `git status --porcelain -uall` is empty **and** HEAD is unchanged from the run's `start_sha` (CBN-260; unreadable counts as moved) **and** the registry has no hard `provider` pin, the loop treats that provider as `leftover=exhausted` for this invocation only, shuts the failed session down, echoes `usage-limit: {provider} exhausted this invocation; re-picking`, and re-calls `pick` with the overlay. The next allow-list member (the record's, else `config.yaml`'s, §"Global config"; the next installed `PICK_ORDER` member when neither is declared) is launched against the same task. If `pick` then has no remaining member, the last failure is the run record — one record per task, not one per attempt. The same holds when the re-picked provider cannot launch (CBN-316): the loop echoes `usage-limit: re-pick {provider} cannot launch: {error}` and records the last failure, attributed to the provider that ran (CBN-316); a refusal before any worker ran still exits without a record. A pin, a dirty tree, a moved HEAD, a `timeout`, a `worker-launch` failure, or a tail with no usage/session-limit phrase (including a generic rate-limit 429) escalates immediately, as before. When that escalation is a usage-limit refusal and the tree is non-empty or HEAD differs from the launch SHA, `recovery` names the exhausted provider and says the partial work waits until that provider has usage again (CBN-469). An unreadable HEAD is not that case. This is not a leftover-dump parser and does not write `DUMP_ARGV`. The overlay is not carried across invocations: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — usage-limit overlay stays per-invocation (CBN-289)".

Worker prompt: `/ft-task {id} --unattended` when there is no open in-progress note (CBN-EPIC-14.3, superseding CBN-013's `--fast`). Every tier sends it, `gated` included; gates the worker cannot answer **park** the tasknote (`status: blocked` + `park-reason:`), recorded as `outcome: blocked` / `escalation: worker-parked`. Why every tier: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — `--unattended` on every tier (CBN-EPIC-14.3)". If the candidate's open note is `in-progress`, send a continue prompt instead — `/ft-task` is start-only — and that prompt carries the posture too (§"Continue prompt"). A `blocked` open note is denied at pick as `parked` (§"Flaitron reader", CBN-252); no record is written. No prompt shape sends `--micro` (§"External review", CBN-338).

**Park and continue (CBN-443).** On `proceed-on-green`, a `blocked` record is not by itself a drain stop. Once the worker is stopped, and before the card is written, `presence.park_hold` reads the target: when the tree is empty and every path changed since the task's `start_sha` is a workflow path (`.flaitron/PLAN.md`, `.flaitron/tasknote/…`, `.flaitron/sidequest/…`; never `.flaitron/core`), the park is **clean** (the commit is the worker's: flaitron's `--unattended` park recipe, v8.1.0+, makes it; Caobunga's prompt no longer asks, CBN-446) and the drain re-reads and continues, echoing `park: {id} committed with a clean tree — continuing the drain`. The re-read's `parked`, `blocked` and `audit` denials keep the drain off the parked row, rows `Blocked by` it, and its epic's audits. Anything else **holds** the repo: the drain stops `outcome` with `— repo held: {reason}` on the detail. Each park lands on the receipt's `parked` list (§"Invocation fields") and its handoff line — `parked {id} ({code}) → resume /ft-task {id}; continued with {ids}` or `; repo held: {reason}`, with `De-scope verdict; confirm and close it attended` in place of the resume for a De-scope park — is echoed as `parked:`, printed on the last-run card, and appended to `fleet`'s stopped-short cell. A parked row stays in `remaining_tasks`, so the invocation is never successful. `gated` is unchanged. Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — park and continue (CBN-443)".

**Target-pin guard (CBN-108).** `--unattended` is a *target-repo capability*, not
a caobunga-side switch: only a project whose `.flaitron/core` pin ships an
`/ft-task` that parses the token honors it. Before each launch
the loop probes the target (§"Flaitron reader" → §"Unattended capability probe")
and **degrades rather than refusing**:

Degraded prompt: `/ft-task {id} --fast` when the target's pinned `/ft-task` does not recognize `--unattended`.

**Pinned-skill cue (CBN-291).** Both fresh-launch prompts above (not the
continue shapes) carry one sentence after the posture flag:

```text
This repo pins /ft-task at `{skill}`: if the copy you loaded is a different file, follow the pinned one instead.
```

`{skill}` is `layout.pinned_skill_rel`: the `SKILL.md` beside §"Continue
prompt"'s `{module}`, and only when it is on disk; otherwise the sentence is
omitted. Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — pinned-skill cue, not a skew refusal (CBN-291)".

**Foreground-only cue (CBN-199).** Every prompt shape above — both
fresh-launch variants and both continue variants — carries **one appended
sentence**, ahead of the follow-up cue below, stating the one harness fact a
headless one-shot session cannot infer for itself:

```text
This session is headless and one-shot: run every command in the foreground and wait for it to finish — a background task's completion never re-invokes you, and ending your turn ends the session.
```

Static and provider-neutral, with no probe and no degrade. The failures behind it: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — foreground-only cue incidents (CBN-199)".

**It is also a denial (CBN-212).** The `claude_code`
recipe carries `--settings <guard-settings>` (argv table above): a
`PreToolUse` command hook on `Bash`, `caobunga.hooks.guard`, that
exits 2 on `run_in_background` with the same instruction on stderr. No recipe
carries `--bare`. The prompt sentence stays.
The guard screens the harness parameter only, not `&` / `nohup` inside a
command string. Incident, verification, and rejected options:
[decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — background-call denial (CBN-212)".

**The same hook guards the registry (CBN-247)** ([decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — registry guard (CBN-247, CBN-251)"). The `--settings` matcher
also covers `Write|Edit|MultiEdit|NotebookEdit`, and `hooks.guard` exits 2 with
`REGISTRY_DENIAL` on two shapes. The first is a `Bash` command with
`caobunga register` or `caobunga providers` (CBN-414) in command position: at the start or after a separator,
past `VAR=x` assignments and a launcher (`uv run`, `python -m`). Quoted text,
such as a `grep` pattern or a commit message, is not command position and
passes. The second is a file tool whose path sits under the store home, checked
after `~`-expansion, resolution against the payload `cwd`, following symlinks,
and case-folding. The hook resolves the home as
`store.default_home()` does (`$CAOBUNGA_HOME`, else `~/.caobunga`).
`local._default_spawn` re-exports `Store.home`, made absolute,
into the worker's environment (CBN-251) and strips `MallocStackLogging*` keys (CBN-379).
This is a tripwire against a drifting worker, not a sandbox. The `caobunga register` / `providers`
token match is the one exception to not screening shell text, scoped to those
subcommands. A shell write into the
home (`echo >`, `sed -i`, `cp`) goes unscreened, and the three non-Claude
recipes have no guard at all (argv table above). The post-hoc half covers both gaps for every
recipe (CBN-424): the loop digests the registry before launch and after the
worker stops, and a change escalates `registry-changed` (§"Escalation reasons").
A run that raises once the first digest is taken (a failed worker start, `head-lost`,
`git-unreadable`, an interrupt) writes no task record, so the invocation receipt names
the changed files in a `recovery` step instead, read after the worker is shut down (CBN-428).
It reports a write after the fact; it does not undo one.

**No nested dispatch (CBN-524).** `local._default_spawn` also exports
`CAOBUNGA_IN_WORKER=1` (`worker.ENV_IN_WORKER`) into every worker, whatever the
recipe. `caobunga run` and `caobunga fleet` check it first and refuse with exit 2
on any non-empty value
(`caobunga {verb} refuses inside a caobunga worker session …`) before any store
read or launch, so a worker cannot start a dispatch of its own; `fleet`'s child
`run`s inherit the marker too. The test suite clears it in an autouse conftest
fixture, since a worker dispatched into this repo runs the suite with it set.
Like the hook, it stops a drifting worker, not a hostile one: unsetting the
variable gets past it.

**Park-check cue (CBN-327).** Every prompt shape above — both fresh-launch
variants and both continue variants — carries **one appended passage** after
the foreground-only cue and ahead of the follow-up cue:

```text
Before you end the session, re-read your tasknote: if you parked it, confirm its frontmatter says `status: blocked` — a `park-reason:` line without that status does not park the task. If you fix it and the note is then the tree's only uncommitted change, commit just that note as a new commit (never amend).
```

It asks; it does not repair. Close detection still reads `status:` alone, so a
note left `in-progress` with a `park-reason:` is recorded `failed` /
`worker-exited`, never `blocked` (§"Continue prompt" close-detection steps).
Static, with no probe and no degrade. Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — park-check cue (CBN-327)".

**Follow-up cue (CBN-138.2).** Every prompt shape above — both fresh-launch
variants and both continue variants — ends with **one appended sentence**
telling the worker what to do with work it discovers beyond the task's scope.
The cue is appended to the posture rather than folded into it ([decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — follow-up cue history (CBN-138.2)").

Unprobed since the flaitron v7 hard cut (CBN-330): the cue is one static sentence. A
sub-v7 pin is out of support: it still gets the posture degrade below, but the
cue is not adapted and no echo flags it.

```text
If you discover work beyond this task's scope, file it before closing: `/ft-file-task --unattended`.
```

`--fast` is the fallback; the target-pin guard never
refuses. The degrade is echoed — `{id}: flaitron pin does not recognize --unattended; sending --fast`
— and is deliberately **not** a run-record field. Prompt-cue rationale: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — prompt-cue rationale (CBN-498)". The probe reaches the
continue prompt as well (§"Continue prompt"). Why degrade over refuse:
[decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — posture degrade, not refusal (CBN-108)".

**Park-commit warning (CBN-459).** `layout.park_commits` probes the pinned
`unattended-mode.md` for the `Lone-park commit` step; without it (or on a
`--fast` degrade) a park's note stays uncommitted. `register` and `--unattended` dispatch print:

```text
{id}: flaitron pin's park does not commit its note (v8.1.0+ does); a parked note stays uncommitted
```

Warn, never refuse. Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Continue prompt — point, don't restate".

### Target-tree report

`caobunga status <id>` always prints the operator-presence verdict as a `tree:` block (`clean`, `dirty`, `unreadable`). The fleet table has a `tree` column (`clean` / `dirty (N)` / `unreadable`); both Status API endpoints and dashboard carry it (§"Status API"). Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Target-tree report — always-visible verdict (CBN-411)".

- **Computed at the project's own tier**, not at a fixed posture — `unattended` and `drain` both move the candidate (§"Flaitron reader"), and the candidate decides the exemption. `observe` picks as `gated` would and is reported anyway.
- **The classification is the deliverable.** Each blocking line that is an open tasknote for another task is labeled as such, and when one open tasknote is the *only* thing blocking, the block states the counterfactual — the one dispatch the gate would read clean for. Why, and why the tier: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Target-tree report — why classification is the deliverable (CBN-123 F3)".
- **It states every condition the gate refuses on.** A dirty block whose lines are all filing artifacts says so (CBN-138.4), with tasknote ownership and the PLAN.md filed-rows rule read from the same last-run record the gate reads (CBN-434, CBN-435), naming the condition without offering the commit ([decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Target-tree report — filing artifacts and the retired `ignored` state").
- **Report-only.** Nothing new refuses, denies, or re-orders on it, and the gate's exit code and placement are unchanged. Same posture as `unparsed` (CBN-115) and drift (CBN-125): state it, refuse nothing.
- **Derived per read, never persisted**, and never written back: Caobunga does not clean a target tree any more than it seeds a marker (§"Marker coverage", read-only in both directions).

### Continue prompt

A candidate whose open note is already `in-progress` is not launched with
`/ft-task` — that skill is start-only — so it gets prose instead. That prose
**carries the posture** (CBN-109; history: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Continue prompt — why it carries the posture (CBN-109)").

Continue prompt:

```text
Continue {id}. Drive the remaining flaitron phases in `{path}` through closure. Do not re-invoke /ft-task (that skill is start-only). Run under the --unattended posture (`{module}`): at any gate you cannot answer, park the tasknote by that file's park recipe — it writes `status: blocked` plus `park-reason: <code> — <prose>` — and stop.
```

Degraded continue prompt:

```text
Continue {id}. Drive the remaining flaitron phases in `{path}` through closure. Do not re-invoke /ft-task (that skill is start-only). Run under the --fast posture (this pin does not recognize --unattended): suppress the visual-confirmation ask and commit autonomously at closure.
```

`{module}` is the repo-relative `unattended-mode.md` path resolved by
`layout.unattended_module_rel` — `.flaitron/core/claude/skills/ft-task/unattended-mode.md`
on a pinned adopter, `claude/skills/ft-task/unattended-mode.md` on a core-less
flaitron-self (§"Unattended capability probe", CBN-156). It goes through the same
`_probe_skill_dir` gate `supports_unattended` reads, so the file the prompt names
is the file the probe proved on disk (CBN-189; [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Continue prompt — `{module}` resolution (CBN-189)").

Both continue shapes also carry the foreground-only cue, the park-check cue,
and the follow-up cue as further appended sentences, exactly as the fresh-launch
shapes do (§"Run loop"); the fenced text above is the posture half, and the four
are composed rather than written out four times. This branch needs the cues most ([decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Continue prompt — the cues, and the gate exemption").

Continue uses prose rather than frontmatter conversion. The unattended variant states the park action and points at the target’s recipe; the degraded variant names its supported posture without a recipe pointer. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Continue prompt — recipe and conversion choices (CBN-460)".

Close detection reads the worker repo, never a transcript. Steps 1–3 read `HEAD`’s committed PLAN and archive (`git show`, `git ls-tree`); open-note checks in steps 4–5 read the checkout. `no-tasknote` means HEAD has the completed row and no archived note. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — committed closure rationale (CBN-460)".

1. PLAN row for this id is `[x]` at `HEAD` **and** `git rev-parse HEAD` moved from the pre-launch SHA.
2. Archived note at `.flaitron/tasknote/archive/*/{id}.md` at `HEAD` → `closed`, or `de-scoped` when `**Verdict:** De-scope`.
3. No archive and no open note → `no-tasknote`.
4. Open note `status: blocked` → `blocked` (SHA optional).
5. `[x]` without a new commit keeps waiting. Timeout / worker `error` → write `outcome: failed` (summary = orchestrator error string) and exit 4.

`commit_sha` is the closure commit: the first commit of the final run in `start_sha..HEAD` whose PLAN reads the row `[x]` and whose tree carries HEAD's archived note when there is one. It is HEAD unless work stacked on the close; any git read that cannot say falls back to HEAD (CBN-279), since a closed record needs a sha, except on the strict re-read of a still-reachable close (CBN-357), which keeps the first snapshot. Do not recover SHA via `git log --grep`. `summary` is the archived `**Final Summary:**` lede, or the PLAN stub for `no-tasknote`. `next_task` is the post-close `**Suggested next task:**` id when it differs from the closed id and would dispatch at this posture, else the candidate.

**`next_task` is read at the run's own dispatch posture (CBN-117).** `status_card.py` renders it as `- **next:**` (§"Last-run card"). `inspect_close` passes `record.tier in LAUNCHING_TIERS` to `read_project`, never `supports_unattended(root)`. At every posture, keep `suggested_next` only if `flaitron.dispatchable` validates it through `eligibility`; otherwise use `candidate`. An absent id denies. Attended validation uses membership and `Blocked by` only, with no marker checks (CBN-151). Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — next-task validation rationale (CBN-411)".

A drain's last record omits `next_task` exactly at its exhaustion exit. Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — `next_task` posture (CBN-117, CBN-151)".

**Every drain-ending exit names itself (CBN-119.4).** A drain echoes exactly one `drain: <reason> — <detail>` line at the return, from a closed set of six reasons:

| Reason | Emitted when | Detail |
|---|---|---|
| `complete` | no eligible candidate remains, and nothing that could have continued was denied | `no eligible candidate remains` |
| `incomplete` | no eligible candidate remains, but denied rows could have continued | the denied `id (code)` list, from the same renderer as the exit-3 message |
| `outcome` | the last close stopped the walk (`failed` / a holding `blocked` / green `de-scoped` / green `no-tasknote`) | the task id, the outcome, and `park_reason` plus `repo held: …` when the stop was a park |
| `suite` | the last close was `closed` / `de-scoped` / `no-tasknote` but its deterministic suite was not `green` (CBN-EPIC-202.4, CBN-304) | `<id> suite <verdict> — ` then every non-green verb: `<verb> exit <n>` / `<verb> timeout` / `<verb> refused: <reason>`, comma-separated |
| `landing` | a green isolated close main did not get (CBN-EPIC-450.4) | `<id> <outcome> close not landed: <why>` |
| `unpinned` | the re-read after a close picked a row the drain's first read would not have dispatched, `Blocked by` aside (CBN-246, CBN-260) | `<id> not dispatchable on the drain's first read; not dispatched — check who changed it before re-running` |

**`complete` vs `incomplete` is scoped to the whole queue.** A drain has no cohort, so any denial is a row it would have taken. `test_contract.py` guards the table against the reasons `loop.py` emits.

**A drain is pinned to the marked set its first read saw (CBN-246).** `execute_run` snapshots ids allowed by `eligibility` with only `Blocked by` set aside; neither `coverage.marked_tasks` nor the bare marker defines the set (CBN-260). A blocked `[handoff]` row stays out. Later candidates outside the set stop `unpinned` (exit 0), also recorded on the invocation receipt (§"Invocation results"). Operator and worker seeds both wait for the next `run`, which pins anew; the detail asks who changed the row. The pin is by id: text edits and removal of `Blocked by` remain possible. `gated` is unaffected. Background: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — drain pin boundaries and mid-run seeds (CBN-411)".

The `drain:` line tells an exhaustion exit from a marker exit ([decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — drain exit reasons (CBN-119.4)"); the receipt records it too (CBN-272, §"Invocation results"). `gated` is not a drain and echoes nothing.

`started_at` is stamped when the run begins, so a record carries both endpoints whether or not a worker launched. `escalation_reason` is carried on the close snapshot by both producers (close classification and the loop's own `WorkerError` catch) and projected onto the record. The record is written once; nothing after the write rewrites it (the Hermes second write retired at CBN-258).

Exit 3 (`no next task`) writes no run record (start-of-run only). After a later-tier loop drains the eligible set, return the last run record and exit 0 — including a drain the suite gate ended on a closed-but-red run (CBN-EPIC-202.4; §"Run loop" → "Suite gate"). After each write the CLI dumps that run record as YAML (same formatter as `status <project>` last-run). Observe does not dump a record. A last-run card write failure (`ReportError`) does not rewrite the run record; the CLI still dumps it, then exits 4. An interrupt that unwinds a run after it wrote a record dumps the last one written, then exits `130` (CBN-502); one before any record dumps nothing. Last outcome `failed` still exits 4.

**Interrupts (CBN-375):** press once, then wait for the `interrupted` receipt; repeats re-print the notice; the third force-quits, which can skip the receipt. SIGHUP (a closed terminal) and SIGTERM unwind as a first press, repeats of either absorbed, never counted; the receipt's `detail` names the signal (CBN-430).

**One close, one block (CBN-135).** The CLI dumps each *close* once, tracking the last dumped record by identity. Every record the loop returns is its only write ([decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Run loop — one close, one block (CBN-135)").

## Invocation results

`loop.execute_invocation` returns a durable `InvocationResult` (CBN-272), including
preflight refusals that have no task record. `execute_run` remains the adapter
returning the last `RunRecord` / `None` and re-raising the original exceptions.
Both accept the same injected collaborators. Direct-run exits are 0/2/3/4/5
(§"Exit codes"). A closed
task followed by a red/timeout/refused suite still exits 0, but its
invocation is **unsuccessful**. Aggregators consume `successful`, never legacy
exit codes or the last task outcome. `fleet` does so for every child that exits
`0` or `3` (CBN-372, CBN-468); every other code folds on the code alone.

A launching invocation writes a `running` checkpoint, links each task record
immediately after its atomic write (before reports), then atomically overwrites
its receipt at termination. Checkpoints and
terminal writes use the Store lock and temp/fsync/replace pattern. Unknown or
invalid requested slugs are captured as data under this global directory, never
used to build paths. Known `observe` invocations remain read-only and return an
in-memory result; they write no receipt, even when refused. Persistence failures
raise rather than claim durability. An abrupt process death may leave `running`:
never success, until the slug's next launching `run` reconciles it under the run
lock (CBN-376): a receipt whose `pid` is dead (or, lacking one, whose `path` is the
registered path) becomes `abandoned` / `process-gone`, its evidence re-read, `detail`
counting commits since `started_at`, echoed as `stale-receipt:` lines. Nothing
in the target is cleaned, committed or relaunched; `observe` skips it. Before then,
`status` reports it read-only by the same `pid` check (CBN-421); a receipt with no
`pid` reads `unknown` there, since only the run lock proves it dead. A proven-dead one
also carries its commits since `started_at` on `status`, the digest and the project
detail's `stale_receipts` (CBN-444), all read-only. Why: [decisions/worker-run-loop.md](decisions/worker-run-loop.md) §"Stale running receipts (CBN-376)".

After a
launching attempt it prints `invocation:`, `invocation-record:` and `recovery:`
lines alongside the existing per-close dumps and drain echoes. An `outcome` stop adds its cause to `invocation:` (CBN-287), minus the summary when the run has a `commit_sha` (CBN-302). Multi-task runs add a per-task tally (CBN-295). When the
receipt itself cannot be written (a full disk), neither `invocation:` nor
`invocation-record:` prints. Instead `run` writes to stderr
`invocation-record-unwritten: <OS reason>`, a `stopped first:` line naming
whatever the run had already stopped on (when it had), and its own `recovery:` line,
dumps its last run record if one was written, and exits `4` — over whatever code
the run itself would have exited with (`130`, `2`, `3`), since no receipt records
it. Any checkpoint already written stays `running` for the next run to reconcile
(CBN-442). Logs remain
filesystem pointers; transcripts never reach a report surface.

### Invocation status

| Invocation status | Meaning |
|---|---|
| `running` | No terminal decision; crashed/unfinished checkpoints require reconciliation |
| `observed` | Read-only tier completed; no dispatch authorized |
| `complete` | Tier-bounded approved work closed and verified green |
| `empty` | No authorized work; an unmarked-only queue is harmless but its denials remain visible |
| `refused` | Registry/readiness/routing/start refusal before any task record |
| `incomplete` | Requested work did not finish, or suite/report/shutdown/unknown-row evidence prevents success |
| `interrupted` | Caught interruption; preserve partial work and reconcile actual commits |
| `abandoned` | A later run found its process gone (CBN-376) |

`successful` and `approved_scope_finished` are true only for observed/complete/empty
with no remaining approved tasks. A committed green close (`closed` / `de-scoped` /
`no-tasknote`) drops out of `remaining_tasks` and, on `gated`, finishes its one-task scope
as `complete`; a drain still stops on the latter two (CBN-301). A drain retains
the initial safe pin and also names initially marked denied rows as unfinished
requested work. Initial dependency-only blocks stay pinned and may clear between
dispatches. Unmarked rows never become authorization. New/unpinned rows are deferred
and stop with an unsuccessful receipt. A drain may finish its approved scope while
its legacy whole-queue echo says `incomplete` over an unmarked tail. Malformed rows
remain unparsed evidence and prevent a claim of complete scope.

### Invocation fields

Invocation schema version is independent of registry/task-record versions. Lists are explicit (empty is
measured empty); unavailable optional evidence is omitted. Denials carry only
`task_id`, `reason`, `line`; task payloads live at referenced ledger paths.

| Invocation field | Meaning |
|---|---|
| `schema_version` | 1 |
| `invocation_id` | Existing compact clock key shared with task records |
| `receipt_id` | Clock plus unique random suffix; receipt filename key |
| `project` | Requested slug, including an invalid or unknown one |
| `started_at` | UTC request time |
| `pid` | Orchestrator pid; reconcile's liveness evidence |
| `finished_at` | UTC terminal decision time (`abandoned`: when found); absent while running |
| `status` | Invocation status above |
| `stop_reason` | Registry/readiness stage or stop vocabulary (`StopReason` in `models.py`); serialized string values unchanged |
| `detail` | Concrete stop evidence; outcome stops include the last record's summary |
| `successful` | Aggregation success independent of direct-run exit |
| `approved_scope_finished` | Successful, with no remaining approved tasks |
| `legacy_exit_code` | Existing direct-run result; 130 on caught interrupt; absent while running or `abandoned` |
| `path` | Registered repository path when known |
| `tier` | Saved tier when known |
| `task_id` | Current or deferred task when known |
| `authorized_tasks` | Initial tier-bounded requested set |
| `remaining_tasks` | Requested tasks without this invocation's closed/green task evidence |
| `run_records` | Ordered task-record paths; payloads are not copied |
| `denials` | Latest eligibility denials, including park code/prose and PLAN line |
| `unparsed_lines` | Latest malformed PLAN row line numbers |
| `provider` | Most recently selected/current provider, or registered pin before selection |
| `model` | Most recently selected/current runtime model, or registered pin |
| `escalation_reason` | Current task record's failure classification when available |
| `last_commit_sha` | Most recent real closure SHA from this invocation's task records |
| `head_sha` | Best-effort final HEAD; not itself proof of task closure |
| `tree` | Best-effort final porcelain; absent means unreadable |
| `tasknote_path` | Current open/archived note when known |
| `tasknote_status` | Open note status when present |
| `park_reason` | Full current park code/prose when known |
| `worker_log` | Existing current worker diagnostic file |
| `suite_log` | Existing suite file for the most recently measured task, or the refused baseline's (CBN-420) |
| `timeout_seconds` | Resolved worker time limit |
| `shutdown` | Aggregate shutdown returned/failed; any failure persists; absence is unknown/no session |
| `recovery` | Safe operator steps and prerequisites for continuation |
| `parked` | Each drain park in order (CBN-443): `task_id`, `park_reason` code, `park_prose` (the record's unclipped prose, CBN-448), `held` (why it held the repo; absent when the drain continued), `descoped` (a park on a De-scope verdict, which has nothing to resume; `false` otherwise), `continued_with` (ids dispatched after it) |
| `worktrees` | Each started worktree (`WorktreeRun`), checkpointed at start with no `landing`, so a dead run's reconcile reads it (CBN-EPIC-450.6) |

Stop reasons preserve `complete`, `incomplete`, `unpinned`, `outcome`, `suite`;
`gated` and `observe` name tier stops. Preflight stages are `registry`, `disabled`,
`active-run`, `timeout-config`, `project-read`, `git-unreadable`, `not-a-repo`, `dirty-tree`,
`provider`, `worktree`, `baseline`, `worker-start`; `head-lost` and `landing` are post-launch stops; first-read empty/denied requests use `empty`/`denied`.
`provider` is a validate-only pick before each dispatch's worktree and baseline, so its refusal leaves no `wt-<ID>` and runs no suite; the launch picks again (CBN-513).
`report`, `orchestrator-error`, `interrupted` and `process-gone` identify other termination paths.
An `OSError` on the project read at `project-read` (and on `observe`'s one read) is a `UserError` (exit 2) that keeps that stage rather than `orchestrator-error` (CBN-326); only `wait.poll`'s reads treat it as transient (CBN-168).
A running checkpoint's stage is provisional, not a terminal refusal.

Recovery preserves partial work and names available evidence. A park recommends
attended `/ft-task <ID>` after resolving its reason; missing committed closure
requires inspecting HEAD/tree/note/log and resuming attended; worker failures name
routing/diagnostics; a usage-limit refusal after a non-empty tree or a HEAD that differs from the launch SHA names the exhausted provider and says that partial work waits until that provider has usage again (CBN-469); a suite stop keeps the real SHA and requires the deterministic
suite to be green before authorizing continuation, without rewriting history.
A `git-unreadable` stop names the git install / a hung git process, and leaves
`head_sha` and `tree` absent rather than re-reading the same repo (CBN-320). A
registered path that git reports has no readable `HEAD` — not a repository, or an
unborn `HEAD` — stops `not-a-repo` instead and keeps its tree read (CBN-321). A
`HEAD` that vanishes after the worker launched stops `head-lost` (exit 2), whose
recovery inspects the repo and partial work rather than the provider (CBN-322).
`shutdown: returned` reports an adapter call, not independent proof that every
descendant died; timeouts and shutdown failures require process inspection before
resume. No auto-clean, generic retry or unsafe arbitrary commit. Rationale: [decisions/worker-run-loop.md](decisions/worker-run-loop.md)
§"Invocation receipts and direct-run compatibility (CBN-272)".

## Usage adapters

Library, not a CLI verb. CBN-022's picker calls `caobunga.usage.probe_all()`. CBN-023's gated loop reaches leftover only through `pick` (inject `usage=` in tests).

v1 providers (worker-provider tokens, stable order): `grok_cli`, `claude_code`, `codex`, `cursor_cli`, `opencode_cli`. Binaries on PATH: `grok`, `claude`, `codex`, `cursor-agent`, `opencode`.

| Field | Type | Notes |
|---|---|---|
| `provider` | string | worker-provider token |
| `installed` | bool | Binary present on PATH. Present ≠ leftover available. |
| `leftover` | enum | `available` / `exhausted` / `unknown` |
| `remaining` | float or omit | Fraction remaining in `[0.0, 1.0]` when leftover is known; omit/`None` when unknown |

Best-effort: missing binary, timeout, nonzero exit, unparseable stdout, or no non-interactive leftover dump → `leftover=unknown`. Never `WorkerError`. Do not start an interactive TUI (no `/usage` inside a session). Do not read provider credential files. Do not persist the payload; it is not a report field.

Today none of the five CLIs expose leftover on a non-interactive dump. Installed CLIs still return `unknown` until a parser is wired to a stable command. `probe(..., dump_argv=…)` is the seam.

## Task-class → model map

Library, not a CLI verb. CBN-022's picker calls `caobunga.taskmap.resolve` (via `pick`). CBN-023's gated loop calls `caobunga.taskmap.resolve_effort` directly and nothing else on the map, once per pick with the provider that pick chose (CBN-332), so a CBN-213 re-pick launches at the new provider's rung. It is not folded into `pick` (CBN-EPIC-15.3). Does not call `usage.probe`.

`plan_model` is the PLAN.md `[model]` token (`NextTask.plan_model`). Runtime `model` is the string the provider CLI's model flag accepts (`recipes.Recipe.model_flag`). They are not the same field.

`classify(plan_model)` → `light` / `medium` / `heavy`. Omit, blank, or unknown token → `medium`. Known aliases follow Flaitron `SPEC/model.md` inherent tiers: `haiku` → light; `moderate` (legacy `medium`) / `sonnet` / `grok` / `codex` → medium; `opus` → heavy. The frontier band (`frontier` / `fable` / `mythos` / `astra`) has no alias: the §"Flaitron reader" frontier dimension denies it at launch (CBN-331), so no dispatch classifies it, and an attended read buckets it like any unknown token. **`xheavy` also → heavy**, for the attended reads that still need a tier from the token. Concrete tokens are class hints, not a provider pin (`[opus]` is heavy on every v1 worker). Why: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Task-class → model map — xheavy folds to heavy, and the fourth-class deferral is withdrawn (CBN-112, CBN-114)".

**Provider-name tokens are tier hints, never provider pins.** `grok` and `codex` classify as medium. To request heavy work use `[heavy]`; to pin a provider use `register --provider` / `--providers`. Background: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Task-class → model map — provider-token examples (CBN-460)".

`resolve(plan_model, provider)` returns the pinned runtime id. Unknown provider → `ValueError`. Never `WorkerError`. `resolve_effort(plan_model, provider)` returns that provider's reasoning-effort rung for the same token, or `None` for a known provider with no effort row. Unknown provider → `ValueError`, as for `resolve`. Bump table cells when CLIs rename; that is not a `schema_version` bump.

Pins reflect live CLI inventories. Verify by live probe: Codex's catalog is partial. Codex pins flat `gpt-6.1-sol`, the flaitron map's Codex column (CBN-454); Luna, Terra, and Astra stay unpinned. Background: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Task-class → model map — inventory verification rationale (CBN-411)".

**Stale-pin guard (CBN-166).** Read-only `pins.check_all()` never refuses or re-pins. `status <project>` and digest's `## Model pins` report installed providers only; fleet status has no pins column (CBN-256). No catalog command (Claude/OpenCode): `pins: <provider> catalog unavailable`. Partial catalog (Codex `CATALOG_PARTIAL`): `pins: <provider> catalog partial (TAP-gated ids hidden)`, without comparison. Failed/empty/unparseable catalog: `pins: <provider> catalog unreadable`. Otherwise warn `pins: <provider> <id> not in catalog` for each missing pin. Clean providers print only the summary line. Background: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Task-class → model map — catalog comparison rationale (CBN-411)".


| class | `grok_cli` | `claude_code` | `codex` | `cursor_cli` | `opencode_cli` |
|---|---|---|---|---|---|
| light | `grok-4.7` | `sonnet` | `gpt-6.1-sol` | `composer-2.5` | `anthropic/claude-sonnet-4-6` |
| medium | `grok-4.7` | `opus` | `gpt-6.1-sol` | `grok-4.7-high` | `anthropic/claude-sonnet-4-6` |
| heavy | `grok-4.7` | `opus` | `gpt-6.1-sol` | `grok-4.7-xhigh` | `anthropic/claude-opus-4-6` |

Grok/Codex use flat model-id rows; class still routes effort. On `claude_code`, explicit `sonnet` / `opus` tokens pass through `resolve`. `fable` is advertised but never dispatched (CBN-331), with neither passthrough nor Cursor override. Cursor light uses Composer, medium/heavy Grok 4.7 ids with effort encoded. Background: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Task-class → model map — flat pins and alias rationale (CBN-411)".

**Runner cap (CBN-448).** Heavy-ceiling families, effort ≤ `xhigh`, never Fable / Mythos / Astra (flaitron `docs/EXTERNAL-AGENTS.md` step 11). No pin or rung in the tables here names a frontier family or exceeds `xhigh` (test-pinned), and a registry `model:` pin naming one as a word of its id (`taskmap.frontier_family`) is `UserError` (exit 2) at pick, ahead of the not-installed check. Why: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Task-class → model map — runner cap (CBN-448)".

Effort mapping (CBN-EPIC-15.3, per-provider since CBN-332). One rung per class per flag-taking provider:

| task class | `grok_cli` | `claude_code` | `codex` |
|---|---|---|---|
| light | `medium` | `high` | `medium` |
| medium | `high` | `medium` | `medium` |
| heavy | `xhigh` | `high` | `high` |

Effort follows flaitron’s tier/platform map (CBN-331/416/454). Cursor and OpenCode return `None` without effort rows; Cursor encodes medium/heavy effort in its Grok ids (CBN-333). Vendor-ladder-verified values reach argv through `Recipe.effort_argv`. Background: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Task-class → model map — effort-map provenance (CBN-460)" and §"Task-class → model map — inventory and effort notes (CBN-498)".

## Picker

Library, not a CLI verb. CBN-023's gated loop calls `caobunga.picker.pick(...)` with the candidate `plan_model` and registry pins. Calls `usage.probe_all()` unless `usage=` is injected, and `taskmap.resolve` for the runtime id.

`pick(plan_model, *, provider=None, model=None, providers=None, usage=None)` → `{provider, model, reason, why}`. `plan_model` is the PLAN.md `[model]` token. Runtime `model` is the provider CLI's model string. Registry pins are the optional `provider` / `model` kwargs, and the registry allow-list is the optional `providers` kwarg (all from the project record; `providers` falls back to `config.yaml`'s list when the record has neither pin nor list, §"Global config"). Unknown provider, model-without-provider, pinned provider not installed, or no eligible worker → `ValueError`; the last two raise its `ProviderUnavailable` subclass, which the loop maps to exit 5. Never `WorkerError`.

`reason` is closed: `project-override` / `leftover` / `installed`. `why` is one operator-facing line. Do not persist either field on a run record or other report surface — those surfaces already carry chosen `provider` / `model` / `plan_model`. This clause governs the *provider choice* only; `eligibility_reason` (§"Run record" → Eligibility reason) is persisted by design.

Policy when pins are omitted:

1. When `providers` is declared, drop every candidate outside it.
2. Skip `installed=false` and `leftover=exhausted`.
3. Prefer `leftover=available`, highest `remaining` (`None` last).
4. Else first `leftover=unknown` installed worker, in **declared order** when `providers` is set, otherwise `picker.PICK_ORDER` (`claude_code`, `codex`, `grok_cli`, `cursor_cli`, `opencode_cli`).
5. None eligible → `ValueError` (naming the allow-list when one is declared).

The allow-list (CBN-091) filters eligibility and supplies the tiebreak; it does not outrank leftover. A declared member that is exhausted, uninstalled, or absent from the probe rows is skipped in favor of a later member. Pinned `provider` wins even when leftover is exhausted, and ignores the allow-list entirely. The two are mutually exclusive **on the stored record**, not merely per invocation: `register --providers` clears any stored `provider` and `model` pin, and `register --provider` clears any stored `providers` allow-list (CBN-EPIC-95.4). Pins move as a unit, so `--provider` without `--model` drops a stale model pin rather than carrying it onto a different provider. An update naming neither leaves both alone. Pinned `model` is used as-is (runtime id, not a PLAN token). Incident behind the move-as-a-unit rule: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Picker — pin/allow-list merge incident (CBN-EPIC-95.2, CBN-EPIC-95.3, CBN-EPIC-95.4)".

Unknown leftover uses the installed/declared-order tiebreak; a future stable parser enables budget spreading within the allow-list. Background: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Picker — unknown-leftover consequence (CBN-460)".

CBN-213 overlays `leftover=exhausted` onto a provider **after** a clean-tree, HEAD-unchanged usage/session-limit refusal in the same invocation, then re-calls this policy. A hard pin still wins even when the overlay would have skipped that provider, which is why the loop does not re-enter `pick` on a pin. Why the overlay is the loop's, not the dump's: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Picker — usage-limit re-pick overlay (CBN-213)".

## Out of scope (do not invent here)

Historical implementation ownership: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Out of scope — implementation ownership history (CBN-460)".

| Concern | Owner |
|---|---|
| Fleet batch verb (`fleet`) | CBN-312 (landed; reopened CBN-124’s decline) |

## Compatibility

Bump `schema_version` when a required field is added, renamed, or removed. Optional fields may be added at version 1. Readers ignore unknown keys.

**v1 → v2 (CBN-EPIC-202.2).** `suite` (§"Suite") is required exactly when `outcome` is `closed` / `de-scoped` / `no-tasknote`. v1 records load unchanged: a v1 record's missing `suite` reads as *unknown*, never `green`. Why: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Compatibility — v1 → v2 bump rationale (CBN-EPIC-202.2, CBN-EPIC-202.3)".

**Hermes retire (CBN-258).** The four `hermes_*` fields stay optional on the model and are no longer written — a write-side change only, so no bump. Old records load and render unchanged; `briefs/` and `reviews/` under an old home are inert history. Why no bump: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Compatibility — Hermes retire, no bump (CBN-258)".

A `caobunga-status.md` left in a target repo from before CBN-188.2 is not Caobunga's to clean: it is ordinary blocking dirt, the operator's own `git rm`. History: [decisions/picker-model-map.md](decisions/picker-model-map.md) §"Compatibility — stray `caobunga-status.md` history (CBN-188.2, CBN-188.3, CBN-154)" and §"Compatibility — bump and stray-card rationale (CBN-498)".
