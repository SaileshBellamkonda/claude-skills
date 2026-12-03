# Time, identifiers, and text crates

jiff vs chrono vs time, time zones, instants vs wall clocks, uuid/ulid, regex, and unicode-segmentation.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Defaults
- Date and time
- Instant vs wall clock
- Identifiers
- regex
- unicode-segmentation
- Feature flags
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

## Defaults

Default: `jiff` for date/time (`Timestamp` for instants, `ZonedDateTime` for calendar math in a time zone), `uuid` v7
for sortable ids and v4 for opaque random ones, `regex` compiled once, `std::time::Instant` for durations. Project
conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| jiff | 1.1.0 | 1.85 | date/time, time zones, spans (default choice, 1.x semver-stable) |
| time | 0.3.55 | 1.88 | alternative when already used or minimal deps are required |
| chrono | 0.4.45 | 1.62 | existing code only: flagged unmaintained (RUSTSEC-2026-0543); `chrono-tz` and `humantime` too |
| uuid | 1.29.3 | 1.89 | UUIDs (features `v4`, `v7`, `serde`) |
| ulid | 3.0.0 | none declared | ULIDs (26-char sortable ids) |
| regex | 1.13.2 | 1.65 | linear-time regular expressions |
| unicode-segmentation | 1.13.3 | 1.85 | grapheme clusters and word boundaries |

## Date and time

Model the type to the meaning: an instant in time is `Timestamp` (store, compare, send as RFC 3339 UTC); a civil
date/time with no zone is `civil::Date`/`civil::DateTime` (birthdays, "09:00 daily"); calendar arithmetic and display
in a zone use `ZonedDateTime`. Adding `Span::new().days(1)` to a zoned value keeps the wall-clock time across DST
changes, while `hours(24)` adds elapsed time. On Unix jiff reads the system tz database (`tzdb-zoneinfo`);
`tzdb-bundle-platform` bundles one only where none exists (Windows).

```rust
use jiff::civil::date;
use jiff::{Span, Timestamp, ZonedDateTime};
use serde::{Deserialize, Serialize};

#[derive(Debug, Serialize, Deserialize)]
struct Event {
    at: Timestamp, // RFC 3339 on the wire
}

fn main() -> Result<(), jiff::Error> {
    let ev: Event = serde_json::from_str(r#"{"at":"2026-03-08T07:00:00Z"}"#).unwrap();
    println!("{} {}", Timestamp::now() > ev.at, serde_json::to_string(&ev).unwrap());

    // 2026-03-08 is the US spring-forward day.
    let start: ZonedDateTime = date(2026, 3, 8).at(1, 30, 0, 0).in_tz("America/New_York")?;
    let later = start.checked_add(Span::new().hours(1))?;
    println!("{start} -> {later}"); // 01:30-05:00 -> 03:30-04:00
    println!("{}", start.checked_add(Span::new().days(1))?); // next calendar day, same wall time
    let ts: Timestamp = "2026-03-08T12:00:00Z".parse()?;
    println!("{}", ts.in_tz("Asia/Tokyo")?);
    Ok(())
}
```

Rules: store and transmit UTC instants (RFC 3339), keep the IANA zone name (not a fixed offset) when future local times
must stay correct, convert to a zone only at the edge, and handle DST gaps/folds explicitly (jiff's default
disambiguation is "compatible"; use `in_tz` results, not manual offsets). Never subtract wall-clock times and call it
elapsed time.

```rust
use time::format_description::well_known::Rfc3339;
use time::{Duration, OffsetDateTime};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let later = OffsetDateTime::now_utc() + Duration::hours(1);
    let s = later.format(&Rfc3339)?; // needs feature `formatting`
    assert_eq!(OffsetDateTime::parse(&s, &Rfc3339)?, later); // needs feature `parsing`
    Ok(())
}
```

`time` has no built-in tz database: it models UTC offsets (`OffsetDateTime`) only; use jiff when named zones matter.

chrono-to-jiff mapping for migrations:

| chrono | jiff |
|---|---|
| `Utc::now()`, `DateTime<Utc>` | `Timestamp::now()`, `Timestamp` |
| `DateTime<Tz>` + `chrono-tz` | `ZonedDateTime` (tz database built in) |
| `NaiveDate` / `NaiveDateTime` | `civil::Date` / `civil::DateTime` |
| `TimeDelta` / `Duration` | `SignedDuration` (exact) or `Span` (calendar units) |

## Instant vs wall clock

`std::time::Instant` is monotonic: use it for elapsed time, timeouts, and rate limits; it never goes backwards and has
no calendar meaning. `SystemTime` and `Timestamp::now()` are wall clock: they can jump (NTP, manual changes), so never
use them to measure durations or order events across hosts. In async code use `tokio::time::{Instant, sleep, timeout}`.
Inject a clock (a trait or a `Fn() -> Timestamp`) so tests do not sleep.

## Identifiers

| Need | Use |
|---|---|
| Database primary key, time-ordered | `Uuid::now_v7()` (feature `v7`): index-friendly, reveals creation time |
| Opaque token or correlation id | `Uuid::new_v4()` (feature `v4`): fully random |
| Human-copyable sortable id | `ulid::Ulid::generate()` (3.0: there is no `Ulid::new()`) |
| Secrets (session, API keys) | at least 128 bits from a CSPRNG (`rand` `rng()`), not a UUID/ULID, hashed at rest |

