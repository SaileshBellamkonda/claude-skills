# G004 — Excel export
Name: Excel export
Goal: A formatter writes any report as an XLSX workbook, once the Owner asks for it.
Needs: G001
Wave: 2
Worktree: lane-a
Base: —
Status: blocked      Commit: —
User gate: —
Conventions: _conventions.md#export
Priority: later; waits for the Owner
Risk: An XLSX library adds a heavy dependency and a second streaming model; revisit after the Owner answers Q2.
Rollback: Nothing is built yet; if started and abandoned, drop the task and delete the new files.

## Tasks

- [!] **G004.1** — Add an XLSX formatter
  Trigger: the Owner asks for XLSX output and answers the open question about Excel versions
  Objective: `XlsxFormatter` writes a report as an XLSX workbook through the same registry as the CSV formatter.
  Traces: D1
  Deps: G001.3 (closes G001)
  Owner: agent:implementer
  Size: M
  Paths: new: `src/export/xlsx_writer.py`, `tests/export/test_xlsx_writer.py`
  Accept: The workbook opens in the supported Excel versions with one sheet and a header row.
  Verify: `python -m pytest tests/export/test_xlsx_writer.py -q` → expect: 5 passed
  Refs: research/export-formats.md
  Open question: Q2
