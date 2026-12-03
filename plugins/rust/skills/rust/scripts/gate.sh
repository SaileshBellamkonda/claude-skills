#!/usr/bin/env bash
# Validate loop for a Rust project: fmt --check, clippy -D warnings, test, doc -D warnings, deny. Writes nothing.
# Usage: gate.sh [dir] [--only step,...] [--skip step,...] [--all-features]
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: gate.sh [dir] [--only step,...] [--skip step,...] [--all-features]

Runs the green-build gate against the Cargo project at/above dir (default: .). Never modifies sources
(rustfmt runs with --check); cargo builds write target/, and Cargo.lock only if none exists.
Every selected step runs even after an earlier one fails.

Steps (in order):
  fmt     cargo fmt --all --check
  clippy  cargo clippy --workspace --all-targets [--all-features] -- -D warnings
  test    cargo test --workspace [--all-features]
  doc     RUSTDOCFLAGS="-D warnings" cargo doc --workspace --no-deps
  deny    cargo deny check   (skipped unless cargo-deny is installed AND deny.toml exists)
--locked is added to clippy/test/doc when Cargo.lock exists at the workspace root.

stdout (JSON): {"ok":bool,"workspace_root":path,"locked":bool,"all_features":bool,
  "steps":[{"name":"fmt","status":"pass|fail|skipped","seconds":1.234,"reason":"only on skipped"}]}
stderr: tool output. Exit codes: 0 all selected steps pass/skipped, 1 a step failed, 2 usage error,
3 prerequisite missing (cargo, project, or the clippy/rustfmt component for a selected step).
USAGE
}

jstr() {
  local s=${1-}
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '"%s"' "$s"
}
die_usage() { echo "gate: $1" >&2; usage >&2; exit 2; }

ALL_STEPS=(fmt clippy test doc deny)
valid_step() { local s; for s in "${ALL_STEPS[@]}"; do [ "$s" = "$1" ] && return 0; done; return 1; }

dir=""; only=""; skip=""; all_features=0
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --only) [ $# -ge 2 ] || die_usage "--only needs a value"; only=$2; shift 2 ;;
    --skip) [ $# -ge 2 ] || die_usage "--skip needs a value"; skip=$2; shift 2 ;;
    --all-features) all_features=1; shift ;;
    --*) die_usage "unknown option: $1" ;;
    *) [ -z "$dir" ] || die_usage "only one dir allowed"; dir=$1; shift ;;
  esac
done
dir=${dir:-.}
[ -d "$dir" ] || die_usage "not a directory: $dir"
dir=$(cd "$dir" && pwd)

selected=()
for s in "${ALL_STEPS[@]}"; do
  if [ -n "$only" ]; then
    case ",$only," in *",$s,"*) ;; *) continue ;; esac
  fi
  case ",$skip," in *",$s,"*) continue ;; esac
  selected+=("$s")
done
for n in ${only//,/ } ${skip//,/ }; do valid_step "$n" || die_usage "unknown step: $n"; done

command -v cargo >/dev/null 2>&1 || { echo "gate: cargo not found on PATH" >&2; exit 3; }
manifest=$(cd "$dir" && cargo locate-project --workspace --message-format plain 2>/dev/null) || {
  echo "gate: no Cargo project found at or above $dir" >&2; exit 3; }
ws_root=$(dirname "$manifest")
export RUSTUP_AUTO_INSTALL=0

has_step() { local s; for s in "${selected[@]+"${selected[@]}"}"; do [ "$s" = "$1" ] && return 0; done; return 1; }
if has_step fmt && ! (cd "$dir" && cargo fmt --version >/dev/null 2>&1); then
  echo "gate: rustfmt component not installed (rustup component add rustfmt)" >&2; exit 3; fi
if has_step clippy && ! (cd "$dir" && cargo clippy --version >/dev/null 2>&1); then
  echo "gate: clippy component not installed (rustup component add clippy)" >&2; exit 3; fi

locked=(); locked_json=false
if [ -f "$ws_root/Cargo.lock" ]; then locked=(--locked); locked_json=true; fi
feat=(); [ "$all_features" = 1 ] && feat=(--all-features)

now_us() { if [ -n "${EPOCHREALTIME-}" ]; then local t=${EPOCHREALTIME/./}; echo "$t"; else echo $((SECONDS * 1000000)); fi; }
fmt_secs() { local us=$1; printf '%d.%03d' $((us / 1000000)) $(((us % 1000000) / 1000)); }

results=(); any_fail=0
record() { # name status us [reason]
  local r
  r=$(printf '{"name":%s,"status":%s,"seconds":%s' "$(jstr "$1")" "$(jstr "$2")" "$(fmt_secs "$3")")
  [ -n "${4-}" ] && r+=$(printf ',"reason":%s' "$(jstr "$4")")
  results+=("$r}")
}

run_step() { # name, then command
  local name=$1; shift
  local t0 t1 rc=0
  echo "gate: [$name] $*" >&2
  t0=$(now_us)
  (cd "$dir" && "$@" >&2) || rc=$?
  t1=$(now_us)
  if [ "$rc" = 0 ]; then record "$name" pass $((t1 - t0)); else record "$name" fail $((t1 - t0)); any_fail=1; fi
}

for s in "${selected[@]+"${selected[@]}"}"; do
  case "$s" in
    fmt) run_step fmt cargo fmt --all --check ;;
    clippy) run_step clippy cargo clippy --workspace --all-targets "${locked[@]+"${locked[@]}"}" "${feat[@]+"${feat[@]}"}" -- -D warnings ;;
    test) run_step test cargo test --workspace "${locked[@]+"${locked[@]}"}" "${feat[@]+"${feat[@]}"}" ;;
    doc) run_step doc env "RUSTDOCFLAGS=-D warnings ${RUSTDOCFLAGS-}" cargo doc --workspace --no-deps "${locked[@]+"${locked[@]}"}" ;;
    deny)
      if ! (cd "$dir" && cargo deny --version >/dev/null 2>&1); then
        record deny skipped 0 "cargo-deny not installed"
      elif [ ! -f "$ws_root/deny.toml" ] && [ ! -f "$ws_root/.deny.toml" ]; then
        record deny skipped 0 "no deny.toml at workspace root"
      else
        run_step deny cargo deny check
      fi ;;
  esac
done

steps_json=""
for r in "${results[@]+"${results[@]}"}"; do steps_json+="${steps_json:+,}$r"; done
ok=true; [ "$any_fail" = 0 ] || ok=false
af=false; [ "$all_features" = 1 ] && af=true
printf '{"ok":%s,"workspace_root":%s,"locked":%s,"all_features":%s,"steps":[%s]}\n' \
  "$ok" "$(jstr "$ws_root")" "$locked_json" "$af" "$steps_json"
[ "$any_fail" = 0 ] || exit 1