```rust
use std::sync::LazyLock;

use regex::{Regex, RegexBuilder};
use unicode_segmentation::UnicodeSegmentation;
use uuid::Uuid;

// Compile once: `Regex::new` is expensive; matching is linear in the haystack.
static ID_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^(?<prefix>[a-z]{2,8})-(?<num>\d+)$").expect("valid regex"));

fn parse_id(s: &str) -> Option<(&str, u64)> {
    let caps = ID_RE.captures(s)?;
    Some((caps.name("prefix")?.as_str(), caps["num"].parse().ok()?))
}

// A pattern supplied by a user: cap the compiled program size.
fn user_regex(pattern: &str) -> Result<Regex, regex::Error> {
    RegexBuilder::new(pattern).size_limit(1 << 20).build()
}

fn main() {
    assert_eq!(parse_id("ord-42"), Some(("ord", 42)));
    assert!(user_regex("(a+)+$").is_ok()); // linear-time engine: no catastrophic backtracking
    println!("{} {}", Uuid::now_v7(), Uuid::new_v4());

    let s = "e\u{301}a\u{1F1E9}\u{1F1EA}"; // e + combining acute, a, German flag
    assert_eq!(s.chars().count(), 5);
    assert_eq!(s.graphemes(true).count(), 3);
}
```

## regex

The `regex` crate guarantees time linear in the haystack (no backtracking blowup, so no ReDoS from matching), but
compilation costs time and memory proportional to the pattern and its Unicode classes. Compile once into a `static
LazyLock<Regex>` (std since 1.80) and never inside a loop or request path. For untrusted patterns set
`RegexBuilder::size_limit` (and `dfa_size_limit`) and cap the pattern length. Use `regex::bytes::Regex` for non-UTF-8
input, `RegexSet` to test many patterns in one pass, and named groups (`(?<name>..)`, `caps["name"]`) rather than
indexes. The engine has no lookaround or backreferences; reach for the `fancy-regex` crate only when you truly need
them, and note that its backtracking can be slow on hostile input. `regex-lite` trades speed and Unicode for a much
smaller binary and compile time.

## unicode-segmentation

User-perceived characters are grapheme clusters, not `char`s: use `s.graphemes(true)` (extended clusters) to count,
truncate, or reverse text shown to users; `s.unicode_words()` and `split_word_bounds()` for word boundaries. Normalize
before comparing text that may arrive composed or decomposed (the `unicode-normalization` crate).

## Feature flags

- jiff: defaults are `std`, `tz-system`, `tz-fat`, `tzdb-bundle-platform`, `tzdb-zoneinfo`, `tzdb-concatenated`,
  `perf-inline`; add `serde` for (de)serialization. Set `default-features = false` plus `alloc`/`std` and one `tzdb-*`
  source for `no_std` or slim builds; `js` for wasm.
- uuid: no generation features by default: enable `v4`/`v7` (and `serde`); `v7` pulls in randomness.
- time: opt in to `formatting`, `parsing`, `macros`, `serde`, `local-offset` explicitly.
- regex: `unicode` features are on by default; disable unused ones (`default-features = false`, `std`, `perf`) to
  shrink binaries.

## Pitfalls

- Storing local time without a zone, or an offset instead of an IANA zone name, for future events.
- Using `SystemTime`/`Timestamp` differences as durations (the clock can step backwards).
- Parsing user dates with ambiguous formats; require RFC 3339 on the wire.
- Compiling a `Regex` per call; interpolating user text into a pattern without `regex::escape`.
- Using UUID v7 where leaking creation time matters, or treating any UUID/ULID as a secret.
- Slicing strings by byte index at user-visible boundaries (panics on non-char boundaries; splits graphemes).

## Recent breaking changes

| Change | Migration |
|---|---|
| jiff 0.2 -> 1.0 (2026-11-15): `Zoned` renamed `ZonedDateTime`; `Timestamp::to_zoned` -> `to_zoned_datetime`; `Timestamp - Timestamp` returns `SignedDuration`; `Timestamp` to `SystemTime` is fallible; MSRV 1.85 | rename types and methods; handle new `Result`s |
| ulid 2 -> 3: `Ulid::new()` gone; use `Ulid::generate()` | rename call sites |
| chrono flagged unmaintained (2026-09) | plan a move to jiff; existing code keeps working |

## Performance notes

- `Regex` is cheap to clone (shared program) but costly to build; reuse `Captures` locations with `captures_read` in
  hot loops and prefer `is_match`/`find` when groups are not needed.
- jiff and `Instant` calls are cheap; avoid reparsing the same format string (`strptime`/`strftime` per item): parse
  RFC 3339 directly via `str::parse`.
- UUID v7 keeps B-tree inserts mostly append-only; random v4 primary keys cause page splits and cache misses.
- Grapheme segmentation is much slower than `chars()`: segment only when user-visible boundaries matter.

## Sources

- https://docs.rs/jiff/1.1.0/jiff/ ; https://github.com/BurntSushi/jiff/blob/master/CHANGELOG.md
- https://docs.rs/time/0.3.55/time/ ; https://github.com/chronotope/chrono/issues/1768
- https://docs.rs/uuid/1.29.3/uuid/ ; https://docs.rs/ulid/3.0.0/ulid/
- https://docs.rs/regex/1.13.2/regex/ ; https://docs.rs/unicode-segmentation/1.13.3/unicode_segmentation/

Verified against Rust 1.100.1, jiff 1.1.0, time 0.3.55, uuid 1.29.3, ulid 3.0.0, regex 1.13.2, unicode-segmentation 1.13.3 on 2026-12-03.
