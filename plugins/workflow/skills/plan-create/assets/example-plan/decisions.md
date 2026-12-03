# Decisions - Add CSV export to the Contoso reporting service

Ids are sparse and never reused. A change adds a new entry and marks the old one `(superseded by <id>)`; a task must
never trace a superseded entry.

## Context

Contoso users copy report tables into spreadsheets by hand. Support wants a download button. The reporting service is
a shared, read-heavy service, so the export must stream and must not load the primary database.

## Goals

- A CSV download for every report, correct for quotes, commas and newlines inside cells.
- No change to how reports are computed.

## Owner decisions

- **D1** (2026-12-03) — CSV is the only export format in this plan; XLSX is deferred until the Owner asks for it.
- **D2** (2026-12-03) — Delimiter and chunk size live in one settings module shared by the writer and the endpoint.

## Planner choices

- **P1** — Strict start is the default: a dependent group starts only after the groups in its Needs are merged and
  verified (plan-config `start-rule: strict`). Approved with the plan.

## Assumptions

- **AS1** — Reports fit a chunked streaming model. Default: chunk size 1000 rows. Validate by: G002.2. Break
  trigger: a single row larger than 1 MB.

## Risks

- **RK1** — Very large exports time out at the gateway. Mitigation: stream in chunks and cap rows per export.

## Hazards

- **HZ1** — The reporting database is shared with the dashboards: exports read from the replica and never write.

## Open questions

- **Q1** [answered → D1] — Does the first release need XLSX as well as CSV?
- **Q2** [open] — Which Excel versions must the XLSX export support? Recommended: the current and previous major
  version. Research: research/export-formats.md

## Owner's own words

> "Support just wants a download button for the report tables. CSV is enough for now." (2026-12-03)

## Glossary

- **Chunk**: a block of at most 1000 rows written to the response before the next block is read.
- **Gate**: the one command that builds and tests the project (`make check`).
