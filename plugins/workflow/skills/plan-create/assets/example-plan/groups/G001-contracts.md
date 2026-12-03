# G001 — Export contracts
Name: Contracts
Goal: The export interface, shared settings and contracts note are merged, so wave 2 can build on them.
Needs: —
Wave: 1
Worktree: coordinator
Base: —
Status: done      Commit: 3f9c2ab
User gate: —
Conventions: _conventions.md#contracts
Priority: core; critical path
Risk: A contract that is too narrow forces a rewrite in both wave-2 groups; a surface-pinning test guards it.
Rollback: Revert the single contracts commit; nothing depends on it until the wave-2 lanes merge.

## Tasks

- [x] **G001.1** — Define the export contracts
  Objective: `ExportRequest`, `ExportFormatter` and the formatter registry exist as plain contract types.
  Traces: R1, D1
  Deps: —
  Owner: coordinator
  Size: S
  Paths: new: `src/export/contracts.py`, `tests/export/test_contracts.py`
  Details:
    - `ExportRequest` is immutable and carries the report id, the format, the delimiter and the tenant.
    - `ExportFormatter.write(request, rows)` yields encoded chunks and never the whole file.
    - The registry rejects a second formatter for the same format name.
  Accept: Both types import without side effects and the registry rejects a duplicate format name.
  Verify: `python -m pytest tests/export/test_contracts.py -q` → expect: 3 passed
  Result: 2026-12-02 3 passed; the registry raises on a duplicate format name

- [x] **G001.2** — Add the shared export settings
  Objective: One settings module holds the delimiter, the chunk size and the row cap, with the documented defaults.
  Traces: R4, D2
  Deps: G001.1 (predecessor)
  Owner: coordinator
  Size: S
  Paths: `src/export/contracts.py`; new: `src/export/settings.py`, `tests/export/test_settings.py`
  Details:
    - Defaults: delimiter `,`, chunk size 1000 rows, row cap 100000.
    - A tenant override replaces the delimiter only; the chunk size is fixed.
  Accept: The defaults are importable constants and a tenant delimiter overrides the comma.
  Verify:
    - `python -m pytest tests/export/test_settings.py -q` → expect: 4 passed
    - `python -c "from export.settings import CHUNK_ROWS; print(CHUNK_ROWS)"` → expect: 1000
    - manual: the defaults match the table in the contracts note
  Result: dispatched 2026-12-02 agent impl-1
  Result: 2026-12-02 4 passed; CHUNK_ROWS prints 1000; defaults table checked by hand

- [x] **G001.3** — Publish the contracts note
  Objective: `docs/export.md` documents the contracts and the settings for the teams that will call the export.
  Traces: R1, D2
  Deps: G001.2 (predecessor)
  Owner: coordinator
  Size: S
  Paths: `docs/index.md`; new: `docs/export.md`
  Accept: The note names every contract type and the index links to it.
  Verify: `grep -c "ExportFormatter" docs/export.md` → expect: 1 or more
  Result: 2026-12-03 grep prints 4; docs index links to the note; merged as 3f9c2ab
