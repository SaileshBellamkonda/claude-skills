# Serialization crates

serde derive and attributes, serde_json, TOML, YAML, binary formats, CSV, and zero-copy deserialization.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Choosing a format
- serde derive and attributes
- serde_json
- TOML and YAML
- Binary formats and CSV
- Zero-copy borrowing
- Feature flags
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

## Choosing a format

Default: serde + `serde_json` for wire/APIs, `toml` for human-edited config, `postcard` for compact Rust-to-Rust
binary. Project conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| serde | 1.0.229 | 1.56 | derive `Serialize`/`Deserialize` (feature `derive`) |
| serde_json | 1.0.154 | 1.71 | JSON, typed or `Value` |
| toml | 1.2.3 | 1.85 | TOML 1.1 read/write |
| serde_with | 3.25.0 | 1.88 | `#[serde_as]` adapters (`DisplayFromStr`, durations) |
| yaml_serde | 0.10.7 | 1.82 | YAML (drop-in for the archived `serde_yaml`) |
| postcard | 1.2.0 | 1.88 | compact non-self-describing binary (2.0 is rc only; stay on 1.x) |
| rmp-serde | 1.3.1 | 1.85 | MessagePack, self-describing |
| csv | 1.4.0 | 1.73 | CSV rows via serde |

Avoid for new code: `serde_yaml` (archived, `0.9.34+deprecated`), `serde_yml` (unsound and unmaintained,
RUSTSEC-2025-0068), `bincode` (development ceased, RUSTSEC-2025-0141; `bincode = "3"` is a `compile_error!` tombstone;
alternatives `postcard`, `bitcode`, `rkyv`, `wincode`).

## serde derive and attributes

Derive on data types; express wire naming in attributes, not in Rust identifiers.

| Attribute | Effect | Note |
|---|---|---|
| `rename_all = "camelCase"` | container-level renaming | also `snake_case`, `kebab-case`, `SCREAMING_SNAKE_CASE` |
| `rename`, `alias` | per field/variant name; alias adds an accepted input name | alias is deserialize-only |
| `default`, `default = "path"` | missing field uses `Default` or a function | container-level `default` needs `Default` on the type |
| `skip_serializing_if = "Option::is_none"` | omit on output | pair with `default` so it round-trips |
| `deny_unknown_fields` | reject unknown keys | strict request/config types; unsupported with `flatten` |
| `flatten` | inline a nested struct or collect extra keys into a map | buffers input; see Pitfalls |
| `tag = ".."` | internally tagged enum | no tuple variants |
| `tag = "..", content = ".."` | adjacently tagged enum | every variant shape |
| `untagged` | try variants in order | worst errors; last resort |
| `with = "module"` | custom (de)serialize functions | prefer `serde_with` adapters |

The default enum representation is externally tagged (`{"Variant": ..}`). Pick the wire shape first and set it
explicitly on public types.

```rust
use serde::{Deserialize, Serialize};

#[derive(Debug, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct Settings {
    listen_addr: String,
    #[serde(default = "default_retries")]
    max_retries: u32,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    proxy_url: Option<String>,
}

fn default_retries() -> u32 { 3 }

// Adjacently tagged: {"type":"created","data":{...}}
#[derive(Debug, Serialize, Deserialize, PartialEq)]
#[serde(tag = "type", content = "data", rename_all = "snake_case")]
enum Event {
    Created { id: u64 },
    Renamed { id: u64, to: String },
}

fn main() -> Result<(), serde_json::Error> {
    let s: Settings = serde_json::from_str(r#"{"listenAddr":"0.0.0.0:8080"}"#)?;
    assert_eq!(s.max_retries, 3);
    assert!(serde_json::from_str::<Settings>(r#"{"listenAddr":"x","typo":1}"#).is_err());
    let e = Event::Renamed { id: 7, to: "b".into() };
    let json = serde_json::to_string(&e)?;
    assert_eq!(json, r#"{"type":"renamed","data":{"id":7,"to":"b"}}"#);
    assert_eq!(serde_json::from_str::<Event>(&json)?, e);
    Ok(())
}
```

