# JSON Serialization

`System.Text.Json`: serializer options, source generation, polymorphism, contracts, DOM and reader/writer APIs, streaming, schema export and version additions.
Applies to: .NET 5–11

## Contents

- [Basics and options](#basics-and-options)
- [Source generation](#source-generation)
- [Attributes](#attributes)
- [Polymorphism](#polymorphism)
- [Contract customization](#contract-customization)
- [Required members and nullability](#required-members-and-nullability)
- [Strict mode and untrusted input](#strict-mode-and-untrusted-input)
- [JsonNode, JsonDocument, Utf8JsonReader and Utf8JsonWriter](#jsonnode-jsondocument-utf8jsonreader-and-utf8jsonwriter)
- [Streaming](#streaming)
- [Schema export](#schema-export)
- [Version additions](#version-additions)
- [XML serialization and BinaryFormatter](#xml-serialization-and-binaryformatter)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Basics and options

```csharp
public sealed record OrderDto(int Id, string Customer, decimal Total);

string json = JsonSerializer.Serialize(new OrderDto(1, "Ada", 9.5m), JsonSerializerOptions.Web);
OrderDto? order = JsonSerializer.Deserialize<OrderDto>(json, JsonSerializerOptions.Web);
```

| Option | Default | Notes |
|---|---|---|
| `PropertyNamingPolicy` | none (PascalCase as declared) | `JsonNamingPolicy.CamelCase`; `SnakeCaseLower`/`KebabCaseLower` and upper variants `.NET 8`; `PascalCase` `.NET 11` |
| `PropertyNameCaseInsensitive` | `false` | `true` in the Web defaults |
| `DefaultIgnoreCondition` | `Never` | `WhenWritingNull` skips nulls, `WhenWritingDefault` skips defaults |
| `WriteIndented` | `false` | `.NET 9`: `IndentCharacter`, `IndentSize` |
| `NumberHandling` | strict | Web defaults allow numbers as strings |
| `UnmappedMemberHandling` | `Skip` | `Disallow` throws on unknown properties (`.NET 8`) |
| `IncludeFields` | `false` | Public fields are ignored unless enabled |
| `MaxDepth` | 64 | Raise only deliberately |
| `ReferenceHandler` | none | `IgnoreCycles` (`.NET 6`) or `Preserve` |
| `ReadCommentHandling`, `AllowTrailingCommas` | off | Opt-in leniency |

- `JsonSerializerOptions.Web` (`.NET 9`) is a shared read-only instance with the ASP.NET Core defaults (camelCase, case-insensitive reads, numbers from strings). Equivalent constructor: `new JsonSerializerOptions(JsonSerializerDefaults.Web)`.
- **Cache and reuse options** (`static readonly` field or DI singleton). Every new instance rebuilds converter and metadata caches; creating options per call is a well-known performance pitfall.
- Options become immutable after first use; changing them afterwards throws `InvalidOperationException`. `options.MakeReadOnly()` (`.NET 8`) freezes them early.
- The default encoder escapes HTML-sensitive and non-ASCII characters; do not relax `Encoder` for output embedded in HTML.
- `DateTime`/`DateTimeOffset` use ISO 8601; `Guid` uses the `D` format; enums serialize as numbers unless `JsonStringEnumConverter` is applied.
- `object`-typed properties deserialize to `JsonElement`, not CLR primitives; there is no `dynamic` support.
- Serialization works with `Stream`, `string`, `ReadOnlySpan<byte>`; prefer UTF-8 overloads (`SerializeToUtf8Bytes`, `Deserialize(ReadOnlySpan<byte>)`) over strings.

## Source generation

Compile-time metadata: no reflection, faster startup, trim and Native AOT safe. **Required for Native AOT and trimming**: [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).

```csharp
[JsonSourceGenerationOptions(JsonSerializerDefaults.Web, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(OrderDto))]
[JsonSerializable(typeof(List<OrderDto>))]
internal partial class AppJsonContext : JsonSerializerContext
{
}

string json = JsonSerializer.Serialize(order, AppJsonContext.Default.OrderDto);
OrderDto? back = JsonSerializer.Deserialize(json, AppJsonContext.Default.OrderDto);
```

- Register **every** serialized root type and each generic instantiation with `[JsonSerializable]`; nested property types are discovered automatically.
- Pass `JsonTypeInfo<T>` (`Context.Default.Type`) or the context to every call. A call without it falls back to reflection, which throws under AOT or when reflection is disabled.
- Disable the reflection fallback to catch misses early: `<JsonSerializerIsReflectionEnabledByDefault>false</JsonSerializerIsReflectionEnabledByDefault>` (set automatically by `PublishAot`).
- Combine contexts: `options.TypeInfoResolver = JsonTypeInfoResolver.Combine(A.Default, B.Default)`; ASP.NET Core: `options.SerializerOptions.TypeInfoResolverChain.Insert(0, AppJsonContext.Default)` ([../aspnetcore/minimal-apis.md](../aspnetcore/minimal-apis.md)).
- `[JsonSourceGenerationOptions]` accepts most options, including `ReferenceHandler` (`.NET 10`, for example `JsonKnownReferenceHandler.Preserve`) so cycles no longer throw.
- Generator diagnostics are `SYSLIB10xx`; fix partial/nesting errors rather than suppressing them.

## Attributes

| Attribute | Use |
|---|---|
| `[JsonPropertyName("x")]` | Explicit name; wins over any naming policy |
| `[JsonIgnore(Condition = ...)]` | Skip a member; `.NET 11` allows a type-level default (not `Always`) |
| `[JsonInclude]` | Include a non-public getter/setter or a field; `.NET 11` source generation also accepts private, internal and protected members |
| `[JsonConstructor]` | Pick the deserialization constructor |
| `[JsonExtensionData]` | Capture unmapped properties (`Dictionary<string, JsonElement>` or `JsonObject`) |
| `[JsonPropertyOrder(n)]` | Control write order |
| `[JsonNumberHandling]` | Per-member number-from-string rules |
| `[JsonConverter(typeof(...))]` | Custom converter for a type or member |
| `[JsonStringEnumMemberName("x")]` | Custom enum member name when serialized as string (`.NET 9`) |
| `[JsonNamingPolicy]` | Per-type or member naming policy (`.NET 11`) |

- AOT-safe enum strings: `[JsonConverter(typeof(JsonStringEnumConverter<Status>))]` (generic converter, `.NET 8`), not the non-generic one.
- Records with a primary constructor deserialize through that constructor automatically.
- Custom converters derive from `JsonConverter<T>` (override `Read`/`Write` on `ref Utf8JsonReader`/`Utf8JsonWriter`) or `JsonConverterFactory` for open generics. `.NET 11` allows `[JsonConverter(typeof(OptionConverter<>))]` with an open generic converter on a generic type.

## Polymorphism

`.NET 7` attribute-based; works with source generation.

```csharp
[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(Circle), "circle")]
[JsonDerivedType(typeof(Square), "square")]
public abstract record Shape;

public sealed record Circle(double Radius) : Shape;
public sealed record Square(double Side) : Shape;

string json = JsonSerializer.Serialize<Shape>(new Circle(2));   // {"kind":"circle","Radius":2}
```

- Serialize with the **base type** as the static type (`Serialize<Shape>`); serializing a derived instance as its own type writes no discriminator.
- The discriminator should be first in the payload; `AllowOutOfOrderMetadataProperties` (`.NET 9`) relaxes that for untrusted or foreign producers at some buffering cost.
- Unknown discriminator: `UnknownDerivedTypeHandling` (`FailSerialization`, `FallBackToBaseType`, `FallBackToNearestAncestor`) and `IgnoreUnrecognizedTypeDiscriminators`.
- Only registered derived types are accepted; never use `object` as a polymorphic root for untrusted input.
- `.NET 11`: closed-hierarchy inference via `[JsonPolymorphic(InferClosedTypePolymorphism = true)]`, open generic derived types `[JsonDerivedType(typeof(Derived<>), "d")]`, and union types: a C# union serializes as its active case with no wrapper or discriminator, and deserialization picks the case by token kind (`[JsonUnion]` with a classifier for object cases). F# discriminated union support is reflection-only. Union language semantics: [../language/unions-and-closed-hierarchies.md](../language/unions-and-closed-hierarchies.md).

## Contract customization

`.NET 7` modify the serialization contract at run time without custom converters.

```csharp
DefaultJsonTypeInfoResolver resolver = new();
resolver.Modifiers.Add(static (JsonTypeInfo typeInfo) =>
{
    if (typeInfo.Kind != JsonTypeInfoKind.Object)
    {
        return;
    }

    for (int i = typeInfo.Properties.Count - 1; i >= 0; i--)
    {
        if (typeInfo.Properties[i].Name == "password")
        {
            typeInfo.Properties.RemoveAt(i);
        }
    }
});

JsonSerializerOptions options = new(JsonSerializerDefaults.Web) { TypeInfoResolver = resolver };
```

- Modifiers can change `JsonPropertyInfo` (`ShouldSerialize`, `Order`, `IsRequired`, name), add synthetic properties, set `CreateObject`, and attach converters.
- With source generation, wrap the context: `AppJsonContext.Default.WithAddedModifier(modifier)` (`.NET 8`) or build a resolver chain.
- `JsonSerializerOptions.GetTypeInfo<T>()` and `TryGetTypeInfo<T>(out ...)` return a typed `JsonTypeInfo<T>` without a cast (`.NET 11`).

## Required members and nullability

```csharp
public sealed class Book
{
    public required string Title { get; init; }
    public string? Author { get; init; }
}

JsonSerializerOptions options = new()
{
    RespectNullableAnnotations = true,              // .NET 9: null into non-nullable throws
    RespectRequiredConstructorParameters = true,    // .NET 9: constructor parameters without defaults are required
};
```

- `required` members (`.NET 7`, C# 11) and `[JsonRequired]` make a missing property throw `JsonException`.
- Without `RespectNullableAnnotations`, a `null` JSON value is silently assigned to a non-nullable property; without `RespectRequiredConstructorParameters`, missing non-optional constructor parameters get `default`.
- `.NET 11`: properties omitted from JSON keep their `init` initializer values, and constructors with `in`/`ref readonly` parameters bind by element type.

## Strict mode and untrusted input

```csharp
JsonSerializerOptions strict = JsonSerializerOptions.Strict;   // .NET 10
```

`Strict` (`.NET 10`) sets `UnmappedMemberHandling.Disallow`, `AllowDuplicateProperties = false`, case-sensitive binding, `RespectNullableAnnotations` and `RespectRequiredConstructorParameters`. Output written with the default options deserializes with `Strict`.

- Duplicate properties are otherwise last-wins; `AllowDuplicateProperties = false` (`.NET 10`, also on `JsonDocumentOptions`) throws `JsonException` for objects, dictionaries and `JsonObject`. This blocks parser-differential attacks between services.
- For public endpoints cap payload size at the transport (Kestrel request limits), keep `MaxDepth` low, never deserialize into `object`, avoid `ReferenceHandler.Preserve` on untrusted input, and register derived types explicitly.
- Catch `JsonException` and return a generic error; the message can echo parts of the payload and path.

## JsonNode, JsonDocument, Utf8JsonReader and Utf8JsonWriter

```csharp
JsonNode? root = JsonNode.Parse("""{ "name": "Ada", "tags": ["a", "b"] }""");
string? name = root?["name"]?.GetValue<string>();
root!["age"] = 36;                                  // JsonNode is mutable

using JsonDocument document = JsonDocument.Parse(json);   // read-only, pooled memory: always dispose
JsonElement element = document.RootElement.GetProperty("name");
string value = element.GetString() ?? string.Empty;       // copy out before disposing

ArrayBufferWriter<byte> buffer = new();
using (Utf8JsonWriter writer = new(buffer))
{
    writer.WriteStartObject();
    writer.WriteString("id", "42");
    writer.WriteNumber("count", 3);
    writer.WriteEndObject();
}
```

| Type | Use when |
|---|---|
| `JsonSerializer` + DTOs | Known shape, default choice |
| `JsonNode` (`JsonObject`, `JsonArray`) | Edit or build dynamic JSON; mutable, allocates a tree |
| `JsonDocument`/`JsonElement` | Read-only inspection, low allocation; dispose it, do not keep `JsonElement`s after disposal (`Clone()` to keep) |
| `Utf8JsonReader` | Forward-only, no allocation, `ref struct`; handle partial buffers with `JsonReaderState` |
| `Utf8JsonWriter` | Hand-written output to a `Stream` or `IBufferWriter<byte>`; dispose or `Flush` before reading the buffer |

- `.NET 9`: `JsonObject` supports ordered operations (`IndexOf`, `Insert`, `SetAt`); `JsonReaderOptions.AllowMultipleValues` reads whitespace-separated top-level documents.
- `.NET 10`: `OrderedDictionary<TKey,TValue>` index-returning `TryAdd` speeds up `JsonObject` updates ([collections-and-linq.md](collections-and-linq.md)).
- `.NET 11`: `Utf8JsonWriter.Reset(...)` accepts options plus a `Stream` or `IBufferWriter<byte>` so a writer can be pooled.
- Do not mix `JsonNode` with Native AOT unless the types are registered in the context; `JsonNode` itself is AOT safe.

## Streaming

```csharp
await using FileStream stream = File.OpenRead(path);
await foreach (OrderDto? item in JsonSerializer.DeserializeAsyncEnumerable<OrderDto>(
    stream, AppJsonContext.Default.OrderDto, cancellationToken).ConfigureAwait(false))
{
    if (item is not null)
    {
        await HandleAsync(item, cancellationToken).ConfigureAwait(false);
    }
}

await JsonSerializer.SerializeAsync(destination, items, AppJsonContext.Default.ListOrderDto, cancellationToken)
    .ConfigureAwait(false);
```

- `DeserializeAsyncEnumerable<T>` (`.NET 6`) yields elements of a top-level JSON array as they arrive; do not buffer the whole payload.
- `.NET 10` `JsonSerializer.DeserializeAsync` and `DeserializeAsyncEnumerable` accept a `PipeReader` (counterpart to the existing `PipeWriter` serialization) with no stream adapter ([io-files-compression.md](io-files-compression.md)).
- `.NET 9`: the `DeserializeAsyncEnumerable` overloads with a `topLevelValues` parameter (`true`) read a run of whitespace-separated top-level values (JSON Lines) instead of one root array.
- `.NET 11` JSON Lines output: `JsonSerializer.SerializeAsyncEnumerable(stream or PipeWriter, items, topLevelValues: true)` writes compact values each followed by LF; `topLevelValues: false` (default) writes one JSON array.
- Serialize `IAsyncEnumerable<T>` properties directly; the serializer streams them.
- Always pass the `CancellationToken`; use `ConfigureAwait(false)` in libraries.

## Schema export

`.NET 9` `System.Text.Json.Schema.JsonSchemaExporter` produces a JSON Schema for a CLR type that matches what the serializer reads and writes (OpenAPI, tool-calling contracts).

```csharp
JsonNode schema = JsonSchemaExporter.GetJsonSchemaAsNode(JsonSerializerOptions.Web, typeof(OrderDto));
string text = schema.ToJsonString();
```

- Respects naming policy, `required`, nullability (with `RespectNullableAnnotations`), polymorphism and number handling. `.NET 11` adds built-in converters for `Decimal32/64/128` and `BFloat16` that export schemas.
- Use a trim- and AOT-safe path by passing a source-generated `JsonTypeInfo` when targeting Native AOT.
- OpenAPI document generation in ASP.NET Core: [../aspnetcore/openapi.md](../aspnetcore/openapi.md).

## Version additions

| Release | Additions |
|---|---|
| `.NET 6` | Source generation, `IAsyncEnumerable<T>` streaming, `ReferenceHandler.IgnoreCycles`, `JsonNode` DOM |
| `.NET 7` | `[JsonPolymorphic]`/`[JsonDerivedType]`, contract customization, `required` members, `JsonSerializerOptions.TypeInfoResolver` |
| `.NET 8` | Snake and kebab naming, `JsonUnmappedMemberHandling`, `JsonStringEnumConverter<T>`, `MakeReadOnly`, `JsonSerializerDefaults` on the generator attribute, `TypeInfoResolverChain` |
| `.NET 9` | `JsonSerializerOptions.Web`, `JsonSchemaExporter`, `RespectNullableAnnotations`, `RespectRequiredConstructorParameters`, `IndentCharacter`/`IndentSize`, ordered `JsonObject`, `JsonStringEnumMemberName`, `AllowMultipleValues`, `DeserializeAsyncEnumerable` with `topLevelValues`, `AllowOutOfOrderMetadataProperties` |
| `.NET 10` | `JsonSerializerOptions.Strict`, `AllowDuplicateProperties`, `PipeReader` deserialization, `ReferenceHandler` in source-gen options |
| `.NET 11` | Union types and `JsonUnion`, F# unions (reflection), JSON Lines output, closed-hierarchy inference, open generic derived types and converters, `PascalCase` naming policy, `JsonNamingPolicyAttribute`, type-level `[JsonIgnore]`, `IReadOnlySet<T>` and `IReadOnlyDictionary` extension data, `Utf8JsonWriter.Reset` |

## XML serialization and BinaryFormatter

- `XmlSerializer` (`System.Xml.Serialization`) works on public types with parameterless constructors, uses reflection and runtime code generation, and is not trim or Native AOT friendly; prefer JSON for new wire formats.
- For XML documents use `XDocument`/`XmlReader`; keep DTD processing prohibited (the default on .NET) and do not set an `XmlResolver` for untrusted input.
- `DataContractSerializer` is for existing contracts only.
- **`BinaryFormatter` was removed in `.NET 9`**: the types remain, but every call throws `NotSupportedException` regardless of project type. It is unsafe; migrate to `System.Text.Json`, `XmlSerializer`/`DataContractSerializer`, protobuf or MessagePack. Migration guide: https://learn.microsoft.com/en-us/dotnet/standard/serialization/binaryformatter-migration-guide/

## Pitfalls

| Smell | Fix |
|---|---|
| New `JsonSerializerOptions` per call | Cache one instance |
| Reflection serialization in a Native AOT or trimmed app | Source-generated context, register all types |
| Silent `null` into non-nullable properties | `RespectNullableAnnotations` |
| Missing property becomes `0`/`null` | `required`, `[JsonRequired]`, `RespectRequiredConstructorParameters` |
| Duplicate properties accepted | `AllowDuplicateProperties = false` or `Strict` (`.NET 10`) |
| Derived type serialized as base shape | Serialize with the base static type |
| Using `JsonDocument` after `Dispose` | `Clone()` the element or copy values out first |
| `Deserialize<object>` on untrusted JSON | Use a concrete DTO |
| Deserializing a whole large array into a `List<T>` | `DeserializeAsyncEnumerable<T>` |
| Case or naming mismatch with another service | One shared options instance with an explicit naming policy |

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries
- https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/overview
- https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/source-generation
- https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/polymorphism
- https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/custom-contracts
- https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/extract-schema
- https://learn.microsoft.com/en-us/dotnet/standard/serialization/binaryformatter-migration-guide/

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
