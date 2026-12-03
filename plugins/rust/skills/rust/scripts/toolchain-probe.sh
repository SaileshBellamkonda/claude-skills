#!/usr/bin/env bash
# Read-only Rust environment/project probe; prints a JSON summary on stdout.
# Usage: toolchain-probe.sh [dir]   (see --help for the JSON keys)
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: toolchain-probe.sh [dir]

Read-only probe of the Rust toolchain and the project at/above dir (default: .).
JSON on stdout, diagnostics on stderr. Exit codes: 0 ok, 2 usage error, 3 cargo not found.
A directory with no Cargo.toml still exits 0 with "project": null.

JSON keys (stable):
  rustc, cargo           {version, commit_hash, commit_date} or null
  active_toolchain       `rustup show active-toolchain` line, or null (no rustup)
  toolchain_file         {path, channel, components[], targets[], profile} or null
  project                null or {manifest, workspace_root, is_workspace, resolver,
                         resolver_explicit, source: "metadata"|"grep"}
  packages[]             {name, version, edition, rust_version|null, manifest}; empty in the grep fallback of a virtual workspace
  msrv                   lowest package rust-version (numeric compare), or null
  config_files           {rustfmt, clippy, deny, cargo_config, cargo_lock, ...: path|null}
  tools                  {clippy, rustfmt, miri, cargo-deny, cargo-audit, cargo-nextest,
                         cargo-llvm-cov, cargo-hack, cargo-semver-checks,
                         cargo-machete: true|false}
RUSTUP_AUTO_INSTALL=0 is set internally so the probe never downloads a toolchain.
USAGE
}

jstr() {
  local s=${1-}
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '"%s"' "$s"
}
jnull_or_str() { if [ -n "${1-}" ]; then jstr "$1"; else printf 'null'; fi; }
jbool() { if [ "$1" = 1 ]; then printf 'true'; else printf 'false'; fi; }
# join args as JSON string array
jarr() { local out="" a; for a in "$@"; do out+="${out:+,}$(jstr "$a")"; done; printf '[%s]' "$out"; }

