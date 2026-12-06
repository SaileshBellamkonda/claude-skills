# Date and time functions

Lookup catalog of the built-in current-time, truncation, extraction, time zone, construction, formatting and series
functions with the interval and DST rules that bite; open it when writing time-based queries, bucketing or audit
timestamps.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Current time](#current-time)
- [Truncate, bin, extract](#truncate-bin-extract)
- [Time zones](#time-zones)
- [Construct and convert](#construct-and-convert)
- [Interval arithmetic and DST](#interval-arithmetic-and-dst)
- [to_char, to_date, to_timestamp](#to_char-to_date-to_timestamp)
- [Series, random and special values](#series-random-and-special-values)
- [Sources](#sources)

## Current time

| Name | Returns | Clock | Gotcha |
|---|---|---|---|
| `now()` | `timestamptz` | Transaction start | Traditional spelling of `transaction_timestamp()`; identical to `CURRENT_TIMESTAMP` |
| `CURRENT_TIMESTAMP`, `CURRENT_TIMESTAMP(p)` | `timestamptz` | Transaction start | `p` rounds to 0 to 6 fractional digits; no parentheses when written without `p` |
| `transaction_timestamp()` | `timestamptz` | Transaction start | Same value for every statement in the transaction |
| `statement_timestamp()` | `timestamptz` | Receipt of the latest client command | Equals the transaction start only for its first statement |
| `clock_timestamp()` | `timestamptz` | Wall clock | Changes inside a single statement; not stable, so never use it in an index or a generated column |
| `timeofday()` | `text` | Wall clock | Text, not a timestamp; avoid |
| `CURRENT_DATE` | `date` | Transaction start | Date in the session `TimeZone` |
| `CURRENT_TIME[(p)]` | `timetz` | Transaction start | Avoid `timetz` |
| `LOCALTIMESTAMP[(p)]` | `timestamp` | Transaction start | No zone: do not store it |
| `LOCALTIME[(p)]` | `time` | Transaction start | |

- A long transaction, or a pooled connection that never commits, makes `now()` stale. Use `clock_timestamp()` for
  "when did this row really change" inside a procedure that runs for a long time.
- `'now'::timestamptz` and `'today'`, `'tomorrow'` are converted when parsed; in a column `DEFAULT` the literal is
  frozen at DDL time. Write `DEFAULT now()` and `CURRENT_DATE + 1`.
- Audit columns: `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`; stamp updates in a trigger with `now()` unless the
  per-row wall clock matters.

## Truncate, bin, extract

| Name | Signature | Returns | Since | Gotcha |
|---|---|---|---|---|
| `date_trunc` | `date_trunc(field, timestamp)` | `timestamp` | all | Fields: `microseconds`, `milliseconds`, `second`, `minute`, `hour`, `day`, `week`, `month`, `quarter`, `year`, `decade`, `century`, `millennium` |
| `date_trunc` | `date_trunc(field, timestamptz [, zone])` | `timestamptz` | zone form 12 | Without `zone` it truncates in the session zone, so the result depends on `TimeZone`; with `zone` it is immutable (since 16) and can back an expression index |
| `date_trunc` | `date_trunc(field, interval)` | `interval` | all | |
| `date_bin` | `date_bin(stride interval, source, origin)` | `timestamp` or `timestamptz` | 14 | Arbitrary buckets such as 15 minutes; stride must be positive and cannot contain months or years |
| `extract` | `extract(field FROM source)` | `numeric` | 14 | Before 14 it returned `double precision`; sources are `timestamp`, `timestamptz`, `date`, `time`, `interval` |
| `date_part` | `date_part(text, source)` | `double precision` | all | Historical; use `extract` |

`extract` fields: `century`, `day`, `decade`, `dow`, `doy`, `epoch`, `hour`, `isodow`, `isoyear`, `julian`,
`microseconds`, `millennium`, `milliseconds`, `minute`, `month`, `quarter`, `second`, `timezone`, `timezone_hour`,
`timezone_minute`, `week`, `year`.

- `dow` is Sunday 0 to Saturday 6; `isodow` is Monday 1 to Sunday 7.
- `week` is the ISO week, so pair it with `isoyear`, not `year`, around New Year.
- `second` includes fractions; `microseconds` and `milliseconds` are the seconds field scaled, not a total.
- `epoch` of a `timestamptz` is seconds since 1970-01-01 UTC; of an `interval` it is the total length.
- Infinite inputs give `Infinity` for monotonic fields (`epoch`, `julian`, `year`, `isoyear`, `decade`, `century`,
  `millennium`) and NULL for the rest.
- Date-range bucketing: prefer a half-open `ts >= date_trunc(...) AND ts < date_trunc(...) + interval '1 month'` over
  `BETWEEN` (the wiki warns about `BETWEEN` with timestamps).

```sql
SELECT date_trunc('month', o.created_at, 'Europe/London') AS month_start, count(*)
FROM sales.orders o
GROUP BY 1;

SELECT date_bin('15 minutes', o.created_at, TIMESTAMPTZ '2001-01-01 00:00:00+00') AS bucket, count(*)
FROM sales.orders o
GROUP BY 1;
```

## Time zones

- `timestamptz` stores UTC. "The originally stated or assumed time zone is not retained and cannot be retrieved
  later." Output is rendered in the session `TimeZone`. `timestamp` stores the wall-clock digits only.
- Set the zone per transaction with `SET LOCAL TimeZone = 'Europe/London'` or `set_config('TimeZone', ..., true)`.

| Expression | Input | Returns | Since |
|---|---|---|---|
| `ts AT TIME ZONE zone` | `timestamp` | `timestamptz` (interprets the wall clock in `zone`) | all |
| `tstz AT TIME ZONE zone` | `timestamptz` | `timestamp` (the wall clock in `zone`) | all |
| `ts AT LOCAL`, `tstz AT LOCAL` | either | shorthand for `AT TIME ZONE` the session zone | 17 |
| `timezone(zone, ts)` | either | function form of `AT TIME ZONE` | all |
| `timezone(ts)` | either | function form of `AT LOCAL` | 17 |

- `zone` can be a name (`'America/Denver'`) or an interval (`INTERVAL '-08:00'`). Use IANA names, not abbreviations:
  abbreviations are looked up in the session first (since 18) and then in `timezone_abbreviations`.
- A POSIX-style string such as `'+05'` means UTC minus 5, the opposite of ISO. Prefer an interval for numeric offsets.
- Local calendar day of a UTC instant: `(o.created_at AT TIME ZONE 'Europe/London')::date`. Index that expression
  separately if you filter on it (`AT TIME ZONE` with a constant zone is immutable).
- `CAST(ts AS date)` on a `timestamptz` uses the session zone and is only stable, so it cannot back an index.

## Construct and convert

| Name | Signature | Returns | Notes |
|---|---|---|---|
| `make_date` | `make_date(year int, month int, day int)` | `date` | Negative year means BC |
| `make_time` | `make_time(hour int, min int, sec double precision)` | `time` | |
| `make_timestamp` | `make_timestamp(year, month, mday, hour, min, sec double precision)` | `timestamp` | |
| `make_timestamptz` | `make_timestamptz(year, month, mday, hour, min, sec double precision [, timezone text])` | `timestamptz` | Without `timezone` uses the session zone |
| `make_interval` | `make_interval(years, months, weeks, days, hours, mins, secs double precision)` | `interval` | All parameters named and default 0: `make_interval(days => 10)` |
| `age` | `age(timestamp, timestamp)`, `age(timestamp)` | `interval` | Symbolic "years months days"; the one-argument form subtracts from `CURRENT_DATE` midnight |
| `justify_days` / `justify_hours` / `justify_interval` | `justify_days(interval)` | `interval` | 30 days to a month; 24 hours to a day; both with sign fixes |
| `isfinite` | `isfinite(date \| timestamp \| interval)` | boolean | False for `infinity` and `-infinity` |
| `to_timestamp` | `to_timestamp(double precision)` | `timestamptz` | Unix epoch seconds |
| `date_add` / `date_subtract` | `date_add(timestamptz, interval [, zone])` | `timestamptz` | Add an interval in a named zone, honouring that zone's DST (since 16) |
| `OVERLAPS` | `(s1, e1) OVERLAPS (s2, e2)` | boolean | Half-open periods: ranges sharing only an endpoint do not overlap; for indexed overlap use range types and `&&` |

Prefer `tstzrange` columns with an `EXCLUDE USING gist` constraint over two timestamp columns plus `OVERLAPS`; see
[constraints-keys.md](../schema/constraints-keys.md).

## Interval arithmetic and DST

An `interval` is stored as three fields: months, days, microseconds. Adding it to a `timestamp` or `timestamptz`
applies months first (clamping the day of month), then days (keeping local time), then microseconds literally.

| Expression | Result | Why |
|---|---|---|
| `DATE '2024-03-31' + interval '1 month'` | `2024-04-30` | Day clamps to the end of the shorter month |
| `DATE '2024-03-31' + interval '2 months'` | `2024-05-31` | Months apply to the original date, not stepwise |
| `timestamptz '2005-04-02 12:00-07' + interval '1 day'` (session `America/Denver`) | `2005-04-03 12:00:00-06` | Day is a calendar day: local time is kept across the DST jump |
| `... + interval '24 hours'` | `2005-04-03 13:00:00-06` | Hours are elapsed time |
| `timestamp '2001-09-29 03:00' - timestamp '2001-07-27 12:00'` | `63 days 15:00:00` | Subtraction never returns months |

- Use `'1 day'` for "same wall-clock tomorrow" and `'24 hours'` for elapsed time; both in the session zone, so pin
  `TimeZone` first.
- `age()` and `justify_*` give months of 30 days; never use them for billing durations. Use `extract(epoch FROM ...)`
  for exact seconds.
- `interval` accepts `infinity` (since 17), and `ago` may appear only at the end of an interval literal (since 17).
- Interval output style (`IntervalStyle`): `postgres` (default), `postgres_verbose`, `sql_standard`, `iso_8601`.
  Drivers usually need `iso_8601` or binary format to avoid ambiguity.

## to_char, to_date, to_timestamp

| Function | Signature | Returns |
|---|---|---|
| `to_char` | `to_char(timestamp \| timestamptz \| interval \| numeric, text)` | `text` |
| `to_date` | `to_date(text, text)` | `date` |
| `to_timestamp` | `to_timestamp(text, text)` | `timestamptz` |
| `to_number` | `to_number(text, text)` | `numeric` |

Date and time patterns:

| Pattern | Meaning | Pattern | Meaning |
|---|---|---|---|
| `YYYY` `YY` `Y` | year (last 4, 2, 1 digits) | `IYYY` `IW` `ID` | ISO year, ISO week, ISO day of week (Monday 1) |
| `MM` | month 01-12 | `Month` `Mon` | month name, abbreviation (case follows pattern) |
| `DD` | day of month | `DDD` | day of year |
| `D` | day of week, Sunday 1 | `Day` `Dy` | day name, abbreviation |
| `HH24` | hour 00-23 | `HH` `HH12` | hour 01-12 (pair with `AM`/`PM`) |
| `MI` `SS` | minute, second | `MS` `US` | milliseconds, microseconds |
| `FF1` to `FF6` | fractional seconds | `SSSS` | seconds past midnight |
| `Q` `WW` `W` | quarter, week of year, week of month | `CC` `J` | century, Julian day |
| `TZ` `TZH` `TZM` | zone abbreviation, hours, minutes | `OF` | offset from UTC (`hh` or `hh:mi`) |

Modifiers: `FM` prefix (fill mode, affects only the next pattern; drops padding), `TH`/`th` suffix (ordinal), `FX`
prefix (fixed format, must be first), `TM` prefix (translation to `lc_time` names). `SP` is not implemented.

```sql
SELECT to_char(now(), 'YYYY-MM-DD"T"HH24:MI:SSOF');          -- literal T in double quotes
SELECT to_char(o.created_at AT TIME ZONE 'UTC', 'IYYY-"W"IW') FROM sales.orders o;
SELECT to_date('05 Dec 2000', 'DD Mon YYYY');                -- 2000-12-05
SELECT to_char(1485, 'FM9,999.00');                          -- 1,485.00
```

- `to_date` and `to_timestamp` are lenient: letter case ignored, separators match any single separator, extra
  spaces skipped, weekday and quarter fields accepted but ignored. Two-digit years land nearest 2020 (`95` is 1995).
  Validate user input with a `CHECK` or with `make_date`, which raises on impossible dates.
- Since PostgreSQL 12 only letters, not arbitrary punctuation, can be skipped as literal input text.
- `to_timestamp` accepts `TZ` and `OF` (since 17): `TZ` takes abbreviations or numeric offsets, `OF` numeric only.
- `to_char` numeric patterns: `9` (blank if leading zero), `0` (always), `.` `,` (exact), `D` `G` (locale), `S` `PR` `MI`
  `PL` `SG`, `L`, `V`, `EEEE`, `RN`; `RN` also works in `to_number` (since 18). `V` cannot be combined with a decimal
  point and `EEEE` must end the template.
- `to_char(timestamptz, ...)` renders in the session zone; stamp output formats with an explicit
  `AT TIME ZONE` when the audience has a fixed zone.

## Series, random and special values

| Name | Signature | Returns | Since | Gotcha |
|---|---|---|---|---|
| `generate_series` | `generate_series(start, stop [, step])` for integer, bigint, numeric | set | all | Zero rows if any input is NULL or the direction is wrong; step 0 errors |
| `generate_series` | `generate_series(timestamp, timestamp, interval)` | `setof timestamp` | all | |
| `generate_series` | `generate_series(timestamptz, timestamptz, interval [, zone text])` | `setof timestamptz` | zone arg 16 | Without `zone`, `'1 day'` steps use the session zone; pass the zone for DST-correct daily series |
| `random` | `random()` | `double precision` in [0, 1) | all | |
| `random` | `random(min, max)` for integer, bigint, numeric | same type | 17 | Both bounds inclusive; numeric keeps the larger number of fractional digits |
| `random` | `random(min, max)` for `date`, `timestamp`, `timestamptz` | same type | 19 | Inclusive; shares the generator with `setseed(double precision)` |

```sql
SELECT g.day::date
FROM generate_series(TIMESTAMPTZ '2024-10-26 00:00 Europe/London',
                     TIMESTAMPTZ '2024-10-30 00:00 Europe/London',
                     INTERVAL '1 day',
                     'Europe/London') g (day);
```

Special input values: `infinity`, `-infinity` (date, timestamp, and interval since 17), `epoch`
(`1970-01-01 00:00:00+00`), `now`, `today`, `tomorrow`, `yesterday`, `allballs`. `infinity` sorts after every timestamp;
use it as an open-ended `valid_to` only when ranges are not an option. `timestamp` and `interval` accept a precision
of 0 to 6; resolution is 1 microsecond, range 4713 BC to 294276 AD. Since 16 `+infinity` is accepted as input, and
`epoch` or `infinity` combined with other fields is rejected.

## Sources

- https://www.postgresql.org/docs/current/functions-datetime.html
- https://www.postgresql.org/docs/current/functions-formatting.html
- https://www.postgresql.org/docs/current/datatype-datetime.html
- https://www.postgresql.org/docs/current/functions-srf.html
- https://www.postgresql.org/docs/current/functions-math.html
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