`serde_with` replaces most hand-written `with` modules: put `#[serde_as]` before `#[derive]`, then `#[serde_as(as =
"DisplayFromStr")]` (number as string) or `#[serde_as(as = "DurationSeconds<u64>")]` on a field.

## serde_json

Default: deserialize into typed structs; use `serde_json::Value` only for dynamic or pass-through data.

| Need | Use |
|---|---|
| Typed parse | `from_str::<T>` / `from_slice` / `from_reader` (wrap sources in `BufReader`) |
| Dynamic access | `Value`; `v["a"][0]` (missing -> `Null`), `v.pointer("/a/0")` |
| `Value` to type | `from_value::<T>(v)` (no re-parse) |
| Keep a sub-document unparsed | `Box<RawValue>` (feature `raw_value`) |

Parsing is depth-limited (128) by default, a guard against stack overflow on hostile input; the `unbounded_depth`
feature removes it, so leave it off for untrusted data. Other opt-in features: `preserve_order` (insertion-ordered maps
via `indexmap`), `float_roundtrip` (exact f64 parse, slower), `arbitrary_precision` (see Pitfalls).

## TOML and YAML

`toml` 1.x implements TOML 1.1: `toml::from_str` / `toml::to_string` with derives. Use `toml_edit` when comments and
formatting must survive a rewrite. TOML has no null: skip `None` with `skip_serializing_if`.

