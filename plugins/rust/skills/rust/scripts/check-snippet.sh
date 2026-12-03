#!/usr/bin/env bash
# Compile/run/test/clippy a Rust snippet in a throwaway crate; JSON summary on stdout.
# Usage: check-snippet.sh <file.rs> [--mode check|run|test|clippy] [--edition E] [--dep n[@v][:f,f]] [--toolchain X] [--keep]
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: check-snippet.sh <file.rs> [options]

Builds the snippet in a throwaway crate (empty [workspace] table, so no parent workspace adopts it).
src/main.rs if the snippet contains `fn main`, else src/lib.rs. Never touches the snippet's project.

Options:
  --mode check|run|test|clippy   check = cargo check --all-targets (default); run = cargo run --quiet;
                                 test = cargo test; clippy = cargo clippy --all-targets -- -D warnings
  --edition 2015|2018|2021|2024  default 2024
  --dep name[@version][:feat1,feat2]
                                 repeatable. With @version: written to Cargo.toml verbatim as a requirement
                                 ("1", "=1.2.3"). Without version: `cargo add name` (needs registry access).
  --toolchain X                  run `cargo +X ...` (exit 3 if not installed)
  --keep                         keep the temp crate and report its path as crate_dir
  -h, --help                     this text

Isolation: cargo runs with the temp crate as cwd (no host .cargo/config.toml or rust-toolchain.toml);
RUSTFLAGS-family and CARGO_TARGET_DIR variables are unset; CARGO_TARGET_DIR is the reusable cache
${TMPDIR:-/tmp}/rust-skill-check-snippet/target-<toolchain-or-default>.

stdout: {"ok":bool,"mode":"..","edition":"..","toolchain":"rustc x.y.z","errors":N,"warnings":N,"crate_dir":path|null}
stderr: all compiler/program output.
Exit codes: 0 ok, 1 compile/test/clippy failure, 2 usage error, 3 missing prerequisite (cargo, toolchain, clippy).
USAGE
}

die_usage() { echo "check-snippet: $1" >&2; usage >&2; exit 2; }
jstr() {
  local s=${1-}
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '"%s"' "$s"
}

file=""; mode=check; edition=2024; toolchain=""; keep=0; deps=()
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --mode) [ $# -ge 2 ] || die_usage "--mode needs a value"; mode=$2; shift 2 ;;
    --edition) [ $# -ge 2 ] || die_usage "--edition needs a value"; edition=$2; shift 2 ;;
    --dep) [ $# -ge 2 ] || die_usage "--dep needs a value"; deps+=("$2"); shift 2 ;;
    --toolchain) [ $# -ge 2 ] || die_usage "--toolchain needs a value"; toolchain=$2; shift 2 ;;
    --keep) keep=1; shift ;;
    --*) die_usage "unknown option: $1" ;;
    *) [ -z "$file" ] || die_usage "only one snippet file allowed"; file=$1; shift ;;
  esac
done
[ -n "$file" ] || die_usage "missing <file.rs>"
[ -f "$file" ] || die_usage "no such file: $file"
case "$mode" in check|run|test|clippy) ;; *) die_usage "bad --mode: $mode" ;; esac
case "$edition" in 2015|2018|2021|2024) ;; *) die_usage "bad --edition: $edition" ;; esac

command -v cargo >/dev/null 2>&1 || { echo "check-snippet: cargo not found on PATH" >&2; exit 3; }
export RUSTUP_AUTO_INSTALL=0
plus=()
[ -n "$toolchain" ] && plus=("+$toolchain")

# Run from a neutral cwd so a host rust-toolchain.toml cannot affect the probes below.
tmp_root=${TMPDIR:-/tmp}
rustc_line=$(cd "$tmp_root" && rustc "${plus[@]+"${plus[@]}"}" -V 2>/dev/null) || {
  echo "check-snippet: toolchain not usable${toolchain:+: $toolchain}" >&2; exit 3; }
(cd "$tmp_root" && cargo "${plus[@]+"${plus[@]}"}" -V >/dev/null 2>&1) || {
  echo "check-snippet: cargo not usable${toolchain:+ for toolchain $toolchain}" >&2; exit 3; }
if [ "$mode" = clippy ]; then
  (cd "$tmp_root" && cargo "${plus[@]+"${plus[@]}"}" clippy --version >/dev/null 2>&1) || {
    echo "check-snippet: clippy component not installed" >&2; exit 3; }
fi
rustc_ver=$(printf '%s' "$rustc_line" | sed -nE 's/^rustc ([^ ]+).*/\1/p')
toolchain_label="rustc ${rustc_ver:-unknown}"

