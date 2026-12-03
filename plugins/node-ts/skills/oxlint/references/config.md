# oxlint configuration

Every key of `.oxlintrc.json` / `.oxlintrc.jsonc` / `oxlint.config.ts`, how files are discovered, merged and overridden.

Applies to: oxlint 1.90.0, oxlint-tsgolint 7.0.2005

## Contents
- Config files and discovery
- Top-level keys
- `plugins`
- `categories`
- `rules` and severities
- `overrides`
- `env` and `globals`
- `settings`
- `options` (root-only)
- `ignorePatterns`
- `extends`
- `jsPlugins`
- `oxlint.config.ts`

## Config files and discovery

| File | Notes |
|---|---|
| `.oxlintrc.json` | JSONC: comments and trailing commas are accepted (verified). |
| `.oxlintrc.jsonc` | since 1.52 |
| `oxlint.config.ts` (also `.js`/`.mjs` style JS configs) | since 1.43; marked experimental in 1.90, needs Node.js (TS config needs Node with type stripping, >= 22.18). Exports `defineConfig({...})`. |

- No `-c`: oxlint uses the config in the cwd, else searches parent directories (since 1.64).
- `-c path` / `--config path`: explicit config file.
- Nested configs: any `.oxlintrc.json(c)` in a subdirectory applies to files under it **instead of** the parent config (no merge; verified). Use `extends` to inherit. Disable with `--disable-nested-config`. Nested configs are not searched outside the base config's directory (since 1.59).
- No config at all: plugins `typescript`, `unicorn`, `oxc` (+ eslint core), category `correctness` at `warn` -> exit 0 on findings.
- `oxlint --init` writes a starter `.oxlintrc.json`.
- `oxlint --print-config` prints the fully resolved config (no linting).
- Unknown top-level keys are a parse error: `unknown field 'foo', expected one of $schema, plugins, jsPlugins, categories, rules, settings, env, globals, overrides, options, ignorePatterns, extends`.

## Top-level keys

| Key | Type | Purpose |
|---|---|---|
| `$schema` | string | `"./node_modules/oxlint/configuration_schema.json"` for editor completion |
| `plugins` | string[] | Built-in plugins to enable (replaces default set) |
| `jsPlugins` | (string \| {name, specifier})[] | ESLint-compatible JS plugins (alpha) |
| `categories` | object | Severity per rule category |
| `rules` | object | Per-rule severity/options; overrides categories |
| `overrides` | array | Per-glob reconfiguration |
| `env` | object<string, boolean> | Predefined global sets |
| `globals` | object | Individual globals |
| `settings` | object | Plugin settings (`jsdoc`, `react`, `jsx-a11y`, `next`, `vitest`, `jest`, custom) |
| `options` | object | Linter options (root config only) |
| `ignorePatterns` | string[] | gitignore-style ignores relative to config dir |
| `extends` | string[] | Paths of configs to inherit |

## `plugins`

Allowed values (1.90): `eslint`, `typescript`, `unicorn`, `oxc`, `import`, `jsdoc`, `jest`, `vitest`, `jsx-a11y`, `nextjs`, `react`, `react-perf`, `promise`, `node`, `vue`.

- Default when omitted: `typescript`, `unicorn`, `oxc`. ESLint core rules are always available.
- Setting `plugins` **replaces** the default list. Always list everything wanted:
  ```jsonc
  "plugins": ["eslint", "typescript", "unicorn", "oxc", "import", "node", "promise"]
  ```
- `react` includes react-hooks rules (`react/rules-of-hooks`, `react/exhaustive-deps`); `typescript` covers `@typescript-eslint`; `import` covers `import-x`.
- Rules of a plugin that is not enabled are ignored silently.

## `categories`

Keys: `correctness`, `suspicious`, `pedantic`, `perf`, `style`, `restriction`, `nursery`. Values: severities.

```json
"categories": { "correctness": "error", "suspicious": "error", "perf": "warn" }
```

- Applies only to enabled plugins.
- `rules` entries win over categories.
- `nursery` = unstable rules; leave off in CI.
- `pedantic`/`style`/`restriction` produce many opinionated hits; prefer enabling individual rules.

## `rules` and severities

Severity values: `"off"` / `"allow"` / `0`, `"warn"` / `1`, `"error"` / `"deny"` / `2`.

```jsonc
"rules": {
  "no-debugger": "error",                       // eslint core: bare name or "eslint/no-debugger"
  "eqeqeq": ["error", "always", { "null": "ignore" }],
  "typescript/no-explicit-any": ["error", { "ignoreRestArgs": true }],
  "@typescript-eslint/no-floating-promises": "error", // alias of typescript/
  "import/no-cycle": "error",
  "unicorn/prefer-node-protocol": "error"
}
```

- Name form: `<plugin>/<rule>`; core ESLint rules may omit the prefix. Accepted aliases: `@typescript-eslint/` -> `typescript/`, `import-x/` -> `import/`. ESLint prefixes like `n/` (eslint-plugin-n) are **not** aliases: `Plugin 'n' not found` -> use `node/`.
- Options: `[severity, ...options]`, same shape as the ESLint/typescript-eslint rule. Option keys are validated per rule by the schema; check `node_modules/oxlint/configuration_schema.json` or the rule page.
- Unknown built-in rule name is an error (since 1.58): `Rule 'x' not found in plugin 'eslint'`.

## `overrides`

```jsonc
"overrides": [
  {
    "files": ["**/*.test.ts", "test/**"],       // required
    "excludeFiles": ["**/*.generated.ts"],      // override does not apply to these (not a global ignore)
    "plugins": ["eslint", "typescript", "unicorn", "oxc", "vitest"],
    "jsPlugins": [],
    "env": { "vitest": true },
    "globals": { "myGlobal": "readonly" },
    "rules": { "typescript/no-explicit-any": "off" }
  }
]
```