Default YAML crate: `yaml_serde` (the YAML organization's continuation of `serde_yaml`; same API, new crate name);
`serde_norway` and `serde_yaml_ng` are same-API alternatives. Prefer TOML or JSON for new configs; bound input size
before parsing untrusted YAML.

```rust
use serde::Deserialize;

#[derive(Debug, Deserialize)]
struct Server {
    host: String,
    port: u16,
}

fn main() {
    let s: Server = toml::from_str("host = \"127.0.0.1\"\nport = 8080").unwrap();
    println!("{} {}", s.host, s.port);
    let ports: Vec<u16> = yaml_serde::from_str("[80, 443]").unwrap();
    println!("{ports:?} {}", toml::to_string(&toml::Table::new()).unwrap().len());
}
```

## Binary formats and CSV

| Format | Crate | Self-describing | Pick when |
|---|---|---|---|
| postcard | `postcard` 1.2.0 | no | both ends are Rust and share the type; smallest output; `no_std` friendly |
| MessagePack | `rmp-serde` 1.3.1 | with `to_vec_named` | cross-language, JSON-like model |
| Zero-copy archive | `rkyv` | no | mmap/zero-copy reads of trusted data |
| CSV | `csv` 1.4.0 | header row | flat tabular rows |

A non-self-describing format ties compatibility to field order: append fields at the end and version the envelope.
`rmp_serde::to_vec` writes structs as arrays; use `to_vec_named` when other languages read the data. Cap input size
before deserializing untrusted binary into types with unbounded `Vec`/`String` fields. `postcard::to_allocvec` needs
feature `alloc` or `use-std`.

```rust
use serde::{Deserialize, Serialize};

#[derive(Debug, Serialize, Deserialize, PartialEq)]
struct Frame {
    seq: u32,
    payload: Vec<u8>,
}

fn main() {
    let f = Frame { seq: 1, payload: vec![1, 2, 3] };
    let bytes = postcard::to_allocvec(&f).unwrap();
    assert_eq!(postcard::from_bytes::<Frame>(&bytes).unwrap(), f);
    let mp = rmp_serde::to_vec_named(&f).unwrap();
    assert_eq!(rmp_serde::from_slice::<Frame>(&mp).unwrap(), f);
    let mut rdr = csv::Reader::from_reader("a,b\n1,2\n".as_bytes());
    assert_eq!(rdr.records().count(), 1);
}
```

`csv::Reader` buffers internally (no `BufReader` needed). CSV is flat: nested structs, `flatten`, and data-carrying
enums do not serialize.

## Zero-copy borrowing

Borrow from the input when the buffer outlives the value. `&'a str` works only when the JSON string has no escapes
(otherwise deserialization errors); `Cow<'a, str>` with `#[serde(borrow)]` borrows when possible and allocates
otherwise. Default: `Cow` + `borrow` for fields that may contain escapes.

```rust
use std::borrow::Cow;

use serde::Deserialize;

#[derive(Debug, Deserialize)]
struct Tag<'a> {
    #[serde(borrow)]
    name: Cow<'a, str>,
}

fn main() -> Result<(), serde_json::Error> {
    let input = String::from(r#"{"name":"a"}"#);
    let tag: Tag<'_> = serde_json::from_str(&input)?;
    assert!(matches!(tag.name, Cow::Borrowed(_)));
    println!("{}", tag.name);
    Ok(())
}
```

Borrowed types need `from_str`/`from_slice` over a live buffer (not `from_reader`/`from_value`); APIs accepting any
source use `DeserializeOwned`.

## Feature flags

- Libraries: `serde` with only `derive`, exposed behind your own `serde` feature (`dep:serde`). Never enable
  `serde_json` optional features in a library: features are additive across the graph, so one enabler changes behavior
  for every crate.
- `toml` defaults (`std`, `serde`, `parse`, `display`) cover read and write; `preserve_order` keeps key order.

## Pitfalls

- `flatten` buffers the whole map before dispatch, makes `deny_unknown_fields` ineffective, and gives vague errors; use
  it only for "extra keys" and shared-envelope cases.
- `untagged` and internally tagged enums buffer input; `untagged` errors say only "did not match any variant".
- `arbitrary_precision` stores each `Number` as decimal text so `Value` preserves huge integers and `1e400`; numbers
  then travel through a private token type (slower) and the feature is graph-wide. Keep it off unless numbers beyond
  `u64`/`f64` must round-trip.
- Integers above 2^53 lose precision in JavaScript consumers; send IDs as strings (`DisplayFromStr`).
- `#[serde(default)]` does not apply to an explicit `null`; use `Option<T>`. JSON has no `NaN`/infinity.

## Recent breaking changes

- toml 0.9 -> 1.0 (2026-02): TOML 1.1; `Time::second`/`nanosecond` are `Option` (update datetime handling).
- `serde_yaml` archived: rename to `yaml_serde`. `bincode` 3.0.0 is a tombstone: move to `postcard` (stay on 1.x).

## Performance notes

- Deserialize straight into typed structs (`Value` allocates a node per element); borrow (`&str`, `Cow<str>`) for large
  read-only documents; reuse one buffer across `from_slice` calls.
- Avoid `flatten` and `untagged` on hot paths: both buffer through an intermediate `Content` tree.
- `csv`: reuse records; read `ByteRecord`s to skip UTF-8 validation for non-text columns.

## Sources

- https://docs.rs/serde/1.0.229/serde/
- https://serde.rs/attributes.html
- https://docs.rs/serde_json/1.0.154/serde_json/
- https://docs.rs/toml/1.2.3/toml/
- https://docs.rs/serde_with/3.25.0/serde_with/
- https://docs.rs/yaml_serde/0.10.7/yaml_serde/
- https://docs.rs/postcard/1.2.0/postcard/
- https://docs.rs/rmp-serde/1.3.1/rmp_serde/
- https://docs.rs/csv/1.4.0/csv/
- https://rustsec.org/advisories/RUSTSEC-2025-0141

Verified against Rust 1.100.1, serde 1.0.229, serde_json 1.0.154, toml 1.2.3, serde_with 3.25.0, yaml_serde 0.10.7, postcard 1.2.0, rmp-serde 1.3.1, csv 1.4.0 on 2026-12-03.
