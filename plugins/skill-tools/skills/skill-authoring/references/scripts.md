# Scripts

When a skill ships scripts: choosing the language (any language, and several in one skill), the rules every script
follows whatever its language, how each runtime is kept apart from the host project, the scaffolder's language options,
the exact-match `allowed-tools` rule, line endings and exit codes.

Applies to: Claude Code 2.1+ skills (Agent Skills specification); scripts in any language. Examples checked with Python
3.10+, bash 5, Node.js 22.18+, PowerShell 7.6, .NET SDK 10, Go 1.22 and cargo 1.100

## Contents

- [When a script is worth it](#when-a-script-is-worth-it)
- [Choosing a language](#choosing-a-language)
- [Several languages in one skill](#several-languages-in-one-skill)
- [Common conventions](#common-conventions)
- [Isolation from the host project](#isolation-from-the-host-project)
- [Per-language examples](#per-language-examples)
- [Python scripts](#python-scripts)
- [C# file-based apps](#c-file-based-apps)
- [C# isolation files](#c-isolation-files)
- [Scaffolding script languages](#scaffolding-script-languages)
- [Invocation and allowed-tools](#invocation-and-allowed-tools)
- [CRLF, shebangs and BOM](#crlf-shebangs-and-bom)
- [Exit codes](#exit-codes)
- [Testing a script](#testing-a-script)
- [Sources](#sources)

## When a script is worth it

Write a script when Claude would otherwise reinvent the same logic on every run (parsing a format, validating output,
building a chart), when an operation is fragile and must follow an exact sequence, or when a validate, fix, repeat loop needs a
checker with clear errors. If transcripts of test runs show the agent writing a similar helper each time, bundle it. Start
with instructions; add a script only when a step needs code. Never put an API key, password or other credential in a script
or anywhere in the skill: everyone the skill is shared with receives its files; use a connector instead.

## Choosing a language

No language is the house default. The author (or the user they build the skill for) picks it per script:

- Prefer the runtime the skill's users already have for the task: a Node.js skill ships Node.js scripts, a .NET skill
  C# file-based apps, a Rust skill bash around `cargo`. Every extra runtime is one more install the user must make.
- Otherwise pick a general-purpose interpreter that runs where the skill runs (Python, Node.js, PowerShell), or a shell
  script for a short command sequence with little logic. Check claude.ai or CI images too when the skill is used there.
- Use only the language's standard library or built-ins; a package means a lock file, an install step and the host's
  package configuration (see [isolation](#isolation-from-the-host-project)).
- Choose a runtime whose single-file run command passes the script's exit code through. `go run` does not (see the
  [examples](#per-language-examples)), and single-file Rust needs nightly cargo.
- State each runtime and minimum version in the SKILL.md Requirements and in `compatibility`.

## Several languages in one skill

One skill may bundle scripts in more than one language, for example a bash wrapper that calls a TypeScript parser.

- Give each script its own `allowed-tools` rule with its own interpreter, written exactly as in the body.
- List every runtime in Requirements and `compatibility`; a user without one of them should know which script fails.
- Keep each script self-contained; a call from one script to another goes through the interpreter with an absolute path
  built from the script's own location, never through the current directory.
- Apply each language's isolation rules; the scripts folder can need a file for one runtime (C#'s `global.json`) that is
  harmless to the others.
- Keep the same header shape, output format and exit codes across languages, so the SKILL.md instructions read the same.

## Common conventions

These hold for every language:

- Small and deterministic; one job per script; no network unless the skill's purpose needs it, and then say so in the
  header and in Requirements.
- A header comment (or docstring) in the first 60 lines with the script's name, purpose, `Usage:`, options and exit codes
  (0 ok, 1 findings, 64 usage). Lint checks for a `Usage:` line and the words "exit codes" in any comment style
  (`script-header`); the codes the script really returns are a review item.
- Self-contained or with documented dependencies; helpful error messages that say what to change (an error that lists the
  valid choices lets Claude self-correct); handle edge cases instead of crashing.
- Print findings as `LEVEL code path:line: message`-style lines plus a summary, or as JSON behind a flag, so the output is
  easy to act on and to parse.
- Read text with universal newlines and write files back with the line ending they had (or LF for new files).
- Deterministic output order; no timestamps in output that a test would compare.
- No secrets: never read credentials from the skill folder, and do not print environment variables.

## Isolation from the host project

The current directory is the user's project, and many runtimes read settings from it, from its parent folders, from the
environment or from the user's profile. A script must behave the same in every project. For each runtime check:

- Configuration files found by walking up from the current directory or from the script's folder (`package.json`,
  `go.mod`, `global.json`, `Directory.Build.props`, `.editorconfig`), and add an isolation file to `scripts/` where the
  runtime supports one.
- Environment variables that inject code or flags (`PYTHON*`, `BASH_ENV`, `NODE_OPTIONS`, `GOFLAGS`), and use the
  runtime's isolation flag where one exists.
- Startup or profile scripts (PowerShell profiles), and the flag that skips them.
- Package folders a bare import resolves from (a host `node_modules`, a user site-packages): use built-ins only.

## Per-language examples

Examples, not a closed list: any language works when its scripts follow the conventions above. Each row was checked
against the official documentation in Sources and by running a script.

| Language | Run as | Isolation | Notes |
|---|---|---|---|
| Bash | `bash <script>` | A non-interactive bash first runs the file named by `BASH_ENV`; it reads no `~/.bashrc` or profile | `set -euo pipefail`; POSIX tools only; no native Windows support |
| C# (.NET 10 file-based app) | `dotnet run --file <script> -- <args>` | Inherits `Directory.Build.*`, `Directory.Packages.props`, `nuget.config` and `global.json` from its folder and every parent; ship the [isolation files](#c-isolation-files) | See [C# file-based apps](#c-file-based-apps) |
| Go | `go run <script>` | The main module and `go.work` come from the current directory: a host `go.mod` whose `go` line is newer than the toolchain downloads that toolchain (`GOTOOLCHAIN=auto`) or fails (`local`); `GOFLAGS` applies. `go -C <scripts-dir> run <file>` with its own `go.mod` there avoids the host module but needs absolute arguments | The exit status of `go run` is not the program's: a non-zero exit is reported as `exit status N` and `go run` exits 1; build the binary when 64 must reach the caller |
| Node.js (JavaScript) | `node <script>.mjs` | The nearest `package.json` `type` decides whether a `.js` file is ESM or CommonJS; `.mjs` is always ESM. Bare imports resolve from `node_modules` folders above the script; import only `node:` built-ins | `process.exitCode = 64` sets the exit code |
| Node.js (TypeScript) | `node <script>.mts` | As for JavaScript; `.mts` is always ESM, a `.ts` file follows `package.json` `type` | Type stripping is on by default from Node.js 22.18 and 23.6; erasable syntax only; `tsconfig.json` is ignored |
| PowerShell 7 | `pwsh -NoProfile -NonInteractive -File <script> <args>` | `-NoProfile` skips the profile scripts; `-NonInteractive` turns prompts into errors | `-File` must be the last `pwsh` parameter; on Windows it runs only `.ps1` files; `exit 64` sets the process exit code |
| Python | `python3 -I <script>` | `-I` keeps the script's folder off `sys.path` and ignores `PYTHON*` variables and the user site-packages | See [Python scripts](#python-scripts) |
| Rust | not stated as a stable single-file runner | `cargo -Zscript <file>.rs` is still an unstable, nightly-only feature | Ship a shell or other script around `cargo`, or a small crate built in a temporary folder |
| Any other language | its interpreter, then the script path | Find the configuration, environment and package lookups the runtime does from the current directory | Scaffold it with a `NAME:EXT:COMMENT:RUN` spec or a profiles file |

## Python scripts

- Python 3.10+ standard library only; one self-contained file. Run with `python3 -I`: isolated mode implies `-E`, `-P` and
  `-s`, so Python does not put the script's folder on `sys.path`, ignores every `PYTHON*` environment variable and skips the
  user site-packages. A sibling module would not import, which is why each script is a single file.
- Four-space indent, type hints where they help, `from __future__ import annotations`, a `main(argv) -> int` that returns the
  exit code and `sys.exit(main(sys.argv[1:]))` under `__main__`.
- `argparse` exits with 2 on bad arguments; override `error()` to print the usage and exit 64.

## C# file-based apps

- Run with `dotnet run --file <path> -- <args>`; arguments for the script go after `--`. The `--file` form matters: without
  it, a project file in the current directory wins and the `.cs` path is passed to that project as an argument.
- Needs the .NET 10 SDK or later. File-based apps enable Native AOT publishing by default; the house style turns it off with
  `#:property PublishAot=false`, because a skill script is run, never published.
- Directives (`#:property`, `#:package`, `#:project`, `#:sdk`) go at the top; `#:package Name@Version` needs a version unless
  central package management supplies one. Prefer no packages.
- House style: a header comment with Usage and exit codes, then `#:property PublishAot=false`, a top-level
  `return Tool.Run(args);`, then a `static class` with the logic; tabs for indentation.
- If the current directory's `global.json` pins an SDK below 10, run from the skill's `scripts` folder with absolute paths.
- Builds are cached per file; two concurrent runs of the same file contend over the build output, so build once, then run
  with `--no-build`.
- Do not place a file-based app inside a project's folder tree: the project's `Directory.Build.*` files and `global.json`
  would apply.

## C# isolation files

A file-based app inherits MSBuild and NuGet settings from the same folder and every parent folder: `Directory.Build.props`,
`Directory.Build.targets`, `Directory.Packages.props`, `nuget.config` and `global.json`. Inside a repository, the host's settings
(analyzers, warnings as errors, central package versions, an SDK pin) would silently apply to the skill's scripts. So a skill
with C# scripts carries, in its `scripts/` folder:

| File | Content | Purpose |
|---|---|---|
| `global.json` | SDK `10.0.100`, `rollForward` `latestMajor`, `allowPrerelease` `false` | Pins a known SDK instead of the host's pin |
| `.editorconfig` | `root = true`, UTF-8, tabs | Stops the editorconfig cascade at the scripts folder |
| `Directory.Build.props` | empty `<Project>` | MSBuild stops at the nearest file, so the host's props never apply |
| `Directory.Build.targets` | empty `<Project>` | Same, for targets |
| `Directory.Packages.props` | empty `<Project>` | Keeps the host's central package versions out |

The isolation set does not cover `nuget.config`: package sources from the host still apply, which is one more reason to
use no packages. Templates for all five live in `assets/templates/scripts/isolation/csharp/`; the C# profile copies them
when the scaffolder's `--lang` includes `csharp`.

## Scaffolding script languages

The scaffolder writes one starter script per chosen language from the generic `assets/templates/scripts/script.template`:
a header in the language's comment syntax (purpose, Requires, `Usage:`, output, exit codes), then the profile's body.

- `--lang` repeats and takes comma lists: `--lang python --lang bash` equals `--lang python,bash`. Names and aliases come
  from the built-in profiles; `--list-langs` prints them (bash, csharp, javascript, powershell, python, typescript).
- Any other language: one spec per `--lang`, `NAME:EXT:COMMENT:RUN`, such as `perl:pl:#:perl` or
  `lua:lua:--:lua {script}`. EXT has no dot and may be empty; COMMENT is the line-comment prefix and cannot hold a colon;
  RUN is the command before the script's arguments, `{script}` marks the script path and is appended when absent. Text
  after `{script}` (C#'s `--`) goes between the path and the arguments. A spec's starter has the header and a TODO body.
- `--profiles FILE` adds profiles from a JSON file with the schema of `assets/script-languages.json` (`extension`,
  `comment`, `run`; optional `aliases`, `requires`, `shebang`, `header`, `body`, `files`, `notes`); a profile there
  replaces a built-in of the same name, and its `files` paths are relative to that file. Use it for a language you
  scaffold often, or to give a spec language a runnable body.
- No `--lang`, or `--lang none`, writes no script; `none` cannot be combined with a language.
- Files are `scripts/check.<ext>`, or `check-<language>.<ext>` when two languages share an extension. Each language adds
  one `allowed-tools` rule, one Scripts row and command, its runtime to `compatibility`, and its extra files (C# isolation).
- A run command names the interpreter before `{script}` and may not contain parentheses, which would break the
  `Bash(...)` rule.

## Invocation and allowed-tools

- Invoke every script through the skill-directory variable, never a relative path: the current directory is the user's
  project, not the skill folder.
- Name the interpreter in the command (`bash`, `node`, `pwsh -File`, `python3 -I`, `dotnet run --file`), so neither the
  shebang nor the execute bit matters.
- Write the command in `SKILL.md` exactly as the matching `allowed-tools` rule: `Bash(...)` rules containing the variable match
  the exact command the body tells Claude to run, so a different flag order, interpreter or path form triggers a permission
  prompt. One rule per script, in any language.
- References describe flags and behavior only; the variable is substituted in `SKILL.md` and in `allowed-tools`, nowhere else.
- When testing non-interactively, allow the script on the command line with an absolute path in the rule; a wildcard before
  the path would approve more than intended.

## CRLF, shebangs and BOM

- A CRLF checkout (a `.gitattributes` rule, or a Windows `core.autocrlf`) puts a carriage return after the shebang, so
  running `./x.py` or `./x.sh` fails with a missing interpreter. Invoking through the interpreter avoids executing the
  shebang; bash itself still trips over CRLF inside a script, so keep `.sh` files LF in `.gitattributes`.
- The .NET documentation requires LF line endings and no BOM when a C# file carries a shebang.
- Frontmatter in `SKILL.md` and rules files with CRLF line endings was ignored by Claude Code before 2.1.333; keep LF in
  new skills.
- Read files with a BOM-tolerant decoder and universal newlines.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success, nothing to report |
| 1 | findings (lint errors, a missing file) or a refused action |
| 64 | usage error: bad option, invalid argument, missing folder |

State the codes in the header and in the Scripts section of `SKILL.md`. Argument parsers often exit 2 on bad usage by
default (Python's `argparse`); override that. Check that the runner passes the code through (`go run` reports it as 1).

## Testing a script

- Run it against a known-good input and a known-bad one, and with no arguments; assert all three exit codes.
- Run it with a stripped environment and from another working directory to prove it does not rely on either.
- Run it from a folder that holds conflicting host settings for its runtime: a `package.json` with another `type`, a
  `go.mod` with a newer `go` line, a `global.json` pin below the needed SDK, a `PYTHONPATH`.
- For a skill with several languages, run each script with the exact command from `SKILL.md`.

## Sources

- https://docs.python.org/3/using/cmdline.html
- https://learn.microsoft.com/en-us/dotnet/core/sdk/file-based-apps
- https://www.gnu.org/software/bash/manual/html_node/Bash-Startup-Files.html
- https://nodejs.org/api/packages.html
- https://nodejs.org/api/esm.html
- https://nodejs.org/api/typescript.html
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_pwsh
- https://pkg.go.dev/cmd/go
- https://go.dev/doc/toolchain
- https://doc.rust-lang.org/cargo/reference/unstable.html
- https://code.claude.com/docs/en/skills
- https://claude.com/docs/skills/how-to.md
- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices

Verified against Claude Code 2.1.335 on 2026-12-03.