- Allowed keys: `files`, `excludeFiles`, `plugins`, `jsPlugins`, `env`, `globals`, `rules`. No `ignorePatterns`/`settings`/`categories` inside overrides.
- Later overrides win over earlier ones; all win over top-level `rules`.
- A pattern without `/` such as `"*.test.ts"` matches the basename at any depth (verified).
- `plugins` in an override replaces the plugin list for matching files; omit it to inherit.

## `env` and `globals`

```json
"env": { "builtin": true, "node": true, "es2024": true },
"globals": { "__DEV__": "readonly", "Promise": "off" }
```

- `env` default: `{ "builtin": true }` (latest ECMAScript globals).
- Notable envs: `browser`, `node`, `commonjs`, `shared-node-browser`, `worker`, `serviceworker`, `es2015`..`es2026`, `vitest`, `jest`, `mocha`, `vue`, `svelte`, `astro`.
- `globals` values: `"readonly"`, `"writable"`, `"off"` (the schema enum; use these, not ESLint's `true`/`false`).
- Only matters for rules like `no-undef` (nursery), `no-global-assign`, `no-redeclare`.

## `settings`

```json
"settings": {
  "jsdoc": { "ignorePrivate": true, "ignoreInternal": true, "tagNamePreference": {} },
  "vitest": { "typecheck": false },
  "jest": { "version": 29 },
  "react": { "version": "19.0.0", "linkComponents": [], "formComponents": [] },
  "jsx-a11y": { "components": { "Button": "button" }, "polymorphicPropName": "as" },
  "next": { "rootDir": ["apps/web/"] }
}
```

Unknown keys are allowed here (passed to JS plugins).

## `options` (root-only)

| Key | Type | CLI equivalent | Since |
|---|---|---|---|
| `typeAware` | boolean | `--type-aware` | 1.51 |
| `typeCheck` | boolean | `--type-check` (needs typeAware) | 1.51 |
| `denyWarnings` | boolean | `--deny-warnings` | 1.52 |
| `maxWarnings` | integer >= 0 | `--max-warnings` | 1.52 |
| `reportUnusedDisableDirectives` | severity | `--report-unused-disable-directives-severity` | 1.52 |
| `respectEslintDisableDirectives` | boolean (default `true`) | none | 1.62 |

- Only read from the root config; ignored in nested configs (since 1.55).
- CLI flags take precedence over `options`.
- Unknown keys are an error (`additionalProperties: false`).

## `ignorePatterns`

```json
"ignorePatterns": ["dist/**", "coverage/**", "**/*.d.ts", "src/generated/**"]
```

- gitignore syntax, rooted at the directory containing the config (since 1.74).
- Patterns containing `..` are a config error (since 1.74).
- Also respected: `.gitignore` (even without a git repo, since 1.36), `.eslintignore`, `--ignore-path`, `--ignore-pattern`. `--no-ignore` disables all of them.
- Hidden dot-directories are linted (not ignored by default since 1.13).

## `extends`

```json
{ "extends": ["./configs/base.json", "./configs/strict.json"], "rules": { "no-console": "off" } }
```

- `.oxlintrc.json`: array of file paths, resolved relative to the extending file. Not npm package names.
- Merged first to last; the extending file wins.
- Use it in nested configs to inherit from the root: `"extends": ["../../.oxlintrc.json"]`.

## `jsPlugins`

ESLint-API plugins run in Node (alpha; not covered by semver). `jsPlugins` key since 1.19.

```jsonc
{
  "jsPlugins": [
    "./tools/lint-plugin.mjs",                                  // local file
    "eslint-plugin-playwright",                                 // package
    { "name": "import-js", "specifier": "eslint-plugin-import" } // alias to avoid a reserved name
  ],
  "rules": {
    "local/no-foo": "error",        // prefix = plugin meta.name
    "import-js/no-unresolved": "warn"
  }
}
```

- Reserved names (native plugins): `react`, `unicorn`, `typescript`, `oxc`, `import`, `jsdoc`, `jest`, `vitest`, `jsx-a11y`, `nextjs`, `react-perf`, `promise`, `node`, `vue`, `eslint`. Use `{name, specifier}` to alias.
- `.ts` plugin files need Node >= 22.18 (type stripping), Bun or Deno.
- Types for plugin authors: `@oxlint/plugins` package (since 1.44).

## `oxlint.config.ts`

```ts
import { defineConfig } from "oxlint";
import base from "./oxlint.base.ts";

export default defineConfig({
  extends: [base],                     // config objects, not paths
  plugins: ["eslint", "typescript", "unicorn", "oxc"],
  options: { typeAware: true },
  rules: { "typescript/no-floating-promises": "error" },
});
```

- Must default-export an object (use `defineConfig` for types). No `$schema` key.
- Exported types: `OxlintConfig`, `Oxlintrc`, `OxlintOverride`, `RuleCategories`, `OxlintEnv`, `OxlintGlobals`, `AllowWarnDeny`, `ExternalPluginEntry`.
- Experimental in 1.90; prefer `.oxlintrc.json` unless computed config is needed.

## Sources
- https://oxc.rs/docs/guide/usage/linter/config.html
- https://oxc.rs/docs/guide/usage/linter/config-file-reference.html
- https://oxc.rs/docs/guide/usage/linter/nested-config.html
- https://oxc.rs/docs/guide/usage/linter/js-plugins.html
- https://github.com/oxc-project/oxc/blob/main/apps/oxlint/CHANGELOG.md

Verified against oxlint 1.90.0 on 2026-12-02.
