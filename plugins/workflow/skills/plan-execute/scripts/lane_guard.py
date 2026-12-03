"""lane_guard.py - a PreToolUse hook that stops lane agents from changing git state.

A lane agent implements one task and reports; only the coordinator commits, rebases, merges or deletes. This hook
enforces that for the Bash tool: it reads the hook input (JSON) from stdin and blocks a git command that mutates
history, refs, the index, config or worktrees. A lane worktree is any path with the segments `.claude`, `worktrees`,
`<lane>` in a row, which is where plan-execute cuts its lanes.

Usage:
    python3 -I lane_guard.py [--any-caller] [--lanes-only] < hook-input.json
    python3 -I lane_guard.py --selftest

Who is blocked: by default only a caller whose hook input carries an `agent_id`, which Claude Code documents for hooks
that fire inside a sub-agent or an in-process teammate. For a session started with `--agent` the documentation names
only `agent_type`, so such a session is not seen as an agent: use `--any-caller` for it. The coordinator (no
`agent_id`) rebases and removes lane worktrees itself and is never blocked, unless `--any-caller` is given. Pass
`--any-caller` to block every caller, for example when the hook is attached to a lane sub-agent definition.

Where it blocks: a blocked caller may not mutate git in ANY repository path, the main checkout included. Pass
`--lanes-only` to restore the narrow behaviour: block only when the target is a lane worktree.

Blocked: commit, push, reset, rebase, merge, checkout, switch, add, mv, rm, restore, cherry-pick, revert, pull, am,
clean, bisect, filter-branch, filter-repo, update-ref, update-index, read-tree, commit-tree, fast-import, replace,
prune, and the write forms of stash, tag, branch, worktree, config, symbolic-ref, reflog (expire, delete),
submodule, notes, apply (--index, --cached, --3way), sparse-checkout and gc (--prune). Read forms pass (status,
diff, log, show, ls-files, grep, listings, config --get, config <key>, stash list, branch --list, tag -l and -n).
The command text is split on shell operators; nested `bash -c` strings (also `-lc`, `-xc`, `-ec`), `eval`, `$(...)`,
backticks, here-document bodies fed to a shell, `xargs`, `find -exec`, `sudo`, `env` (`-C`, `-S`) and `-c alias.x=...`
are looked into. In `--lanes-only` mode `cd <dir>`, `git -C <dir>`, `--git-dir`, `--work-tree`, `env -C` and the
GIT_DIR and GIT_WORK_TREE variables decide the target; variables set earlier in the same command (`WT=<dir>;`,
`export GIT_DIR=<dir>`) are expanded and carried into later commands. Here-document bodies written to a file are not
commands and pass. A guard on command text is a safety net, not a sandbox: keep the audit of git status and git log
after every sub-agent turn. Not covered: aliases defined in git config files, GIT_CONFIG_* variables, a program name
built at run time, a script file that runs git, and non-mutating-looking commands that change a remote (fetch, remote).

Exit codes (Claude Code hook protocol, not the 0/1/64 findings convention):
    0   no objection (any tool other than Bash, any command that is not a blocked git mutation); silence is not
        approval, so Claude Code's normal permission rules still decide whether the call runs
    2   block the call; the reason is written to stderr and shown to the agent
    1   the hook input could not be read, or --selftest failed; non-blocking for the hook protocol (a notice shows)
    64  usage error (unknown option)
"""

import json
import os
import re
import shlex
import subprocess
import sys

DOT_CLAUDE = ".claude"
WORKTREES = "worktrees"

