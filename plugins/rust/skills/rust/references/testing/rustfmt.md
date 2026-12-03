# rustfmt

Use a four-line `rustfmt.toml` with stable options only, let `cargo fmt` do the rest, and gate CI with
`cargo fmt --all --check`.

Applies to: Rust 1.85-1.100.1, edition 2024 (rustfmt 1.11.0; style edition notes for 2021). Stable options verified
by running rustfmt 1.11.0-stable on 2026-12-03.

## Contents

- Defaults
- Stable options
- Nightly-only options
- Style edition 2024
- `#[rustfmt::skip]`
- Commands and CI
- Editors and direct `rustfmt`
- Performance notes
- Sources

## Defaults

Default: project conventions win; otherwise copy `assets/templates/rustfmt.toml.template`:

```toml
edition = "2024"
style_edition = "2024"
max_width = 100
newline_style = "Unix"
```

| Key | Default | Note |
| --- | --- | --- |
| `edition` | `2015` for bare `rustfmt`; `cargo fmt` passes the manifest edition | Set it so editors parse like Cargo |
| `style_edition` | Follows `edition` | Set explicitly so direct `rustfmt` matches `cargo fmt` |
| `max_width` | 100 | Rust's default; keep unless the project has a house width |
| `newline_style` | `Auto` | `Unix` stops mixed line endings in cross-platform repos (pair with `.gitattributes` `eol=lf`) |
| `hard_tabs` | `false` | Spaces; leave alone |

Do not tune more. Every extra option is a reason for editor, CI and contributor formatting to disagree.

## Stable options

Everything below is accepted by stable rustfmt without a warning (list from `rustfmt --help=config`):

| Option | Values | Default |
| --- | --- | --- |
| `max_width`, `tab_spaces`, `hard_tabs` | width, spaces, bool | 100, 4, false |
| `newline_style` | `Auto`, `Windows`, `Unix`, `Native` | `Auto` |
| `use_small_heuristics` | `Default`, `Off`, `Max` | `Default` |
| `fn_call_width`, `attr_fn_like_width`, `struct_lit_width`, `struct_variant_width`, `array_width`, `chain_width`, `single_line_if_else_max_width`, `single_line_let_else_max_width` | integers (derived from `use_small_heuristics`) | 60, 70, 18, 35, 60, 60, 50, 50 |
| `short_array_element_width_threshold` | integer | 10 |
| `reorder_imports`, `reorder_modules` | bool | true |
| `hex_literal_case` | `Preserve`, `Upper`, `Lower` | `Preserve` |
| `match_arm_leading_pipes` | `Always`, `Never`, `Preserve` | `Never` |
| `match_block_trailing_comma` | bool | false |
| `fn_params_layout` | `Tall`, `Compressed`, `Vertical` | `Tall` |
| `merge_derives`, `remove_nested_parens` | bool | true |
| `use_try_shorthand`, `use_field_init_shorthand` | bool | false |
| `force_explicit_abi` | bool | true |
| `edition`, `style_edition` | `2015`..`2024` | see above |
| `disable_all_formatting`, `print_misformatted_file_names` | bool | false |

`use_small_heuristics = "Max"` lets short expressions stay on one line up to `max_width`; `"Off"` forces the tall
form. Choose one for the project and never mix per-width overrides with it.

## Nightly-only options

On stable these keys are not errors: rustfmt prints `Warning: can't set <key>, unstable features are only available in
nightly channel` and ignores them. A repo that lists them formats differently under stable CI and a nightly editor.
Default: do not use them in a project whose CI runs stable rustfmt. Verified unstable on 1.11.0-stable (not
exhaustive): `imports_granularity`, `group_imports`, `imports_layout`, `wrap_comments`, `comment_width`,
`normalize_comments`, `normalize_doc_attributes`, `format_code_in_doc_comments`, `format_strings`,
`format_macro_matchers`, `trailing_comma`, `brace_style`, `indent_style`, `binop_separator`, `where_single_line`,
`overflow_delimited_expr`, `force_multiline_blocks`, `blank_lines_upper_bound`, `condense_wildcard_suffixes`,
`spaces_around_ranges`, `inline_attribute_width`, `enum_discrim_align_threshold`, `ignore`, `skip_children`,
`format_generated_files`, `unstable_features`, `version`.

