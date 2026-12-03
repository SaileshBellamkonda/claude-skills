# G002 — CSV writer
Name: CSV writer
Goal: A formatter writes any report as streamed RFC 4180 CSV with the tenant's delimiter.
Needs: G001
Wave: 2
Worktree: lane-a
Base: —
Status: todo      Commit: —
User gate: —
Conventions: _conventions.md#export
Priority: core; critical path
Risk: Quoting edge cases (embedded quotes, bare CR) are easy to get subtly wrong; RFC-based table tests guard them.
Rollback: Revert the lane's commits; the registry then has no csv formatter and the endpoint answers 400.

## Tasks

- [ ] **G002.1** — Write the RFC 4180 quoting and escaping rules
  Objective: `CsvFormatter` quotes and escapes every cell exactly as RFC 4180 requires.
  Traces: R1, D1
  Deps: G001.3 (closes G001)
  Owner: agent:implementer
  Size: M
  Paths: new: `src/export/csv_writer.py`, `tests/export/test_csv_writer.py`
  Details:
    - Quote a cell that contains the delimiter, a double quote, CR or LF; double embedded quotes.
    - End every record with CRLF and write no trailing delimiter.
    - Register the formatter under the format name `csv`.
  Accept: A table-driven test of quoting cases passes and a sample report opens correctly in a spreadsheet.
  Verify:
    - `python -m pytest tests/export/test_csv_writer.py -q -k quoting` → expect: 6 passed
    - `make check` → expect: exit code 0
    - manual: open the sample output in a spreadsheet and confirm the cells line up
  Refs: research/export-formats.md

- [ ] **G002.2** — Stream rows in chunks of 1000
  Objective: The formatter reads and writes one chunk at a time and never holds the whole report.
  Traces: R2, AS1
  Deps: G002.1 (predecessor)
  Owner: agent:implementer
  Size: M
  Paths: `src/export/csv_writer.py`, `tests/export/test_csv_writer.py`
  Accept: A 50000-row input is written with at most one chunk of rows alive at a time.
  Verify: `python -m pytest tests/export/test_csv_writer.py -q -k streaming` → expect: 3 passed

- [ ] **G002.3** — Use the tenant's delimiter
  Objective: The formatter uses the delimiter of the request in place of the comma.
  Traces: R4, D2
  Deps: G002.2 (predecessor)
  Owner: agent:implementer
  Size: S
  Paths: `src/export/csv_writer.py`, `tests/export/test_csv_writer.py`
  Accept: A request with a semicolon delimiter yields semicolon-separated, correctly quoted output.
  Verify: `python -m pytest tests/export/test_csv_writer.py -q -k delimiter` → expect: 2 passed
