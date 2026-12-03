# Validation and scripts

Every plan.py subcommand and flag, what each check code means and the usual fix, exit codes, the version stamp and how
to use the tool cheaply. The runnable commands live in SKILL.md; this file describes flags and behaviour only.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [The tool at a glance](#the-tool-at-a-glance)
- [Subcommands and flags](#subcommands-and-flags)
- [Check codes](#check-codes)
- [Output and exit codes](#output-and-exit-codes)
- [The version stamp](#the-version-stamp)
- [Validation loop](#validation-loop)
- [Script performance notes](#script-performance-notes)
- [Sources](#sources)

## The tool at a glance

`plan.py` is one Python 3.10+ file using only the standard library. Run it as `python3 -I plan.py <subcommand> ...`:
`-I` drops the script folder and the working directory from the import path, and avoids shebang problems on CRLF
checkouts. The skill copy creates and checks plan sets; the copy inside a plan root (`<plan-root>/scripts/plan.py`) is
what the agents that run the plan use. `--root` defaults to the parent of the script's folder when the script sits in
`<root>/scripts/`; otherwise it is required. The skill copy therefore needs `--root` on every plan command; `new` alone
defaults it (to `plans/<slug>/` under the working directory's `.claude` folder), and `selftest` and `version` take none.

The skill's `allowed-tools` entry pre-approves only the skill's own copy of the script. A plan's own
`<plan-root>/scripts/plan.py` is a different command text, so each call prompts until the project adds a permission rule
for that exact command (an allow rule such as `Bash(python3 -I <absolute plan root>/scripts/plan.py *)`).

Files are read with universal newlines, and each file is written back in its own dominant line ending, so a CRLF
checkout and an LF one both stay stable. Text is UTF-8.

## Subcommands and flags

```text
new --root DIR --slug S --title T [--key-width 3] [--small] [--force]
validate [--root DIR | --file F] [--write] [--strict] [--fixture] [--codes F,H,...]
ready [--root DIR] [--lanes N]
status [--root DIR]
graph [--root DIR]
tick KEY --mark x|~|!|-|open [--result TEXT] [--replace-result] [--agent ID] [--date YYYY-MM-DD] [--dry-run]
group GKEY [--status S[:COMMIT]] [--base SHA]
selftest
version
```

- **new** (skill copy only; it needs the `assets/templates` folder next to the script). The slug is lowercase letters,
  digits and hyphens; `--key-width` is 2 to 6. It creates the folder from the templates, fills `{{PLAN_TITLE}}`,
  `{{PLAN_SLUG}}`, `{{PLAN_ROOT}}` (the absolute plan root, because lanes run the plan tools by absolute path and the
  plan root is absent in their worktrees), `{{DATE}}`, `{{PLAN_TOOL_VERSION}}`, `{{KEY_WIDTH}}` and
  `{{DEFAULT_BRANCH}}`, writes a first group `G001-setup.md` (digits per `--key-width`), copies itself to
  `<root>/scripts/plan.py` and the lane brief to `<root>/briefs/lane-brief.md`, creates empty `research/` and
  `reports/` folders, then runs `validate --write`. The default branch comes from `git symbolic-ref --short
  refs/remotes/origin/HEAD` (without `origin/`), else the current branch, else `main`; the last two print a stderr
  note, and the value lands in plan-config `default-branch`. The fresh scaffold still holds `{{GATE_COMMAND}}` and one
  `{{FILL_<NAME>}}` line per template instruction paragraph, so that validate prints a K placeholder warning for each
  (exit 0; an error under `--strict`) until you fill it. It warns, but does not fail, when `git check-ignore` says the
  root is not ignored. `--small` writes one file, `<root>.md` (the suffix is
  added when missing), holding a single group, then validates it with `--file`. A non-empty root, or an existing small
  file, is refused without `--force`; `--force` writes over it from the templates, so never use it on a live set.
- **validate** checks the whole root, or one file with `--file` (codes H, T, D, V, Z, Q, K only; no README or folder
  checks; K also scans the one file for `{{FILL_…}}` placeholders). `--write` regenerates the README marker blocks and
  then re-validates. `--strict` makes warnings fail the run (so an unfilled placeholder or a coverage warning fails
  it), requires text in every Risk and Rollback (which the review fills, so `--strict` passes only after the review),
  and turns open questions into errors. `--fixture` skips the P check and the
  presence checks for `scripts/plan.py` and `briefs/lane-brief.md`; it exists for the bundled example plan, which has no
  repository and no copied tools. `--codes` limits output to the listed codes.
- **ready** prints the dispatchable tasks, at most `--lanes` of them (default: the `lanes` config key). A group is
  offered only when it is not done, dropped, blocked or dormant and its Needs satisfy the start rule (strict: every
  Needs group is `done` or `dropped`; relaxed: no Needs group still holds an unstarted `[ ]` task). Its pick is the
  first task that is not `[x]`, `[-]` or `[!]`, provided that task is `[ ]` (a group with a `[~]` task in flight waits
  for its verification and is not offered again) and its Deps are `[x]` or `[-]`. Under `start-rule: relaxed` a Deps key
  written `(closes Gnnn)` that is still `[~]` counts as satisfied as well; no other `[~]` Deps key does. Tasks owned by
  `user` and tasks with an Open question are skipped. A lane must be free: no other group on that lane is in progress or
  holds a `[~]`, and a lane gets at most one pick per call; groups on the coordinator are exempt. Candidates are ordered
  by group Priority (the first word of the `Priority:` header: `core`, then `adjacent`, then `later`), then Wave, then
  key, and only then cut at `--lanes`. The number of groups holding a `[~]`, new picks included, never exceeds the
  `wip-groups` config key; when that cap stops a pick, `ready` says so on stderr. When nothing is ready it prints
  `nothing is ready ...` on stdout, then one indented line per group giving the reason: done or dropped, dormant,
  blocked, in flight (a `[~]` task), waiting on named Needs (strict start) or named Deps, Owner user, an open question,
  a busy lane, or the WIP cap. Pick lines start with a task key; every other line is commentary. `User gate` is
  advisory: it is listed in the README and never stops `ready`, so a task that needs the owner before it can run uses
  `Owner: user`. One line
  per pick: `G002.1  lane-a  branch track/worktree/lane-a  base main  — summary`, where `base` is the group's `Base:`
  SHA, or the `default-branch` while `Base:` is `—`.
- **status** prints the dashboard table, the open questions, the count of manual Verify lines and the WIP warnings.
- **graph** prints the waves (groups per wave), the critical path (longest Needs chain weighted by open task count) and
  the slack per group. Every group with open tasks and zero slack is critical: the slack list marks it `critical`, and
  a `critical (tie)` line names the zero-slack groups that are not on the chain printed above (several chains of equal
  length).
- **tick** changes one task's mark. KEY must be fully qualified (`G002.1`). It refuses `x` or `~` while an earlier
  non-`[!]` task in the group is not `[x]` or `[-]`, and refuses a second `[~]` in a group. `!` needs `--result`
  (inserted as a `Trigger:` right under the task line when none exists). `-` needs `--result` (written as `Dropped:`).
  `~ --agent ID` appends `Result: dispatched <date> agent <ID>`; `~` on a task already at `[~]` stays allowed (a
  re-dispatch after a restart): it appends another `Result: dispatched …` line for the new agent and prints a
  `re-dispatch recorded` note on stderr. `--result` otherwise appends `Result: <date> <TEXT>` after the last line of the
  task block, continuation lines of multi-line fields included; `--replace-result` replaces all Result lines instead.
  `open` reopens a task and keeps its earlier `Result:` lines as history; on a task in a done group it also resets that
  group's `Commit:` to `—`, because the group leaves done (a stderr note says so). Marking a mid-chain task `[!]` (or
  reopening one) changes the chain around it: the next live task must re-point its `(predecessor)` by hand, and until
  then `validate` reports D findings; `tick` prints a note. `--date` overrides today, `--dry-run` shows the change
  without writing. After writing it rewrites the group's header Status to the derived value (keeping `Commit`) and
  regenerates the README blocks. When a group becomes `done` with no commit it prints a reminder to run
  `group --status done:<sha>`.
- **group** rewrites a group's header `Status` and `Commit` line (exactly 6 spaces before `Commit:`) and/or its `Base`
  line, then regenerates the README blocks. `--status done:<sha>` sets both.
- **selftest** builds fixtures in a temp folder and asserts that every check code fires on its negative fixture, the
  example plan is clean, `--write` is idempotent on LF and CRLF copies, `tick` keeps multi-line Verify intact, `ready`
  explains an empty result, `graph` marks ties, `new` detects the default branch, and `new` then `validate` exits 0. It
  prints `selftest: N passed`.
- **version** prints `PLAN_TOOL_VERSION`.

## Check codes

Findings print as `CODE path:line: message`. Errors fail the run; warnings fail it only under `--strict`.

| Code | Severity | Meaning | Usual fix |
|---|---|---|---|
| F | error | A required file is missing, a file in `groups/` is not `_conventions.md` or `G<digits>-<slug>.md`, two files hold one key, a key has the wrong digit count (key width mismatch), a marker block is missing or unbalanced, or a `plan-config` key or value, or a `forbidden-tokens` line, is invalid | Create, move or rename the file; restore the marker lines; fix the config line |
| H | error; warning for `done` without a commit | H1 not `# Gnnn — Title` or its key differs from the file key; a header field missing, empty, extra or out of order; a bad Needs, Wave, Worktree, Base, Priority or Conventions value; Status differs from the derived status; a `-partN` title without `(part i of n)` | Fix the field; `group --status <s>`; record the commit when done |
| T | error | Malformed task line, unknown or out-of-order field, a required field missing, `Trigger` not on `[!]`, `Dropped` not on `[-]`, an `[x]` or `[~]` mark while an earlier task is still open, a second `[~]` in a group, a Traces id that is not defined or an unknown trace id (an `HZ` or `RK` id: cite it in Details or Risk), a bad Owner or Paths value, a Size that is not S or M, a non-`[!]` task in a dormant group, a group with no tasks | Fix the field order; add the field or the missing id; use `tick` |
| D | error | Missing or wrong predecessor or closing key, a Deps key that does not exist, a forward dependency, a cross-group key outside the transitive Needs, a live group that Needs a dormant one | Re-chain the Deps as in [group-and-task-format.md](group-and-task-format.md#the-deps-chain-and-closing-keys) |
| N | error | A Needs cycle, a Needs entry that names a group with no file, or a Wave that differs from 1 plus the largest Wave of Needs | Remove an edge; create the group or fix the key; correct the Wave |
| R | error | A README generated block is stale | `validate --write` |
| P | error; warning when no repository is found | A `Paths` entry is absolute, or does not exist, is not under `new:` and matches no future root; groups whose header Status is `done` or `dropped` are skipped, since finished work may move later | Use a repository-relative path; mark it `new:`, add a `future-roots` glob, or correct it |
| O | error | Two concurrent, live groups share a `Paths` entry that is not a shared file | Move the work, add a Needs edge or register the file ([details](dependencies-and-parallelism.md#overlap-and-shared-files)) |
| V | error | A Verify item is neither a backticked command with `→ expect:` nor `manual:` | Rewrite it to the grammar |
| S | error | A task traces an id marked `(superseded by <id>)`; an id is defined twice in decisions.md or 02-target-structure.md; a `(superseded by …)` or `[answered → …]` target that does not exist | Re-trace and amend the Verify; give the duplicate a new id; fix the dangling target |
| Q | warning for an `Open question:` (error under `--strict`); error for a `Q<n>` that decisions.md lacks | A task has an `Open question:` (so it is not Ready), or names a `Q<n>` that decisions.md does not hold; `status` lists `[open]` questions | Answer it and record the decision, or add the missing entry |
| C | warning | An `R<n>` no task traces, or a task with `Traces: —` | Add the trace or the task |
| Z | error | More than `task-cap` keys in a group, or `Size: L` | Split the group or the task |
| K | error; warning for an unfilled placeholder (error under `--strict`) | A forbidden-token match, or an unfilled `{{UPPER_SNAKE}}` placeholder (`{{GATE_COMMAND}}`, `{{FILL_<NAME>}}`) in a plan file (briefs and scripts are exempt) | Remove the match; fill the placeholder |
| L | error | A relative Markdown link does not resolve, or its `#anchor` matches no heading slug (fenced and inline code are skipped, and so is `reports/`: sub-agent outputs never fail `validate`) | Fix the path or the anchor |
| W | warning | More than `wip-groups` groups hold a `[~]`, or a `[~]` is older than `wip-age-days` | Verify or re-queue the stale work |

## Output and exit codes

Output is one finding per line, then `errors: N, warnings: M`.

| Exit | Meaning |
|---|---|
| 0 | No errors (warnings allowed unless `--strict`) |
| 1 | Errors or findings |
| 64 | Usage error: unknown subcommand, missing or conflicting flags |

## The version stamp

Every `plan.py` carries `PLAN_TOOL_VERSION`, currently `1.0.0`, and `version` prints it. `new` copies the skill's tool
into the plan, so a plan carries the version it was created with. When amending, compare the plan's stamp with the
skill's; a plan's tool that is older is refreshed by copying the skill's file over it (never `new --force`), then
`validate --write`. The tool's behaviour, check codes and the plan format are versioned together: a new minor or major
version may add checks or fields, which is why the stamp matters.

## Validation loop

1. `validate --write`: regenerates the tables and lists findings.
2. Fix every error at the file and line shown; fix warnings that are real.
3. Repeat until `errors: 0`, then, once the review has filled Risk and Rollback, run `validate --strict`.
4. After any `tick` or `group` command the header and README are already regenerated; run `validate` when a header or
   mark was edited by hand. Hand-editing `plan-config` (for example `start-rule`) also leaves the README blocks stale
   (R findings: the dashboard's Next column depends on it) until `validate --write`.
5. Run `selftest` after copying a new tool version into a plan.

Fix the plan, not the checker: loosening a rule or silencing a code with `--codes` to get a pass hides the problem the
check exists to find.

## Script performance notes

- **Validation is local parsing.** It reads the plan's Markdown and calls git only for `check-ignore` and the repository
  toplevel, so it is fast enough to run after every batch of edits.
- **Ask the tool, not the files.** `ready`, `status` and `graph` answer "what next, what blocks, what is critical"
  without opening any group file.
- **Preview before writing.** `tick --dry-run` shows a mark change, including where a Result line would land.
- **Narrow with `--codes`** when working one class of finding; finish with an unrestricted run.

## Sources

- https://code.claude.com/docs/en/skills
- https://code.claude.com/docs/en/permissions

Verified against Claude Code 2.1.335 on 2026-12-03.
