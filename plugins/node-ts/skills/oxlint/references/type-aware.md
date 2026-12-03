# Type-aware linting (oxlint-tsgolint)

How to enable and configure the `typescript/*` rules that need type information, run by `oxlint-tsgolint` on the TypeScript 7 Go compiler.

Applies to: oxlint 1.90.0, oxlint-tsgolint 7.0.2005

## Contents
- How it works
- Install and enable
- tsconfig requirements
- Type-aware rules (61)
- Rule options (common)
- Type checking (`--type-check`)
- Performance and debugging

## How it works

- oxlint discovers files and config, runs native rules, then spawns `tsgolint` (from `oxlint-tsgolint`) for type-aware rules and merges diagnostics.
- tsgolint embeds typescript-go (TypeScript 7). No separate `typescript` install is needed for linting, and the project's TS version is not used.
- Versioning: `7.0.2005` = TypeScript `7.0.2` + tsgolint patch `005`. oxlint declares `peerDependencies: { "oxlint-tsgolint": ">=7.0.2005" }` at 1.90 -- upgrade both together.
- `--type-aware` (tsgolint integration) since 1.11; `options.typeAware` since 1.51; disable comments work for type-aware rules since 1.20; autofixes since 1.32.

## Install and enable

```bash
pnpm add -D oxlint oxlint-tsgolint
```

Enable (either):

```bash
oxlint --type-aware
```

```jsonc
// .oxlintrc.json (root config only)
{
  "options": { "typeAware": true },
  "rules": {
    "typescript/no-floating-promises": "error",
    "typescript/no-misused-promises": "error"
  }
}
```

- `--type-aware` on the CLI overrides `options.typeAware: false`.
- Without type-aware mode, type-aware rules are skipped silently, even if set to `"error"`.
- With `"plugins"` set, `"typescript"` must be in the list.
- Executable lookup: `node_modules/.bin/tsgolint` of the project; override with env `OXLINT_TSGOLINT_PATH=/path/to/tsgolint`. Missing -> `Failed to find tsgolint executable. You may need to add the 'oxlint-tsgolint' package to your project?`
- VS Code: `"oxc.typeAware": true` overrides the config value in the editor.

## tsconfig requirements

- Each file is assigned to the nearest `tsconfig.json` program automatically. The `--tsconfig` flag is for import resolution and is not what type-aware rules use.
- TypeScript 7 rules apply: options removed in TS 7 / deprecated in TS 6 (e.g. `baseUrl`) are unsupported -- migrate them (`paths` without `baseUrl`, `moduleResolution: "bundler"`/`"nodenext"`, no `"node10"`/`"classic"`).
- Keep `include` narrow (`["src"]`), exclude `dist`, `build`, `coverage`. A root `"include": ["**/*"]` makes huge programs and high memory use.
- Monorepo: root `tsconfig.json` with `"files": []` + `references`; each package has its own tsconfig. Build referenced packages first so their `.d.ts` exist (`pnpm -r build && oxlint --type-aware`).
- Files outside every tsconfig get no type info; types that cannot be resolved (missing `@types/node`, unbuilt workspace deps) appear as the `error` type and trigger `no-unsafe-*` ("Unsafe call of a(n) `error` type typed value").
- Some rules need `strictNullChecks` (e.g. `prefer-nullish-coalescing`, `strict-boolean-expressions`, `no-unnecessary-condition`); enable `"strict": true`.

## Type-aware rules (61)

Default = on by default in the `correctness` category once type-aware mode is enabled.

