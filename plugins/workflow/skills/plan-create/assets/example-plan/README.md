# Add CSV export to the Contoso reporting service

Plan `export-csv`, created 2026-12-03 with plan.py 1.0.0. This is the bundled example plan of the plan-create skill: a
small, complete, valid plan set for a made-up product.

## Purpose

Let a Contoso user download any report as an RFC 4180 CSV file: a stable export contract first, then the CSV writer and
the HTTP endpoint in parallel, with an XLSX formatter parked until the Owner asks for it.

This folder is a working record. It is git-ignored and self-contained: nothing committed (code, tests, docs, commit
messages) may cite it, its paths or its ids. Restate the idea in the commit instead.

## Resume steps

1. Read this file, `01-execution-rules.md` and the last entries of `log.md`.
2. Run `python3 -I scripts/plan.py validate` from the plan folder and fix every error before touching anything.
3. Run `python3 -I scripts/plan.py status` for the dashboard, open questions and WIP, then `ready` for the tasks that
   can start now.
4. Dispatch with the lane brief in `briefs/lane-brief.md`; after each task run `plan.py tick` (never edit marks or
   Result lines by hand).
5. Append a dated entry to `log.md` after every working session.

## Start prompt

Paste this to start or resume execution in a fresh session:

```text
Execute the export-csv plan in this folder. Read README.md, 01-execution-rules.md and the tail of log.md first. You
are the coordinator: dispatch lane agents with briefs/lane-brief.md, review their reports, commit, run `make check`, and
tick tasks with scripts/plan.py. Follow strict start. Never push. Park owner questions in PENDING.md and keep going.
```

## Order and lanes

Wave 1 is the contracts group, done by the coordinator alone: the `ExportFormatter` interface, the shared settings and
the contracts note. Wave 2 runs two groups in parallel on separate lanes once the contracts are merged and verified
(strict start): the CSV writer on `lane-a` and the HTTP endpoint on `lane-b`. They share no file. The XLSX group is
dormant: its single task is blocked until the Owner asks for XLSX and answers the open question about Excel versions.

## Verification

The gate is `make check` (lint, type check and the whole test suite). Wave close runs it on the merged result. The
end-to-end acceptance check is a request for a 5000-row report that returns a valid CSV while memory stays flat.

## Risks

- Very large reports time out at the gateway. Mitigation: stream in 1000-row chunks (RK1).
- The reporting database is shared with the dashboards. Mitigation: exports read from the replica only (HZ1).

## Deferred

- XLSX output, until the Owner asks (D1).
- Scheduled and emailed exports.

## Task format

Task blocks, fields, marks, the chain rule, the Verify grammar and the Definition of Ready and Done are specified in
[groups/_conventions.md](groups/_conventions.md). `plan.py validate` enforces them.

## Groups

<!-- groups-table:begin -->
4 groups, 10 task keys (3 done, 0 in progress, 1 blocked, 0 dropped).

| Wave | Group | Short name | Worktree | Needs | Tasks | Status |
|---|---|---|---|---|---|---|
| 1 | [G001](groups/G001-contracts.md) | Contracts | coordinator | — | 3 | done |
| 2 | [G002](groups/G002-csv-writer.md) | CSV writer | lane-a | G001 | 3 | todo |
| 2 | [G003](groups/G003-export-endpoint.md) | Export endpoint | lane-b | G001 | 3 | todo |
| 2 | [G004](groups/G004-excel-export-dormant.md) | Excel export | lane-a | G001 | 1 | blocked |
<!-- groups-table:end -->

## Dashboard

<!-- dashboard:begin -->
| Group | Status | Done | Open | Blocked | Next |
|---|---|---|---|---|---|
| G001 | done | 3/3 | 0 | 0 | — |
| G002 | todo | 0/3 | 3 | 0 | G002.1 |
| G003 | todo | 0/3 | 3 | 0 | G003.1 |
| G004 | blocked | 0/1 | 0 | 1 | — |
<!-- dashboard:end -->

## User gates

<!-- user-gates:begin -->
| Group | Gate |
|---|---|
| G003 | 1 decision, G003.2, default 403 with a JSON error body, due before G003.2 |
<!-- user-gates:end -->

## Coverage

<!-- coverage:begin -->
| Requirement | Tasks |
|---|---|
| R1 | G001.1, G001.3, G002.1, G003.1 |
| R2 | G002.2, G003.3 |
| R3 | G003.2 |
| R4 | G001.2, G002.3 |
<!-- coverage:end -->
