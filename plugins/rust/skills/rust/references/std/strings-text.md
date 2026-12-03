# Strings, paths, C strings and formatting

Choosing string types, handling UTF-8 correctly, OS strings and paths, C interop, and `format!`/`Display` in current Rust.

Applies to: Rust 1.85-1.100.1, edition 2024 (APIs newer than 1.85 are tagged `(since 1.xx)`).

## Contents

- Type choice
- UTF-8 rules
- Useful str/String APIs
- Paths and OS strings
- C strings
- Formatting
- Parsing
- Avoiding allocation
- Sources

## Type choice

Default: take `&str`, return `String` (owned) or `&str` (borrowed from input); project conventions win.

| Type | Use |
|---|---|
| `&str` | parameters; borrowed views |
| `String` | owned, growable, built incrementally |
| `Box<str>` | owned, immutable, no spare capacity (long-lived keys) |
| `Rc<str>` / `Arc<str>` | cheap shared immutable text |
| `Cow<'a, str>` | usually borrowed, sometimes owned (escaping, normalising) |
| `&[u8]` / `Vec<u8>` / `b"..."` | not necessarily UTF-8; protocols, files |
| `OsStr` / `OsString` | OS-provided names (argv, env, file names) |
| `Path` / `PathBuf` | file system paths |
| `CStr` / `CString` / `c"..."` | NUL-terminated C interop |

Do not take `&String` or `&PathBuf` parameters; take `&str` / `&Path` (or `impl AsRef<Path>` for public file APIs).

## UTF-8 rules

`String` and `str` are always valid UTF-8; `len()` is bytes, not chars. Slicing `&s[a..b]` panics if an index is not on
a char boundary. Never index by integer; iterate `chars()` (scalar values) or `char_indices()` (byte offset + char).
`chars().count()` is O(n); grapheme clusters need a crate (`unicode-segmentation`).

```rust
fn main() {
    let s = "héllo";
    assert_eq!(s.len(), 6); // 'é' is 2 bytes
    assert_eq!(s.chars().count(), 5);
    assert!(s.get(0..2).is_none()); // get() instead of a panicking slice

    // floor_char_boundary / ceil_char_boundary (since 1.91): safe truncation point.
    let cut = s.floor_char_boundary(2);
    assert_eq!(&s[..cut], "h");

    for (i, c) in s.char_indices().take(2) {
        println!("{i}: {c}");
    }
}
```

Case: `to_lowercase`/`to_uppercase` are Unicode-aware and allocate; `eq_ignore_ascii_case`, `make_ascii_lowercase` are ASCII
only and do not. Invalid bytes: `String::from_utf8(vec)` returns `Err` (keeps the bytes); `from_utf8_lossy` replaces with
U+FFFD.

## Useful str/String APIs

| API | Since | Note |
|---|---|---|
| `trim_ascii` / `trim_ascii_start` / `_end` | 1.80 | ASCII whitespace only; also on `[u8]` |
| `strip_prefix` / `strip_suffix` / `split_once` | old | return `Option`; prefer over manual slicing |
| `trim_prefix(pat)` / `trim_suffix(pat)` | 1.100 | strip ONE prefix/suffix if present, else return the input; also on `[T]` and `Path::trim_prefix` |
| `floor_char_boundary` / `ceil_char_boundary` | 1.91 | nearest valid boundary |
| `str::substr_range(sub)` | 1.98 | `Option<std::range::Range<usize>>` of a subslice within the parent (the new range type) |
| `str::strip_circumfix(prefix, suffix)` | 1.98 | strip both ends at once |
| `String::extend_from_within(range)` | 1.87 | append a copy of part of itself |
| `String::from_utf16le` / `from_utf16be` (+ `_lossy`) | 1.98 | decode byte buffers, no manual `u16` assembly |
| `String::from_utf8_lossy_owned(vec)` | 1.99 | lossy decode reusing the buffer when valid |
| `String::into_raw_parts()` | 1.93 | `(ptr, len, cap)` for FFI hand-off |
| `char::MAX_LEN_UTF8` / `MAX_LEN_UTF16` | 1.93 | buffer sizes for `encode_utf8` |

```rust
fn main() {
    let line = "key=value";
    let (k, v) = line.split_once('=').unwrap();
    assert_eq!((k, v), ("key", "value"));
    assert_eq!("<x>".strip_circumfix("<", ">"), Some("x")); // since 1.98
    assert_eq!("foofoo".trim_prefix("foo"), "foo"); // since 1.100: once, no Option (trim_start_matches repeats)
    let r = line.substr_range(v).unwrap(); // since 1.98; returns std::range::Range (fields, not ops::Range)
    assert_eq!((r.start, r.end), (4, 9));
    assert_eq!(b"  hi ".trim_ascii(), b"hi"); // since 1.80
    assert_eq!(String::from_utf16le(&[b'h', 0, b'i', 0]).unwrap(), "hi"); // since 1.98
    assert_eq!(String::from_utf8_lossy_owned(vec![b'o', b'k']), "ok"); // since 1.99
}
```

Since 1.100 `str::escape_debug()` always escapes grapheme extenders (combining marks; `{:?}` output is unchanged) and
std uses Unicode 18.0.0 (`char::UNICODE_VERSION`): snapshot tests of escaped or case-mapped text may need updating.

The legacy `std::char::MAX` / `std::char::REPLACEMENT_CHARACTER` module constants are deprecated (since 1.97): use
`char::MAX` and `char::REPLACEMENT_CHARACTER`.

## Paths and OS strings

