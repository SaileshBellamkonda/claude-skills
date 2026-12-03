# Property tests, snapshots, fakes and parameterized tests

Use proptest for invariants over many inputs, insta for large outputs, hand-written fakes for collaborators, rstest
for case tables.

Applies to: Rust 1.85-1.100.1, edition 2024. Crates: proptest 1.12.0, quickcheck 1.1.0, insta 1.49.0, mockall 0.15.0,
rstest 0.29.1, test-case 3.4.1.

## Contents

- Defaults
- proptest
- insta snapshots
- Fakes versus mockall
- rstest
- Performance notes
- Sources

## Defaults

Default: project conventions win; otherwise pick by the question the test asks.

| Question | Tool |
| --- | --- |
| Does this invariant hold for all inputs (round-trip, idempotence, no panic, ordering)? | proptest |
| Does the output (text, JSON, debug dump) still look as reviewed? | insta |
| How does my code behave when a collaborator returns X? | Hand-written fake behind a trait |
| Must my code call a collaborator exactly N times with given arguments? | mockall (sparingly) |
| Same assertion over a table of inputs, or a fixture shared by tests | rstest |

## proptest

Strategies generate inputs; on failure proptest shrinks to a minimal case and persists the seed.

```rust
use proptest::prelude::*;

fn encode(key: &str, value: &str) -> String {
    format!("{key}={value}")
}

fn decode(s: &str) -> Option<(&str, &str)> {
    s.split_once('=').filter(|(k, _)| !k.is_empty())
}

fn small_or_big() -> impl Strategy<Value = u32> {
    prop_oneof![9 => 0_u32..100, 1 => 100_000_u32..1_000_000]
}

proptest! {
    #![proptest_config(ProptestConfig { cases: 128, ..ProptestConfig::default() })]

    #[test]
    fn roundtrips(key in "[a-z]{1,8}", value in "[a-z0-9 ]{0,16}") {
        let line = encode(&key, &value);
        prop_assert_eq!(decode(&line), Some((key.as_str(), value.as_str())));
    }

    #[test]
    fn decode_never_panics(s in ".*") {
        let _ = decode(&s);
    }

    #[test]
    fn quotient_never_exceeds_dividend(a in small_or_big(), b in 0_u32..100) {
        prop_assume!(b != 0); // discards ~1% of cases; never filter most of the space
        prop_assert!(a / b <= a);
    }
}
```

| Piece | Use |
| --- | --- |
| `any::<T>()`, ranges `0..10`, regex strings `"[a-z]{1,8}"` | Built-in strategies; `".*"` = arbitrary text |
| `.prop_map`, `.prop_flat_map`, `.prop_filter(why, f)`, `prop_compose!` | Transform, depend on, constrain or name a strategy |
| `prop_oneof![w => s, ...]`, `Just(v)` | Weighted choice, constants |
| `prop_assert!`, `prop_assert_eq!` | Fail the case with shrinking (do not use plain `assert!` inside) |
| `prop_assume!(cond)` | Discard a case; many discards abort the run: generate valid input instead of filtering |

- Cases per test: 256 (`ProptestConfig::cases`); override per run with `PROPTEST_CASES=2000`.
- Regression files: a failing seed goes to `proptest-regressions/<source path>.txt` (parallel to `src/`) and is
  replayed first on every later run: commit it. A test outside `src/` warns and writes the file beside the test.
- Never mask a failure with a fixed `PROPTEST_RNG_SEED`. quickcheck 1.1.0 is lighter (no regression files).

## insta snapshots

Use a snapshot when asserting a large or structured output by hand would be noisy. Review every change in the diff:
accepting blindly makes the test a rubber stamp. Macros: `assert_snapshot!` (text), `assert_debug_snapshot!` (`Debug`),
`assert_json_snapshot!` (`Serialize`). Features: `json`, `redactions`, `yaml`, `ron`, `toml`, `filters`.

```rust
#[cfg(test)]
mod tests {
    use insta::{assert_json_snapshot, assert_snapshot};
    use serde::Serialize;

    #[derive(Serialize)]
    struct Report {
        id: u64,
        title: &'static str,
        tags: Vec<&'static str>,
    }

    fn report() -> Report {
        Report { id: 7, title: "Weekly", tags: vec!["ops"] }
    }

    #[test]
    fn text_snapshot() {
        assert_snapshot!(report().tags.join(", "), @"ops");
    }

    // Redact unstable fields (ids, timestamps) so the snapshot is deterministic. Needs `redactions`.
    #[test]
    fn json_snapshot_with_redaction() {
        assert_json_snapshot!(report(), { ".id" => "[id]" }, @r#"
        {
          "id": "[id]",
          "title": "Weekly",
          "tags": [
            "ops"
          ]
        }
        "#);
    }
}
```

