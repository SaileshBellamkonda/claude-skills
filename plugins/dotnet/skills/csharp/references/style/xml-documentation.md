# C# XML Documentation

The default documentation profile: which tags each code element needs, their order and wording, the async and
cancellation boilerplate, what is prohibited, and complete examples.

Applies to: C# 12+ / .NET 8+. This is the skill's default profile and it is strict on purpose. A project's own
documentation standard or `.editorconfig` wins where the two differ.

## Contents

- [Scope and when to write it](#scope-and-when-to-write-it)
- [Required tags by element](#required-tags-by-element)
- [Tag order](#tag-order)
- [Formatting and cross-references](#formatting-and-cross-references)
- [Async and cancellation wording](#async-and-cancellation-wording)
- [Inheritance](#inheritance)
- [Prohibited](#prohibited)
- [Special cases](#special-cases)
- [Examples](#examples)
- [Sources](#sources)

## Scope and when to write it

- Every public and protected type and member carries documentation, extension methods included; no exceptions. With
  `GenerateDocumentationFile` on, a missing comment is warning CS1591.
- Write the comment together with the code, in the same change, never as a later pass.

## Required tags by element

| Element | Required | Recommended |
|---|---|---|
| Type (class, struct, record, interface, enum, delegate) | `<summary>` of 2-3 sentences on purpose and responsibility; `<remarks>` with behaviour, usage and integration notes in `<para>` blocks; `<typeparam>` per type parameter | `<example>`, `<seealso>` |
| Type with a primary constructor | everything above, plus one class-level `<param>` per primary-constructor parameter; `<remarks>` states the dependency-injection or initialization contract | |
| Property | `<summary>` starting "Gets or sets" (settable) or "Gets" (get or init only); `<value>` with the type's meaning and its valid range or constraints | `<remarks>` when it validates, has side effects or loads lazily; `<example>` for complex initialization |
| Constructor | `<summary>` of the initialization; `<param>` per parameter; `<exception>` per thrown exception | `<remarks>` for validation and initialization details |
| Method returning `void` | `<summary>`; `<param>` per parameter, `CancellationToken` included; `<typeparam>` per type parameter; `<exception>` per thrown exception | `<remarks>` for behaviour and cancellation |
| Method with a result | the `void` row, plus `<returns>` | `<remarks>` for return semantics |
| Interface member | as for its kind, but **no** `<exception>`: exceptions belong to implementations | |

`<exception>` covers every exception a member throws on purpose, guard clauses included.

## Tag order

`<summary>`, `<typeparam>`, `<param>`, `<returns>`, `<exception>`, `<value>`, `<remarks>`, `<example>`, `<seealso>`.

## Formatting and cross-references

- Separate logical sections of `<remarks>` with `<para>`.
- Lists: `<list type="bullet">` or `<list type="number">` with `<item>` children (`type="table"` with `<listheader>`,
  `<term>` and `<description>` for tables).
- Code elements: `<see cref="..."/>`, `<paramref name="..."/>`, `<typeparamref name="..."/>`.
- Language keywords: always `<see langword="null"/>`, `<see langword="true"/>` and so on; never `<c>` for a keyword.
  `<c>` is for other inline code, `<code>` for blocks.
- External links: `<see href="https://..."/>`.
- Inside `<code>` and `<example>`, escape `<` as `&lt;` and `&` as `&amp;` (`&gt;` and `&quot;` are optional); the
  comment must stay well-formed XML.
- `<param>` names match the signature exactly, casing included.

## Async and cancellation wording

Use these texts verbatim, so every asynchronous member reads the same:

| Where | Text |
|---|---|
| `CancellationToken` parameter | `A <see cref="CancellationToken"/> to observe while waiting for the task to complete.` |
| `Task` result | `A <see cref="Task"/> representing the asynchronous operation.` |
| `Task<T>` result | `A <see cref="Task{TResult}"/> that returns <description of the result>.` |
| `ValueTask` / `ValueTask<T>` result | the same sentences with `ValueTask` and `ValueTask{TResult}` |
| `<remarks>` of every asynchronous method | `This method is asynchronous and supports cancellation via the <paramref name="cancellationToken"/> parameter.` in its own `<para>` |

Say "asynchronous methods", not "async methods", throughout. The cancellation sentence replaces an
`<exception cref="OperationCanceledException">` entry; do not add both.

## Inheritance

- `<inheritdoc/>` only where a base class or interface documents the member; never on a new type or on a member with
  no documented base.
- Keep `<inheritdoc/>` alone. The compiler writes it to the XML file as is, and documentation tools (Visual Studio, DocFX,
  Sandcastle) differ in how they combine local tags with the inherited ones; when the member needs more, write the full
  comment instead.

## Prohibited

| Never | Instead |
|---|---|
| First person: "I", "we", "you", "our" | impersonal, descriptive text |
| Vague subjects: "This method", "This class", "This property" (the fixed cancellation sentence is the one exception) | name the element, or drop the subject when obvious |
| Colloquialisms, slang, jokes | formal, plain language |
| Placeholder text (`[Description here]`, `TODO`) in finished code | the real description |
| Restating the name ("Gets or sets the Name property" for `Name`) | what the value means: "Gets or sets the display name shown on invoices." |
| Long, jargon-heavy sentences | one idea per sentence |

## Special cases

- **Extension methods:** document the `this` parameter like any other; `<summary>` states the utility and context;
  `<remarks>` shows how consumers call it.
- **Static classes:** `<summary>` and `<remarks>` explain the utility and why the class is static (helpers, factory).
- **Records with positional parameters:** document each positional parameter with a type-level `<param>`.
- **Partial members:** document one declaration. For a partial method or property the compiler keeps the implementing
  declaration's comment and silently drops the defining one's, so a generator that writes a `<summary>` on its half
  replaces the user's. For a partial type every part's comment is concatenated, giving two `<summary>` elements. No
  warning is reported in either case.

## Examples

Property:

```csharp
/// <summary>
/// Gets or sets the customer's email address.
/// </summary>
/// <value>
/// A valid email address, or <see langword="null"/> when none was provided.
/// </value>
/// <remarks>
/// The application layer validates the address before persistence.
/// </remarks>
public string? Email { get; set; }
```

Asynchronous method:

```csharp
/// <summary>
/// Retrieves customer details by unique identifier.
/// </summary>
/// <param name="customerId">The unique identifier of the customer.</param>
/// <param name="cancellationToken">A <see cref="CancellationToken"/> to observe while waiting for the task to complete.</param>
/// <returns>
/// A <see cref="Task{TResult}"/> that returns the <see cref="Customer"/> when found,
/// or <see langword="null"/> when no customer matches.
/// </returns>
/// <exception cref="ArgumentException">
/// Thrown when <paramref name="customerId"/> is empty or white space.
/// </exception>
/// <remarks>
/// <para>
/// This method is asynchronous and supports cancellation via the <paramref name="cancellationToken"/> parameter.
/// </para>
/// <para>
/// Queries the store with a parameterized command and returns a hydrated entity when a match exists.
/// </para>
/// </remarks>
/// <seealso cref="ICustomerRepository"/>
public async Task<Customer?> GetCustomerAsync(string customerId, CancellationToken cancellationToken = default)
```

Class with a primary constructor:

```csharp
/// <summary>
/// Validates the Contoso payment gateway options before the application starts.
/// Rejects incomplete credentials so a misconfigured host fails fast.
/// </summary>
/// <param name="timeProvider">The clock used to check certificate expiry.</param>
/// <remarks>
/// <para>
/// Implements <see cref="IValidateOptions{TOptions}"/>; register it together with <c>ValidateOnStart</c>.
/// </para>
/// <para>
/// Rules:
/// <list type="bullet">
///   <item>The merchant identifier is not empty.</item>
///   <item>The endpoint is an absolute HTTPS URL.</item>
/// </list>
/// </para>
/// </remarks>
/// <example>
/// <code>
/// services.AddOptions&lt;PaymentGatewayOptions&gt;()
///     .BindConfiguration(&quot;PaymentGateway&quot;)
///     .ValidateOnStart();
/// services.AddSingleton&lt;IValidateOptions&lt;PaymentGatewayOptions&gt;, PaymentGatewayOptionsValidator&gt;();
/// </code>
/// </example>
/// <seealso cref="PaymentGatewayOptions"/>
public sealed class PaymentGatewayOptionsValidator(TimeProvider timeProvider)
    : IValidateOptions<PaymentGatewayOptions>
```

Extension method (failures propagate; nothing is caught to return a default):

```csharp
/// <summary>
/// Provides text helpers for <see cref="Stream"/> instances.
/// The class is static because the helpers hold no state.
/// </summary>
public static class StreamTextExtensions
{
    /// <summary>
    /// Reads the rest of a stream as UTF-8 text, leaving the stream open.
    /// </summary>
    /// <param name="stream">The readable stream, read from its current position.</param>
    /// <param name="cancellationToken">A <see cref="CancellationToken"/> to observe while waiting for the task to complete.</param>
    /// <returns>A <see cref="Task{TResult}"/> that returns the text read.</returns>
    /// <exception cref="ArgumentNullException">Thrown when <paramref name="stream"/> is <see langword="null"/>.</exception>
    /// <exception cref="ArgumentException">Thrown when <paramref name="stream"/> is not readable.</exception>
    /// <remarks>
    /// <para>
    /// This method is asynchronous and supports cancellation via the <paramref name="cancellationToken"/> parameter.
    /// </para>
    /// <para>
    /// I/O errors propagate unchanged; the method never returns partial text in place of a failure.
    /// Call it as <c>string body = await stream.ReadAllTextAsync(cancellationToken);</c>.
    /// </para>
    /// </remarks>
    public static async Task<string> ReadAllTextAsync(this Stream stream, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(stream);
        using StreamReader reader = new(stream, Encoding.UTF8, detectEncodingFromByteOrderMarks: true, bufferSize: -1, leaveOpen: true);
        return await reader.ReadToEndAsync(cancellationToken).ConfigureAwait(false);
    }
}
```

Interface member (no `<exception>`):

```csharp
/// <summary>
/// Retrieves a customer by unique identifier.
/// </summary>
/// <param name="customerId">The unique customer identifier.</param>
/// <param name="cancellationToken">A <see cref="CancellationToken"/> to observe while waiting for the task to complete.</param>
/// <returns>
/// A <see cref="Task{TResult}"/> that returns the <see cref="Customer"/> when found,
/// or <see langword="null"/> when no customer matches.
/// </returns>
/// <remarks>
/// <para>
/// This method is asynchronous and supports cancellation via the <paramref name="cancellationToken"/> parameter.
/// </para>
/// </remarks>
Task<Customer?> GetCustomerAsync(string customerId, CancellationToken cancellationToken = default);
```

## Sources

- [XML documentation comments](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/xmldoc/)
- [Recommended XML tags for C# documentation comments](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/xmldoc/recommended-tags)
- [MSBuild properties: GenerateDocumentationFile](https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props#generatedocumentationfile)
- [Partial members (documentation comments)](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/partial-member)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-05.