Treat file names as `OsStr`, not `str`: they need not be UTF-8. Use `Path`/`PathBuf` methods (`join`, `parent`,
`file_name`, `extension`, `with_extension`, `strip_prefix`, `components`), never string concatenation or `format!`
with `/`. `Path::join` with an absolute argument replaces the base: validate untrusted input before joining
(path traversal). `to_str()` returns `Option`; `to_string_lossy()` and `display()` are for output only.

```rust
use std::path::{Path, PathBuf};

fn main() {
    let p = Path::new("logs/app.tar.gz");
    assert_eq!(p.file_stem().and_then(|s| s.to_str()), Some("app.tar"));
    // file_prefix (since 1.91): stem up to the FIRST dot.
    assert_eq!(p.file_prefix().and_then(|s| s.to_str()), Some("app"));

    let mut out = PathBuf::from("out/report");
    // add_extension (since 1.91) appends; set_extension would replace.
    out.add_extension("tar");
    out.add_extension("gz");
    assert_eq!(out, Path::new("out/report.tar.gz"));
    assert!(p.starts_with("logs"));
}
```

Also `PathBuf::with_added_extension` (since 1.91), `Path::is_empty` and `PathBuf::into_string` (since 1.98).
`OsStr::display()` / `OsString::display()` (since 1.87) print without lossy allocation.
Canonicalize (`fs::canonicalize`) resolves symlinks and requires the path to exist; `Path::components` normalises `.`
but not `..`.

## C strings

C literals `c"..."` (since 1.77) give a `&'static CStr` with a guaranteed trailing NUL and no interior NULs. Use
`CString::new(s)` (fails on interior NUL) for runtime data, keep the `CString` alive while the pointer is in use, and
never call `as_ptr()` on a temporary. Details in `references/language/ffi.md` and `references/language/unsafe.md`.

```rust
use std::ffi::{CStr, CString};

fn main() {
    let lit: &CStr = c"hello";
    assert_eq!(lit.to_bytes(), b"hello");
    let owned = CString::new("dyn").unwrap();
    assert_eq!(owned.as_bytes_with_nul(), b"dyn\0");
    assert!(CString::new("a\0b").is_err());
}
```

## Formatting

Default: `format!("{name} {x:?}")` with inline args (captures plain identifiers only, not expressions or field access).
`{}` is `Display` (user-facing), `{:?}` is `Debug` (derive it), `{:#?}` pretty. Spec: `{:>8.3}` (align, width,
precision), `{:08.2}`, `{:#x}`/`{:#b}`, `{:width$}` / `{:.prec$}` / `{:>1$}`.

```rust
use std::fmt::{self, Write as _};

struct Id(u32);
impl fmt::Display for Id {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "id-{:04}", self.0)
    }
}

fn main() {
    let (w, n) = (6, 3.14159);
    assert_eq!(format!("{n:>w$.2}"), "  3.14");
    assert_eq!(Id(7).to_string(), "id-0007");

    // fmt::from_fn (since 1.93): a Display value from a closure, no wrapper struct.
    let list = fmt::from_fn(|f| {
        for (i, x) in [1, 2, 3].iter().enumerate() {
            if i > 0 { f.write_str(", ")?; }
            write!(f, "{x}")?;
        }
        Ok(())
    });
    assert_eq!(format!("[{list}]"), "[1, 2, 3]");

    // write! into an existing String: no temporary allocation.
    let mut s = String::new();
    write!(s, "{}-{}", 1, 2).unwrap();
    assert_eq!(s, "1-2");
}
```

`fmt::NumBuffer` + `{integer}::format_into` (since 1.98) render an integer into a stack buffer and return `&str`:

```rust
fn main() {
    let mut buf = std::fmt::NumBuffer::<u32>::new();
    let s: &str = 1234u32.format_into(&mut buf);
    assert_eq!(s, "1234");
}
```

- Implement `Display` for user-facing text and `std::error::Error` only with `Display`; do not put secrets in `Debug`.
- `ToString` comes free with `Display`; do not implement it directly.
- `println!` panics if stdout is closed; use `writeln!(io::stdout(), ..)` and handle the `Result` in pipes/CLIs.

## Parsing

Implement `FromStr` for a type parsed from text (`"..".parse::<T>()`); `Err` should be a real error type. Integer
`from_str_radix` handles bases; `NonZero<T>::from_str_radix` (since 1.98).

```rust
use std::str::FromStr;

#[derive(Debug, PartialEq)]
struct Point(i32, i32);

impl FromStr for Point {
    type Err = std::num::ParseIntError;
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let (x, y) = s.split_once(',').unwrap_or((s, "0"));
        Ok(Point(x.trim().parse()?, y.trim().parse()?))
    }
}

fn main() {
    assert_eq!("3, 4".parse::<Point>(), Ok(Point(3, 4)));
    assert!("x".parse::<Point>().is_err());
}
```

## Avoiding allocation

- Return `Cow<'_, str>` when the common path needs no change; `into_owned()` only when mutated.
- `push_str`/`push`/`write!` into one buffer instead of `format!` in a loop; `String::with_capacity`.
- `&s[..]`/`split`/`lines` give borrowed views: store offsets or `substr_range` instead of cloning substrings.
- `s.to_string()` on a `&str` and `.to_owned()` are equivalent; `String::from` is the clearest.
- Compare without allocating: `a.eq_ignore_ascii_case(b)`, `s == "x"` (works across `String`/`&str`).

## Sources

- https://doc.rust-lang.org/std/string/struct.String.html
- https://doc.rust-lang.org/std/primitive.str.html
- https://doc.rust-lang.org/std/path/struct.Path.html
- https://doc.rust-lang.org/std/ffi/struct.CStr.html
- https://doc.rust-lang.org/std/fmt/index.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
