#!/usr/bin/env bash
# Dependency report: duplicate crate versions, optional feature tree for one crate, advisories/bans/licenses.
# Usage: deps-report.sh [dir] [--crate name] [--no-advisories]
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: deps-report.sh [dir] [--crate name] [--no-advisories]

Read-only dependency report for the Cargo project at/above dir (default: .).
  duplicates   `cargo tree --workspace -d -e normal,build` (--locked); needs an existing Cargo.lock, otherwise
               skipped (cargo would have to create one). Duplicates are informational, never a failure.
  --crate N    also `cargo tree -i N -e features` (who pulls N in, with which features)
  advisories   `cargo deny check advisories bans licenses sources` when cargo-deny is installed (advisories
               only when there is no deny.toml, with a reason), else
               `cargo audit` when installed, else tool "none". --no-advisories skips this step.
               These tools may need network access to fetch the advisory database.

stdout (JSON): {"ok":bool,"status":"pass|fail","workspace_root":path,
  "duplicates":[{"name":"syn","versions":["1.0.0","2.0.0"]}]|null,"duplicates_skipped_reason":str|null,
  "crate":{"name":N,"found":bool,"tree":"text"}|null,
  "advisories":{"tool":"cargo-deny|cargo-audit|none","status":"pass|fail|skipped","reason":str|null}}
stderr: tool output. Exit codes: 0 pass, 1 advisory/bans/licenses check failed, 2 usage error, 3 cargo or project missing.
USAGE
}

jstr() {
  local s=${1-}
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '"%s"' "$s"
}
jnull_or_str() { if [ -n "${1-}" ]; then jstr "$1"; else printf 'null'; fi; }
die_usage() { echo "deps-report: $1" >&2; usage >&2; exit 2; }

dir=""; crate=""; advisories=1
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --crate) [ $# -ge 2 ] || die_usage "--crate needs a value"; crate=$2; shift 2 ;;
    --no-advisories) advisories=0; shift ;;
    --*) die_usage "unknown option: $1" ;;
    *) [ -z "$dir" ] || die_usage "only one dir allowed"; dir=$1; shift ;;
  esac
done
dir=${dir:-.}
[ -d "$dir" ] || die_usage "not a directory: $dir"
dir=$(cd "$dir" && pwd)

command -v cargo >/dev/null 2>&1 || { echo "deps-report: cargo not found on PATH" >&2; exit 3; }
manifest=$(cd "$dir" && cargo locate-project --workspace --message-format plain 2>/dev/null) || {
  echo "deps-report: no Cargo project found at or above $dir" >&2; exit 3; }
ws_root=$(dirname "$manifest")
export RUSTUP_AUTO_INSTALL=0 CARGO_TERM_COLOR=never

# ---- duplicates ----
dups_json=null; dups_reason=""
if [ -f "$ws_root/Cargo.lock" ]; then
  tree_out=""; tree_rc=0
  tree_out=$(cd "$dir" && cargo tree --workspace -d -e normal,build --locked 2>/dev/null) || tree_rc=$?
  if [ "$tree_rc" != 0 ]; then
    dups_reason="cargo tree failed (exit $tree_rc)"
  else
    # top-level (column 0) lines are the duplicated packages: "name vX.Y.Z [(proc-macro)] [(path)]"
    pairs=$(printf '%s\n' "$tree_out" | sed -nE 's/^([A-Za-z0-9_-]+) v([0-9][^ ]*).*/\1 \2/p' | sort -u -V || true)
    dups_json='['; first=1; cur=""; vers=""
    flush() {
      [ -n "$cur" ] || return 0
      [ "$first" = 1 ] || dups_json+=','
      first=0
      dups_json+=$(printf '{"name":%s,"versions":[%s]}' "$(jstr "$cur")" "$vers")
    }
    while read -r n v; do
      [ -n "${n-}" ] || continue
      if [ "$n" != "$cur" ]; then flush; cur=$n; vers=""; fi
      vers+="${vers:+,}$(jstr "$v")"
    done <<<"$pairs"
    flush
    dups_json+=']'
  fi
else
  dups_reason="no Cargo.lock at workspace root (run cargo generate-lockfile to enable)"
fi

# ---- per-crate feature tree ----
crate_json=null
if [ -n "$crate" ]; then
  lk=(); [ -f "$ws_root/Cargo.lock" ] && lk=(--locked)
  ct_rc=0; ct_err=$(mktemp); trap 'rm -f "$ct_err"' EXIT
  ct=$(cd "$dir" && cargo tree -i "$crate" -e features "${lk[@]+"${lk[@]}"}" 2>"$ct_err") || ct_rc=$?
  if [ "$ct_rc" != 0 ] && grep -q 'ambiguous' "$ct_err"; then
    # Several versions in the graph: cargo lists the candidates as name@version; invert all of them.
    specs=()
    while IFS= read -r sp; do [ -n "$sp" ] && specs+=(-i "$sp"); done < <(
      grep -oE "^[[:space:]]+${crate}@[^[:space:]]+" "$ct_err" | sed -E 's/^[[:space:]]+//' || true)
    if [ "${#specs[@]}" -gt 0 ]; then
      ct_rc=0
      ct=$(cd "$dir" && cargo tree "${specs[@]}" -e features "${lk[@]+"${lk[@]}"}" 2>"$ct_err") || ct_rc=$?
    fi
  fi
  if [ "$ct_rc" = 0 ]; then found=true; else found=false; ct=""; echo "deps-report: crate '$crate' not in the dependency graph" >&2; fi
  crate_json=$(printf '{"name":%s,"found":%s,"tree":%s}' "$(jstr "$crate")" "$found" "$(jstr "$ct")")
fi

# ---- advisories / bans / licenses / sources ----
adv_tool=none; adv_status=skipped; adv_reason=""
if [ "$advisories" = 0 ]; then
  adv_reason="--no-advisories"
elif (cd "$dir" && cargo deny --version >/dev/null 2>&1); then
  adv_tool=cargo-deny; adv_status=pass
  lk=(); [ -f "$ws_root/Cargo.lock" ] && lk=(--locked)
  if [ -f "$ws_root/deny.toml" ] || [ -f "$ws_root/.deny.toml" ]; then
    checks=(advisories bans licenses sources)
  else
    # Without a policy file the default license/bans rules reject almost everything; check advisories only.
    checks=(advisories); adv_reason="no deny.toml at workspace root: advisories only"
  fi
  (cd "$dir" && cargo deny "${lk[@]+"${lk[@]}"}" check "${checks[@]}" >&2) || adv_status=fail
elif (cd "$dir" && cargo audit --version >/dev/null 2>&1); then
  adv_tool=cargo-audit; adv_status=pass
  (cd "$ws_root" && cargo audit >&2) || adv_status=fail
else
  adv_reason="neither cargo-deny nor cargo-audit is installed"
fi

ok=true; status=pass
if [ "$adv_status" = fail ]; then ok=false; status=fail; fi
printf '{"ok":%s,"status":%s,"workspace_root":%s,"duplicates":%s,"duplicates_skipped_reason":%s,"crate":%s,"advisories":{"tool":%s,"status":%s,"reason":%s}}\n' \
  "$ok" "$(jstr "$status")" "$(jstr "$ws_root")" "$dups_json" "$(jnull_or_str "$dups_reason")" "$crate_json" \
  "$(jstr "$adv_tool")" "$(jstr "$adv_status")" "$(jnull_or_str "$adv_reason")"
[ "$ok" = true ] || exit 1
