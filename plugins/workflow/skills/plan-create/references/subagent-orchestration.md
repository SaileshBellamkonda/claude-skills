# Sub-agent orchestration

How the coordinator briefs and supervises sub-agents while authoring a plan set: why it coordinates instead of doing the
work, what a brief contains, report-to-file, the protected plan root and where sub-agents write, the parallel cap,
which model each role runs on, auditing git after every run, what sub-agents cannot do, and the token and context
budget.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [The coordinator role](#the-coordinator-role)
- [Brief anatomy](#brief-anatomy)
- [Report to file](#report-to-file)
- [Protected plan root](#protected-plan-root)
- [Parallel cap](#parallel-cap)
- [Models by role](#models-by-role)
- [Audit after every run](#audit-after-every-run)
- [What sub-agents cannot do](#what-sub-agents-cannot-do)
- [Brief templates](#brief-templates)
- [Orchestration performance notes](#orchestration-performance-notes)
- [Sources](#sources)

## The coordinator role

The main agent coordinates: it owns the outline, decisions.md, the log and the validator loop. Research, summarizing and
group writing go to sub-agents. The reason is context, not speed. A long authoring session reads many files, and a
model's recall degrades as its context grows; when the window fills, automatic compaction rewrites history and details
are lost. A sub-agent reads in its own window and returns only a distilled result, so the coordinator's window stays
small and the plan's facts stay where they were written: on disk.

- The coordinator reads capped summaries and the files they name. It never reads a sub-agent's transcript.
- The coordinator decides; sub-agents propose. Only the coordinator edits decisions.md, README prose, log.md and the
  rules files.
- Anything worth keeping goes to a file the moment it exists, so a session restart loses nothing.

## Brief anatomy

A sub-agent starts with only its brief. A vague brief produces overlapping, shallow or invented work, so each brief
states:

| Part | Content |
|---|---|
| Objective | One sentence end state, and what the result is for |
| Inputs | Exact paths (and line ranges when large) to read; the research notes and decisions it must respect |
| Boundaries | The only files it may write; no git mutations; no edits outside its files; no questions to the user; no spawning agents; stop and report instead of guessing |
| Output file | The scratch path (a lane: its worktree path) it writes its full result to, and the format (headings the coordinator will parse) |
| Return cap | The most it returns in chat: lane summary 60 lines, reviewer 40, research 30, pre-mortem 30, writer 20 |
| Effort | A turn or tool-call budget scaled to the task; simple lookups need little |
| Premises | The facts the task assumes, marked "verify against the live tree before relying on them" |

Name every input by path and every deliverable by file name. Say what "done" looks like and what to do when blocked:
write the blocker into the output file's Open concerns heading and return.

## Report to file

Every sub-agent writes its full output to a file and returns a capped summary: research to `<scratch>/<topic>.md`, a
lane agent's report to `<lane-worktree>/.lane-reports/<Gnnn.i>.md` (the first task key it was given), a reviewer's
findings to `<scratch>/review-<YYYY-MM-DD>.md`, a pre-mortem to `<scratch>/premortem-<YYYY-MM-DD>.md`, and a writer's
group files to `<scratch>/groups/`. `<scratch>` is a folder outside the project's `.claude` folder that you name in the
brief (the next section says why). You then move each file into the plan root: `research/`, `reports/<Gnnn.i>.md`,
`reports/review-<YYYY-MM-DD>.md`, `reports/premortem-<YYYY-MM-DD>.md`, `groups/`. `reports/` holds every sub-agent
report, named by task key or by role and date. Reasons:

- Full text survives a session restart; a chat summary does not.
- The coordinator pays for the summary, not the body, and opens the body only for the part it needs.
- Files can be diffed, linked and validated; chat text cannot.

Parse reports by heading, never by position: a lane report has fixed headings (Outcome, Verify, Files, Open concerns) so
a changed order or an extra section cannot shift which line is read as which.

When a sub-agent finishes, the harness hands the coordinator its agent id. Record it: in the log entry for research and
writers, and in the task's `Result:` line for lane work (`tick --mark ~ --agent <id>` writes
`dispatched <date> agent <id>`). To continue an earlier agent, send it a follow-up with the SendMessage tool, addressed
by agent id or name; it keeps its own context. A fresh brief is cheaper when the earlier agent's context is no longer
relevant.

## Protected plan root

The plan root sits under the project's `.claude` folder, which Claude Code treats as a protected path. Per the
permission-modes page (Protected paths), a Write or Edit there prompts in `default` and `acceptEdits`, goes to the
classifier in `auto` and is denied in `dontAsk`; allow rules in settings, such as an `Edit` rule for the folder, do not
pre-approve it, because the safety check runs before allow rules. The permissions page adds that a Bash `>`, `>>` or
`tee` target is checked against protected paths too; the `acceptEdits` section lists protected-path writes among the
actions that still prompt, and neither page says more about `mv` or `cp`. The page exempts a few things under the
`.claude` folder, among them "Claude's own git worktrees" (the project's `worktrees/` folder inside it); the plan root
is not exempt. The pages describe no sub-agent exception, and a sub-agent's calls follow the same decision order as its
parent session. Your own Write and Edit into the plan root therefore prompt as well, and under `dontAsk` are denied;
the pages do not say how an `mv` or `cp` there is treated, beyond the `acceptEdits` note above. Where Write and Edit are
denied, only a plan root outside `.claude` works.

Defaults that avoid a stalled prompt:

1. **Research, writer, reviewer and pre-mortem agents** write to a scratch folder outside the project's `.claude`
   folder that you name in the brief, and you move the files into the plan root.
2. **Lanes** write their report to `<lane-worktree>/.lane-reports/<key>.md`. When you cut a lane, add `/.lane-reports/`
   to the shared exclude file once per repository: `git -C <lane-worktree> rev-parse --git-path info/exclude` prints it
   (a linked worktree's `.git` is a file, and the exclude file belongs to the main repository, so one line covers every
   worktree). That path is under `.git`, itself a protected path, so the append can prompt once. At collect, move the
   report into `<plan-root>/reports/`. The worktree exemption may not cover a worktree you cut yourself, so watch the
   first lane's first report write: a prompt there means the exemption does not apply, and the alternatives below do.
   If the owner tells you the plan root is writable, a lane may write `<plan-root>/reports/<key>.md` directly: the lane
   brief says so.
3. **Alternatives, the owner's choice:** accept once the prompt's session-scoped option (the prompt for a write to the
   folder offers to allow edits in this project's `.claude` folder for the session; the pages do not say whether it
   covers a sub-agent's writes, so the defaults above do not rely on it), or put the plan root outside the `.claude`
   folder with `new --root` and keep it git-ignored; then every agent writes there directly and nothing moves.

## Parallel cap

At most 3 sub-agents run in parallel by default. This is the skill's policy, not a platform limit: current Claude Code
allows many more concurrently. Three keeps the coordinator able to read summaries, answer, merge and audit without
falling behind, and bounds token spend. Raise it only when the work is truly independent and each agent returns a short
summary, and say so in the log.

- Launch independent agents in one message so they run concurrently; wait for all before the next batch.
- Do not start a writer for a group whose Needs or contracts are still in flux.
- Resuming an agent is not a new agent but still adds load: count it.

## Models by role

Sub-agents run on a model alias, never a full model id. Use `sonnet` for research notes, group writing, lane
implementation, summaries, reviews, pre-mortems and dry runs, and `haiku` for mechanical sweeps: inventories, link and
path checks, copying tables, formatting. Never use `opus` or `fable`. When a stronger judgement is needed (a contested
design call, a review you doubt), consult the advisor when the session has one, or ask the owner; do not spawn a
stronger sub-agent. Pass the alias in the Agent tool's `model` parameter, and put it in a plan's rules only as the
alias.

## Audit after every run

Sub-agents with shell access can commit, push, stash or switch branches unasked, even when the brief forbids it. After
every sub-agent turn that had shell access, before trusting its result:

1. `git status --short` in the checkout it worked in: only the files its boundary allows may be changed or new.
2. `git log --oneline <base>..HEAD` on its branch: no commit unless the brief asked for one.
3. `git branch -vv` and the remote-tracking state: nothing pushed, no stray branch or stash.

If it committed unasked, inspect the commit; keep it only when it is exactly the task's change with a message that
follows the project's style, and ask the owner before rewriting history. Record the finding in the log. Put "no git
mutations" in every brief anyway: it prevents most cases, and the audit catches the rest.

## What sub-agents cannot do

- **Ask the user.** AskUserQuestion is removed from every sub-agent, even when listed in its tools. A brief tells the
  agent to write unanswered questions into its output file; the coordinator batches them.
- **Spawn further agents.** The platform allows limited nesting (three layers by default, adjustable by environment),
  but plan briefs forbid it: one coordinator keeps the cap, the audit and the cost countable.
- **Inherit your conversation.** A fresh sub-agent knows only its brief (a fork inherits the whole conversation and
  should be avoided for plan authoring: it carries the coordinator's context cost into every helper).
- **Prompt in the background.** Background agents surface permission prompts in the main session; a brief should not
  depend on a tool the project has not allowed.

## Brief templates

The skill ships one brief per role under `assets/templates/briefs/`: research (a topic and a research note), writer
(group outlines to group files), reviewer (read-only review with capped findings), premortem (Risk and Rollback text for
the coordinator to apply), and lane-brief (copied into the plan for the agents that run tasks). Fill the placeholders,
add the exact paths, and send the result as the sub-agent's prompt.

## Orchestration performance notes

- **Agents cost tokens.** Anthropic measured agents at roughly four times the tokens of a chat, and multi-agent systems
  at roughly fifteen times. Spawn for breadth and independence, not for tasks two file reads can answer.
- **Scale effort to the task.** A one-fact lookup needs one agent and a few tool calls; reserve fan-out for topics that
  decide the design.
- **Pass references, not copies.** Outputs go to files and the coordinator passes paths onward; copying large outputs
  through the coordinator's context wastes the window and loses detail.
- **Summaries of 1,000 to 2,000 tokens are typical;** the 30-line cap here is deliberately tighter.
- **Persist the plan early.** Write the outline and decisions to disk before the context grows long.

## Sources

- https://code.claude.com/docs/en/permission-modes
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/tools-reference
- https://www.anthropic.com/engineering/multi-agent-research-system
- https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
