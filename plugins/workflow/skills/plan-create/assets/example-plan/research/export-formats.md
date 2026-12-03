# Export formats

> 02-target-structure.md and decisions.md win over this file. This note is input to a decision, not a decision.

Question: which CSV dialect should the export write, and what would an XLSX formatter need?
Written: 2026-12-03 by a research agent

## Findings

- RFC 4180 is the common baseline: comma delimiter, CRLF record ends, double-quote quoting with doubled embedded
  quotes (source: the RFC text).
- Locales with a decimal comma usually expect a semicolon delimiter in spreadsheets, which is why the delimiter is a
  per-tenant setting (source: spreadsheet vendor documentation, unverified for every version).
- A cell that starts with an equals sign, plus, minus or at sign can be read as a formula by a spreadsheet; this plan
  does not escape such cells because the export is data, not a document (decision left to the Owner if raised).

## Options

| Option | Fits when | Costs | Source |
|---|---|---|---|
| Plain CSV writer in the service | Only CSV is needed | Quoting rules to maintain | RFC 4180 |
| Library-backed XLSX writer | Users want formatting and types | A new dependency, a second streaming model | Library documentation |

## Recommendation

Ship CSV with a per-tenant delimiter now; keep XLSX dormant until the Owner names the Excel versions to support.

## Sources

- RFC 4180, the CSV media type definition.