| Rule | Category | Default | Fix |
|---|---|---|---|
| `await-thenable` | correctness | yes | suggestion |
| `no-array-delete` | correctness | yes | suggestion |
| `no-base-to-string` | correctness | yes | - |
| `no-duplicate-type-constituents` | correctness | yes | fix |
| `no-floating-promises` | correctness | yes | suggestion |
| `no-for-in-array` | correctness | yes | - |
| `no-implied-eval` | correctness | yes | - |
| `no-meaningless-void-operator` | correctness | yes | fix/suggestion |
| `no-misused-spread` | correctness | yes | suggestion |
| `no-redundant-type-constituents` | correctness | yes | - |
| `no-unsafe-unary-minus` | correctness | yes | - |
| `no-useless-default-assignment` | correctness | yes | - |
| `require-array-sort-compare` | correctness | yes | - |
| `restrict-template-expressions` | correctness | yes | - |
| `unbound-method` | correctness | yes | - |
| `no-misused-promises` | pedantic | | - |
| `no-unsafe-argument`, `no-unsafe-assignment`, `no-unsafe-call`, `no-unsafe-member-access`, `no-unsafe-return` | pedantic | | - |
| `only-throw-error` | pedantic | | - |
| `prefer-promise-reject-errors` | pedantic | | - |
| `require-await` | pedantic | | suggestion |
| `return-await` | pedantic | | fix/suggestion |
| `restrict-plus-operands` | pedantic | | - |
| `strict-boolean-expressions` | pedantic | | - |
| `strict-void-return` | pedantic | | - |
| `switch-exhaustiveness-check` | pedantic | | suggestion |
| `no-deprecated` | pedantic | | - |
| `no-confusing-void-expression` | pedantic | | fix/suggestion |
| `no-mixed-enums` | pedantic | | - |
| `prefer-includes` | pedantic | | fix |
| `prefer-nullish-coalescing` | pedantic | | fix |
| `prefer-readonly-parameter-types` | pedantic | | - |
| `related-getter-setter-pairs` | pedantic | | - |
| `consistent-return` | suspicious | | - |
| `no-generated-empty-object-type` | suspicious | | - |
| `no-unnecessary-boolean-literal-compare` | suspicious | | fix |
| `no-unnecessary-template-expression` | suspicious | | fix |
| `no-unnecessary-type-arguments` | suspicious | | fix |
| `no-unnecessary-type-assertion` | suspicious | | fix |
| `no-unnecessary-type-conversion` | suspicious | | suggestion |
| `no-unnecessary-type-parameters` | suspicious | | suggestion |
| `no-unsafe-enum-assignment` | suspicious | | - |
| `no-unsafe-enum-comparison` | suspicious | | suggestion |
| `no-unsafe-type-assertion` | suspicious | | - |
| `consistent-type-exports` | style | | fix |
| `dot-notation` | style | | fix |
| `no-unnecessary-qualifier` | style | | - |
| `prefer-find` | style | | suggestion |
| `prefer-readonly` | style | | fix |
| `prefer-reduce-type-parameter` | style | | fix |
| `prefer-regexp-exec` | style | | - |
| `prefer-return-this-type` | style | | fix |
| `prefer-string-starts-ends-with` | style | | fix |
| `non-nullable-type-assertion-style` | restriction | | suggestion |
| `promise-function-async` | restriction | | fix |
| `use-unknown-in-catch-callback-variable` | restriction | | suggestion |
| `no-unnecessary-condition` | nursery | | suggestion |
| `prefer-optional-chain` | nursery | | dangerous fix |

Not implemented: `naming-convention`, `prefer-destructuring`.

## Rule options (common)

Options match typescript-eslint. Verified keys at 1.90:

```jsonc
"typescript/no-floating-promises": ["error", {
  "ignoreVoid": true, "ignoreIIFE": false, "checkThenables": false,
  "allowForKnownSafePromises": [], "allowForKnownSafeCalls": []
}],
"typescript/no-misused-promises": ["error", {
  "checksConditionals": true, "checksSpreads": true,
  "checksVoidReturn": { "arguments": true, "attributes": false, "properties": true, "returns": true, "variables": true, "inheritedMethods": true }
}],
"typescript/strict-boolean-expressions": ["error", {
  "allowString": true, "allowNumber": false, "allowNullableObject": true,
  "allowNullableBoolean": false, "allowNullableString": false, "allowNullableNumber": false,
  "allowNullableEnum": false, "allowAny": false
}],
"typescript/restrict-template-expressions": ["error", { "allowNumber": true, "allowBoolean": false, "allowNullish": false, "allowAny": false, "allowRegExp": false, "allowNever": false, "allowArray": false }],
"typescript/switch-exhaustiveness-check": ["error", { "considerDefaultExhaustiveForUnions": false, "requireDefaultForNonUnion": false, "allowDefaultCaseForExhaustiveSwitch": true }],
"typescript/return-await": ["error", "in-try-catch"],   // "in-try-catch" | "always" | "never" | "error-handling-correctness-only"
"typescript/only-throw-error": ["error", { "allowThrowingUnknown": true, "allowThrowingAny": false, "allowRethrowing": true }]
```

Type/value specifiers (`allowForKnownSafePromises`, `allow`): a string type name, or `{ "from": "file", "name": "T", "path": "src/x.ts" }`, `{ "from": "lib", "name": "Promise" }`, `{ "from": "package", "name": "Foo", "package": "pkg" }` (`name` may be a string array).

## Type checking (`--type-check`)

```bash
oxlint --type-aware --type-check
```

- Reports TypeScript compiler diagnostics (e.g. `typescript(TS2322)`) alongside lint results. Config: `options.typeCheck: true` (since 1.51). Experimental at 1.90.
- Requires type-aware mode; `--type-check` alone errors unless `typeAware` is on (since 1.52).
- Only files oxlint lints are checked -> keep `tsc --noEmit` (or `tsgo`) for whole-project checking and declaration emit.
- Also reports invalid/removed tsconfig options.

## Performance and debugging

- `oxlint --type-aware --debug=timings` lists the slowest rules (native vs type-aware).
- `OXC_LOG=debug oxlint --type-aware` logs program/tsconfig assignment; a program with thousands of files means `include` is too broad.
- Memory grows with program size; very large repos may need narrower tsconfigs or `--threads`.
- Disable comments work as for any rule: `// oxlint-disable-next-line typescript/no-floating-promises -- fire and forget`. Prefer `void promise` for intentional fire-and-forget (with `ignoreVoid: true`, the default).

## Sources
- https://oxc.rs/docs/guide/usage/linter/type-aware.html
- https://github.com/oxc-project/tsgolint
- https://typescript-eslint.io/rules/
- https://github.com/oxc-project/oxc/blob/main/apps/oxlint/CHANGELOG.md

Verified against oxlint 1.90.0 and oxlint-tsgolint 7.0.2005 on 2026-12-02.
