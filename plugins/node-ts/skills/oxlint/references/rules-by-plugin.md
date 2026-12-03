# oxlint rules by plugin

Notable rules per built-in plugin with their category, as shipped in oxlint 1.90.0 (872 rules total).

Applies to: oxlint 1.90.0, oxlint-tsgolint 7.0.2005

## Contents
- How to look rules up
- Categories
- eslint (core)
- typescript
- unicorn
- oxc
- import
- node
- promise
- vitest / jest
- jsdoc
- Front-end plugins (react, react-perf, jsx-a11y, nextjs, vue)

## How to look rules up

```bash
oxlint --rules                 # table (human)
oxlint --rules -f json         # [{scope, value, category, type_aware, fix, default, docs_url}]
```

- `default: true` = enabled with no config (the `correctness` rules of the default plugins).
- `type_aware: true` = runs only with `--type-aware` / `options.typeAware` (see `type-aware.md`).
- `fix`: `fixable_fix` (safe, `--fix`), `fixable_suggestion` (`--fix-suggestions`), `*_dangerous_*` (`--fix-dangerously`), `pending`/`none` = no autofix.
- Rule doc: `https://oxc.rs/docs/guide/usage/linter/rules/<plugin>/<rule>.html`.
- JSON scope names use underscores (`jsx_a11y`, `react_perf`); config prefixes use hyphens (`jsx-a11y/`, `react-perf/`).

## Categories

| Category | Meaning | Default |
|---|---|---|
| `correctness` | outright wrong or useless code | on (`warn`) |
| `suspicious` | most likely wrong | off |
| `pedantic` | strict, occasional false positives | off |
| `perf` | slower than necessary | off |
| `style` | idiomatic style | off |
| `restriction` | bans language/library features | off |
| `nursery` | unstable, under development | off |

Count per plugin (1.90): eslint 187, typescript 112 (61 type-aware), unicorn 138, oxc 27, import 33, node 11, promise 16, vitest 73, jest 60, jsdoc 23, react 85, react-perf 4, jsx-a11y 36, nextjs 21, vue 46.

## eslint (core)

Prefix optional (`no-console` == `eslint/no-console`). 57 correctness rules on by default, e.g. `no-debugger`, `no-unused-vars`, `no-unused-expressions`, `no-unsafe-finally`, `no-unsafe-optional-chaining`, `no-constant-binary-expression`, `no-self-assign`, `no-unreachable`, `use-isnan`, `valid-typeof`, `no-useless-catch`, `no-useless-escape`, `no-unassigned-vars`.

| Category | Notable rules |
|---|---|
| suspicious | `no-shadow`, `no-new`, `no-useless-constructor`, `no-useless-concat`, `no-unneeded-ternary`, `no-extend-native`, `preserve-caught-error`, `no-unmodified-loop-condition` |
| pedantic | `eqeqeq`, `array-callback-return`, `no-fallthrough`, `no-throw-literal`, `no-promise-executor-return`, `require-await`, `radix`, `max-lines`, `max-depth`, `no-else-return`, `no-prototype-builtins`, `no-self-compare` |
| style | `prefer-const`, `curly`, `object-shorthand`, `prefer-template`, `prefer-spread`, `prefer-rest-params`, `prefer-object-has-own`, `no-nested-ternary`, `sort-imports`, `sort-keys`, `func-style`, `no-duplicate-imports`, `no-magic-numbers`, `default-param-last` |
| restriction | `no-console`, `no-var`, `no-param-reassign`, `no-empty`, `no-empty-function`, `no-use-before-define`, `no-restricted-imports`, `no-restricted-globals`, `no-plusplus`, `no-bitwise`, `complexity`, `default-case`, `no-undefined`, `no-void` |
| perf | `no-await-in-loop`, `no-useless-call` |
| nursery | `no-undef`, `no-unreachable-loop`, `no-useless-assignment`, `no-restricted-exports` |

## typescript

Prefix `typescript/` (alias `@typescript-eslint/`). Rules marked (T) are type-aware.