Workflow (`cargo install --locked cargo-insta`, same version line as the crate):

| Step | Command / behaviour |
| --- | --- |
| Run tests | A mismatch writes a pending snapshot (`.snap.new` for file snapshots) and fails the test |
| Review | `cargo insta review` (interactive accept / reject / skip); `cargo insta accept`, `cargo insta reject` for all |
| File snapshots | `assert_snapshot!(value)` stores `snapshots/<module>__<name>.snap` next to the source; commit them |
| CI | `CI` set: insta never writes, a mismatch just fails. Force with `INSTA_UPDATE=no` (others: `auto`, `new`, `always`, `unseen`, `force`) |

Keep snapshots small: snapshot a rendering, not a struct graph that changes every sprint.
`insta::with_settings!({ sort_maps => true }, { ... })` makes `HashMap` output deterministic.

## Fakes versus mockall

Default: a hand-written fake behind a trait you own: plain Rust, refactors with the code, asserts observable behaviour
not call choreography. Use mockall (0.15.0) only when the interaction itself is the contract (called once, with these
arguments) or a big third-party trait needs one method stubbed.

```rust
use mockall::automock;

#[automock]
trait Clock {
    fn now_secs(&self) -> u64;
}

fn is_expired(clock: &impl Clock, deadline: u64) -> bool {
    clock.now_secs() > deadline
}

// Default: a hand-written fake behind the same trait.
struct FixedClock(u64);

impl Clock for FixedClock {
    fn now_secs(&self) -> u64 {
        self.0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fake_clock() {
        assert!(is_expired(&FixedClock(100), 50));
    }

    #[test]
    fn mock_checks_the_call_count() {
        let mut clock = MockClock::new();
        clock.expect_now_secs().times(1).return_const(10_u64);
        assert!(!is_expired(&clock, 50));
    }
}
```

- `#[automock]` generates `MockClock`; expectations: `expect_<method>()` with `.times(n)`, `.with(..)`,
  `.return_const(v)`, `.returning(|..| ..)`; unmet `times` fail when the mock drops. Keep mockall a dev-dependency
  with `#[cfg_attr(test, mockall::automock)]`.
- Do not mock types you do not own or `std` APIs; wrap them in a small trait and fake that. Do not mock a database or
  a provider seam: run the real thing in a container (see `references/testing/integration-environments.md`).

## rstest

Parameterize with `#[case]`, share setup with `#[fixture]`; `#[values(1, 2, 3)]` on an argument generates the
cartesian product of all `#[values]` arguments.

```rust
use rstest::{fixture, rstest};

fn split(s: &str) -> Option<(&str, &str)> {
    s.split_once('=').filter(|(k, _)| !k.is_empty())
}

#[fixture]
fn sample() -> &'static str {
    "a=b"
}

#[rstest]
#[case("a=b", Some(("a", "b")))]
#[case("=b", None)]
fn splits(#[case] input: &str, #[case] expected: Option<(&str, &str)>) {
    assert_eq!(split(input), expected);
}

#[rstest]
fn uses_a_fixture(sample: &str) {
    assert!(split(sample).is_some());
}

// Stack `#[rstest]` above the runtime attribute for async cases.
#[rstest]
#[case(1)]
#[case(2)]
#[tokio::test]
async fn async_case(#[case] n: u32) {
    tokio::task::yield_now().await;
    assert!(n > 0);
}
```

Each case becomes its own test (`splits::case_1`), so failures name the row and filters work. Name cases:
`#[case::empty_key("=b", None)]`. A fixture runs per test: share expensive per-process setup through a `static`
(`LazyLock`/`OnceLock`), not the fixture body. test-case 3.4.1 is a lighter table macro
(`#[test_case(1, 2 => 3; "adds")]`); use one of rstest or test-case, not both.

## Performance notes

- proptest runs 256 cases per property: keep each case cheap (no I/O); raise `PROPTEST_CASES` in a nightly soak.
- rstest `#[values]` multiplies: three arguments with 10 values each is 1000 tests.

## Sources

- https://docs.rs/proptest/1.12.0/proptest/
- https://docs.rs/insta/1.49.0/insta/
- https://docs.rs/mockall/0.15.0/mockall/
- https://docs.rs/rstest/0.29.1/rstest/
- https://docs.rs/test-case/3.4.1/test_case/

Verified against Rust 1.100.1, proptest 1.12.0, insta 1.49.0, mockall 0.15.0, rstest 0.29.1, quickcheck 1.1.0, test-case 3.4.1 on 2026-12-03.
