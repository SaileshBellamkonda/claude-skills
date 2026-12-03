# Lifetimes

Elision, `'static`, lifetimes in types, variance, higher-ranked bounds, and `impl Trait` capture rules.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- Elision rules
- `'_` and `mismatched_lifetime_syntaxes`
- `'static` misconceptions
- Lifetimes in structs and impls
- Variance
- Higher-ranked trait bounds
- `impl Trait` capture and `use<..>`
- Performance notes

## Defaults

- Rely on elision; name a lifetime only when the output borrows from a specific input among several, or a type
  stores a reference. Project conventions win.
- Write `'_` for elided lifetimes in paths (`Formatter<'_>`, `Ref<'_, T>`) so the borrow is visible.
- Prefer owned fields over reference fields in long-lived structs; reference-holding structs are for short-lived
  views (parsers, iterators, guards).
- Never add `'static` bounds to make an error go away without checking that the data is really owned.

## Elision rules

| Rule | Example | Expands to |
|---|---|---|
| Each elided input lifetime gets its own parameter | `fn f(a: &str, b: &str)` | `fn f<'a, 'b>(a: &'a str, b: &'b str)` |
| Exactly one input lifetime -> assigned to all elided outputs | `fn first(s: &str) -> &str` | `fn first<'a>(s: &'a str) -> &'a str` |
| `&self` / `&mut self` present -> its lifetime goes to elided outputs | `fn name(&self, k: &str) -> &str` | output borrows `self` |
| Otherwise an elided output is an error | `fn pick(a: &str, b: &str) -> &str` | E0106: name it |

`dyn Trait` default object lifetime: `Box<dyn Trait>` means `Box<dyn Trait + 'static>`; `&'a dyn Trait` means
`&'a (dyn Trait + 'a)`.

## `'_` and `mismatched_lifetime_syntaxes`

The `mismatched_lifetime_syntaxes` lint (warn, since 1.89) flags signatures that hide a lifetime in one position and
show it in another, such as `fn items(&self) -> Iter<u8>`. Fix by making the output visible: `Iter<'_, u8>`.

```rust
pub struct Buf {
    data: Vec<u8>,
}

impl Buf {
    pub fn items(&self) -> std::slice::Iter<'_, u8> {
        self.data.iter()
    }
}
```

Enable `elided_lifetimes_in_paths` (part of `rust_2018_idioms`) to require `'_` everywhere it is hidden.

## `'static` misconceptions

| Belief | Reality |
|---|---|
| `T: 'static` means "lives forever" | `T` contains no non-`'static` borrows; `String` and `Vec<u8>` are `'static` |
| `&'static T` is required for threads | `thread::spawn` needs `F: 'static` (owned captures); `thread::scope` (1.63) borrows locals |
| `'static` data must be a literal | `Box::leak` produces `&'static mut T` at runtime (intentional leak) |
| `'static` bound on a trait object is free | `Box<dyn Error>` already defaults to `+ 'static`; adding it to generics restricts callers |

## Lifetimes in structs and impls

```rust
pub struct Parser<'src> {
    input: &'src str,
    pos: usize,
}

impl<'src> Parser<'src> {
    pub fn new(input: &'src str) -> Self {
        Parser { input, pos: 0 }
    }

    /// Returned slices borrow the source, not the parser.
    pub fn next_word(&mut self) -> Option<&'src str> {
        let rest = self.input[self.pos..].trim_start();
        let start = self.input.len() - rest.len();
        let end = rest.find(' ').map_or(self.input.len(), |i| start + i);
        self.pos = end;
        (start < end).then(|| &self.input[start..end])
    }
}
```

Tie outputs to `'src`, not to `&mut self`, so callers can hold several words while continuing to parse.

## Variance

| Type | Variance in `'a` | Variance in `T` |
|---|---|---|
| `&'a T` | covariant | covariant |
| `&'a mut T` | covariant | invariant |
| `Box<T>`, `Vec<T>`, `Option<T>` | - | covariant |
| `Cell<T>`, `RefCell<T>`, `UnsafeCell<T>` | - | invariant |
| `fn(T) -> U` | - | contravariant in `T`, covariant in `U` |
| `*const T` / `*mut T` | - | covariant / invariant |
| `PhantomData<T>` | - | as `T` |

Invariance is why `&mut Vec<&'static str>` cannot be passed where `&mut Vec<&'a str>` is expected. For raw-pointer
types that logically own a `T`, add `PhantomData<T>`; for "borrows `'a`", add `PhantomData<&'a T>`.

## Higher-ranked trait bounds

`for<'a>` says "for every lifetime": needed when a closure or trait object receives references it did not create.
Elided lifetimes in `Fn` sugar are already higher-ranked, so write `for<'a>` mainly in `where` clauses over
non-`Fn` traits.

```rust
pub fn apply<F>(f: F) -> usize
where
    F: for<'a> Fn(&'a str) -> &'a str, // same as `Fn(&str) -> &str`
{
    let owned = String::from("hello world");
    f(&owned).len()
}

pub trait Visitor {
    fn visit(&mut self, item: &str);
}

pub fn run<V>(v: &mut V)
where
    for<'x> &'x mut V: Visitor,
{
    let mut r = &mut *v;
    r.visit("a");
}
```

## `impl Trait` capture and `use<..>`

- Edition 2024: return-position `impl Trait` captures every in-scope generic parameter, including lifetimes.
- Edition 2021: only type parameters are captured; lifetimes need `+ '_` or the Captures trick.
- Precise capturing `+ use<'a, T>` (since 1.82; in trait methods since 1.87) states the capture list explicitly. Use
  it to opt out of capturing a lifetime the hidden type does not use, so callers can drop the borrow early.
- A `use<..>` list must include every type parameter in scope (types cannot be omitted, only lifetimes).

```rust
pub fn evens<'a>(v: &'a [u32], _scratch: &mut Vec<u32>) -> impl Iterator<Item = u32> + use<'a> {
    v.iter().copied().filter(|n| n % 2 == 0)
}

pub fn ids(names: &[String]) -> impl Iterator<Item = usize> + use<> {
    (0..names.len()).collect::<Vec<_>>().into_iter()
}

pub trait Source {
    fn values(&self) -> impl Iterator<Item = u8> + use<Self>;
}
```

Here `evens` does not hold the `&mut Vec` borrow, and `ids` holds no borrow of `names` at all.

## Performance notes

Lifetimes are compile-time only: annotating or eliding them never changes generated code. Restructuring to owned
data to avoid lifetimes may add allocations; borrowed views (`&str`, `&[T]`) stay zero-copy.

## Sources

- https://doc.rust-lang.org/reference/lifetime-elision.html
- https://doc.rust-lang.org/reference/subtyping.html
- https://doc.rust-lang.org/reference/trait-bounds.html#higher-ranked-trait-bounds
- https://doc.rust-lang.org/reference/types/impl-trait.html
- https://doc.rust-lang.org/edition-guide/rust-2024/rpit-lifetime-capture.html
- https://doc.rust-lang.org/rustc/lints/listing/warn-by-default.html#mismatched-lifetime-syntaxes

Verified against Rust 1.100.1 on 2026-12-03.
