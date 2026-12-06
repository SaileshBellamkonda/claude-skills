#!/usr/bin/env bash
# check-sql.sh - Apply PostgreSQL scripts to a throwaway container, re-apply them to prove idempotency, run pgTAP tests.
#
# Bash and POSIX tools only, one self-contained file. Run it with `bash`, never `./check-sql.sh`.
# Requires: bash and a running container engine: docker (honours DOCKER_HOST) or podman, or the one named by
#           CONTAINER_ENGINE. Without an engine it exits 3 and changes nothing.
# Network: pulls the postgres image once; with --pgtap also installs postgresql-<major>-pgtap from the image's apt repo.
# Isolation: a fresh container on tmpfs with a random name, removed on exit; no host files are written.
#
# Usage:  bash check-sql.sh [--pg N | --image IMAGE] [--no-reapply] [--pgtap TEST]... <file>...
#         Files are applied in the order given with psql -v ON_ERROR_STOP=1 (autocommit), as the postgres superuser.
#         --pg N        postgres:N image (default 19); --image overrides it entirely
#         --no-reapply  apply once only (default: apply all files a second time to prove they are re-runnable)
#         --pgtap TEST  after applying, CREATE EXTENSION pgtap and run TEST; repeatable
# Output: one line per step ("ok ..." or "FAIL ..."), psql output of a failing step, then a summary line.
# Exit codes: 0 ok; 1 an apply or a test failed; 3 no container engine available (skipped); 64 usage.

set -euo pipefail

usage() {
	sed -n 's/^# \{0,1\}//; /^Usage:/,/^Exit codes:/p' "$0" >&2
}

pg_major=19
image=""
reapply=1
files=()
tests=()

while [ "$#" -gt 0 ]; do
	case "$1" in
		--pg) [ "$#" -ge 2 ] || { usage; exit 64; }; pg_major=$2; shift 2 ;;
		--image) [ "$#" -ge 2 ] || { usage; exit 64; }; image=$2; shift 2 ;;
		--no-reapply) reapply=0; shift ;;
		--pgtap) [ "$#" -ge 2 ] || { usage; exit 64; }; tests+=("$2"); shift 2 ;;
		-h | --help) usage; exit 0 ;;
		-*) echo "check-sql: unknown option $1" >&2; usage; exit 64 ;;
		*) files+=("$1"); shift ;;
	esac
done

if [ "${#files[@]}" -eq 0 ] && [ "${#tests[@]}" -eq 0 ]; then
	usage
	exit 64
fi
case "$pg_major" in '' | *[!0-9]*) echo "check-sql: --pg needs a major version number" >&2; exit 64 ;; esac
for f in "${files[@]}" "${tests[@]}"; do
	[ -f "$f" ] || { echo "check-sql: no such file: $f" >&2; exit 64; }
done
image=${image:-postgres:$pg_major}

engine=""
for candidate in ${CONTAINER_ENGINE:-docker podman}; do
	if command -v "$candidate" > /dev/null 2>&1 && "$candidate" info > /dev/null 2>&1; then
		engine=$candidate
		break
	fi
done
if [ -z "$engine" ]; then
	echo "check-sql: no container engine answered (docker or podman); skipped" >&2
	exit 3
fi

name="pgsql-check-$$-${RANDOM}"
cleanup() { "$engine" rm -f "$name" > /dev/null 2>&1 || true; }
trap cleanup EXIT

if ! out=$("$engine" run -d --rm --name "$name" \
	-e POSTGRES_PASSWORD=check \
	--tmpfs /var/lib/postgresql:rw \
	"$image" 2>&1); then
	echo "FAIL could not start $image with $engine"
	printf '%s\n' "$out"
	exit 1
fi

# The init server listens on the Unix socket only; TCP answers once the real server is up.
ready=0
for _ in $(seq 1 90); do
	if "$engine" exec "$name" pg_isready -q -h 127.0.0.1 -U postgres > /dev/null 2>&1; then
		ready=1
		break
	fi
	sleep 1
done
if [ "$ready" -ne 1 ]; then
	echo "FAIL server in $image did not become ready" >&2
	"$engine" logs "$name" 2>&1 | tail -20 >&2
	exit 1
fi
server_version=$("$engine" exec "$name" psql -X -tA -h 127.0.0.1 -U postgres -c 'SHOW server_version')

psql_file() {
	"$engine" exec -i "$name" psql -X -q -v ON_ERROR_STOP=1 -h 127.0.0.1 -U postgres -d postgres "$@"
}

apply_all() {
	local pass=$1 f out
	for f in "${files[@]}"; do
		if out=$(psql_file < "$f" 2>&1); then
			echo "ok apply $pass $f"
		else
			echo "FAIL apply $pass $f"
			printf '%s\n' "$out"
			return 1
		fi
	done
}

status=0
if [ "${#files[@]}" -gt 0 ]; then
	apply_all 1 || status=1
	if [ "$status" -eq 0 ] && [ "$reapply" -eq 1 ]; then
		apply_all 2 || status=1
	fi
fi

if [ "$status" -eq 0 ] && [ "${#tests[@]}" -gt 0 ]; then
	if ! out=$("$engine" exec "$name" sh -c \
		'apt-get update -qq > /dev/null && apt-get install -y -qq "postgresql-${PG_MAJOR}-pgtap" > /dev/null' 2>&1); then
		echo "FAIL install postgresql-<major>-pgtap in $image"
		printf '%s\n' "$out"
		exit 1
	fi
	psql_file -c 'CREATE EXTENSION IF NOT EXISTS pgtap' > /dev/null
	for t in "${tests[@]}"; do
		out=$(psql_file -tA < "$t" 2>&1) || { echo "FAIL test $t"; printf '%s\n' "$out"; status=1; continue; }
		if printf '%s\n' "$out" | grep -Eq '^not ok|^# Looks like you (failed|planned)'; then
			echo "FAIL test $t"
			printf '%s\n' "$out" | grep -E '^(not ok|#)'
			status=1
		else
			echo "ok test $t ($(printf '%s\n' "$out" | grep -c '^ok') passed)"
		fi
	done
fi

applied="${#files[@]} file(s)"
[ "$reapply" -eq 1 ] && applied="$applied twice"
if [ "$status" -eq 0 ]; then
	echo "check-sql: ok, $applied, ${#tests[@]} test file(s) on $image (server $server_version, $engine)"
else
	echo "check-sql: FAILED on $image (server $server_version, $engine)"
fi
exit "$status"
