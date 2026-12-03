# Decision guides

How to choose between the options a skill author meets: scope, layout, script languages, activation, and distribution.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [One skill or several](#one-skill-or-several)
- [References flat or in subfolders](#references-flat-or-in-subfolders)
- [Script language](#script-language)
- [One language or several](#one-language-or-several)
- [When a script is worth it](#when-a-script-is-worth-it)
- [paths or no paths](#paths-or-no-paths)
- [Inline or context fork](#inline-or-context-fork)
- [Model invocation and visibility](#model-invocation-and-visibility)
- [Research inline or through sub-agents](#research-inline-or-through-sub-agents)
- [Where to distribute](#where-to-distribute)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default: take it unless a later
row's "Choose when" holds and its "Avoid when" does not.

## One skill or several

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One focused skill | The requests form one coherent unit of work and share vocabulary | One task would always need two skills loaded together | [skill-anatomy.md](skill-anatomy.md#progressive-disclosure) |
| Several focused skills | The domains are separable and their requests are distinguishable by the user's words | The split forces cross-skill hand-offs on every task, or the descriptions overlap | [evals.md](evals.md#near-miss-design) |
| Fold into an existing skill | The new content answers the same prompts as a sibling and would need its near misses rewritten | The sibling is already near 220 lines or covers a different tool | [skill-md-body.md](skill-md-body.md#length-budget) |
| Project instructions instead | The rule applies to every conversation in one repository | The rule is domain knowledge needed only for some tasks | [skill-anatomy.md](skill-anatomy.md#when-a-skill-is-the-wrong-tool) |

## References flat or in subfolders

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Flat `references/` | Up to about a dozen files, one routing table | Files cluster into areas that a task touches separately | [reference-files.md](reference-files.md#flat-or-subfolders) |
| Category subfolders | More than a dozen files, or areas such as syntax, pages and components | The depth turns into chains of references that point to references | [skill-md-body.md](skill-md-body.md#routing-table) |

## Script language

No language is preferred; the default is whichever runtime the skill's users already have. Ask the user when the request
does not say. Python, C#, Node.js and the rest below are examples, not a ranking.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| The runtime the skill's users already have for the task | Default: the skill belongs to an ecosystem (Node.js scripts in a Node.js skill, C# in a .NET skill, bash around `cargo` in a Rust skill), so nothing new is installed | That runtime is missing where the skill runs (a claude.ai sandbox, a CI image) | [scripts.md](scripts.md#choosing-a-language) |
| A general-purpose interpreter (Python, Node.js, PowerShell, Ruby, Perl) | The skill belongs to no ecosystem and the logic parses formats or needs data structures | The skill's users cannot be expected to have it installed | [scripts.md](scripts.md#per-language-examples) |
| A shell script (bash or POSIX sh) | A short command sequence with little logic, on Linux and macOS | It needs heavy quoting, structured data or native Windows support | [scripts.md](scripts.md#per-language-examples) |
| A compiled language run from one file (C# file-based app, `go run`) | The users have the SDK and the script inspects that ecosystem's artifacts | Start-up time matters on every call, the host's build settings cannot be isolated, or the runner hides the exit code (`go run`) | [scripts.md](scripts.md#per-language-examples) |
| A language without a built-in profile (scaffolded with a `NAME:EXT:COMMENT:RUN` spec or a profiles file) | The team's runtime is not in `--list-langs` | A built-in profile or one of its aliases (`node`, `pwsh`, `sh`) already covers it | [scripts.md](scripts.md#scaffolding-script-languages) |
| No script | A sentence of instruction gets the right result | The agent keeps reinventing the same helper | [scripts.md](scripts.md#when-a-script-is-worth-it) |

## One language or several

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One language for all scripts | Default: one runtime covers every job, so the user installs one thing | One job needs another ecosystem's tool or library | [scripts.md](scripts.md#several-languages-in-one-skill) |
| Several languages in one skill | Each script's job fits a different runtime (a bash wrapper plus a TypeScript parser) and the users have both | One language would do; every extra runtime is another install and another set of isolation rules | [scripts.md](scripts.md#several-languages-in-one-skill) |

## When a script is worth it

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Instructions only | The task tolerates variation and the model already knows the technique | The same wrong approach recurs in test runs | [skill-md-body.md](skill-md-body.md#writing-style) |
| Bundled script | The agent reinvents the same logic per run, the sequence is fragile, or a validate loop needs clear errors | The script would be larger than the instruction it replaces, or it needs credentials | [scripts.md](scripts.md#when-a-script-is-worth-it) |

## paths or no paths

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| No `paths` | Default; the first trigger touches no existing file (creating a skill or plan), or the skill spans many file types | You want the skill offered only around files of one kind and the skill is Claude-Code-only | [frontmatter-and-description.md](frontmatter-and-description.md#fields) |
| `paths` with extension globs | The skill is about one file kind and a matching file exists when the task starts | Targets are created by the task itself; the upload target is claude.ai (the key is rejected there) | [pitfalls.md](pitfalls.md#frontmatter-and-description) |

## Inline or context fork

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Inline (default) | The skill guides the main conversation and needs its history | The skill's work produces bulky output the main thread should not carry | [skill-anatomy.md](skill-anatomy.md#lifecycle) |
| `context: fork` with an `agent` type | The skill is a self-contained task that runs well in a subagent and returns a summary | The task depends on earlier conversation, or the skill is reference knowledge rather than a task | [frontmatter-and-description.md](frontmatter-and-description.md#fields) |

## Model invocation and visibility

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Default (model and user can invoke) | Claude should pick the skill when a request matches | The skill has side effects the user wants to trigger deliberately | [frontmatter-and-description.md](frontmatter-and-description.md#trigger-design) |
| `disable-model-invocation: true` | The skill performs an action (a deploy, a commit) that must be manual, or it triggers too often | You rely on Claude loading it; this also blocks subagent preloading | [frontmatter-and-description.md](frontmatter-and-description.md#fields) |
| `user-invocable: false` | The skill is background knowledge Claude should apply but users should not run | The user needs `/name` to start it | [frontmatter-and-description.md](frontmatter-and-description.md#fields) |

## Research inline or through sub-agents

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Sub-agents, one per topic, on `sonnet` | Several official pages must be read for references; the main agent needs only summaries with numbers and URLs | The question is one page or a single known fact | [portability-and-maintenance.md](portability-and-maintenance.md#re-verification-cadence) |
| Inline fetch | One page answers the question | Reading the page would flood the main context | [reference-files.md](reference-files.md#sources-section) |

## Where to distribute

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Project `.claude/skills/` committed | The skill serves one repository's team | The skill must reach other repositories unchanged | [skill-anatomy.md](skill-anatomy.md#where-skills-live) |
| Personal `~/.claude/skills/` | The skill is yours across projects | Others need it too | [skill-anatomy.md](skill-anatomy.md#where-skills-live) |
| Plugin | Several skills, hooks or agents ship together, or you want a namespace | A single local skill is enough | [portability-and-maintenance.md](portability-and-maintenance.md#packaging) |
| Zip for claude.ai or the API | Users upload skills outside Claude Code | The skill uses Claude-Code-only keys you cannot drop | [portability-and-maintenance.md](portability-and-maintenance.md#packaging) |

## Sources

- https://agentskills.io/skill-creation/best-practices
- https://code.claude.com/docs/en/skills
- https://claude.com/docs/skills/how-to.md
- https://learn.microsoft.com/en-us/dotnet/core/sdk/file-based-apps
- https://pkg.go.dev/cmd/go

Verified against Claude Code 2.1.335 on 2026-12-03.