| Category | Notable rules |
|---|---|
| correctness (default on) | `no-duplicate-enum-values`, `no-extra-non-null-assertion`, `no-misused-new`, `no-non-null-asserted-optional-chain`, `no-this-alias`, `no-unsafe-declaration-merging`, `no-wrapper-object-types`, `prefer-as-const`, `triple-slash-reference`; (T) `await-thenable`, `no-floating-promises`, `no-array-delete`, `no-base-to-string`, `no-for-in-array`, `no-implied-eval`, `no-misused-spread`, `no-redundant-type-constituents`, `require-array-sort-compare`, `restrict-template-expressions`, `unbound-method` |
| suspicious | `no-extraneous-class`, `no-confusing-non-null-assertion`, `no-unnecessary-type-constraint`; (T) `no-unnecessary-type-assertion`, `no-unnecessary-template-expression`, `no-unnecessary-type-arguments`, `no-unsafe-enum-comparison`, `no-unsafe-type-assertion`, `consistent-return` |
| pedantic | `ban-ts-comment`, `ban-types`, `no-unsafe-function-type`, `prefer-ts-expect-error`, `prefer-enum-initializers`; (T) `no-misused-promises`, `no-unsafe-argument`, `no-unsafe-assignment`, `no-unsafe-call`, `no-unsafe-member-access`, `no-unsafe-return`, `only-throw-error`, `prefer-nullish-coalescing`, `prefer-includes`, `require-await`, `return-await`, `restrict-plus-operands`, `strict-boolean-expressions`, `switch-exhaustiveness-check`, `no-deprecated`, `no-confusing-void-expression`, `prefer-promise-reject-errors` |
| style | `array-type`, `consistent-type-definitions`, `consistent-type-imports`, `consistent-type-assertions`, `consistent-indexed-object-style`, `no-inferrable-types`, `no-empty-interface`, `prefer-for-of`, `prefer-function-type`; (T) `consistent-type-exports`, `dot-notation`, `prefer-readonly`, `prefer-find`, `prefer-string-starts-ends-with` |
| restriction | `no-explicit-any`, `no-non-null-assertion`, `explicit-function-return-type`, `explicit-module-boundary-types`, `no-namespace`, `no-require-imports`, `no-var-requires`, `no-empty-object-type`, `no-dynamic-delete`, `no-restricted-types`, `no-import-type-side-effects`; (T) `promise-function-async`, `use-unknown-in-catch-callback-variable` |
| nursery | (T) `no-unnecessary-condition`, `prefer-optional-chain` |

Not available: `naming-convention`, `prefer-destructuring` (typescript versions).

## unicorn

On by default (correctness): `no-await-in-promise-methods`, `no-empty-file`, `no-invalid-fetch-options`, `no-invalid-remove-event-listener`, `no-new-array`, `no-single-promise-in-promise-methods`, `no-thenable`, `no-unnecessary-await`, `no-useless-spread`, `no-useless-length-check`, `no-useless-fallback-in-spread`, `prefer-set-size`, `prefer-string-starts-ends-with`.

| Category | Notable rules |
|---|---|
| suspicious | `consistent-function-scoping`, `no-array-reverse`, `no-array-sort`, `no-instanceof-builtins`, `no-accessor-recursion`, `prefer-add-event-listener` |
| pedantic | `prefer-at`, `prefer-string-replace-all`, `prefer-string-slice`, `prefer-array-some`, `prefer-array-flat`, `prefer-date-now`, `prefer-top-level-await`, `prefer-type-error`, `no-useless-undefined`, `no-new-buffer`, `no-instanceof-array`, `no-typeof-undefined`, `explicit-length-check`, `new-for-builtins` |
| style | `catch-error-name`, `filename-case`, `throw-new-error`, `error-message`, `no-null`, `prefer-structured-clone`, `prefer-global-this`, `prefer-optional-catch-binding`, `numeric-separators-style`, `switch-case-braces`, `prefer-ternary`, `text-encoding-identifier-case` |
| restriction | `prefer-node-protocol`, `prefer-module`, `no-process-exit`, `no-array-for-each`, `no-array-reduce`, `no-anonymous-default-export`, `no-abusive-eslint-disable`, `prefer-number-properties`, `import-style` |
| perf | `prefer-array-find`, `prefer-array-flat-map`, `prefer-set-has` |

## oxc

Oxc-original rules. Default on (correctness): `bad-array-method-on-arguments`, `bad-char-at-comparison`, `bad-comparison-sequence`, `bad-min-max-func`, `bad-object-literal-comparison`, `bad-replace-all-arg`, `const-comparisons`, `double-comparisons`, `erasing-op`, `missing-throw`, `number-arg-out-of-range`, `only-used-in-recursion`, `uninvoked-array-callback`.
Others: `approx-constant`, `misrefactored-assign-op`, `no-async-endpoint-handlers`, `no-this-in-exported-function` (suspicious); `no-accumulating-spread`, `no-map-spread` (perf); `no-barrel-file`, `no-const-enum`, `no-optional-chaining`, `no-async-await`, `no-rest-spread-properties` (restriction); `branches-sharing-code` (pedantic).

## import

Must add `"import"` to `plugins`. Module resolution uses the auto-discovered `tsconfig.json` (override with `--tsconfig`).