If the team insists on `group_imports` or `imports_granularity`, run `cargo +nightly fmt` for everything (CI included)
and say so in the contributing guide; otherwise keep imports ordered by hand in one group per origin.

## Style edition 2024

Selected by `edition = "2024"` in `Cargo.toml` (via `cargo fmt`) or `style_edition = "2024"`. Verified differences:

| Change | Edition 2021 style | Edition 2024 style |
| --- | --- | --- |
| Import sorting | ASCIIbetical: `v10, v2`, lowercase before uppercase | Version sort: `v2, v10`; uppercase before lowercase (`Zed, a_b`) |
| Raw identifiers | Sorted with the `r#` prefix (`r#a` after `q`) | Sorted by the identifier (`r#a` before `b`) |

```text
input : use foo::{v10, v2, Zed, a_b};     use foo::{q, b, r#a};
2021  : use foo::{a_b, v10, v2, Zed};     use foo::{b, q, r#a};
2024  : use foo::{Zed, a_b, v2, v10};     use foo::{r#a, b, q};
```

The 2024 edition also fixes many layout bugs (trailing-comment alignment, long-string expressions, nested tuple
indexing `.0.0`, wrapped long array patterns, blank lines in `where` clauses). Migrating is `cargo fmt` once, in its
own commit, so history stays reviewable. To opt a project out temporarily: `style_edition = "2021"` (rustfmt keeps the
`edition` for parsing independent of the style).

## `#[rustfmt::skip]`

Skip only what formatting makes worse: hand-aligned tables, matrices, generated-looking data. Scope it to the item.

```rust
#[rustfmt::skip]
const IDENTITY: [[u8; 3]; 3] = [
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
];

fn main() {
    let sum: u32 = IDENTITY.iter().flatten().map(|&b| u32::from(b)).sum();
    assert_eq!(sum, 3);
}
```

Also available: `#[rustfmt::skip]` on statements, expressions and modules, and `#![rustfmt::skip]` for a whole file
(generated code). A skipped region is never reformatted, so keep it tiny and commented only if the reason is not
obvious.

## Commands and CI

| Command | Use |
| --- | --- |
| `cargo fmt --all` | Format every workspace member |
| `cargo fmt --all --check` | CI gate: exits non-zero and prints a diff, writes nothing |
| `cargo fmt -p my-crate` | One package |
| `rustfmt --check --edition 2024 src/lib.rs` | One file without Cargo |
| `rustfmt --help=config` | The stable option list, with defaults |
| `rustfmt --print-config default <path>` | Every option (including unstable ones) with defaults |
| `cargo fmt -- --config max_width=80` | One-off override, for experiments |

CI: run `cargo fmt --all --check` first (fastest failure); pin the toolchain so rustfmt's version, and thus its
output, is fixed (a rustfmt upgrade can reformat the tree: land it as a standalone formatting commit). `rustfmt.toml`
or `.rustfmt.toml` is found by walking up from each file, so a workspace root file applies to every member.

## Editors and direct `rustfmt`

Editors often call `rustfmt` directly, which uses edition 2015 unless told otherwise, while `cargo fmt` uses the
manifest edition: this is why `rustfmt.toml` sets both `edition` and `style_edition`. Point the editor at `cargo fmt`
or `rustfmt` with the config file present and confirm one file round-trips (`cargo fmt --all --check` clean after
save).

## Performance notes

- `cargo fmt` is I/O-bound and fast; there is no benefit to skipping it in pre-commit hooks beyond a changed-file
  filter (`rustfmt --check <files>`).
- Fewer `#[rustfmt::skip]` regions and no unstable keys keep the formatter deterministic across editors and CI.

## Sources

- https://rust-lang.github.io/rustfmt/
- https://doc.rust-lang.org/edition-guide/rust-2024/rustfmt-style-edition.html
- https://doc.rust-lang.org/edition-guide/rust-2024/rustfmt-version-sorting.html
- https://doc.rust-lang.org/edition-guide/rust-2024/rustfmt-formatting-fixes.html
- https://doc.rust-lang.org/cargo/commands/cargo-fmt.html
- https://doc.rust-lang.org/reference/attributes.html#tool-attributes
- https://github.com/rust-lang/rustfmt

Verified against Rust 1.100.1 (rustfmt 1.11.0) on 2026-12-03.
