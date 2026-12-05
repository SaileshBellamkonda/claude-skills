# Authoring workflow

How to author a plan set end to end: triage, every step in detail, how plan mode interacts, the amend operations, the
hand-off, and how to work when sub-agents or questions are unavailable.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [Triage](#triage)
- [Steps in detail](#steps-in-detail)
- [Plan-mode lifecycle](#plan-mode-lifecycle)
- [Small-change mode](#small-change-mode)
- [Amend mode](#amend-mode)
- [Hand-off and the Start prompt](#hand-off-and-the-start-prompt)
- [Working without sub-agents or questions](#working-without-sub-agents-or-questions)
- [Authoring performance notes](#authoring-performance-notes)
- [Sources](#sources)

## Triage

| Signal | Mode |
|---|---|
| One agent, one concern, roughly six tasks or fewer, no decisions to ask | Small change: `new --small` |
| Several agents or lanes, several concerns, a spec or design doc, open questions | New plan set |
| A plan root for this work already exists | Amend mode: never start a second set for the same work |
| A one-step edit, a typo, a question about an approach | No plan set: built-in plan mode or just do it |

When unsure between small and full, start small: promoting a small plan to a set is cheap (see
[plan-set-format.md](plan-set-format.md#small-change-plan)). The cost comparison is in
[decision-guides.md](decision-guides.md#plan-set-small-change-or-built-in-plan-mode).

## Steps in detail

The numbers match SKILL.md.

1. **Triage.** The table above decides the mode before anything else is written.
2. **Project conventions win.** Read the project's instructions and nearby plans before anything else: where plans live,
   the build and test gate, the commit style, branch and worktree naming, words that must never appear in committed
   files. Each becomes a `P<n>` in decisions.md; none is silently overridden by this skill's defaults.
3. **Scaffold.** Pick a slug and check the plan root does not exist, then
   `new --root <plan-root> --slug <slug> --title "<title>"`. It creates the folder from the templates with empty
   `research/` and `reports/` folders, writes a first group `G001-setup.md`, copies the tool and the lane brief, writes
   the repository's default branch into plan-config `default-branch` (origin's HEAD, else the current branch, else
   `main` with a stderr note; fix it if wrong) and validates. Every instruction paragraph of a template is an HTML
   comment followed by a `{{FILL_<NAME>}}` line, and `validate` lists each one as a K warning until you replace it, so
   the scaffold's warnings are your to-do list. Heed a warning that the root is not git-ignored: fix the ignore rule
   before writing more. Only the key of the first group is fixed: rename its slug (with `mv`), its H1 title, `Name` and
   `Goal` freely (for example `G001-contracts`); `validate --write` regenerates the README tables and links. Keep the
   setup tasks first in G001 (the gate command and the ignore check are real chores), then either add the contract
   tasks to G001 as further sequential tasks of the same group, or put the contracts in G002 (Needs G001) and let the
   feature groups Need that. In plan mode, keep notes in the plan-mode file until approval and scaffold afterwards (see
   the lifecycle below).
4. **Capture the request.** Put the owner's words verbatim, dated, in the "Owner's own words" section of decisions.md,
   then write every open question as `Q<n> [open]` with a recommended answer.
5. **Research.** Name 1 to 3 topics worth a sub-agent: unknown code areas, external APIs, prior art, constraints that
   decide the design. For each, fill the research brief, name a scratch folder outside the project's `.claude` folder in
   it, and start a sub-agent on `sonnet` (at most 3 in parallel). It writes its note there and returns at most 30
   lines; you move the note to `research/<topic>.md`. Log agent ids. Small topics you can answer with two file reads
   are cheaper inline: see [decision-guides.md](decision-guides.md#research-inline-or-by-sub-agent).
6. **Ask.** Mark questions the research answered as `[answered → D<n>]` (or `P<n>`, `AS<n>`; see
   [requirements-and-decisions.md](requirements-and-decisions.md#answered-questions)). Batch the rest into
   AskUserQuestion: at most 4 per call, recommended option first, one decision per question, short options. Record
   answers as `D<n>` with the date.
7. **Requirements and structure.** Write 02-target-structure.md: the design, a `## Requirements` section of `R<n>` EARS
   lines, the contracts-first note (see
   [dependencies-and-parallelism.md](dependencies-and-parallelism.md#contracts-first)), and the `future-roots` block
   for paths that do not exist yet.
8. **Outline.** On paper first: groups, their Needs, lanes, and a task list per group in one line each. Check the chain
   rule, that concurrent groups touch disjoint paths (or shared files), and that no group exceeds 12 keys. Pick a lane
   count with [the lane guide](dependencies-and-parallelism.md#choosing-a-lane-count).
9. **Write groups.** First run the project's gate once, or a single representative test command, and note what it
   printed: write Verify expectations from observed output only and never predict a count nobody saw. When the gate
   cannot run, use `→ expect: exit 0` or a `manual:` item and record an `RK<n>` saying why. Give each writer sub-agent
   the writer brief, its group outlines, `_conventions.md`, decisions.md and the research notes. Writers own disjoint
   group files, write them to the scratch folder the brief names, return at most 20 lines (files written, open
   concerns) and never touch decisions.md, README or log.md. You move the files into `groups/`. Batch groups so no
   batch exceeds three writers.
10. **Validate.** Loop `validate --write`, fix each finding in the file that owns it, repeat until `errors: 0`. A K
    warning is prose still to write (`{{FILL_<NAME>}}`) or a value to set (`{{GATE_COMMAND}}`). Codes and fixes:
    [validation-and-scripts.md](validation-and-scripts.md#check-codes).
11. **Review and pre-mortem.** Fresh read-only reviewer plus the pre-mortem, both on `sonnet`, per
    [review-and-premortem.md](review-and-premortem.md). Apply accepted findings, write the pre-mortem's Risk and
    Rollback text into the group headers and its candidate `RK<n>` entries into decisions.md (you do that, not the
    sub-agent).
12. **Strict validate.** `validate --write --strict`. Strict turns every warning into an error and needs Risk and
    Rollback text in every group, so it can pass only after step 11 filled them and no placeholder or coverage warning
    is left.
13. **Hand off.** See [Hand-off and the Start prompt](#hand-off-and-the-start-prompt).
14. **Load only what the task needs** from SKILL.md's routing table.

## Plan-mode lifecycle

Plan mode blocks edits until the plan is approved, and the harness may let you write only the plan-mode file. Plan sets
are many files, so split the work around the approval:

1. **Before approval.** Do steps 1, 2 and 4 to 8 on paper, in the plan-mode file, and explore read-only. Sub-agents
   cannot write research notes yet: ask them for their findings as a capped summary (at most 30 lines) and keep it in
   the plan-mode file. Ask the batched questions now; they are cheaper before any file exists.
2. **The plan-mode file** holds the compact outline: slug, request in one paragraph, the decisions so far, the groups
   with Needs and lane, the contracts-first group, open risks. Aim for one screen.
3. **Approval.** Exit plan mode through the normal approval prompt.
4. **After approval.** Scaffold (step 3), write the research notes from the saved summaries, record the request and
   decisions, then expand the outline into files (steps 9 to 13). The plan-mode file is an ephemeral record: do not link
   to it from the plan set.
5. **Afterwards.** Once the plan-mode file has been executed, or its content has moved into the plan set (its
   successor), it is obsolete: offer to delete it and do so only with the owner's word (its folder is managed by the
   harness and set in its settings; never hard-code a path). The plan-set folder stays until its tracker marks every
   group done. Never keep the same content in both, and never copy one into the other.

## Small-change mode

`new --root <plan-root> --slug <slug> --title "<title>" --small` writes `<plan-root>.md`, one group in the task format.
There is no folder, README, decisions file or generated table, so keep it honest:

- Two to six tasks, each Size S, each with a command Verify. Put the request and any assumption in the group's Goal and
  Details.
- `validate --file <plan-root>.md` is the whole check.
- No sub-agents, no research fan-out, no question batching beyond one AskUserQuestion call if truly needed.

## Amend mode

Read README (dashboard and Start prompt), decisions.md and the groups you will touch; read nothing else. After every
amendment: `validate --write`, add a `log.md` entry saying what changed and why, and keep ids stable.

| Operation | How |
|---|---|
| Add a group | Next free key (never reuse a dropped one); copy the group template and fill every `{{FILL_…}}`; set Needs and Wave; first task's Deps names each Needs group's closing key; check overlap against concurrent groups |
| Add a task | Next free number in the group; its Deps names the nearest earlier non-`[!]` task; append before any dormant `[!]` tasks only when order matters, otherwise at the end. Appending to a group that others Need moves its closing key (the last live task): re-point the `(closes Gnnn)` Deps in every dependent group's first task, or `validate` reports a D error. Prefer a follow-up group (Needs the first) when the group is done or already has dependents |
| Split a group | Create the part groups with the `-partN` slug and `(part i of n)` title and new keys; mark moved, not-started tasks `[-]` with `Dropped: moved to Gnnn.i`; keep started or done tasks where they are |
| Merge groups | Rarely worth it. Create the target tasks under new keys, drop the sources with `[-]` and a pointer, and redirect every Needs and Deps that named them |
| Drop a task | `tick --mark -` with a `--result` reason. The mark stays in the chain and counts as satisfied, so the successor's Deps need no rewrite |
| Supersede a decision | Add the new `D<n>`; add `(superseded by D<n>)` to the old entry; fix every S error by re-tracing; amend a Verify whose behaviour changed |
| Answer a question | Mark `Q<n>` as `[answered → D<n>]` (or `P<n>`, `AS<n>`), add the entry, and clear or edit any task `Open question:` lines it settled |
| Refresh the tool | Compare `version` from the skill copy with the stamp in the plan's `scripts/plan.py`; when the plan's is older, copy the skill's file over it and run `validate --write`. Never use `new --force` on a live set: it rebuilds from templates |

Never edit a `[x]` task's Objective or Verify to fit what was built; add a follow-up task instead. A change that alters
requirements gets a `D<n>`, not a silent edit.

## Hand-off and the Start prompt

The README's Start prompt is paste-able text for a fresh session. `new` already wrote one, with the absolute plan root
filled in; review it and adjust it to the plan (the start rule if the plan is relaxed, the push and merge policy,
anything the owner said about when to stop). It names the plan root, says which files to read first, and says where to
take the next task from. The text `new` writes, in the template's wording:

```text
Execute the plan in <plan-root>. Read README.md, 01-execution-rules.md and the tail of log.md first. You are the
coordinator: dispatch lane agents with briefs/lane-brief.md, review their reports, commit, run the gate, and tick tasks
with scripts/plan.py. Follow strict start. Never push. Park owner questions in PENDING.md and keep going.
```

Then append a `log.md` entry (what was planned, key decisions, open questions), and tell the user in at most 15 lines:
groups and waves, the critical path, user gates, unanswered questions, top risks, and the plan root. When the
plan-execute skill is installed it runs the plan from this prompt; without it, the README's Resume steps and the
execution rules are enough.

## Working without sub-agents or questions

When sub-agents or AskUserQuestion are unavailable (for example this skill runs inside a sub-agent, or the question
dialog times out), work inline and take the recommended default for every unresolved question. Record each as an
`AS<n>` with a Default, a validate-by task and a break trigger, so the owner can overturn it cheaply. Do the research
yourself with the same notes-to-file discipline, and still run the independent review in a fresh pass: re-read the
validator output and the checklist, not your own memory of writing, and write the findings to
`reports/review-<YYYY-MM-DD>.md` as the reviewer brief would (a sub-agent reviewer writes to its scratch folder and you
move the file). A fallback review is not optional: strict validation depends on the Risk and Rollback text it produces.

## Authoring performance notes

- **Outline before files.** Fixing a wrong dependency in a one-line outline costs nothing; in twelve group files it
  costs a writer round.
- **Validate after every batch,** not after the whole set: errors then point at one writer's files.
- **Keep the coordinator's context small.** It holds the outline, decisions and validator output, not group bodies.

## Sources

- https://code.claude.com/docs/en/permission-modes
- https://code.claude.com/docs/en/tools-reference
- https://code.claude.com/docs/en/sub-agents
- https://www.anthropic.com/engineering/multi-agent-research-system

Verified against Claude Code 2.1.335 on 2026-12-03.
