# Requirements and decisions

How to write requirements in EARS form, keep the decisions register, run the questions ledger (research first, then
ask), record assumptions, supersede a changed decision, and how the S, Q and C checks hold the rest to account.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [Requirements in EARS form](#requirements-in-ears-form)
- [Writing a testable requirement](#writing-a-testable-requirement)
- [The decisions register](#the-decisions-register)
- [Questions ledger](#questions-ledger)
- [Answered questions](#answered-questions)
- [Assumptions register](#assumptions-register)
- [Supersede rule](#supersede-rule)
- [How the checks enforce this](#how-the-checks-enforce-this)
- [Decision performance notes](#decision-performance-notes)
- [Sources](#sources)

## Requirements in EARS form

Requirements live in the `## Requirements` section of 02-target-structure.md, one per line, as
`- **R<n>** — <EARS sentence>.` Keywords are upper case so a reader can scan for them. The forms:

| Form | Pattern | Example |
|---|---|---|
| Ubiquitous | THE `<system>` SHALL `<response>` | `- **R1** — THE export service SHALL write every amount with two decimals.` |
| Event | WHEN `<trigger>` THE `<system>` SHALL `<response>` | `- **R2** — WHEN a period is requested THE export service SHALL return a CSV of its invoices.` |
| State | WHILE `<state>` THE `<system>` SHALL `<response>` | `- **R3** — WHILE an export runs THE API SHALL report status running.` |
| Unwanted behaviour | IF `<condition>` THEN THE `<system>` SHALL `<response>` | `- **R4** — IF the period is in the future THEN THE API SHALL answer 422.` |
| Optional feature | WHERE `<feature present>` THE `<system>` SHALL `<response>` | `- **R5** — WHERE signing is enabled THE service SHALL attach a signature header.` |
| Complex | WHILE ... WHEN ... THE ... SHALL ... | `- **R6** — WHILE a period is closed WHEN an export is requested THE service SHALL serve the cached file.` |

The pattern is the EARS (Easy Approach to Requirements Syntax) set; the plan's line format keeps the leading `R<n>` id.

## Writing a testable requirement

- **One SHALL per line.** A sentence with "and" usually hides two requirements; split it so each can be traced and
  verified on its own.
- **Name the system and the response, not the mechanism.** "THE API SHALL answer 422" survives a rewrite;
  "THE handler SHALL call validate()" does not.
- **Make the response checkable** by a command or an observation. If no Verify can ever exist for it, it is a goal: put
  it in the Goal of a group or the design text instead.
- **Ids are sparse and never reused.** A new behaviour takes the next number; do not repurpose a gap.
- **Changes need a decision.** Edit an `R<n>` line or add a new one only together with a `D<n>` that records why, or a
  `P<n>` in fallback mode when there is no owner to decide, and mention it in the log. The coverage table then shows
  which tasks must follow.

## The decisions register

decisions.md holds the plan's memory. Only the coordinator writes it; sub-agents suggest entries in their notes.

| Section | Id | Use |
|---|---|---|
| Owner decisions | `D<n>` (dated) | Something the owner decided, including answers to questions |
| Planner choices | `P<n>` | A choice the planner made on evidence or convention, approved with the plan: conventions adopted, start rule, lane count |
| Assumptions | `AS<n>` | A default taken in place of an owner answer, with a validate-by task and a break trigger; see below |
| Risks | `RK<n>` | A thing that may go wrong, with a Mitigation; cite it in Details or a group's Risk, never in Traces |
| Hazards | `HZ<n>` | A standing condition every task must respect; cite it in Details or a group's Risk, never in Traces |
| Open questions | `Q<n>` | `[open]` or `[answered → D<n>]` (also `P<n>` or `AS<n>`) |
| Owner's own words | none | Verbatim quotes, dated, never paraphrased |
| Glossary | none | Terms a fresh agent would misread |

`P<n>` and `AS<n>` differ in what backs them: a `P<n>` rests on evidence or a convention, so nobody needs to confirm it;
an `AS<n>` rests on nothing but the planner's default, so it names where it will be checked and what breaks it. Tasks
trace R, D, P and AS ids only (the T check rejects any other family).

Rules: ids are never reused; every entry is one or two sentences; a `D<n>` carries a date; a `P<n>` states the
alternative it beat in a few words so a later reader can overturn it knowingly.

## Questions ledger

The ledger is the list of `Q<n>` entries. Work it in this order:

1. **Write every open question** as `Q<n> [open] — <question>. Recommended: <x>.` A question without a recommendation is
   not ready to ask.
2. **Research first.** Point each question at a research note (`Research: research/<topic>.md`), then settle everything
   the code, the docs or the project's own instructions can answer. Mark those answered (see below) or fold the result
   into a `P<n>`.
3. **Batch what is left** into AskUserQuestion: at most 4 questions per call, one decision each, the recommended option
   first, options short and mutually exclusive. The 4 is this skill's policy, chosen so the owner can answer in one
   sitting. If more remain, ask the most blocking four, then re-plan, then ask the next batch.
4. **Record the answers** as `D<n>` with the date, update `Q<n>` to `[answered → D<n>]`, and reflect the answer in
   02-target-structure.md and the affected tasks.
5. **Unanswered or timed-out questions** (the question dialog can close itself when a timeout setting is on, and a
   sub-agent cannot ask at all) take their recommended default as an `AS<n>`; the task that depends on the answer gets
   an `Open question:` line only when no safe default exists.

A question the owner has to read twice is badly written. State the situation in one sentence, the options with their
consequence in a few words each, and never ask what research already answered.

## Answered questions

A question that is no longer open keeps its `Q<n>` entry and changes its state word:
`- **Q2** [answered → D3] — <question>.` The arrow names the entry that settled it: `D<n>` when the owner decided
(including standing instructions), `P<n>` when research or a convention decided it and the planner chose, `AS<n>` when
no answer exists and a default was taken. `plan.py` treats any `[answered …]` state as closed and accepts the ASCII
`->` as well as the `→` (write `→`); the target id must exist, or the S check reports it. An answered question never
needs an `Open question:` line on a task, so delete any such line the answer settled.

## Assumptions register

An assumption is a default taken in place of an answer or a fact that was not checked. Entry format:

```text
- **AS1** — The export runs inside the API process. Default: in-process. Validate by: G002.3. Break trigger: exports
  over 30 s.
```

- **Default** is what the plan does now; **Validate by** is a task key whose Verify tests the assumption; **Break
  trigger** is the observation that makes the assumption false, after which the plan is amended.
- Trace the assumption from the tasks that depend on it (`Traces: AS1`) so the coverage view shows its blast radius.
- An assumption never stands in for a requirement. If research and the owner cannot settle a requirement, ask or record
  an `AS<n>`; never weaken the requirement silently to make the plan fit.

## Supersede rule

A decision changes by addition. Add the new `D<n>`, then append `(superseded by D<n>)` to the old entry. The same holds
for `P<n>`, `AS<n>` and any other id. The old entry stays, so the history reads true.

After superseding: find tasks that trace the old id (the S check lists them), re-point `Traces:` at the new id, and
re-read each task's Details, Accept and Verify for behaviour the old decision implied. A Verify that still asserts the
old behaviour is the usual cause of a task that later fails for no visible reason.

## How the checks enforce this

| Check | Rule | Fix |
|---|---|---|
| S (error) | A task traces an id whose decisions.md entry contains `(superseded by <id>)` | Re-trace to the replacement and amend the Verify |
| Q | A task with an `Open question:` is not Ready; `--strict` makes it an error; `status` lists every `Q<n> [open]` | Answer it (record the `D<n>`) or take a default as an `AS<n>`, then delete the line |
| C (warning) | An `R<n>` no task traces, or a task with `Traces: —` | Add the trace, or write the task that satisfies the requirement |
| K (error) | A forbidden token appears in a plan file | Remove it |

Codes, output format and exit codes are in [validation-and-scripts.md](validation-and-scripts.md).

## Decision performance notes

- **Research shrinks the ledger.** Every question research answers is one the owner does not read.
- **Recommend, then ask.** A recommended option the owner confirms costs one click; an open prompt costs a paragraph.
- **Batch.** One call with four questions interrupts the owner once instead of four times.
- **Defaults are cheap to overturn when recorded.** An `AS<n>` with a break trigger turns a silent guess into a managed
  risk.

## Sources

- https://alistairmavin.com/ears/ (the EARS author's own site)
- https://doi.org/10.1109/RE.2009.9 (Mavin, Wilkinson, Harwood and Novak, "Easy Approach to Requirements Syntax (EARS)",
  IEEE International Requirements Engineering Conference, 2009)
- https://code.claude.com/docs/en/tools-reference
- https://code.claude.com/docs/en/sub-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