case "${1-}" in -h|--help) usage; exit 0 ;; esac
[ $# -le 1 ] || { usage >&2; exit 2; }
dir=${1:-.}
[ -d "$dir" ] || { echo "toolchain-probe: not a directory: $dir" >&2; exit 2; }
dir=$(cd "$dir" && pwd)
command -v cargo >/dev/null 2>&1 || { echo "toolchain-probe: cargo not found on PATH" >&2; exit 3; }
export RUSTUP_AUTO_INSTALL=0
have_py=0; command -v python3 >/dev/null 2>&1 && have_py=1

# version triple: "rustc 1.99.1 (58cf8f9c3 2026-10-13)" -> 3 fields
ver_json() {
  local line=$1 v h d
  [ -n "$line" ] || { printf 'null'; return; }
  v=$(printf '%s' "$line" | sed -nE 's/^[a-z]+ ([0-9][^ ]*).*/\1/p')
  h=$(printf '%s' "$line" | sed -nE 's/.*\(([0-9a-f]+) [0-9-]+\).*/\1/p')
  d=$(printf '%s' "$line" | sed -nE 's/.*\([0-9a-f]+ ([0-9-]+)\).*/\1/p')
  printf '{"version":%s,"commit_hash":%s,"commit_date":%s}' \
    "$(jnull_or_str "$v")" "$(jnull_or_str "$h")" "$(jnull_or_str "$d")"
}

rustc_line=$(cd "$dir" && rustc -V 2>/dev/null || true)
cargo_line=$(cd "$dir" && cargo -V 2>/dev/null || true)
active=""
if command -v rustup >/dev/null 2>&1; then
  active=$(cd "$dir" && rustup show active-toolchain 2>/dev/null | head -n1 || true)
fi

# walk up helper: first ancestor (inclusive) containing any of the given names
find_up() {
  local d=$dir n
  while :; do
    for n in "$@"; do [ -f "$d/$n" ] && { printf '%s/%s' "$d" "$n"; return 0; }; done
    [ "$d" = / ] && return 1
    d=$(dirname "$d")
  done
}

# ---- toolchain file ----
tc_json=null
if tcf=$(find_up rust-toolchain.toml rust-toolchain); then
  channel=""; comps=(); targs=(); profile=""
  if [ "$have_py" = 1 ] && python3 -c 'import tomllib' 2>/dev/null; then
    parsed=$(python3 - "$tcf" <<'PY' || true
import sys, tomllib
p = sys.argv[1]
raw = open(p, encoding="utf-8").read()
try:
    t = tomllib.loads(raw).get("toolchain", {})
except Exception:
    t = {"channel": raw.strip().splitlines()[0].strip()} if raw.strip() else {}
print("C\t" + str(t.get("channel", "")))
print("P\t" + str(t.get("profile", "")))
for c in t.get("components", []): print("M\t" + c)
for c in t.get("targets", []): print("T\t" + c)
PY
)
    while IFS=$'\t' read -r k v; do
      case "$k" in C) channel=$v ;; P) profile=$v ;; M) comps+=("$v") ;; T) targs+=("$v") ;; esac
    done <<<"$parsed"
  else
    case "$tcf" in
      *.toml)
        channel=$(sed -nE 's/^[[:space:]]*channel[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$tcf" | head -n1)
        profile=$(sed -nE 's/^[[:space:]]*profile[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$tcf" | head -n1)
        while IFS= read -r c; do [ -n "$c" ] && comps+=("$c"); done < <(
          sed -nE 's/^[[:space:]]*components[[:space:]]*=[[:space:]]*\[(.*)\].*/\1/p' "$tcf" | grep -oE '"[^"]+"' | tr -d '"' || true)
        while IFS= read -r c; do [ -n "$c" ] && targs+=("$c"); done < <(
          sed -nE 's/^[[:space:]]*targets[[:space:]]*=[[:space:]]*\[(.*)\].*/\1/p' "$tcf" | grep -oE '"[^"]+"' | tr -d '"' || true)
        ;;
      *) channel=$(head -n1 "$tcf" | tr -d '[:space:]') ;;
    esac
  fi
  tc_json=$(printf '{"path":%s,"channel":%s,"components":%s,"targets":%s,"profile":%s}' \
    "$(jstr "$tcf")" "$(jnull_or_str "$channel")" "$(jarr "${comps[@]+"${comps[@]}"}")" \
    "$(jarr "${targs[@]+"${targs[@]}"}")" "$(jnull_or_str "$profile")")
fi

# ---- project ----
project_json=null; packages_json='[]'; msrv=""
manifest=""
if manifest=$(find_up Cargo.toml); then :; else manifest=""; fi
if [ -n "$manifest" ]; then
  mdir=$(dirname "$manifest")
  src=grep; ws_root=$mdir; pkg_rows=""
  if [ "$have_py" = 1 ]; then
    if meta=$(cd "$mdir" && cargo metadata --no-deps --format-version 1 --offline 2>/dev/null); then
      pkg_rows=$(printf '%s' "$meta" | python3 -c '
import json, sys
m = json.load(sys.stdin)
print("W\x1f" + m.get("workspace_root", ""))
ids = set(m.get("workspace_members", []))
for p in m["packages"]:
    if p["id"] in ids:
        print("\x1f".join(["P", p["name"], p["version"], p.get("edition", ""), p.get("rust_version") or "", p["manifest_path"]]))
' 2>/dev/null || true)
      [ -n "$pkg_rows" ] && src=metadata
    fi
  fi
  rows=()
  if [ "$src" = metadata ]; then
    while IFS=$'\x1f' read -r k a b c d e; do
      case "$k" in
        W) ws_root=$a ;;
        P) rows+=("$a"$'\x1f'"$b"$'\x1f'"$c"$'\x1f'"$d"$'\x1f'"$e") ;;
      esac
    done <<<"$pkg_rows"
  else
    # grep fallback: root manifest only
    nm=$(sed -nE 's/^[[:space:]]*name[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$manifest" | head -n1)
    ed=$(sed -nE 's/^[[:space:]]*edition[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$manifest" | head -n1)
    rv=$(sed -nE 's/^[[:space:]]*rust-version[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$manifest" | head -n1)
    vs=$(sed -nE 's/^[[:space:]]*version[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$manifest" | head -n1)
    [ -n "$nm" ] && rows+=("$nm"$'\x1f'"$vs"$'\x1f'"$ed"$'\x1f'"$rv"$'\x1f'"$manifest")
  fi
  root_manifest="$ws_root/Cargo.toml"; [ -f "$root_manifest" ] || root_manifest=$manifest
  is_ws=0; grep -qE '^\[workspace([].]|$)' "$root_manifest" 2>/dev/null && is_ws=1
  resolver=$(sed -nE 's/^[[:space:]]*resolver[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$root_manifest" | head -n1)
  explicit=1
  if [ -z "$resolver" ]; then
    explicit=0
    root_ed=$(sed -nE 's/^[[:space:]]*edition[[:space:]]*=[[:space:]]*"([^"]*)".*/\1/p' "$root_manifest" | head -n1)
    case "$root_ed" in 2024) resolver=3 ;; 2021|2022) resolver=2 ;; *) resolver=1 ;; esac
  fi
  first=1; packages_json='['
  for r in "${rows[@]+"${rows[@]}"}"; do
    IFS=$'\x1f' read -r pn pv pe pr pm <<<"$r"
    [ "$first" = 1 ] || packages_json+=','
    first=0
    packages_json+=$(printf '{"name":%s,"version":%s,"edition":%s,"rust_version":%s,"manifest":%s}' \
      "$(jstr "$pn")" "$(jnull_or_str "$pv")" "$(jnull_or_str "$pe")" "$(jnull_or_str "$pr")" "$(jstr "$pm")")
    if [ -n "$pr" ]; then
      if [ -z "$msrv" ] || [ "$(printf '%s\n%s\n' "$pr" "$msrv" | sort -V | head -n1)" = "$pr" ]; then msrv=$pr; fi
    fi
  done
  packages_json+=']'
  project_json=$(printf '{"manifest":%s,"workspace_root":%s,"is_workspace":%s,"resolver":%s,"resolver_explicit":%s,"source":%s}' \
    "$(jstr "$manifest")" "$(jstr "$ws_root")" "$(jbool "$is_ws")" "$(jstr "$resolver")" "$(jbool "$explicit")" "$(jstr "$src")")
  search_root=$ws_root
else
  search_root=$dir
fi

# ---- config files (project root, then cwd-ancestors for .cargo/config) ----
cf() { local f; for f in "$@"; do if [ -f "$search_root/$f" ]; then printf '%s/%s' "$search_root" "$f"; return 0; fi; done; return 0; }
cfg_cargo=$(cf .cargo/config.toml .cargo/config)
cfg_json=$(printf '{"rustfmt":%s,"clippy":%s,"deny":%s,"cargo_config":%s,"cargo_lock":%s,"rust_toolchain":%s}' \
  "$(jnull_or_str "$(cf rustfmt.toml .rustfmt.toml)")" "$(jnull_or_str "$(cf clippy.toml .clippy.toml)")" \
  "$(jnull_or_str "$(cf deny.toml)")" "$(jnull_or_str "$cfg_cargo")" "$(jnull_or_str "$(cf Cargo.lock)")" \
  "$(jnull_or_str "${tcf:-}")")

# ---- tools ----
cargo_list=$(cd "$dir" && cargo --list 2>/dev/null || true)
comps_installed=""
if command -v rustup >/dev/null 2>&1; then
  comps_installed=$(cd "$dir" && rustup component list --installed 2>/dev/null || true)
fi
has_comp() { # $1 = component name, $2 = cargo subcommand fallback
  if [ -n "$comps_installed" ]; then
    printf '%s\n' "$comps_installed" | grep -qE "^$1(-preview)?-" && echo 1 || echo 0
  else
    has_sub "$2"
  fi
}
has_sub() { printf '%s\n' "$cargo_list" | grep -qE "^[[:space:]]+$1([[:space:]]|\$)" && echo 1 || echo 0; }
tools_json=$(printf '{"clippy":%s,"rustfmt":%s,"miri":%s,"cargo-deny":%s,"cargo-audit":%s,"cargo-nextest":%s,"cargo-llvm-cov":%s,"cargo-hack":%s,"cargo-semver-checks":%s,"cargo-machete":%s}' \
  "$(jbool "$(has_comp clippy clippy)")" "$(jbool "$(has_comp rustfmt fmt)")" "$(jbool "$(has_comp miri miri)")" \
  "$(jbool "$(has_sub deny)")" "$(jbool "$(has_sub audit)")" "$(jbool "$(has_sub nextest)")" \
  "$(jbool "$(has_sub llvm-cov)")" "$(jbool "$(has_sub hack)")" "$(jbool "$(has_sub semver-checks)")" \
  "$(jbool "$(has_sub machete)")")

printf '{"rustc":%s,"cargo":%s,"active_toolchain":%s,"toolchain_file":%s,"project":%s,"packages":%s,"msrv":%s,"config_files":%s,"tools":%s}\n' \
  "$(ver_json "$rustc_line")" "$(ver_json "$cargo_line")" "$(jnull_or_str "$active")" "$tc_json" \
  "$project_json" "$packages_json" "$(jnull_or_str "$msrv")" "$cfg_json" "$tools_json"