ALWAYS_BLOCKED = frozenset({
    "commit", "push", "reset", "rebase", "merge", "checkout", "switch", "add", "mv", "rm", "restore", "cherry-pick",
    "revert", "pull", "am", "clean", "update-ref", "update-index", "read-tree", "commit-tree", "fast-import", "replace",
    "bisect", "filter-branch", "filter-repo", "prune",
})
READ_ONLY = frozenset({
    "status", "diff", "log", "show", "ls-files", "grep", "blame", "rev-parse", "describe", "shortlog", "cat-file",
    "ls-tree", "rev-list", "show-ref", "for-each-ref", "diff-tree", "diff-index", "diff-files", "merge-base",
    "name-rev", "whatchanged", "ls-remote", "fetch", "version", "help", "var", "check-ignore", "check-attr", "cherry",
    "count-objects", "range-diff", "archive", "format-patch", "remote",
})
GIT_OPTIONS_WITH_VALUE = frozenset({"-C", "--git-dir", "--work-tree", "--namespace", "--super-prefix"})
WRAPPER_VALUE_OPTIONS = {
    "env": frozenset({"-C", "--chdir", "-u", "--unset", "-S", "--split-string", "-a", "--argv0"}),
    "sudo": frozenset({"-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt", "-C", "--close-from", "-D",
                       "--chdir", "-r", "--role", "-t", "--type", "-T", "--command-timeout", "-U", "--other-user"}),
    "timeout": frozenset({"-s", "--signal", "-k", "--kill-after"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "stdbuf": frozenset({"-i", "-o", "-e", "--input", "--output", "--error"}),
    "time": frozenset({"-f", "--format", "-o", "--output"}),
    "exec": frozenset({"-a"}),
    "xargs": frozenset({"-a", "--arg-file", "-d", "--delimiter", "-E", "-I", "-L", "-n", "-P", "-s", "--max-args",
                        "--max-procs", "--max-lines", "--max-chars", "--process-slot-var"}),
    "command": frozenset(),
    "nohup": frozenset(),
}
WRAPPERS = frozenset(WRAPPER_VALUE_OPTIONS)
CHDIR_OPTIONS = {"env": frozenset({"-C", "--chdir"}), "sudo": frozenset({"-D", "--chdir"})}
SPLIT_STRING_OPTIONS = frozenset({"-S", "--split-string"})
FIND_EXEC = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
SHELL_VALUE_OPTIONS = frozenset({"-o", "+o", "-O", "+O", "--rcfile", "--init-file"})
SEPARATOR = re.compile(r"^[;&|()<>\n]+$")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
SUBSTITUTION = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(?:'([^']*)'|\"([^\"]*)\"|(\\?)([A-Za-z_][A-Za-z0-9_]*))")
DECLARERS = frozenset({"export", "declare", "local", "readonly", "typeset"})

TAG_CHANGING_SHORT = frozenset("dasufmFe")
TAG_CHANGING_LONG = frozenset({"--delete", "--annotate", "--sign", "--local-user", "--force", "--message", "--file",
                               "--edit"})
TAG_LISTING_LONG = frozenset({"--list", "--verify", "--contains", "--points-at", "--merged", "--no-merged", "--sort",
                              "--format", "--column"})
BRANCH_CHANGING_SHORT = frozenset("dDmMcCfu")
BRANCH_CHANGING_LONG = frozenset({"--delete", "--move", "--copy", "--force", "--set-upstream-to", "--unset-upstream",
                                  "--edit-description"})
BRANCH_LISTING_LONG = frozenset({"--list", "--all", "--remotes", "--show-current", "--contains", "--merged",
                                 "--no-merged", "--points-at", "--format", "--sort", "--column"})
CONFIG_VALUE_OPTIONS = frozenset({"-f", "--file", "--blob", "--type", "--default", "--comment"})
CONFIG_WRITE_LONG = frozenset({"--unset", "--unset-all", "--add", "--replace-all", "--rename-section",
                               "--remove-section", "--edit"})
CONFIG_READ_LONG = frozenset({"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "--get-color",
                              "--get-colorbool"})
CONFIG_WRITE_WORDS = frozenset({"set", "unset", "edit", "rename-section", "remove-section"})
NOTES_WRITE_WORDS = frozenset({"add", "append", "copy", "edit", "merge", "remove", "prune"})


def lane_of(path: str, cwd: str) -> str | None:
    """Return the lane name when `path` (resolved against `cwd`) lies inside a lane worktree, else None."""
    if not path:
        return None
    full = os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))
    parts = [part for part in re.split(r"[\\/]+", full) if part]
    for index in range(len(parts) - 2):
        if parts[index] == DOT_CLAUDE and parts[index + 1] == WORKTREES:
            return parts[index + 2]
    return None