| Category | Notable rules |
|---|---|
| correctness | `default`, `namespace` |
| suspicious | `no-self-import`, `no-named-as-default`, `no-named-as-default-member`, `no-absolute-path`, `no-empty-named-blocks`, `no-unassigned-import` |
| restriction | `no-cycle`, `no-default-export`, `no-commonjs`, `no-amd`, `extensions`, `no-dynamic-require`, `no-relative-parent-imports`, `unambiguous` |
| style | `no-duplicates`, `first`, `newline-after-import`, `consistent-type-specifier-style`, `no-mutable-exports`, `no-namespace`, `prefer-default-export`, `no-nodejs-modules`, `exports-last`, `group-exports` |
| nursery | `export`, `named` |
| pedantic | `max-dependencies` |

`import/no-unresolved` and `import/order` are not built in.

## node

Must add `"node"` to `plugins`. Prefix `node/` (not `n/`).
`no-exports-assign` (suspicious); `handle-callback-err`, `no-new-require`, `no-path-concat`, `no-process-env`, `no-top-level-await` (restriction); `callback-return`, `exports-style`, `global-require`, `no-mixed-requires`, `no-sync` (style).

## promise

Must add `"promise"` to `plugins`.
`no-callback-in-promise`, `no-new-statics`, `valid-params` (correctness); `always-return`, `no-multiple-resolved`, `no-promise-in-callback` (suspicious); `catch-or-return`, `spec-only` (restriction); `avoid-new`, `no-nesting`, `no-return-wrap`, `param-names`, `prefer-await-to-then`, `prefer-await-to-callbacks`, `prefer-catch` (style); `no-return-in-finally` (nursery).

## vitest / jest

Add `"vitest"` (or `"jest"`) to `plugins`, usually inside a test-file override. Vitest rules (73):

| Category | Notable rules |
|---|---|
| correctness | `expect-expect`, `no-focused-tests`, `no-disabled-tests`, `no-conditional-expect`, `no-conditional-tests`, `no-standalone-expect`, `valid-expect`, `valid-describe-callback`, `valid-title`, `valid-expect-in-promise`, `require-awaited-expect-poll`, `hoisted-apis-on-top`, `require-to-throw-message`, `require-mock-type-parameters`, `warn-todo` |
| style | `no-identical-title`, `no-duplicate-hooks`, `consistent-test-it`, `consistent-vitest-vi`, `prefer-to-be`, `prefer-to-have-length`, `prefer-strict-equal`, `prefer-spy-on`, `prefer-hooks-on-top`, `prefer-importing-vitest-globals`, `no-importing-vitest-globals`, `max-nested-describe`, `require-top-level-describe`, `no-import-node-test` |
| suspicious / pedantic / restriction | `no-commented-out-tests`, `no-conditional-in-test`, `require-test-timeout` |

`settings.vitest.typecheck: true` adapts rules for type tests. Jest has the parallel set (`jest/...`, 60 rules) incl. `no-done-callback`, `no-deprecated-functions`.

## jsdoc

Add `"jsdoc"`. `check-tag-names`, `check-property-names`, `implements-on-classes`, `no-defaults`, `require-property*`, `require-yields` (correctness); `require-param`, `require-param-type`, `require-param-description`, `require-returns`, `require-returns-type` (pedantic); `check-access`, `empty-tags` (restriction); `no-blank-blocks` (style). Tune via `settings.jsdoc`.

## Front-end plugins

- `react` (85; includes hooks): `rules-of-hooks`, `exhaustive-deps`, `jsx-key`, `no-unstable-nested-components`, `only-export-components`, `button-has-type`. React Compiler checks are split into per-category rules (since 1.79).
- `react-perf`: `jsx-no-new-object-as-prop`, `jsx-no-new-array-as-prop`, `jsx-no-new-function-as-prop`, `jsx-no-jsx-as-prop`.
- `jsx-a11y` (36): `alt-text`, `anchor-is-valid`, `aria-props`, `aria-role`, `click-events-have-key-events`, `label-has-associated-control`.
- `nextjs` (21): `no-img-element`, `no-html-link-for-pages`, `google-font-display`, `inline-script-id`.
- `vue` (46): `define-props-declaration`, `define-emits-declaration`, `no-export-in-script-setup`, `require-default-export`.

## Sources
- https://oxc.rs/docs/guide/usage/linter/rules.html
- https://oxc.rs/docs/guide/usage/linter/plugins.html
- `oxlint --rules -f json` output of oxlint 1.90.0

Verified against oxlint 1.90.0 on 2026-12-02.
