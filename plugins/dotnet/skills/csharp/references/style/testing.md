# C# Testing

Unit-test conventions: xUnit, Arrange/Act/Assert, NSubstitute test doubles, naming, layout and what to cover.

Applies to: C# 12+ / .NET 8+ with xUnit and NSubstitute. These are defaults; a project's own test conventions win.

## Contents

- [Defaults at a glance](#defaults-at-a-glance)
- [Project and file layout](#project-and-file-layout)
- [Test class shape](#test-class-shape)
- [Arrange, Act, Assert](#arrange-act-assert)
- [Naming](#naming)
- [One behaviour per test](#one-behaviour-per-test)
- [Theories and test data](#theories-and-test-data)
- [Test doubles with NSubstitute](#test-doubles-with-nsubstitute)
- [Assertions](#assertions)
- [Async tests and cancellation](#async-tests-and-cancellation)
- [Determinism](#determinism)
- [What to cover](#what-to-cover)
- [Categories and running tests](#categories-and-running-tests)
- [Sources](#sources)

## Defaults at a glance

| Topic | Default |
|---|---|
| Framework | xUnit (`[Fact]`, `[Theory]`) |
| Structure | Arrange / Act / Assert (AAA) |
| Test doubles | NSubstitute (`Substitute.For<T>()`) |
| Layout | test projects mirror the source hierarchy, one test class per type under test |
| Coverage | all critical domain business logic has unit tests |
| Style | the same editorconfig as production code: explicit types, braces, `sealed` classes |

## Project and file layout

Mirror the source tree one to one under a separate `test` root. A test project takes the source project's name with a
`.Tests` suffix, and a test class takes the type's name with a `Tests` suffix.

```text
src/
    Orders/
        Orders.csproj
        OrderService.cs
        Models/
            Order.cs
test/
    Orders/
        Orders.Tests.csproj
        OrderServiceTests.cs
        Models/
            OrderTests.cs
```

- The test namespace follows the folder, like production code (`dotnet_style_namespace_match_folder`).
- A test project references the project under test and nothing it does not need. A unit-test project never references
  an application host.
- Test projects are not packable and not published. Keep package versions in the central package file the solution
  already uses, not in the test `.csproj`.
- Reach internals through `InternalsVisibleTo` granted to the matching test project only, not through `public`.

## Test class shape

```csharp
namespace Contoso.Shop.Orders;

public sealed class OrderServiceTests
{
    private readonly IOrderRepository _repository = Substitute.For<IOrderRepository>();
    private readonly OrderService _sut;

    public OrderServiceTests()
    {
        _sut = new OrderService(_repository);
    }

    [Fact]
    public async Task GetOrderAsync_KnownId_ReturnsOrder()
    {
        // Arrange
        Order expected = new() { Id = "o-1", Name = "First order" };
        _repository.FindAsync("o-1", Arg.Any<CancellationToken>()).Returns(expected);

        // Act
        Order? actual = await _sut.GetOrderAsync("o-1", TestContext.Current.CancellationToken);

        // Assert
        Assert.Same(expected, actual);
    }
}
```

- xUnit creates a new instance of the class for every test, so fields and the constructor give each test fresh
  state. Do not share mutable state between tests.
- Name the object under test `_sut` (system under test) or the type's camelCase name; be consistent in a project.
- Need async setup or teardown? Implement `IAsyncLifetime`. Need an expensive shared resource? Use
  `IClassFixture<T>` (one per class) or a collection fixture (one per group of classes).
- Test classes are `sealed`, public, and have a parameterless constructor (unless injecting a fixture).

## Arrange, Act, Assert

- **Arrange**: build the input, the substitutes and the object under test.
- **Act**: one call to the behaviour under test, assigned to a typed local.
- **Assert**: verify the outcome.
- Separate the three phases with a blank line, or with `// Arrange`, `// Act`, `// Assert` comments when a test is
  longer than a few lines. Keep the same style across a file.
- No logic in a test: no `if`, `for`, `switch`, no try/catch. A test that needs a branch is two tests.
- When an exception is expected, Act and Assert merge into one `Assert.Throws...` expression.

## Naming

A test name states the behaviour under test; no single format is mandated. The default is `Method_Scenario_Expected`:

| Part | Content | Example |
|---|---|---|
| Method | the member under test (keep its `Async` suffix) | `GetOrderAsync` |
| Scenario | the input or state | `UnknownId`, `BlankId`, `AfterDispose` |
| Expected | the observable result | `ReturnsNull`, `ThrowsArgumentException`, `CallsRepositoryOnce` |

```text
GetOrderAsync_UnknownId_ReturnsNull
GetOrderAsync_BlankId_ThrowsArgumentException
Dispose_CalledTwice_DoesNotThrow
Add_DuplicateKey_ThrowsInvalidOperationException
```

- Test methods that return `Task` do not get an extra `Async` suffix.
- The name states a behaviour, not an implementation (`ReturnsNull`, not `CallsFindThenChecksNull`).
- Keep the member name as the prefix of every method. Split a test class into one class per member only when it
  grows unwieldy.

## One behaviour per test

- A test fails for exactly one reason. Several asserts are fine when they describe one outcome (a returned object's
  fields); they are not fine when they check unrelated behaviours.
- Vary input with a `[Theory]`, not with a loop or copy-pasted tests.
- Test the public contract, not private methods. If a private method seems to need its own test, the logic belongs
  in its own type.
- Do not assert on incidental details (log text, call order) unless that is the behaviour.

## Theories and test data

```csharp
[Theory]
[InlineData(null)]
[InlineData("")]
[InlineData("   ")]
public async Task GetOrderAsync_BlankId_ThrowsArgumentException(string? orderId)
{
    // Act and assert
    await Assert.ThrowsAnyAsync<ArgumentException>(
        () => _sut.GetOrderAsync(orderId!, TestContext.Current.CancellationToken));
}
```

- `[InlineData]` for a few constants; `[MemberData]` or `[ClassData]` for computed or larger sets; give each case a
  readable display name when the values are not self-explanatory.
- Build test data with object initializers on `required`/`init` DTOs so each test shows the values it depends on.
  Use a small builder or factory method when many tests need the same valid object.
- Keep data minimal and specific. A test should show why its values matter.

## Test doubles with NSubstitute

| Need | NSubstitute |
|---|---|
| Create a double | `IOrderRepository repository = Substitute.For<IOrderRepository>();` |
| Stub a return value | `repository.FindAsync("o-1", Arg.Any<CancellationToken>()).Returns(order);` |
| Stub an async result | `.Returns(order)` on a `Task<T>` or `ValueTask<T>` member |
| Stub a failure | `.Throws(new InvalidOperationException())`, `.ThrowsAsync(...)` (namespace `NSubstitute.ExceptionExtensions`) |
| Match arguments | `Arg.Any<T>()`, `Arg.Is<T>(x => x.Id == "o-1")` |
| Verify a call | `await repository.Received(1).SaveAsync(order, Arg.Any<CancellationToken>());` |
| Verify no call | `await repository.DidNotReceive().SaveAsync(Arg.Any<Order>(), Arg.Any<CancellationToken>());` |
| Capture a callback | `.Returns(call => ...)` or `.When(x => x.Run()).Do(...)` |

- Substitute at boundaries: I/O, network, clock, randomness, other bounded contexts. Use a real object for pure logic.
- Substitute interfaces (or virtual members). Do not substitute sealed types, DTOs or value objects; construct them.
- Do not substitute a type you do not own (`HttpClient`, a vendor SDK client). Wrap it in a small interface you own,
  or fake the handler (`HttpMessageHandler`).
- Prefer a hand-written in-memory fake over a substitute when a collaborator is used in many tests or holds state.
- Verify only what matters to the behaviour (`Received` on a side effect such as "saved once"). Do not verify calls
  that merely supply input; the result already proves they happened.
- Match the cancellation token with `Arg.Any<CancellationToken>()` unless the test is about token propagation, then
  pass a specific token and verify it.

## Assertions

| Assertion | Use |
|---|---|
| `Assert.Equal(expected, actual)` | values; expected first, actual second |
| `Assert.Same(expected, actual)` | reference identity |
| `Assert.Null(x)` / `Assert.NotNull(x)` | nullability; `NotNull` also flows the nullable state |
| `Assert.True(cond)` / `Assert.False(cond)` | only when no more specific assert exists |
| `Assert.Single(items)`, `Assert.Empty(items)`, `Assert.Contains(x, items)` | collections |
| `Assert.Collection(items, first => ..., second => ...)` | element-by-element checks |
| `Assert.Throws<T>(...)` / `Assert.ThrowsAsync<T>(...)` | exact exception type |
| `Assert.ThrowsAny<T>(...)` / `Assert.ThrowsAnyAsync<T>(...)` | the type or a derived type |

- `ArgumentException.ThrowIfNullOrWhiteSpace` throws `ArgumentNullException` for `null` and `ArgumentException` for
  empty or white space; assert `ThrowsAnyAsync<ArgumentException>` to cover both.
- Check the parameter name when it matters: `Assert.Equal("orderId", ex.ParamName)`.
- Use floating-point comparison with a precision argument. Use `TimeProvider` rather than comparing against `DateTime.Now`.
- Add a third-party assertion library only if the project already uses one.
- A "does not happen" assertion (no second message, no retry within a window) can pass wrongly on a slow machine but
  never fail wrongly. Name the window in the test (`Publish_Duplicate_NotDeliveredWithinOneSecond`), and prefer a fake
  clock or an explicit completion signal that makes it a positive assertion.

## Async tests and cancellation

- Test methods return `Task` (or `ValueTask`), never `async void`.
- Never block on a task (`.Result`, `.Wait()`) in a test.
- Do not add `ConfigureAwait(false)` in test methods; xUnit's analyzer (xUnit1030) flags it. If CA2007 is on in test
  projects, prefer turning it off there in `.editorconfig`; if it stays on, `ConfigureAwait(true)` satisfies both.
- xUnit v3: pass `TestContext.Current.CancellationToken` to every call that accepts a token (analyzer xUnit1051), so
  the run can cancel a hanging test. On xUnit v2 use `CancellationToken.None`.
- Test cancellation explicitly: pass a pre-cancelled token and assert `OperationCanceledException`.

## Determinism

- No real clock: inject `TimeProvider` and use `FakeTimeProvider` (package `Microsoft.Extensions.TimeProvider.Testing`).
- No `Random` without a seed, no `Guid.NewGuid()` in an assertion, no dependency on culture or time zone: set
  `CultureInfo` explicitly or use the invariant culture.
- No network, no machine-specific files, no sleeping (`Task.Delay`) to wait for another thread.
- Waits: when the code under test can raise a signal (an event, a `TaskCompletionSource`, a metric or log collector),
  await it with `WaitAsync(timeout)`; when the observed thing is external (a container, a file, remote state), poll
  with a deadline and fail with the last observation. Use a fake time provider for timers. Never a bare sleep.
- Tests do not depend on order and do not leave state behind. Use temporary directories and delete them in
  `Dispose`.

## What to cover

- All critical domain business logic: branches, boundaries, invalid input and failure paths.
- Guard clauses on public APIs: `null`, empty and white-space strings, out-of-range numbers.
- Disposal: calling `Dispose` twice is safe and a disposed object throws `ObjectDisposedException`.
- Cancellation and error propagation in async code.
- Skip: private members, auto-properties, framework behaviour, and generated code.
- A bug fix starts with a test that reproduces the bug and fails.
- Pin a public extension point (an interface, options type or enum that other packages implement or consume) so any change
  is deliberate: PublicApiAnalyzers (`PublicAPI.Shipped.txt`), package validation, or an API snapshot test.
- A seam with several implementations (stores, transports, clocks) is specified once as a framework-neutral scenario
  set in its own project; each implementation's test project consumes it by `ProjectReference`, never by linking
  source files (`<Compile Include="..\..\Shared\*.cs" />`), which compiles the scenarios into every assembly under
  different settings.
- Test an extension scenario (a consumer implementing your interfaces, registering through your `Add{Feature}` method)
  from a project that has no `InternalsVisibleTo` grant, so it sees only what a real consumer sees.

## Categories and running tests

- Tag tests that need Docker, a database or the network with a trait, for example
  `[Trait("Category", "Integration")]`, so the default unit run stays fast and offline.
- Tests that need a privileged container (`--privileged`, host networking, devices) get their own trait (for example
  `Category=Privileged`), so the integration tier stays runnable on engines and runners that do not grant those
  rights, and the privileged tier is selected on purpose.
- Run a subset with the framework's filter. xUnit v3 on Microsoft.Testing.Platform uses trait switches:
  `dotnet test --filter-not-trait "Category=Integration"` (and `--filter-trait "Category=Integration"` to select them).
  xUnit v2 on VSTest, MSTest and NUnit use `--filter "Category!=Integration"` instead. Setup and CI wiring:
  [testing-recipes.md](../testing-recipes.md#a-xunit-v3-test-project-on-microsofttestingplatform). Running tests is the
  user's call (or the msbuild skill's, if installed); this skill does not run them.

## Sources

- [Unit testing best practices for .NET](https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-best-practices)
- [xUnit.net (documentation, fixtures, getting started)](https://xunit.net/)
- [xUnit analyzers rules](https://xunit.net/xunit.analyzers/rules/)
- [NSubstitute documentation](https://nsubstitute.github.io/help/getting-started/)
- [FakeTimeProvider](https://learn.microsoft.com/en-us/dotnet/api/microsoft.extensions.time.testing.faketimeprovider)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
