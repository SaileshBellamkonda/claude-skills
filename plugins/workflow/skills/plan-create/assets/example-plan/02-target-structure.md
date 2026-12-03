# Target structure - Add CSV export to the Contoso reporting service

This file is the design source of truth. When it disagrees with a research note or a report, this file and
`decisions.md` win.

## Goals and non-goals

- Goal: a Contoso user can download any report as an RFC 4180 CSV file, streamed, with the tenant's delimiter.
- Non-goal: XLSX, scheduled exports and emailed exports (see Deferred in the README).

## Design

The export lives in one package, `src/export/`. A caller asks the endpoint for `GET /reports/{id}/export?format=csv`;
the endpoint checks the caller's permission, builds an `ExportRequest`, picks the formatter registered for the format
and streams its output with a chunked response. The CSV formatter writes rows in chunks of 1000 and never holds the
whole report in memory. Delimiter and chunk size come from one settings module shared by the writer and the endpoint.

```text
src/export/contracts.py    ExportRequest, ExportFormatter (interface), registry
src/export/settings.py     delimiter, chunk size, row cap
src/export/csv_writer.py   CsvFormatter: quoting, escaping, streaming
src/export/endpoint.py     HTTP route, permission check, response streaming
tests/export/              one test module per source module
docs/export.md             the contracts note for other teams
```

### Contracts

- `ExportFormatter.write(request, rows) -> Iterator[bytes]`: yields encoded chunks, never the whole file.
- `ExportRequest(report_id, format, delimiter, tenant)`: immutable, built by the endpoint.
- `ExportFormatterRegistry.register(format, formatter)`: the endpoint looks formatters up by format name.

## Requirements

- **R1** — WHEN a user requests a report export in CSV format THE service SHALL return the report rows as an RFC 4180
  CSV file.
- **R2** — WHILE an export is streaming THE service SHALL hold at most one chunk of 1000 rows in memory.
- **R3** — IF the caller lacks the permission for the report THEN THE service SHALL answer 403 and return no rows.
- **R4** — WHERE a tenant configures a delimiter THE service SHALL use it in place of the comma.

## Contracts first

The contracts group is wave 1 and owned by the coordinator. The writer and the endpoint both build against
`ExportFormatter` and the settings module, so they start only after the contracts are merged and verified, and they
never edit the same file.

## Future roots

Paths that do not exist yet but that tasks may name without `new:`.

<!-- future-roots:begin -->
- `src/export/**`
- `tests/export/**`
<!-- future-roots:end -->