def tokenize(command: str) -> list[str]:
    """Split a command line into words and operator tokens (quotes respected); falls back to a crude split."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
        lexer.commenters = ""
        return list(lexer)
    except ValueError:
        return [part for part in re.split(r"(\s+|[;&|()<>\n])", command) if part and not part.isspace()]


def simple_commands(tokens: list[str]) -> list[list[str]]:
    """Group tokens into simple commands, splitting on shell operators."""
    commands: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if SEPARATOR.match(token):
            if current:
                commands.append(current)
            current = []
        else:
            current.append(token)
    if current:
        commands.append(current)
    return commands


def expand(word: str, variables: dict[str, str]) -> str:
    """Replace $NAME and ${NAME} with values set earlier in the command; unknown names are left as written."""
    return VARIABLE.sub(lambda match: variables.get(match.group(1) or match.group(2), match.group(0)), word)


def split_heredocs(command: str) -> tuple[str, list[str]]:
    """Drop here-document bodies from `command`; return the rest and the text of bodies the shell would run.

    A body fed to a shell (`bash <<EOF`) is a script; the substitutions inside an unquoted-delimiter body run too.
    A body written to a file is plain text. An unterminated here-document is left in place (fail closed).
    """
    lines = command.split("\n")
    kept: list[str] = []
    scripts: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        kept.append(line)
        index += 1
        feeds_shell = any(os.path.basename(word) in SHELLS for word in tokenize(line))
        for match in HEREDOC.finditer(line):
            strip_tabs = bool(match.group(1))
            delimiter = match.group(2) or match.group(3) or match.group(5)
            quoted = match.group(2) is not None or match.group(3) is not None or bool(match.group(4))
            body: list[str] = []
            closed = False
            probe = index
            while probe < len(lines):
                text = lines[probe].rstrip("\r")
                probe += 1
                if (text.lstrip("\t") if strip_tabs else text) == delimiter:
                    closed = True
                    break
                body.append(lines[probe - 1])
            if not closed:
                continue
            index = probe
            text = "\n".join(body)
            if feeds_shell:
                scripts.append(text)
            elif not quoted:
                scripts.extend(first or second for first, second in SUBSTITUTION.findall(text))
    return "\n".join(kept), scripts


def unquoted_substitutions(text: str) -> list[str]:
    """Return the command strings inside `$(...)` and backticks that the shell would run (single quotes skipped)."""
    kept: list[str] = []
    single = double = escaped = False
    for char in text:
        if escaped:
            escaped = False
            kept.append(" " if char in "`$" else char)
        elif char == "\\" and not single:
            escaped = True
            kept.append(char)
        elif char == "'" and not double:
            single = not single
            kept.append(" ")
        elif char == '"' and not single:
            double = not double
            kept.append(char)
        else:
            kept.append(" " if single else char)
    return [first or second for first, second in SUBSTITUTION.findall("".join(kept))]


def strip_wrappers(words: list[str], env: dict[str, str]) -> tuple[list[str], str]:
    """Drop leading VAR=value words and wrappers (env, sudo, xargs, ...); record assignments; return (words, chdir)."""
    words = list(words)
    chdir = ""
    while words:
        head = words[0]
        if ASSIGNMENT.match(head):
            name, _, value = head.partition("=")
            env[name] = value
            words.pop(0)
            continue
        wrapper = os.path.basename(head)
        if wrapper not in WRAPPERS:
            break
        words.pop(0)
        while words:
            word = words[0]
            if ASSIGNMENT.match(word):
                name, _, value = word.partition("=")
                env[name] = value
                words.pop(0)
            elif word == "--":
                words.pop(0)
                break
            elif word.startswith("-") and len(word) > 1:
                words.pop(0)
                name, equals, value = word.partition("=")
                if not equals and name in WRAPPER_VALUE_OPTIONS[wrapper]:
                    value = words.pop(0) if words else ""
                if name in CHDIR_OPTIONS.get(wrapper, ()) and value:
                    chdir = value
                if wrapper == "env" and name in SPLIT_STRING_OPTIONS and value:
                    try:
                        words[:0] = shlex.split(value)
                    except ValueError:
                        words[:0] = value.split()
            else:
                break
        if wrapper in {"timeout", "nice"} and words and re.match(r"^[0-9.]+[smhd]?$", words[0]):
            words.pop(0)
    return words, chdir


def shell_script(words: list[str]) -> str | None:
    """Return the command string of `bash -c`, `bash -lc`, `sh -ec` and the like, or None when there is none."""
    index = 1
    while index < len(words):
        word = words[index]
        if word in SHELL_VALUE_OPTIONS:
            index += 2
        elif re.fullmatch(r"-[A-Za-z]+", word):
            if "c" in word[1:]:
                return words[index + 1] if index + 1 < len(words) else None
            index += 1
        elif word.startswith(("--", "+")):
            index += 1
        else:
            return None
    return None


def split_options(args: list[str], value_options: frozenset[str] | set[str] = frozenset()
                  ) -> tuple[set[str], set[str], list[str]]:
    """Split `args` into (long options, short option letters, positionals); a value_options word swallows the next."""
    longs: set[str] = set()
    shorts: set[str] = set()
    positionals: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        index += 1
        if arg == "--":
            positionals.extend(args[index:])
            break
        if arg.startswith("--"):
            name, equals, _ = arg.partition("=")
            longs.add(name)
            if name in value_options and not equals:
                index += 1
        elif re.fullmatch(r"-[A-Za-z]+[0-9]*", arg):
            shorts.update(arg[1:].rstrip("0123456789"))
            if arg in value_options:
                index += 1
        else:
            positionals.append(arg)
    return longs, shorts, positionals


def tag_changes(args: list[str]) -> bool:
    """`git tag` creates, deletes or edits a tag; listing forms (-l, -n, -v, --contains, --sort ...) do not."""
    longs, shorts, positionals = split_options(args, {"--sort", "--format", "--column"})
    if shorts & TAG_CHANGING_SHORT or longs & TAG_CHANGING_LONG:
        return True
    listing = bool(shorts & set("lnv")) or bool(longs & TAG_LISTING_LONG)
    return bool(positionals) and not listing


def branch_changes(args: list[str]) -> bool:
    """`git branch` creates, deletes, moves, copies or edits a branch; listing forms do not."""
    longs, shorts, positionals = split_options(args, {"--sort", "--format", "--column"})
    if shorts & BRANCH_CHANGING_SHORT or longs & BRANCH_CHANGING_LONG:
        return True
    listing = bool(shorts & set("lar")) or bool(longs & BRANCH_LISTING_LONG)
    return bool(positionals) and not listing


def config_changes(args: list[str]) -> bool:
    """`git config` write forms: key and value, --unset, --add, --edit, `set`, `unset`; --get, --list, one key read."""
    longs, shorts, positionals = split_options(args, CONFIG_VALUE_OPTIONS)
    if longs & CONFIG_WRITE_LONG or "e" in shorts:
        return True
    if positionals and positionals[0] in CONFIG_WRITE_WORDS:
        return True
    if longs & CONFIG_READ_LONG or "l" in shorts or (positionals and positionals[0] in {"get", "list"}):
        return False
    return len(positionals) >= 2


def symbolic_ref_changes(args: list[str]) -> bool:
    """`git symbolic-ref` with a target (two words) or --delete; `symbolic-ref HEAD` only reads."""
    longs, shorts, positionals = split_options(args, {"-m"})
    return "--delete" in longs or "d" in shorts or len(positionals) >= 2


def first_word(args: list[str], value_options: frozenset[str] | set[str] = frozenset()) -> str:
    """The first non-option word of `args`, or an empty string."""
    positionals = split_options(args, value_options)[2]
    return positionals[0] if positionals else ""


CONDITIONAL = {
    "stash": lambda args: not args or args[0] not in {"list", "show"},
    "worktree": lambda args: not args or args[0] != "list",
    "tag": tag_changes,
    "branch": branch_changes,
    "config": config_changes,
    "symbolic-ref": symbolic_ref_changes,
    "reflog": lambda args: first_word(args) in {"expire", "delete"},
    "submodule": lambda args: first_word(args) not in {"", "status", "summary"},
    "notes": lambda args: first_word(args, {"--ref"}) in NOTES_WRITE_WORDS,
    "apply": lambda args: any(arg in {"--index", "--cached", "--3way", "-3"} for arg in args),
    "sparse-checkout": lambda args: first_word(args) != "list",
    "gc": lambda args: any(arg.startswith("--prune") for arg in args),
}
KNOWN_SUBCOMMANDS = ALWAYS_BLOCKED | READ_ONLY | frozenset(CONDITIONAL)


def is_mutation(subcommand: str, args: list[str]) -> bool:
    """True when `git <subcommand> <args>` changes history, refs, the index, config, the tree or worktrees."""
    if subcommand in ALWAYS_BLOCKED:
        return True
    check = CONDITIONAL.get(subcommand)
    return bool(check and check(args))


def analyse_git(words: list[str], env: dict[str, str], cwd: str, lanes_only: bool, depth: int
                ) -> tuple[str, str] | None:
    """Analyse one `git ...` word list; return (lane or "", subcommand) when it must be blocked, else None."""
    effective = cwd
    git_dir = env.get("GIT_DIR", "")
    work_tree = env.get("GIT_WORK_TREE", "")
    aliases: dict[str, str | None] = {}
    index = 1
    while index < len(words):
        word = words[index]
        if word == "-C" and index + 1 < len(words):
            effective = os.path.normpath(os.path.join(effective, os.path.expanduser(words[index + 1])))
            index += 2
        elif word in {"-c", "--config-env"} and index + 1 < len(words):
            record_alias(aliases, words[index + 1], word == "--config-env")
            index += 2
        elif word.startswith("--config-env="):
            record_alias(aliases, word.split("=", 1)[1], True)
            index += 1
        elif word.startswith("-c") and len(word) > 2:
            record_alias(aliases, word[2:], False)
            index += 1
        elif word in GIT_OPTIONS_WITH_VALUE and index + 1 < len(words):
            if word == "--git-dir":
                git_dir = words[index + 1]
            elif word == "--work-tree":
                work_tree = words[index + 1]
            index += 2
        elif word.startswith("--git-dir="):
            git_dir = word.split("=", 1)[1]
            index += 1
        elif word.startswith("--work-tree="):
            work_tree = word.split("=", 1)[1]
            index += 1
        elif word.startswith("-"):
            index += 1
        else:
            break
    if index >= len(words):
        return None
    subcommand, args = words[index], words[index + 1:]
    mutating = False
    if subcommand in aliases:
        value = aliases[subcommand]
        if value and value.startswith("!"):
            return find_block(value[1:], effective, depth + 1, dict(env), lanes_only)
        try:
            parts = shlex.split(value) if value else []
        except ValueError:
            parts = []
        if parts:
            subcommand, args = parts[0], parts[1:] + args
        else:
            mutating = True
    mutating = mutating or is_mutation(subcommand, args) or (bool(aliases) and subcommand not in KNOWN_SUBCOMMANDS)
    if not mutating:
        return None
    candidates = [effective, git_dir, work_tree]
    if subcommand == "worktree":
        candidates += [arg for arg in args if not arg.startswith("-")]
    for candidate in candidates:
        lane = lane_of(candidate, effective)
        if lane:
            return lane, subcommand
    return None if lanes_only else ("", subcommand)


def record_alias(aliases: dict[str, str | None], setting: str, from_env: bool) -> None:
    """Remember an `alias.<name>=<value>` setting given with `git -c` (a value from the environment is unknown)."""
    name, _, value = setting.partition("=")
    if name.lower().startswith("alias."):
        aliases[name[len("alias."):]] = None if from_env or not value else value


def check_command(words: list[str], env: dict[str, str], cwd: str, known: dict[str, str], depth: int,
                  lanes_only: bool) -> tuple[str, str] | None:
    """Check one simple command whose leading wrappers and assignments are already removed."""
    head = os.path.basename(words[0])
    merged = {**known, **env}
    if head == "git":
        return analyse_git(words, merged, cwd, lanes_only, depth)
    if head in SHELLS:
        script = shell_script(words)
        return find_block(script, cwd, depth + 1, merged, lanes_only) if script else None
    if head == "eval" and len(words) > 1:
        return find_block(" ".join(words[1:]), cwd, depth + 1, merged, lanes_only)
    if head == "find":
        for position, word in enumerate(words):
            if word in FIND_EXEC and position + 1 < len(words):
                found = check_wrapped(words[position + 1:], cwd, known, depth, lanes_only)
                if found:
                    return found
    return None


def check_wrapped(words: list[str], cwd: str, known: dict[str, str], depth: int, lanes_only: bool
                  ) -> tuple[str, str] | None:
    """Strip wrappers from a command nested inside another (find -exec) and check it."""
    env: dict[str, str] = {}
    words, chdir = strip_wrappers(words, env)
    if not words:
        return None
    here = os.path.normpath(os.path.join(cwd, os.path.expanduser(chdir))) if chdir else cwd
    return check_command(words, env, here, known, depth, lanes_only)


def find_block(command: str, cwd: str, depth: int = 0, variables: dict[str, str] | None = None,
               lanes_only: bool = False) -> tuple[str, str] | None:
    """Return (lane or "", subcommand) for the first blocked git mutation in `command`, else None."""
    if depth > 3:
        return None
    command, scripts = split_heredocs(command)
    scripts = scripts + unquoted_substitutions(command)
    current = cwd
    known = dict(variables or {})
    for words in simple_commands(tokenize(command)):
        words = [expand(word, known) for word in words]
        env: dict[str, str] = {}
        words, chdir = strip_wrappers(words, env)
        if not words:
            known.update(env)
            continue
        here = os.path.normpath(os.path.join(current, os.path.expanduser(chdir))) if chdir else current
        head = os.path.basename(words[0])
        if head in DECLARERS:
            known.update({word.partition("=")[0]: word.partition("=")[2] for word in words[1:] if "=" in word})
        elif head in {"cd", "pushd"} and len(words) > 1 and "$" not in words[1] and words[1] != "-":
            current = os.path.normpath(os.path.join(current, os.path.expanduser(words[1])))
        else:
            found = check_command(words, env, here, known, depth, lanes_only)
            if found:
                return found
    for script in scripts:
        found = find_block(script, current, depth + 1, known, lanes_only)
        if found:
            return found
    return None


def decide(payload: object, any_caller: bool, lanes_only: bool = False) -> str | None:
    """Return the block reason for a hook payload, or None to allow the call."""
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return None
    if not any_caller and not payload.get("agent_id"):
        return None
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip():
        return None
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else os.getcwd()
    found = find_block(command, cwd, lanes_only=lanes_only)
    if not found:
        return None
    lane, subcommand = found
    place = f"in lane worktree '{lane}'" if lane else "for a lane agent, in any repository"
    return (f"lane_guard: `git {subcommand}` is blocked {place}. Lane agents never change git state: leave the "
            f"files edited, list the proposed commit in your report and return. The coordinator commits, rebases "
            f"and merges.")


def run_hook(any_caller: bool, lanes_only: bool) -> int:
    """Hook entry point: read the PreToolUse JSON from stdin and exit 0 (allow), 2 (block) or 1 (unreadable)."""
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError) as exc:
        print(f"lane_guard: cannot read the hook input: {exc}", file=sys.stderr)
        return 1
    reason = decide(payload, any_caller, lanes_only)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


def selftest() -> int:
    """Run built-in cases; print `selftest: N passed` and return 0, or list the failures and return 1."""
    root = os.path.join(os.sep, "srv", "repo")
    lane = os.path.join(root, DOT_CLAUDE, WORKTREES, "lane-a")
    other = os.path.join(root, DOT_CLAUDE, WORKTREES, "lane-b")
    sub = os.path.join(lane, "src")
    lane_git = os.path.join(lane, ".git")
    modes = {
        "agent": (True, False, False),    # (has agent_id, --any-caller, --lanes-only): the default for a sub-agent
        "lanes": (True, False, True),     # sub-agent with --lanes-only
        "coord": (False, False, False),   # the coordinator, no agent_id
        "any": (False, True, False),      # --any-caller
        "anylanes": (False, True, True),  # --any-caller --lanes-only
    }

    def payload(command: str, cwd: str, agent: bool = True, tool: str = "Bash") -> dict:
        data: dict = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": cwd,
                      "tool_input": {"command": command}}
        if agent:
            data["agent_id"] = "agent-1"
        return data

    def verdict(command: str, cwd: str, mode: str = "agent", tool: str = "Bash") -> str | None:
        agent, any_caller, lanes_only = modes[mode]
        return decide(payload(command, cwd, agent, tool), any_caller, lanes_only)

    heredoc_report = "cat > report.md <<'EOF'\nProposed: git commit -m x\nEOF"
    # (name, command, cwd[, mode]); mode defaults to a sub-agent with the default flags
    block = [
        ("commit in lane", "git commit -m x", lane),
        ("commit from a subfolder", "git commit -am x", sub),
        ("commit in the main checkout", "git commit -m x", root),
        ("-C into main from a lane", f"git -C {root} commit -m x", lane),
        ("-C into lane from main", f"git -C {lane} commit -m x", root),
        ("cd into lane then push", f"cd {lane} && git push origin x", root),
        ("relative -C from a sibling lane", "git -C ../lane-a reset --hard", other),
        ("compound command", "git status && git commit -m x", lane),
        ("newline separated", "git status\ngit rebase main", lane),
        ("env prefix", "FOO=1 git checkout -b x", lane),
        ("nested bash -c", 'bash -c "git stash"', lane),
        ("eval", "eval 'git merge x'", lane),
        ("subshell", f"(cd {lane}; git switch y)", root),
        ("command substitution", "echo $(git commit -m a)", lane),
        ("quoted command substitution", 'echo "$(git commit -m a)"', root),
        ("backtick substitution", "echo `git commit -m a`", root),
        ("worktree remove from main", f"git worktree remove {lane}", root),
        ("branch delete", "git branch -D x", lane),
        ("branch create", "git branch topic", lane),
        ("tag create", "git tag v1", lane),
        ("tag delete", "git tag -d v1", root),
        ("tag delete after a list flag", "git tag -l -d v1", root),
        ("stash save", "git stash", lane),
        ("git-dir option", f"git --git-dir={lane_git} commit -m x", root),
        ("GIT_WORK_TREE variable", f"GIT_WORK_TREE={lane} git add .", root),
        ("global options before subcommand", "git -c core.editor=true --no-pager commit", lane),
        ("variable then -C", f'WT={lane}; git -C "$WT" commit -m x', root),
        ("export then cd", f"export WT={lane} && cd \"$WT\" && git push", root),
        ("braced variable", f"W={lane}\ngit -C ${{W}}/src reset --hard", root),
        ("variable inside bash -c", f'WT={lane}; bash -c \'git -C "$WT" merge x\'', root),
        ("login shell flag cluster -lc", "bash -lc 'git commit -m x'", root),
        ("flag cluster -xc", "bash -xc 'git commit -m x'", root),
        ("flag cluster -ic", "bash -ic 'git commit -m x'", root),
        ("sh -ec", "sh -ec 'git commit -m x'", root),
        ("bash with -o before -c", "bash -o pipefail -c 'git commit -m x'", root),
        ("bash -c after other flags", "bash --norc -l -c 'git push'", root),
        ("export GIT_DIR then commit", f"export GIT_DIR={lane_git}; git commit -m x", root),
        ("GIT_DIR assignment then commit", f"GIT_DIR={lane_git}; git commit -m x", root),
        ("export GIT_WORK_TREE then add", f"export GIT_WORK_TREE={lane}\ngit add .", root),
        ("exported GIT_DIR into nested bash", f"export GIT_DIR={lane_git}; bash -c 'git commit -m x'", root,
         "lanes"),
        ("heredoc into a shell", "bash <<'EOF'\ngit commit -m x\nEOF", root),
        ("heredoc into a shell via pipe", "cat <<'EOF' | sh\ngit push\nEOF", root),
        ("unquoted heredoc substitution", "cat > r.md <<EOF\nrun $(git commit -m x)\nEOF", root),
        ("command after a heredoc", f"{heredoc_report}\ngit commit -m x", root),
        ("unterminated heredoc fails closed", "echo \"<<EOF\"\ngit commit -m x", root),
        ("xargs git", "echo a | xargs git commit -m", root),
        ("xargs with options", "git ls-files | xargs -n 1 -I{} git rm {}", root),
        ("find -exec git", "find . -name x -exec git add {} \\;", root),
        ("find -exec bash -c", "find . -exec bash -c 'git commit -m x' \\;", root),
        ("sudo git", "sudo git commit -m x", root),
        ("sudo with user", "sudo -u builder git commit -m x", root),
        ("env -C into lane", f"env -C {lane} git commit -m x", root, "lanes"),
        ("env -C into main", f"env -C {root} git commit -m x", lane),
        ("env -S string", "env -S 'git commit -m x'", root),
        ("env assignment before git", f"env GIT_DIR={lane_git} git commit -m x", root, "lanes"),
        ("command wrapper", "command git commit -m x", root),
        ("alias through -c", "git -c alias.ci=commit ci -m x", root),
        ("alias with options", "git -c 'alias.sv=commit -am' sv x", root),
        ("shell alias", "git -c 'alias.x=!git push' x", root),
        ("unknown subcommand with an alias set", "git -c alias.l=log frob", root),
        ("alias from the environment", "git --config-env=alias.ci=ALIAS_CI ci", root),
        ("config write", "git config user.name x", root),
        ("config global write", "git config --global alias.ci commit", root),
        ("config unset", "git config --unset user.name", root),
        ("config set subcommand", "git config set user.name x", root),
        ("config with a file value", "git config -f settings.ini a.b c", root),
        ("symbolic-ref write", "git symbolic-ref HEAD refs/heads/x", root),
        ("symbolic-ref delete", "git symbolic-ref -d HEAD", root),
        ("reflog expire", "git reflog expire --expire=now --all", root),
        ("reflog delete", "git reflog delete HEAD@{1}", root),
        ("submodule update", "git submodule update --init", root),
        ("submodule foreach", "git submodule foreach 'git clean -fd'", root),
        ("filter-branch", "git filter-branch --tree-filter x HEAD", root),
        ("notes add", "git notes add -m x", root),
        ("notes with ref", "git notes --ref=review remove HEAD", root),
        ("apply --index", "git apply --index change.diff", root),
        ("apply --cached", "git apply --cached change.diff", root),
        ("apply --3way", "git apply --3way change.diff", root),
        ("update-ref", "git update-ref -d refs/heads/x", root),
        ("read-tree", "git read-tree HEAD", root),
        ("commit-tree", "git commit-tree HEAD^{tree} -m x", root),
        ("sparse-checkout set", "git sparse-checkout set src", root),
        ("gc --prune", "git gc --prune=now", root),
        ("prune", "git prune", root),
        ("lanes-only still blocks a lane", "git commit -m x", lane, "lanes"),
        ("lanes-only blocks -C into a lane", f"git -C {lane} commit -m x", root, "lanes"),
        ("lanes-only blocks the variable form", f'WT={lane}; git -C "$WT" commit -m x', root, "lanes"),
        ("lanes-only blocks export GIT_DIR", f"export GIT_DIR={lane_git}; git commit -m x", root, "lanes"),
        ("any caller flag", "git rebase main", lane, "any"),
        ("any caller in the main checkout", "git commit -m x", root, "any"),
        ("any caller with lanes-only in a lane", "git commit -m x", lane, "anylanes"),
    ]
    allow = [
        ("status", "git status --short", lane),
        ("diff", "git diff --stat", lane),
        ("log with a quoted commit word", 'git log --grep="git commit" -5', lane),
        ("echo of a command", 'echo "git commit"', lane),
        ("single-quoted substitution text", "echo '$(git commit)'", lane),
        ("escaped backticks in a double-quoted report line", 'echo "use \\`git commit\\` later" >> r.md', lane),
        ("heredoc report body", heredoc_report, lane),
        ("heredoc report body with dash and tabs", "cat > r.md <<-EOF\n\tgit push\n\tEOF", lane),
        ("heredoc report body in a main checkout", heredoc_report, root),
        ("unquoted heredoc without substitutions", "cat > r.md <<EOF\nrun git commit later\nEOF", root),
        ("here-string", "grep x <<< 'git commit'", root),
        ("quoted separators in a message", 'git log --grep="a; git push"', lane),
        ("stash list", "git stash list", lane),
        ("branch listing", "git branch --list", lane),
        ("branch with no arguments", "git branch", lane),
        ("branch sort with a value", "git branch --sort=-committerdate", root),
        ("branch sort with a separate value", "git branch --sort -committerdate", root),
        ("branch sort for a pattern", "git branch --sort=refname --list 'track/*'", root),
        ("branch verbose all", "git branch -vv -a", root),
        ("tag listing", "git tag -l", lane),
        ("tag -n", "git tag -n", root),
        ("tag -n with a count", "git tag -n5 'v1*'", root),
        ("tag sorted", "git tag --sort=-v:refname", root),
        ("tag contains", "git tag --contains HEAD", root),
        ("worktree list", "git worktree list", lane),
        ("config --get", "git config --get user.name", root),
        ("config --list", "git config --list --show-origin", root),
        ("config one key", "git config user.name", root),
        ("config get subcommand", "git config get user.name", root),
        ("config list subcommand", "git config list", root),
        ("config with a type value", "git config --type=bool core.bare", root),
        ("config with a separate type value", "git config --type bool core.bare", root),
        ("symbolic-ref read", "git symbolic-ref --short HEAD", root),
        ("symbolic-ref plain", "git symbolic-ref HEAD", root),
        ("reflog", "git reflog", root),
        ("reflog show", "git reflog show -n 5 HEAD", root),
        ("submodule status", "git submodule status", root),
        ("submodule bare", "git submodule", root),
        ("notes list", "git notes list", root),
        ("notes show with a ref", "git notes --ref review show HEAD", root),
        ("apply --check", "git apply --check change.diff", root),
        ("apply --stat", "git apply --stat change.diff", root),
        ("sparse-checkout list", "git sparse-checkout list", root),
        ("gc without prune", "git gc --auto", root),
        ("bash -lc read-only", "bash -lc 'git status'", root),
        ("bash script file", "bash scripts/run.sh -c", root),
        ("xargs of a read-only command", "git ls-files | xargs grep -n x", root),
        ("find -exec of a read-only command", "find . -name x -exec grep -n y {} \\;", root),
        ("sudo of a non-git command", "sudo -u builder ls", root),
        ("alias to a read-only command", "git -c alias.l=log l -3", root),
        ("-c with a config key", "git -c core.pager=cat log -1", root),
        ("unknown variable", 'git -C "$UNSET" log', root),
        ("lanes-only: commit in the main checkout", "git commit -m x", root, "lanes"),
        ("lanes-only: -C into main", f"git -C {root} commit -m x", lane, "lanes"),
        ("lanes-only: variable naming the main checkout", f'WT={root}; git -C "$WT" commit -m x', lane, "lanes"),
        ("lanes-only: alias in the main checkout", "git -c alias.ci=commit ci", root, "lanes"),
        ("lanes-only: config write in the main checkout", "git config user.name x", root, "lanes"),
        ("lanes-only: env -C into main", f"env -C {root} git commit -m x", lane, "lanes"),
        ("coordinator rebasing a lane", f"git -C {lane} rebase main", root, "coord"),
        ("coordinator committing in a lane", "git commit -m x", lane, "coord"),
        ("coordinator committing in main", "git commit -m x", root, "coord"),
        ("coordinator removing a lane", f"git worktree remove {lane}", root, "coord"),
        ("coordinator with a shell wrapper", "bash -lc 'git merge --ff-only x'", root, "coord"),
        ("any caller reading", "git log -3", root, "any"),
        ("any caller with lanes-only in main", "git commit -m x", root, "anylanes"),
    ]
    failures = []
    passed = 0
    for entry in block:
        name, command, cwd = entry[0], entry[1], entry[2]
        if verdict(command, cwd, entry[3] if len(entry) > 3 else "agent") is None:
            failures.append(f"should block: {name}")
        else:
            passed += 1
    for entry in allow:
        name, command, cwd = entry[0], entry[1], entry[2]
        reason = verdict(command, cwd, entry[3] if len(entry) > 3 else "agent")
        if reason is not None:
            failures.append(f"should allow: {name} ({reason})")
        else:
            passed += 1
    other_inputs = [
        ("not Bash", decide(payload("git commit", lane, tool="Edit"), False)),
        ("no command", decide({"tool_name": "Bash", "agent_id": "a", "cwd": lane, "tool_input": {}}, False)),
        ("not a dict", decide(["git", "commit"], False)),
    ]
    for name, reason in other_inputs:
        if reason is not None:
            failures.append(f"should allow: {name} ({reason})")
        else:
            passed += 1
    script = os.path.abspath(__file__)
    for name, stdin, flags, want, needle in (
        ("process block", json.dumps(payload("git commit -m x", lane)), [], 2, "lane_guard"),
        ("process block in main", json.dumps(payload("git commit -m x", root)), [], 2, "any repository"),
        ("process lanes-only allow", json.dumps(payload("git commit -m x", root)), ["--lanes-only"], 0, ""),
        ("process allow", json.dumps(payload("git status", lane)), [], 0, ""),
        ("process coordinator allow", json.dumps(payload("git rebase x", lane, agent=False)), [], 0, ""),
        ("process any-caller block", json.dumps(payload("git rebase x", root, agent=False)), ["--any-caller"], 2,
         "lane_guard"),
        ("process malformed", "{not json", [], 1, "cannot read"),
    ):
        done = subprocess.run([sys.executable, "-I", "-B", script, *flags], input=stdin, capture_output=True,
                              text=True, check=False)
        if done.returncode != want or needle not in done.stderr:
            failures.append(f"{name}: exit {done.returncode}, stderr {done.stderr.strip()!r}")
        else:
            passed += 1
    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        print(f"selftest: {passed} passed, {len(failures)} failed")
        return 1
    print(f"selftest: {passed} passed")
    return 0


def main(argv: list[str]) -> int:
    """Parse the options and dispatch; any unknown option is a usage error."""
    args = set(argv)
    if not args <= {"--selftest", "--any-caller", "--lanes-only"}:
        print("usage: lane_guard.py [--any-caller] [--lanes-only] < hook-input.json | lane_guard.py --selftest",
              file=sys.stderr)
        return 64
    if "--selftest" in args:
        return selftest()
    return run_hook("--any-caller" in args, "--lanes-only" in args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
