# Boundary validation

Scope: turning untrusted input (env vars, JSON, HTTP bodies, CLI args, files, IPC, third-party responses) into trusted types at the edges of a program, with schema libraries that implement Standard Schema.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [Parse, don't validate](#parse-dont-validate)
- [Where the boundaries are](#where-the-boundaries-are)
- [Untrusted means unknown](#untrusted-means-unknown)
- [Standard Schema](#standard-schema)
- [Library-agnostic validation helper](#library-agnostic-validation-helper)
- [Zod 4 example](#zod-4-example)
- [Environment variables](#environment-variables)
- [HTTP bodies](#http-bodies)
- [CLI args](#cli-args)
- [Files and JSON](#files-and-json)
- [Inferring types from schemas](#inferring-types-from-schemas)
- [Anti-patterns](#anti-patterns)
- [Sources](#sources)

## Parse, don't validate

- A validator returns `boolean` and leaves the type unchanged; a parser returns a new, narrower type or fails. Write parsers.
- Parse once, at the edge. Inside the program, functions take the parsed type and never re-check.
- The output type should encode what was checked: `Port` (branded number), `NonEmptyString`, `Email`, `Date` instead of `string`.

```ts
// Bad: validated, but the type still says "anything"
function isConfig(x: any): boolean { return typeof x?.port === "number"; }
if (isConfig(raw)) start(raw);                 // raw is still any

// Good: parsed into a type
const config = ConfigSchema.parse(raw);         // Config
start(config);
```

## Where the boundaries are

| Source | Typical API | Treat as |
|---|---|---|
| Environment | `process.env` | `Record<string, string \| undefined>` → parse once at startup |
| HTTP request body/query/headers | framework `req.body`, `await request.json()` | `unknown` |
| HTTP responses from other services | `await res.json()` | `unknown` (APIs change without notice) |
| CLI arguments | `process.argv`, `util.parseArgs` | strings → parse |
| Files | `JSON.parse(await readFile(...))`, YAML/TOML parsers | `unknown` |
| Message queues, WebSocket, IPC, `postMessage`, worker data | event payload | `unknown` |
| Database rows from untyped drivers / raw SQL | driver result | `unknown`, or trust a typed query builder |
| `localStorage`, cookies, URL params | strings | parse |

Trusted (no runtime validation needed): values produced by your own typed code in the same process.

## Untrusted means unknown

`JSON.parse` and `Response.json()` return `any` in the lib types. Convert to `unknown` immediately; never cast.

```ts
// Bad
const user = JSON.parse(text) as User;            // a lie; crashes far from here
const data: User = await res.json();              // `any` silently assigned

// Good
const raw: unknown = JSON.parse(text);
const user = parseWith(UserSchema, raw);
```

Linters catch the leak: `no-unsafe-assignment`, `no-unsafe-member-access`, `no-unsafe-return` (see the `oxlint` skill). A project-wide wrapper avoids repeating it:

```ts
export function parseJson(text: string): unknown {
  return JSON.parse(text) as unknown;
}
```

## Standard Schema

Standard Schema (https://standardschema.dev) is a common TypeScript interface implemented by Zod (3.24+ and 4), Valibot (1.0+), ArkType (2.0+), Effect Schema and others. Write helpers against it to stay library-agnostic. The spec is published as `@standard-schema/spec` (types only; you may also copy the interface, it is designed for that).

Shape (v1):

```ts
interface StandardSchemaV1<Input = unknown, Output = Input> {
  readonly "~standard": {
    readonly version: 1;
    readonly vendor: string;
    readonly validate: (value: unknown) =>
      | StandardSchemaV1.Result<Output>
      | Promise<StandardSchemaV1.Result<Output>>;
    readonly types?: { readonly input: Input; readonly output: Output } | undefined;
  };
}
// Result: { value: Output; issues?: undefined } | { issues: ReadonlyArray<{ message: string; path?: ReadonlyArray<PropertyKey | { key: PropertyKey }> }> }
// Type helpers: StandardSchemaV1.InferInput<S>, StandardSchemaV1.InferOutput<S>
```

## Library-agnostic validation helper

```ts
import type { StandardSchemaV1 } from "@standard-schema/spec";

export class ValidationError extends Error {
  override readonly name = "ValidationError";
  readonly issues: ReadonlyArray<StandardSchemaV1.Issue>;
  constructor(context: string, issues: ReadonlyArray<StandardSchemaV1.Issue>) {
    super(`${context}: ${issues.map(formatIssue).join("; ")}`);
    this.issues = issues;
  }
}

function formatIssue(issue: StandardSchemaV1.Issue): string {
  const path = issue.path?.map((p) => (typeof p === "object" ? p.key : p)).map(String).join(".");
  return path ? `${path}: ${issue.message}` : issue.message;
}

export async function parseWith<S extends StandardSchemaV1>(
  schema: S, value: unknown, context = "Invalid input",
): Promise<StandardSchemaV1.InferOutput<S>> {
  const result = await schema["~standard"].validate(value);
  if (result.issues) throw new ValidationError(context, result.issues);
  return result.value;
}
```

- `validate` may return a promise (async refinements); always `await` it in generic code. If you need a sync API, throw when the result is a promise.
- Accepting `StandardSchemaV1` in your own library's API lets users bring any schema library.
- For a non-throwing variant return `Result<Output, ValidationError>` (see error-handling.md).

## Zod 4 example

```ts
import { z } from "zod";

export const CreateUser = z.object({
  email: z.email(),
  name: z.string().trim().min(1).max(100),
  age: z.int().min(13).optional(),
  role: z.enum(["member", "admin"]).default("member"),
  tags: z.array(z.string()).max(20).default([]),
});
export type CreateUser = z.infer<typeof CreateUser>;        // output type
export type CreateUserInput = z.input<typeof CreateUser>;   // before defaults/transforms

const parsed = CreateUser.safeParse(body);
if (!parsed.success) {
  return { status: 400, body: { error: z.prettifyError(parsed.error) } };
}
const user: CreateUser = parsed.data;
```

- Zod 4 top-level string formats: `z.email()`, `z.url()`, `z.uuid()`, `z.iso.datetime()`; `z.int()` for integers.
- `z.strictObject({...})` rejects unknown keys; `z.object` strips them (default); `z.looseObject` keeps them.
- Zod schemas are Standard Schemas: `parseWith(CreateUser, body)` works too.
- Valibot equivalent: `v.object({...})` + `v.parse` / `v.safeParse`, type via `v.InferOutput<typeof S>`; ArkType: `type({...})`, call it and check `instanceof type.errors`. Prefer whichever the project already uses.

## Environment variables

Parse the whole environment once at startup into a frozen config object; import that object elsewhere. Never read `process.env.X` deep in the code.

```ts
// config.ts
import { z } from "zod";

const Env = z.object({
  NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
  PORT: z.coerce.number().int().min(1).max(65_535).default(3000),
  DATABASE_URL: z.url(),
  LOG_LEVEL: z.enum(["debug", "info", "warn", "error"]).default("info"),
  FEATURE_X: z.stringbool().default(false),   // "true"/"1"/"yes"/"on" → true
});

export type Config = Readonly<z.infer<typeof Env>>;

export function loadConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const result = Env.safeParse(env);
  if (!result.success) {
    throw new Error(`Invalid environment:\n${z.prettifyError(result.error)}`);
  }
  return Object.freeze(result.data);
}
```

- Inject `env` for tests instead of mutating `process.env`.
- `z.coerce.boolean()` turns any non-empty string (including `"false"`) into `true`; use `z.stringbool()` or an explicit enum.
- Never log the parsed config wholesale; it contains secrets.
- Node `--env-file=.env` loads a dotenv file without a dependency; validation still applies.

## HTTP bodies

- Parse body, query and params separately, each with its own schema; query/params are strings, so coerce explicitly.
- Limit body size before parsing (framework option or stream limit).
- Return 400 with issue messages and paths; do not echo the whole input back.
- Validate responses from other services too, at least the fields you use.
- For typed HTTP clients that ship their own runtime validation (OpenAPI generators with validators), the generated validator is the boundary.

## CLI args

```ts
import { parseArgs } from "node:util";

const { values, positionals } = parseArgs({
  options: {
    port: { type: "string", short: "p" },
    verbose: { type: "boolean", short: "v", default: false },
  },
  allowPositionals: true,
  strict: true, // unknown flags throw
});
const port = z.coerce.number().int().min(1).max(65_535).default(3000).parse(values.port);
```

`parseArgs` returns strings and booleans only; numbers, enums and paths still need parsing.

## Files and JSON

- `JSON.parse(text) as unknown` → schema; catch `SyntaxError` and wrap it with the file path (`{ cause }`).
- Resolve and constrain paths that come from input (`path.resolve(base, p)` must stay under `base`) before reading.
- Prefer schema-driven config files; version the format (`"version": 2`) and parse with a discriminated union per version.

## Inferring types from schemas

- One source of truth: define the schema, derive the type (`z.infer`, `v.InferOutput`, `typeof T.infer`, or `StandardSchemaV1.InferOutput<typeof S>`). Do not write the interface by hand next to it.
- If a hand-written domain type must exist (shared package, generated types), check the schema against it: `const S = z.object({...}) satisfies z.ZodType<User>`.
- Distinguish input vs output types when schemas have defaults or transforms.
- Export the schema and the type under the same name or `XSchema` + `X`; pick one style (see naming-conventions.md).

## Anti-patterns

- `as` casts on parsed JSON, `res.json()`, `req.body`, `process.env`.
- Hand-written `isUser(x: any): x is User` guards that check one field.
- Validating deep inside business logic instead of at the edge, or validating the same data repeatedly.
- `z.any()` / `z.unknown()` holes for "temporarily untyped" fields that never get typed.
- Swallowing validation errors and continuing with defaults silently.

## Sources
- https://standardschema.dev
- https://github.com/standard-schema/standard-schema
- https://zod.dev/api
- https://zod.dev/error-formatting
- https://valibot.dev/guides/introduction/
- https://arktype.io/docs/intro/setup
- https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/
- https://nodejs.org/api/util.html#utilparseargsconfig
- https://nodejs.org/api/cli.html#--env-filefile

Verified against TypeScript 7.0.2 on 2026-12-02.