if grep -qE '\bfn[[:space:]]+main[[:space:]]*(<|\()' "$file"; then entry=main.rs; kind=bin; else entry=lib.rs; kind=lib; fi
if [ "$mode" = run ] && [ "$kind" = lib ]; then die_usage "--mode run needs a snippet with fn main"; fi

crate_dir=$(mktemp -d "$tmp_root/rust-snippet.XXXXXX")
cleanup() { [ "$keep" = 1 ] || rm -rf "$crate_dir"; }
trap cleanup EXIT
mkdir -p "$crate_dir/src"
cp "$file" "$crate_dir/src/$entry"

versioned=(); unversioned=()
for d in "${deps[@]+"${deps[@]}"}"; do
  spec=$d; feats=""
  case "$spec" in *:*) feats=${spec#*:}; spec=${spec%%:*} ;; esac
  name=${spec%%@*}; ver=""
  case "$spec" in *@*) ver=${spec#*@} ;; esac
  [ -n "$name" ] || die_usage "bad --dep: $d"
  if [ -n "$ver" ]; then
    farr=""
    if [ -n "$feats" ]; then
      farr=", features = [$(printf '%s' "$feats" | sed -E 's/[[:space:]]//g; s/([^,]+)/"\1"/g')]"
    fi
    versioned+=("$name = { version = \"$ver\"$farr }")
  else
    unversioned+=("$name|$feats")
  fi
done

{
  printf '[package]\nname = "snippet"\nversion = "0.0.0"\nedition = "%s"\npublish = false\n\n' "$edition"
  printf '[workspace]\n\n[dependencies]\n'
  for l in "${versioned[@]+"${versioned[@]}"}"; do printf '%s\n' "$l"; done
} > "$crate_dir/Cargo.toml"

tc_key=${toolchain:-default}; tc_key=${tc_key//[^A-Za-z0-9._-]/_}
target_cache="$tmp_root/rust-skill-check-snippet/target-$tc_key"
mkdir -p "$target_cache"

run_cargo() {
  (cd "$crate_dir" && env \
    -u RUSTFLAGS -u CARGO_BUILD_RUSTFLAGS -u CARGO_ENCODED_RUSTFLAGS -u RUSTDOCFLAGS \
    -u CARGO_BUILD_RUSTDOCFLAGS -u CARGO_TARGET_DIR -u CARGO_BUILD_TARGET_DIR \
    -u CARGO_BUILD_BUILD_DIR -u CARGO_BUILD_TARGET -u CARGO_BUILD_WARNINGS \
    CARGO_TARGET_DIR="$target_cache" CARGO_TERM_COLOR=never RUSTUP_AUTO_INSTALL=0 \
    cargo "${plus[@]+"${plus[@]}"}" "$@")
}

log="$crate_dir/.cargo-output.log"; : > "$log"
rc=0
for u in "${unversioned[@]+"${unversioned[@]}"}"; do
  n=${u%%|*}; f=${u#*|}
  args=(add "$n")
  [ -n "$f" ] && args+=(--features "$f")
  run_cargo "${args[@]}" >>"$log" 2>&1 || { rc=$?; echo "check-snippet: cargo add $n failed" >>"$log"; break; }
done

if [ "$rc" = 0 ]; then
  case "$mode" in
    check) cargo_args=(check --all-targets) ;;
    run) cargo_args=(run --quiet) ;;
    test) cargo_args=(test) ;;
    clippy) cargo_args=(clippy --all-targets -- -D warnings) ;;
  esac
  # Program/test stdout joins the log on stderr so stdout stays pure JSON.
  run_cargo "${cargo_args[@]}" >>"$log" 2>&1 || rc=$?
fi
cat "$log" >&2

errors=$(grep -E '^error' "$log" | grep -vcE 'aborting due to|could not compile' || true)
warnings=$(grep -E '^warning' "$log" | grep -vcE 'generated [0-9]+ warning|^warning: build failed' || true)
errors=${errors:-0}; warnings=${warnings:-0}
if [ "$rc" != 0 ] && [ "$errors" = 0 ]; then errors=1; fi

ok=false; [ "$rc" = 0 ] && ok=true
dir_json=null; [ "$keep" = 1 ] && dir_json=$(jstr "$crate_dir")
printf '{"ok":%s,"mode":%s,"edition":%s,"toolchain":%s,"errors":%s,"warnings":%s,"crate_dir":%s}\n' \
  "$ok" "$(jstr "$mode")" "$(jstr "$edition")" "$(jstr "$toolchain_label")" "$errors" "$warnings" "$dir_json"
[ "$rc" = 0 ] || exit 1
