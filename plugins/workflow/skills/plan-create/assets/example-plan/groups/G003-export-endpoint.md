# G003 — Export endpoint
Name: Export endpoint
Goal: A user can download a report as CSV, and a caller without the permission gets a 403.
Needs: G001
Wave: 2
Worktree: lane-b
Base: —
Status: todo      Commit: —
User gate: 1 decision, G003.2, default 403 with a JSON error body, due before G003.2
Conventions: _conventions.md#export
Priority: core
Risk: Streaming through the gateway can time out or buffer silently; a row cap and a large-response test guard it.
Rollback: Revert the lane's commits; the route disappears and no other endpoint changes.

## Tasks

- [ ] **G003.1** — Add the export route
  Objective: `GET /reports/{id}/export?format=csv` streams the formatter's chunks with a download filename.
  Traces: R1
  Deps: G001.3 (closes G001)
  Owner: agent:implementer
  Size: M
  Paths: new: `src/export/endpoint.py`, `tests/export/test_endpoint.py`
  Details:
    - Build an `ExportRequest` from the path and the query, look the formatter up in the registry and stream its chunks.
    - Answer 400 for a format with no registered formatter.
  Accept: The route returns 200 with `text/csv` and a `Content-Disposition` filename for a known report.
  Verify: `python -m pytest tests/export/test_endpoint.py -q -k route` → expect: 4 passed

- [ ] **G003.2** — Answer 403 without the report permission
  Objective: A caller who lacks the permission for the report gets 403 and receives no rows.
  Traces: R3
  Deps: G003.1 (predecessor)
  Owner: agent:implementer
  Size: S
  Paths: `src/export/endpoint.py`, `tests/export/test_endpoint.py`
  Accept: The permission check runs before any row is read, and the 403 body carries no report data.
  Verify:
    - `python -m pytest tests/export/test_endpoint.py -q -k permission` → expect: 3 passed
    - manual: the 403 body format matches the Owner's answer to the user gate

- [ ] **G003.3** — Cap the rows per export
  Objective: An export stops at the configured row cap and says so in a response header.
  Traces: R2
  Deps: G003.2 (predecessor)
  Owner: agent:implementer
  Size: S
  Paths: `src/export/endpoint.py`, `tests/export/test_endpoint.py`
  Accept: An export of more rows than the cap ends at the cap with an `X-Export-Truncated` header.
  Verify: `python -m pytest tests/export/test_endpoint.py -q -k cap` → expect: 2 passed
