# C# Compiler Diagnostics (CSxxxx)

Lookup table of commonly hit C# compiler errors and warnings, grouped by theme, with a one-line fix and a link to the detail file.
Applies to: C# 1–15 / .NET 5–11

## Contents

- [How to use](#how-to-use)
- [Unused, unassigned and obsolete](#unused-unassigned-and-obsolete)
- [Language version, preview and runtime gates](#language-version-preview-and-runtime-gates)
- [Nullable reference types](#nullable-reference-types)
- [Async and await](#async-and-await)
- [Pattern matching and switch](#pattern-matching-and-switch)
- [Properties, required members and records](#properties-required-members-and-records)
- [XML documentation](#xml-documentation)
- [Ref safety and spans](#ref-safety-and-spans)
- [Collection expressions and initializers](#collection-expressions-and-initializers)
- [Unions and closed hierarchies](#unions-and-closed-hierarchies)
- [Keyword and parsing breaks](#keyword-and-parsing-breaks)
- [Suppressing compiler warnings](#suppressing-compiler-warnings)
- [Sources](#sources)

## How to use

- Find the code, apply the fix in the third column, and follow the link only when the fix is not obvious.
- A code that is a warning can be raised to an error with `WarningsAsErrors`; the `CS` prefix is optional in project settings.
- Build codes that are not `CS` (CA, IDE, SYSLIB, ASP, IL, NU): [analyzers-ca-ide.md](analyzers-ca-ide.md) and [platform-syslib-asp-il.md](platform-syslib-asp-il.md).
- Obsolete APIs with custom ids (`SYSLIB0xxx`) are not `CS0618`: [../deprecations.md](../deprecations.md).
- Interpolated-string-handler and extension-member diagnostics are not tabulated here because no ids could be verified against the 2026 reference; see [../language/attributes-and-compiler-features.md](../language/attributes-and-compiler-features.md#interpolated-string-handlers) and [../language/extension-members.md](../language/extension-members.md).

## Unused, unassigned and obsolete

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS0168 | Variable declared but never used (level 3) | Delete it, or use it; an initializer such as `new` avoids the warning | [style](../style/code-quality.md) |
| CS0219 | Variable assigned but its value is never used; only for compile-time constants | Remove the dead assignment; a method result assigned to a local does not trigger it | [style](../style/code-quality.md) |
| CS0649 | Field never assigned and always has its default (level 4; reported on build, not while typing) | Assign it, make it a property set by a framework, or delete it | [members](../language/members-and-properties.md#fields) |
| CS0612 | Member is obsolete (no message) | Replace the API | [Obsolete](../language/attributes-and-compiler-features.md#obsolete-experimental-and-conditional) |
| CS0618 | Member is obsolete, with a message (level 2); the default obsoletion id | Follow the message; APIs with custom ids need the custom id to suppress | [deprecations](../deprecations.md) |
| CS0672 | Override of an obsolete member lacks the attribute | Add `[Obsolete]` to the override | [Obsolete](../language/attributes-and-compiler-features.md#obsolete-experimental-and-conditional) |
| CS0171 | Struct field not fully assigned before return (language older than C# 11) | Upgrade to C# 11 so fields auto-default, or chain `: this()` | [structs](../language/types-and-records.md#structs) |
| CS0188 | `this` used before all struct fields are assigned (language older than C# 11) | Same as CS0171 | [structs](../language/types-and-records.md#structs) |
| CS0843 | Auto-property of a struct not fully assigned (language older than C# 11) | Same as CS0171 | [structs](../language/types-and-records.md#structs) |
| CS9014, CS9015, CS9016, CS9017 | Possibly unassigned auto-property or field read | Assign it first, or use C# 11 or later where fields auto-default | [structs](../language/types-and-records.md#structs) |

## Language version, preview and runtime gates

Check the effective version first: [../language/versions.md](../language/versions.md#check-the-effective-version).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS1617 | Invalid `/langversion` option | Use `default`, `latest`, `preview`, `latestMajor` or a valid number | [LangVersion values](../language/versions.md#langversion-values) |
| CS8192 | Language version unsupported or invalid | Correct `<LangVersion>` | [LangVersion values](../language/versions.md#langversion-values) |
| CS8303 | Language version has leading zeroes | `7.3`, not `07.3` | [LangVersion values](../language/versions.md#langversion-values) |
| CS8304 | `Compiler version: 'x'. Language version: y.` is the output of `#error version`; the reference also lists it for a language version newer than the compiler supports | Read the versions it prints; update the SDK when the language version is newer than the compiler | [check the effective version](../language/versions.md#check-the-effective-version) |
| CS8370 | Feature needs C# 8 (project on 7.3) | Raise the TFM, or avoid the feature | [versions](../language/versions.md) |
| CS8400 | Feature needs C# 9 (project on 8) | Same | [versions](../language/versions.md) |
| CS8773 | Feature needs C# 10 (project on 9) | Same | [versions](../language/versions.md) |
| CS8936 | Feature needs C# 11 (project on 10) | Same | [versions](../language/versions.md) |
| CS9058 | Feature needs C# 12 (project on 11) | Same | [versions](../language/versions.md) |
| CS9202 | Feature needs C# 13 (project on 12) | Same | [versions](../language/versions.md) |
| CS9260 | Feature needs C# 14 (project on 13) | Same | [versions](../language/versions.md) |
| CS9327 | Feature needs a later language version than 14.0 (for example collection expression arguments need C# 15) | Use SDK 11.0.100 and `net11.0`; never raise `LangVersion` alone | [C# 15 on net10.0](../language/versions.md#c-15-on-net100) |
| CS9399 | Feature needs a later language version than 15.0 | Read the feature and version in the message | [versions](../language/versions.md) |
| CS8652 | Feature is in preview and unsupported | `LangVersion` `preview`; do not ship it | [versions](../language/versions.md) |
| CS8630 | A compiler option needs a newer language version | Match the option to the language version named | [versions](../language/versions.md) |
| CS8058 | Experimental compiler feature | Enable with `/features:<name>` only knowingly | [versions](../language/versions.md) |
| CS8305, CS9204, CS9268 | Use of an API marked experimental | Prefer a stable API; suppress the reported id only when the churn is accepted | [attributes](../language/attributes-and-compiler-features.md#obsolete-experimental-and-conditional) |
| CS9211 | Invalid `diagnosticId` on `[Experimental]` | Use a valid identifier | [attributes](../language/attributes-and-compiler-features.md#obsolete-experimental-and-conditional) |
| CS1738 | Non-trailing named argument before C# 7.2 | Name every later argument, or upgrade | [versions](../language/versions.md) |
| CS8627 | Nullable type parameter without a constraint (before C# 9) | Add `class`, `struct` or a type constraint | [generics](../language/generics.md#nullability-of-t) |
| CS8701, CS8702, CS8707 | Runtime lacks default interface implementation or interface `protected` access | Target .NET Core 3.0 or .NET 5 and later | [interfaces](../language/types-and-records.md#interfaces) |
| CS8830, CS8831 | Runtime lacks covariant return support | Target .NET 5 and later | [versions](../language/versions.md) |
| CS8919, CS8929 | Runtime lacks static abstract interface members | Target .NET 7 and later | [generics](../language/generics.md#static-abstract-members-and-generic-math) |
| CS9064 | Runtime lacks ref fields | Target .NET 7 and later | [ref fields](../language/memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |
| CS9171 | Runtime lacks inline arrays | Target .NET 8 and later | [inline arrays](../language/memory-ref-and-unsafe.md#inline-arrays) |
| CS9240 | Runtime lacks by-ref-like generics | Target .NET 9 and later | [generics](../language/generics.md#allows-ref-struct) |
| CS9352 | Runtime lacks extended layout types | Target .NET 10 and later | [versions](../language/versions.md) |
| CS9328 | Method uses a feature runtime async does not support | Opt the method out with `RuntimeAsyncMethodGenerationAttribute(false)` | [runtime async](../language/async-and-iterators.md#runtime-async-in-net-11) |
| CS9041 | Referenced library needs a compiler feature this compiler lacks | Update the SDK | [versions](../language/versions.md) |
| CS9057 | Analyzer or generator assembly references a newer compiler than the running one and is not loaded | Update the SDK, or build the generator against an older `Microsoft.CodeAnalysis.CSharp` | [source generators](../language/attributes-and-compiler-features.md#source-generators) |
| CS8785 | A generator threw (for example a duplicate hint name, compared case-insensitively) and contributes nothing | Fix the exception in the message; errors that follow are consequences | [source generators](../language/attributes-and-compiler-features.md#source-generators) |
| CS8795, CS9248, CS9275 | Partial method with accessibility modifiers, partial property, or other partial member (constructor, event) has no implementation part | When it follows CS9057 or CS8785 the generator did not run: fix that warning first | [partial members](../language/attributes-and-compiler-features.md#partial-members-for-generators) |
| CS9269 | `UnscopedRefAttribute` only valid in C# 11+ or net7.0+ | Target C# 11 and net7.0 or later | [ref fields](../language/memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |

## Nullable reference types

Concepts and attributes: [../language/nullability.md](../language/nullability.md#common-warnings). Most fixes: configure the context, add a null check, adjust `?`, add an attribute, or initialize.

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS8600 | Converting null literal or possible null to non-nullable | Null check, `??`, or make the target nullable | [warnings](../language/nullability.md#common-warnings) |
| CS8601 | Possible null reference assignment | Same | [warnings](../language/nullability.md#common-warnings) |
| CS8602 | Dereference of a possibly null reference | `is not null` check, `?.`, or an annotating attribute | [warnings](../language/nullability.md#common-warnings) |
| CS8603 | Possible null reference return | Return non-null, or declare `T?` | [warnings](../language/nullability.md#common-warnings) |
| CS8604 | Possible null argument for a parameter | Check first, or mark the parameter nullable | [warnings](../language/nullability.md#common-warnings) |
| CS8605 | Unboxing a possibly null value | Check or use `is int value` | [warnings](../language/nullability.md#common-warnings) |
| CS8618 | Non-nullable member uninitialized when the constructor exits | Initialize, `required`, make nullable, or `[MemberNotNull]` | [required](../language/nullability.md#required-members-and-initialization) |
| CS8625 | Cannot convert `null` literal to a non-nullable reference | Make the target `T?` | [warnings](../language/nullability.md#common-warnings) |
| CS8629 | Nullable value type may be null | `.HasValue` check or `??` | [nullable value types](../language/nullability.md#nullable-value-types) |
| CS8597 | Thrown value may be null | Check before `throw` | [warnings](../language/nullability.md#common-warnings) |
| CS8607 | Possible null passed to a `[NotNull]` or `[DisallowNull]` target | Fix the value or the attribute | [attributes](../language/nullability.md#nullable-attributes) |
| CS8608, CS8609, CS8610, CS8611 | Nullability mismatch with an overridden member or partial declaration | Match the override or partial signature | [warnings](../language/nullability.md#common-warnings) |
| CS8612, CS8613, CS8614, CS8615, CS8616, CS8617 | Nullability mismatch with an implemented member | Match the interface signature | [warnings](../language/nullability.md#common-warnings) |
| CS8619, CS8620, CS8624 | Nullability mismatch in a value, argument or output | Align type arguments | [warnings](../language/nullability.md#common-warnings) |
| CS8621, CS8622 | Nullability mismatch with the target delegate | Align the lambda or method group | [warnings](../language/nullability.md#common-warnings) |
| CS8631, CS8634, CS8714 | Type argument violates a constraint (`class`, `notnull`, type) because of nullability | Use a satisfying type argument | [generics](../language/nullability.md#generics-and-t) |
| CS8632 | `?` used outside a `#nullable` annotations context | Enable `Nullable` or add `#nullable enable` | [context](../language/nullability.md#nullable-context) |
| CS8669 | Nullable annotation in generated code without a directive | Add `#nullable enable` to the generated source | [context](../language/nullability.md#nullable-context) |
| CS8636, CS8637, CS8668 | Invalid `nullable` option or directive | Use `enable`, `disable`, `restore`, `warnings`, `annotations` | [context](../language/nullability.md#nullable-context) |
| CS8650, CS8651 | `T?` in `is` or `as` | Use the underlying type | [annotations](../language/nullability.md#annotations-and-null-state) |
| CS8639 | `typeof` on a nullable reference type | `typeof(T)` | [annotations](../language/nullability.md#annotations-and-null-state) |
| CS8670 | Initializer dereferences a possibly null member | Initialize the collection or member first | [warnings](../language/nullability.md#common-warnings) |
| CS8762, CS8777 | Parameter must be non-null on exit | Assign before returning, or fix the attribute | [attributes](../language/nullability.md#nullable-attributes) |
| CS8763, CS8770 | `[DoesNotReturn]` method returns, or lacks the attribute its base has | Throw on every path, or add the attribute | [attributes](../language/nullability.md#nullable-attributes) |
| CS8764, CS8765, CS8766, CS8767, CS8768, CS8769 | Override or implementation nullability mismatch, including attributes | Match the base signature and its attributes | [warnings](../language/nullability.md#common-warnings) |
| CS8774, CS8775 | Member must be non-null on exit | `[MemberNotNull]`, or assign it | [attributes](../language/nullability.md#nullable-attributes) |
| CS8824, CS8825 | Output must be non-null because a parameter is non-null | Fix the `[NotNullIfNotNull]` contract | [attributes](../language/nullability.md#nullable-attributes) |
| CS8655, CS8847 | Switch expression does not handle null input (CS8847: a `when` pattern may match) | Add a `null` arm, or use `_` | [exhaustiveness](../language/pattern-matching.md#exhaustiveness-and-warnings) |

## Async and await

Concepts: [../language/async-and-iterators.md](../language/async-and-iterators.md).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS1998 | `async` method has no `await` and runs synchronously | `await` real async work, or drop `async` and return the task | [async model](../language/async-and-iterators.md#the-async-model) |
| CS4014 | Call to a task-returning method is not awaited | `await` it; `_ =` only when fire-and-forget is intended and observed | [fire-and-forget](../language/async-and-iterators.md#async-void-and-fire-and-forget) |
| CS1996 | Cannot `await` inside a `lock` | `SemaphoreSlim.WaitAsync`, or restructure | [locks](../runtime/async-threading-time.md#locks-and-atomics) |
| CS1992, CS4032, CS4033, CS4034 | `await` outside an `async` method or lambda | Add `async` and the right return type | [signatures](../language/async-and-iterators.md#signature-rules) |
| CS1985 | `await` in `catch` (C# 5 only) | Not produced in C# 6 and later | [async model](../language/async-and-iterators.md#the-async-model) |
| CS1986, CS4028, CS4011, CS4027 | Awaited type lacks `GetAwaiter` or a complete awaiter | Await a `Task`, `ValueTask` or a pattern-conforming type; add `using System;` for CS4028 | [async model](../language/async-and-iterators.md#the-async-model) |
| CS4008 | Cannot `await` `void` | Return `Task` from the callee | [signatures](../language/async-and-iterators.md#signature-rules) |
| CS4001 | Expression cannot be awaited | Await a task-like value | [async model](../language/async-and-iterators.md#the-async-model) |
| CS1983, CS4016 | Return expression has the wrong type for an async method | Return `T`, not `Task<T>` | [signatures](../language/async-and-iterators.md#signature-rules) |
| CS1997 | `return value;` in an async method returning `Task` | Return `Task<T>`, or remove the value | [signatures](../language/async-and-iterators.md#signature-rules) |
| CS4009 | Entry point cannot be `async void` or `async int` | `async Task` or `async Task<int>` | [program structure](../language/program-structure.md#main-signatures) |
| CS8892 | An async `Main` is ignored because a sync one exists | Keep one entry point | [program structure](../language/program-structure.md#main-signatures) |
| CS8403 | Iterator returning `IAsyncEnumerable<T>` is not `async` | Add `async` | [async streams](../language/async-and-iterators.md#async-streams) |
| CS8411 | `await foreach` over a type without the async pattern | Implement `IAsyncEnumerable<T>` | [async streams](../language/async-and-iterators.md#async-streams) |
| CS4012 | `ref`, `in`, `out` or `ref struct` parameter in an async method | Pass a copy, `Memory<T>`, or use a sync wrapper | [ref and async](../language/async-and-iterators.md#ref-unsafe-and-ref-structs-in-async-and-iterators) |
| CS4007 | `ref struct` instance live across `await` or `yield` | Narrow its scope to before the `await` | [ref and async](../language/async-and-iterators.md#ref-unsafe-and-ref-structs-in-async-and-iterators) |
| CS8178 | Reference returned by a call kept across `await` | Copy to a local value first | [ref and async](../language/async-and-iterators.md#ref-unsafe-and-ref-structs-in-async-and-iterators) |
| CS8177 | By-reference local in an async method (before C# 13) | Allowed in C# 13 and later when it does not span an `await` | [ref and async](../language/async-and-iterators.md#ref-unsafe-and-ref-structs-in-async-and-iterators) |
| CS1989 | Async lambda converted to an expression tree | Use a non-async lambda or a delegate | [expression trees](../language/expressions-and-lambdas.md#expression-trees) |
| CS4010, CS8031 | Async lambda return type does not match the delegate | Use `Func<Task>` or `Func<Task<T>>` | [async lambdas](../language/expressions-and-lambdas.md#async-lambdas) |
| CS4015 | `MethodImplOptions.Synchronized` on an async method | Remove it; use a lock-free design or `SemaphoreSlim` | [locks](../runtime/async-threading-time.md#locks-and-atomics) |
| CS9123 | `&` on a parameter or local in an async method | Remove address-of | [unsafe](../language/memory-ref-and-unsafe.md#unsafe-code-and-pointers) |

## Pattern matching and switch

Concepts: [../language/pattern-matching.md](../language/pattern-matching.md).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS8509 | Switch expression not exhaustive | Add the missing arms, or a final `_` | [exhaustiveness](../language/pattern-matching.md#exhaustiveness-and-warnings) |
| CS8524 | Not exhaustive: an unnamed enum value is possible | Add a `_` arm | [exhaustiveness](../language/pattern-matching.md#exhaustiveness-and-warnings) |
| CS8846 | Not exhaustive, though a `when` pattern might match | Add an unconditional arm | [exhaustiveness](../language/pattern-matching.md#exhaustiveness-and-warnings) |
| CS8120 | Switch case unreachable | Reorder: specific cases before general | [switch](../language/pattern-matching.md#switch-statements-and-expressions) |
| CS8510 | Switch expression arm unreachable | Reorder or delete the arm | [switch](../language/pattern-matching.md#switch-statements-and-expressions) |
| CS8518, CS8519 | Expression can never match the pattern | Check types and constants for a logic error | [precedence](../language/pattern-matching.md#ordering-and-precedence-pitfalls) |
| CS8520, CS8793, CS8794 | Expression always matches the pattern | Remove the redundant test | [precedence](../language/pattern-matching.md#ordering-and-precedence-pitfalls) |
| CS9336 | Pattern is redundant (often `not` and `or` precedence) | `is not (null or 42)` instead of `is not null or 42` | [precedence](../language/pattern-matching.md#ordering-and-precedence-pitfalls) |
| CS9337 | Pattern too complex to analyze for redundancy | Split into simpler patterns | [precedence](../language/pattern-matching.md#ordering-and-precedence-pitfalls) |
| CS8116 | Nullable type used in a pattern | Use the underlying type | [type patterns](../language/pattern-matching.md#type-declaration-and-constant-patterns) |
| CS8121 | Pattern type incompatible with the expression type | Pick a convertible type | [type patterns](../language/pattern-matching.md#type-declaration-and-constant-patterns) |
| CS8505 | `default` literal as a pattern | Use a literal or `_` | [pattern catalog](../language/pattern-matching.md#pattern-catalog) |
| CS8506 | No best type for the switch expression | Declare the target type or cast an arm | [switch](../language/pattern-matching.md#switch-statements-and-expressions) |
| CS8523 | Bare `_` as a `case` label | `case var _:` | [switch](../language/pattern-matching.md#switch-statements-and-expressions) |
| CS8780 | Variable declared inside `not` or `or` | Declare it outside the combinator | [logical patterns](../language/pattern-matching.md#relational-and-logical-patterns) |
| CS8979, CS8985 | List pattern on a type without `Length` or `Count` and an indexer | Use a countable, indexable type | [list patterns](../language/pattern-matching.md#list-and-slice-patterns) |
| CS9013 | String `null` constant as a pattern for a span | Use an empty string | [list patterns](../language/pattern-matching.md#list-and-slice-patterns) |
| CS9060 | Numeric constant or relational pattern on a generic-math type | Narrow to a concrete numeric type first | [generics](../language/generics.md#static-abstract-members-and-generic-math) |
| CS9134 | Switch expression arm starts with `case` | Remove `case`; use `pattern => value` | [switch](../language/pattern-matching.md#switch-statements-and-expressions) |
| CS9344, CS9345 | `==` or `!=` inside a pattern | Constant pattern for equality; `not` for inequality | [relational](../language/pattern-matching.md#relational-and-logical-patterns) |
| CS9372 | Pattern cannot handle a union value | Match the case types of the union | [unions](../language/unions-and-closed-hierarchies.md#union-patterns-null-and-exhaustiveness) |

## Properties, required members and records

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS9035 | `required` member not set in the initializer or attribute constructor | Assign it in `new T { ... }`, or mark a constructor `[SetsRequiredMembers]` and set it there | [required](../language/nullability.md#required-members-and-initialization) |
| CS9036 | Required member set through a nested or collection initializer | Assign the member directly | [members](../language/members-and-properties.md#properties) |
| CS9034 | Required member is not settable | Give it a `set` or `init` accessor | [members](../language/members-and-properties.md#properties) |
| CS9032 | Required member (or its setter) less visible than the type | Raise the member's accessibility | [members](../language/members-and-properties.md#properties) |
| CS9033 | Manual use of `RequiredMemberAttribute` | Use the `required` keyword | [members](../language/members-and-properties.md#properties) |
| CS9030, CS9031 | Override or hide of a required member without `required` | Keep `required` on overrides; do not hide | [members](../language/members-and-properties.md#properties) |
| CS9038, CS9039 | `[SetsRequiredMembers]` missing on a constructor or its chained constructor | Add it where the constructor assigns every required member | [members](../language/members-and-properties.md#constructors) |
| CS9040 | Type with required members used for a `new()` constraint | Drop the constraint or the `required` modifier | [generics](../language/generics.md#constraints) |
| CS9258 | `field` binds to the backing field where a member named `field` used to bind (warning) | `@field`, `this.field`, or rename | [field keyword](../language/members-and-properties.md#the-field-keyword) |
| CS9272 | Local, or parameter of a nested function, named `field` inside an accessor: an error (compiler breaking-change page, VS 17.14) | Rename, or write `@field` | [field keyword](../language/members-and-properties.md#the-field-keyword) |
| CS9273 | `field` is a keyword inside the accessor in this language version; listed on the property-errors page as a warning with the same fix (the two ids are separate, not one id documented twice) | Rename or `@field` | [field keyword](../language/members-and-properties.md#the-field-keyword) |
| CS9264 | Non-nullable field-backed property may leave the constructor null | `required`, an initializer, or make it nullable | [field keyword](../language/members-and-properties.md#the-field-keyword) |
| CS9266 | One accessor uses `field`, the other uses a separate field | Use `field` in both or neither | [field keyword](../language/members-and-properties.md#the-field-keyword) |
| CS9263 | Initializer on both parts of a partial property | Keep it on one part | [partial members](../language/members-and-properties.md#partial-members) |
| CS8050 | Initializer on a property that is neither auto nor field-backed | Use an auto-property or `field`, or assign in the constructor | [properties](../language/members-and-properties.md#properties) |
| CS8852 | Init-only property assigned outside initializer or constructor | Assign during construction, or use `set` | [init](../language/members-and-properties.md#properties) |
| CS0200 | Assignment to a get-only property | Add `set` or `init`, or assign in the constructor | [properties](../language/members-and-properties.md#properties) |
| CS8908 | Record or record struct with a pointer member | Remove the pointer member | [records](../language/types-and-records.md#records) |
| CS8912 | Record inherits a sealed `ToString` (needs C# 10) | Use C# 10 or later | [records](../language/types-and-records.md#records) |

## XML documentation

Required tags and style: [../style/code-quality.md](../style/code-quality.md#xml-documentation).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS1591 | Missing XML comment for a publicly visible type or member (level 4; appears when a documentation file is generated) | Document the member; for generated or intentionally undocumented code use a narrow `#pragma warning disable CS1591` | [XML docs](../style/code-quality.md#xml-documentation) |
| CS1573 | Parameter has no matching `param` tag while other parameters do (†) | Add the missing `<param>` | [XML docs](../style/code-quality.md#xml-documentation) |
| CS1572 | `param` tag names a parameter that does not exist (†) | Fix or remove the tag | [XML docs](../style/code-quality.md#xml-documentation) |

† Long-standing compiler ids; match the id, not the message text.

## Ref safety and spans

Concepts: [../language/memory-ref-and-unsafe.md](../language/memory-ref-and-unsafe.md).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS8352 | A span or ref struct would outlive the storage it refers to (typically a `stackalloc` or local) | Widen the storage's scope, or heap-allocate | [spans](../language/memory-ref-and-unsafe.md#spans-and-implicit-span-conversions) |
| CS8353 | `stackalloc` span result may be exposed outside the method | Keep it local; never return or store it | [stackalloc](../language/memory-ref-and-unsafe.md#stackalloc) |
| CS8346 | `stackalloc` expression cannot convert to the target type | Target `Span<T>`, `ReadOnlySpan<T>`, or a pointer local declaration | [stackalloc](../language/memory-ref-and-unsafe.md#stackalloc) |
| CS8166, CS8167, CS8168, CS8169 | Returning a parameter, local or member by `ref` when it is not a `ref` | Declare `ref` parameters or `ref` locals | [ref returns](../language/memory-ref-and-unsafe.md#ref-locals-and-ref-returns) |
| CS9075, CS9076 | Returning a `scoped` parameter or its member by reference | Do not mark it `scoped`, or do not return it | [scoped](../language/memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |
| CS9077, CS9078 | Returning a `ref` parameter through another `ref` parameter | Use a direct `return ref` | [ref returns](../language/memory-ref-and-unsafe.md#ref-locals-and-ref-returns) |
| CS8345 | Ref-like type used as a field outside a `ref struct` | Make the containing type a `ref struct` | [ref struct](../language/memory-ref-and-unsafe.md#ref-struct) |
| CS8348, CS8349 | Value could expose referenced variables outside their scope | Narrow the use, or add `scoped` to a parameter that does not escape | [scoped](../language/memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |
| CS8350 | Argument combination could expose a variable through another argument or the receiver | Use arguments with compatible lifetimes, or `scoped` | [scoped](../language/memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |
| CS8351, CS9086 | `ref` conditional branches have incompatible scopes | Make both branches the same scope | [ref locals](../language/memory-ref-and-unsafe.md#ref-locals-and-ref-returns) |
| CS8374, CS9085 | `ref` assignment where the source has a narrower scope | Use a source that lives as long as the destination | [ref locals](../language/memory-ref-and-unsafe.md#ref-locals-and-ref-returns) |
| CS9079, CS9093 | Source can only escape through `return` | Do not ref-assign it to something stored elsewhere | [ref locals](../language/memory-ref-and-unsafe.md#ref-locals-and-ref-returns) |
| CS9096, CS9097 | Ref assignment with a wider value escape scope | Ensure the source's value scope is not wider | [ref locals](../language/memory-ref-and-unsafe.md#ref-locals-and-ref-returns) |
| CS9080, CS9081 | Use may expose variables or a `stackalloc` result (warnings) | Keep the value inside its declaration scope | [stackalloc](../language/memory-ref-and-unsafe.md#stackalloc) |
| CS9084 | Struct member returns `this` or an instance member by reference (warning) | Return by value, or use `[UnscopedRef]` knowingly | [ref fields](../language/memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |
| CS0518 | `InAttribute` missing; needed for synthesized `ref readonly` delegates and local functions (C# 15 compiler) | Reference an assembly that defines it | [deprecations](../deprecations.md#c-language-breaking-changes-that-change-generated-code) |

## Collection expressions and initializers

Concepts: [../language/collections-tuples-ranges.md](../language/collections-tuples-ranges.md#collection-expressions).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS9176 | No target type for the collection expression | Declare the target type (`List<int> x = [..]`) | [collection expressions](../language/collections-tuples-ranges.md#collection-expressions) |
| CS9174 | Target type is not constructible | Use a type with a usable constructor or builder | [builders](../language/collections-tuples-ranges.md#collection-builders) |
| CS9213 | Target has no element type | Use a collection type with an element type | [collection expressions](../language/collections-tuples-ranges.md#collection-expressions) |
| CS9214, CS9215 | Target needs a parameterless constructor and an `Add` taking one argument | Add them, or use a builder | [builders](../language/collections-tuples-ranges.md#collection-builders) |
| CS9203 | Span-typed collection expression may be exposed outside its scope | Use an array, or keep the span local | [collection expressions](../language/collections-tuples-ranges.md#collection-expressions) |
| CS9208, CS9209 | Hidden heap allocation (interface target, or `..` spread) | Create an array explicitly | [collection expressions](../language/collections-tuples-ranges.md#collection-expressions) |
| CS9210 | This `ImmutableArray<T>` version cannot be used with collection expressions | Update the package or runtime | [builders](../language/collections-tuples-ranges.md#collection-builders) |
| CS9212 | Spread over a type that cannot be enumerated | Spread an enumerable value | [collection expressions](../language/collections-tuples-ranges.md#collection-expressions) |
| CS9332 | `..` spread inside a `catch` filter | Move it out of the filter | [collection expressions](../language/collections-tuples-ranges.md#collection-expressions) |
| CS9185, CS9186, CS9187, CS9188 | Invalid `[CollectionBuilder]`: type, method name, signature, or no element type | Fix the builder type, name, or `ReadOnlySpan<T>` signature | [builders](../language/collections-tuples-ranges.md#collection-builders) |
| CS9354 | `with(...)` is not the first element, or is repeated | Put one `with(...)` first | [arguments](../language/collections-tuples-ranges.md#collection-expression-arguments) |
| CS9355 | Target does not support `with(...)` (arrays, spans) | Remove it, or change the target | [arguments](../language/collections-tuples-ranges.md#collection-expression-arguments) |
| CS9356 | `with(...)` argument is `dynamic` | Cast to a concrete type | [arguments](../language/collections-tuples-ranges.md#collection-expression-arguments) |
| CS9357 | Read-only interface target with non-empty `with(...)` | Use an empty `with()` or another target | [arguments](../language/collections-tuples-ranges.md#collection-expression-arguments) |
| CS9359 | No overload takes that many `with(...)` arguments | Match an applicable constructor or builder signature | [arguments](../language/collections-tuples-ranges.md#collection-expression-arguments) |
| CS9358, CS9221 | Element type is a `ref struct` where not allowed | Use a non-ref-like element type | [collection expressions](../language/collections-tuples-ranges.md#collection-expressions) |
| CS1922 | Collection initializer on a type that is not `IEnumerable` | Use an object initializer with property assignments | [initializers](../language/collections-tuples-ranges.md#object-initializers) |
| CS1921, CS1954 | `Add` is not an accessible instance method, or has `ref` or `out` parameters | Provide a conventional `Add` | [initializers](../language/collections-tuples-ranges.md#collection-initializers-and-dictionaries) |
| CS1950 | Ambiguous or invalid `Add` overload for an element | Resolve the overload | [initializers](../language/collections-tuples-ranges.md#collection-initializers-and-dictionaries) |
| CS0826 | No best type for an implicitly typed array | Give an explicit element type, or cast elements | [initializers](../language/collections-tuples-ranges.md#collection-initializers-and-dictionaries) |

## Unions and closed hierarchies

C# 15, SDK 11.0.100, `net11.0`. Concepts: [../language/unions-and-closed-hierarchies.md](../language/unions-and-closed-hierarchies.md).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS9370 | Union declaration has no case types (also what an old field of type `union` parses as) | Add a case type, or `@union` for the old identifier | [unions](../language/unions-and-closed-hierarchies.md#union-types) |
| CS9371 | A case type has no implicit reference or boxing conversion to `object` | Use a type that boxes or is a reference type | [unions](../language/unions-and-closed-hierarchies.md#union-types) |
| CS9373 | Instance field, auto-property or field-like event in a union | Remove it; keep state in the case types | [unions](../language/unions-and-closed-hierarchies.md#union-types) |
| CS9374 | Explicit public single-parameter constructor in a union | Make it `internal` or `private`, or remove it | [unions](../language/unions-and-closed-hierarchies.md#union-types) |
| CS9375 | Union constructor without a `this` initializer to a synthesized or explicit constructor | Chain with `: this(...)` | [unions](../language/unions-and-closed-hierarchies.md#union-types) |
| CS9385, CS9386, CS9387 | Custom union provider missing creation members or a `Value` property, or provider interface used on a `union` declaration | Follow the custom-union shape | [custom unions](../language/unions-and-closed-hierarchies.md#custom-union-types) |
| CS9380 | Type or alias named `closed` | Rename, or `@closed` | [closed](../language/unions-and-closed-hierarchies.md#closed-hierarchies) |
| CS9381 | A closed type is `sealed` or `static` | Remove the modifier | [closed](../language/unions-and-closed-hierarchies.md#closed-hierarchies) |
| CS9382 | Base type is a closed type from another assembly | Derive in the same assembly | [closed](../language/unions-and-closed-hierarchies.md#closed-hierarchies) |
| CS9383 | Subtype type parameter not referenced in the closed base type | Reference every type parameter in the base type | [closed](../language/unions-and-closed-hierarchies.md#closed-hierarchies) |
| CS9384 | `abstract` on a closed type | Remove it; closed types are implicitly abstract | [closed](../language/unions-and-closed-hierarchies.md#closed-hierarchies) |

## Keyword and parsing breaks

Table of version-by-version breaks: [../deprecations.md](../deprecations.md#c-language-breaking-changes-that-change-generated-code).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CS9380, CS9370, CS1519 | `closed` or `union` used as a type name in C# 15 | Escape with `@` | [deprecations](../deprecations.md#c-language-breaking-changes-that-change-generated-code) |
| CS7083 | Interface-typed left operand of `&&` or `||` with a `dynamic` right operand | Cast the left side to a class type or `dynamic` | [deprecations](../deprecations.md#c-language-breaking-changes-that-change-generated-code) |
| CS8170 | Struct member returns `this` by reference under older ref-safety rules | Move to C# 11 and net7.0 or later and use `[UnscopedRef]` | [ref fields](../language/memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |

## Suppressing compiler warnings

- Narrow scope first: `#pragma warning disable CS1591` with a matching `restore`, or `[SuppressMessage]` on one member.
- Project-wide: `<NoWarn>$(NoWarn);CS1591</NoWarn>`; the `CS` prefix is optional.
- Raise selected warnings to errors with `WarningsAsErrors`, or keep them as warnings under `TreatWarningsAsErrors` with `WarningsNotAsErrors`.
- Never suppress nullable (CS86xx), async (CS1998, CS4014) or exhaustiveness (CS8509, CS8524) warnings to get a clean build; fix the cause.
- Suppression policy for analyzers and when it is acceptable: [analyzers-ca-ide.md](analyzers-ca-ide.md#suppression).

## Sources

- [Compiler messages (index)](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/)
- [Nullable reference type warnings](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/nullable-warnings)
- [Resolve errors related to language version and features](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/feature-version-errors)
- [Resolve pattern matching errors and warnings](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/pattern-matching-warnings)
- [Resolve errors and warnings that involve async, await and the Task-asynchronous protocol](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/async-await-errors)
- [Compiler Errors on property declarations](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/property-declaration-errors)
- [Errors and warnings related to ref safety](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/ref-safety-errors)
- [Errors and warnings related to array, collection and stack allocation expressions](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/array-declaration-errors)
- [Errors and warnings related to union type and closed hierarchy declarations](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/union-declaration-errors)
- [Compiler Warning (level 1) CS0612](https://learn.microsoft.com/en-us/dotnet/csharp/misc/cs0612)
- [Compiler Warning (level 2) CS0618](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/cs0618)
- [Compiler Warning (level 3) CS0168](https://learn.microsoft.com/en-us/dotnet/csharp/misc/cs0168)
- [Compiler Warning (level 4) CS0649](https://learn.microsoft.com/en-us/dotnet/csharp/misc/cs0649)
- [Compiler Warning (level 4) CS1591](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/cs1591)
- [Compiler Warning (level 1) CS4014](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/cs4014)
- [Compiler Error CS8352](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/cs8352)
- [Roslyn C# compiler messages source (CS8785, CS8795, CS9057, CS9248, CS9275)](https://github.com/dotnet/roslyn/blob/main/src/Compilers/CSharp/Portable/CSharpResources.resx)
- [C# compiler options: errors and warnings](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-options/errors-warnings)
- [C# compiler breaking changes since C# 13](https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/breaking-changes/compiler%20breaking%20changes%20-%20dotnet%2010)
- [C# compiler breaking changes since C# 14](https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/breaking-changes/compiler%20breaking%20changes%20-%20dotnet%2011)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
