# Durable Task Replay-Safe Code

Orchestration code that survives replay: determinism, awaits, the skill defaults that flip inside an orchestrator,
at-least-once activities, serialization and Native AOT, and framework logs. Durable Task is a Microsoft library outside
the BCL; hosting, DI and logging underneath it follow the `runtime/` files.

Applies to: Durable Task .NET SDK (`Microsoft.DurableTask`), Durable Functions .NET isolated worker, and the Durable Task
Framework (`DurableTask.Core` 3.x). In-process Durable Functions (`IDurableOrchestrationContext`) reached end of support
on 2026-11-10; new code uses the isolated worker.

## Contents

- [Replay and determinism](#replay-and-determinism)
- [Awaits in an orchestrator](#awaits-in-an-orchestrator)
- [Skill defaults that flip in orchestrator code](#skill-defaults-that-flip-in-orchestrator-code)
- [Activities run at least once](#activities-run-at-least-once)
- [Serialization and Native AOT](#serialization-and-native-aot)
- [Framework logs](#framework-logs)
- [Sources](#sources)

## Replay and determinism

An orchestrator re-executes from the start each time it wakes (activity result, timer, event) and rebuilds its state
from history; results already recorded are replayed, not re-run. It must decide only from its input and what it awaits
from the context.

| Never in orchestrator code | Use instead |
|---|---|
| `DateTime.UtcNow`, `DateTime.Now`, `Stopwatch` | `context.CurrentUtcDateTime` |
| `Guid.NewGuid()` | `context.NewGuid()` (SDK and Durable Functions; deterministic); DTFx `OrchestrationContext` has no `NewGuid`: take ids from input or an activity |
| `Task.Delay`, `Thread.Sleep`, `Task.Run`, `HttpClient` | `context.CreateTimer(...)`; I/O and network calls in an activity |
| `Random` without a fixed seed | an activity that returns the number, or a fixed seed |
| static mutable state, environment variables, configuration reads | constants; values passed as input or returned by an activity |
| `ILogger` from DI | `context.CreateReplaySafeLogger<T>()` (SDK); in DTFx check `context.IsReplaying` |

- Nondeterminism detection (`NonDeterministicOrchestrationException`) catches only some violations; do not rely on it.
- Cancel every durable timer the code no longer awaits: the orchestration stays incomplete until all outstanding tasks,
  timers included, complete or are canceled. A losing activity in `Task.WhenAny` is not stopped; it keeps running (and
  is billed on the Consumption plan).

## Awaits in an orchestrator

The framework runs an orchestrator on one thread under its own `SynchronizationContext`; continuations must return to
it. Every await in orchestrator code, and in any helper it awaits, omits `ConfigureAwait` or passes `true`.
`ConfigureAwait(false)` resumes on the thread pool: nondeterministic execution or deadlocks. This is the exception to
the library rule in [async-and-iterators.md](../../language/async-and-iterators.md#configureawait); turn CA2007 off for
orchestrator files instead of "fixing" its warnings.

```csharp
public static partial class ChargeOrchestration
{
    public static async Task<string> RunAsync(TaskOrchestrationContext context, ChargeRequest request)
    {
        // Replay-stable values only: the same on every replay.
        string idempotencyKey = $"{context.InstanceId}:charge";
        DateTime deadline = context.CurrentUtcDateTime.AddMinutes(5);

        using CancellationTokenSource timeoutCts = new();
        Task<string> chargeTask = context.CallActivityAsync<string>(
            "ChargeCard", new ChargeInput(request.OrderId, request.Amount, idempotencyKey));
        Task timeoutTask = context.CreateTimer(deadline, timeoutCts.Token);

        Task winner = await Task.WhenAny(chargeTask, timeoutTask);   // no ConfigureAwait(false)
        if (winner == chargeTask)
        {
            timeoutCts.Cancel();   // Cancel, not CancelAsync; an outstanding timer blocks completion
            return await chargeTask;
        }

        throw new TimeoutException($"Charging order {request.OrderId} did not finish by {deadline:O}.");
    }

    // Replayed code: linear-time engine, explicit infinite timeout (SYSLIB1044 info: cached Regex, no generated code).
    [GeneratedRegex(@"^[A-Z]{2}-\d{6}$", RegexOptions.NonBacktracking | RegexOptions.CultureInvariant, Timeout.Infinite)]
    private static partial Regex OrderIdPattern();
}
```

DTFx (`TaskOrchestration<TResult, TInput>.RunTask(OrchestrationContext context, TInput input)`) follows the same rules
with `ScheduleTask<TResult>` for activities and `CreateTimer<T>(fireAt, state, cancelToken)`.

## Skill defaults that flip in orchestrator code

Only inside replayed orchestrator code; activities follow the normal defaults.

| Skill default | In orchestrator code | Why |
|---|---|---|
| `ConfigureAwait(false)` in library code | omit it (or `true`) | see [Awaits in an orchestrator](#awaits-in-an-orchestrator) |
| inject `TimeProvider` ([async-threading-time.md](../../runtime/async-threading-time.md#timeprovider)) | `context.CurrentUtcDateTime` and `context.CreateTimer` | the time must come from history; `TimeProvider.System` reads the wall clock, and `Task.Delay(..., timeProvider)` is not a durable timer |
| `[GeneratedRegex]` with a match timeout for untrusted input | `RegexOptions.NonBacktracking` with an infinite timeout (`Timeout.Infinite` on the attribute, `Regex.InfiniteMatchTimeout` on the constructor) | a timeout fires after elapsed time, so a replay on a busier host can throw where the first run matched; `NonBacktracking` is linear in the input length instead. An explicit timeout also overrides a process-wide `REGEX_DEFAULT_MATCH_TIMEOUT`. With `NonBacktracking` the generator reports SYSLIB1044 and emits a cached `Regex`, not generated code |
| `CancelAsync()` when callbacks may be slow ([async-threading-time.md](../../runtime/async-threading-time.md#cancellationtokensource)) | `Cancel()` | `CancelAsync` runs the registered callbacks on `TaskScheduler.Default`, off the orchestrator thread; a durable timer's callback edits the orchestration's open-task table. The official timer samples use `Cancel()` |

## Activities run at least once

- The runtime guarantees each activity runs at least once: a failure after it completes but before its result is
  recorded runs it again. Replay never re-runs an activity whose result is recorded.
- Make every external effect idempotent with a stable, operation-specific key and atomic deduplication on the service
  side (a unique constraint, a conditional write, the provider's idempotency key). A separate "does it exist?" check
  before the write does not stop concurrent duplicates.
- Build the key in the orchestrator from replay-stable values (`context.InstanceId` plus the step name, or
  `context.NewGuid()`) and pass it as activity input. A key generated inside the activity changes on the rerun.

## Serialization and Native AOT

- `DurableTask.Core` (netstandard2.0) serializes inputs, outputs and history with Newtonsoft.Json (`JsonDataConverter`)
  and builds `CreateClient<T>` / `CreateRetryableClient<T>` proxies with Castle DynamicProxy at run time. It carries no
  trim or AOT annotations: leave `IsAotCompatible`, `IsTrimmable` and `PublishAot` off for projects that use it.
- The Durable Task .NET SDK's default `JsonDataConverter` uses reflection-based System.Text.Json
  (`IncludeFields = true`). Changing the converter or its options can break orchestrations already in flight, because
  their history was written with the old settings; drain or version them first.

## Framework logs

- DTFx writes its `ILogger` events (`TaskHubWorker` and `TaskHubClient` take an `ILoggerFactory` since 2.4.0) with
  explicit, stable event ids and names from `DurableTask.Core.Logging.EventIds`, for example `TaskActivityFailure` 62,
  `ProcessWorkItemFailed` 29, `DispatcherLoopFailed` 30; the source treats changing either as a breaking change. Key
  alerts on the id and name, never on the rendered message.
- `TaskHubWorkerStarting` reuses the id and name of `TaskHubWorkerStarted` (11); do not use either to tell start from
  started.
- Orchestrator logs repeat on every replay unless they go through a replay-safe logger or an `IsReplaying` check.

## Sources

- [Durable orchestrator code constraints](https://learn.microsoft.com/en-us/azure/azure-functions/durable/durable-functions-code-constraints)
- [Durable Functions orchestrations (replay, recorded results)](https://learn.microsoft.com/en-us/azure/azure-functions/durable/durable-functions-orchestrations)
- [Durable Functions types and features (activities, at-least-once, idempotency)](https://learn.microsoft.com/en-us/azure/azure-functions/durable/durable-functions-types-features-overview)
- [Durable timers (cancellation, Cancel samples)](https://learn.microsoft.com/en-us/azure/azure-functions/durable/durable-functions-timers)
- [Durable Task .NET SDK: TaskOrchestrationContext](https://github.com/microsoft/durabletask-dotnet/blob/main/src/Abstractions/TaskOrchestrationContext.cs)
- [Durable Task .NET SDK: JsonDataConverter](https://github.com/microsoft/durabletask-dotnet/blob/main/src/Abstractions/Converters/JsonDataConverter.cs)
- [DurableTask.Core: OrchestrationContext](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/OrchestrationContext.cs)
- [DurableTask.Core: TaskOrchestration](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/TaskOrchestration.cs)
- [DurableTask.Core: TaskOrchestrationContext (timer cancellation callback)](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/TaskOrchestrationContext.cs)
- [Durable Task .NET SDK: TaskOrchestrationContextWrapper (CreateTimer)](https://github.com/microsoft/durabletask-dotnet/blob/main/src/Worker/Core/Shims/TaskOrchestrationContextWrapper.cs)
- [DurableTask.Core: project file](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/DurableTask.Core.csproj)
- [DurableTask.Core: JsonDataConverter](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/Serializing/JsonDataConverter.cs)
- [DurableTask.Core: logging README](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/Logging/README.md)
- [DurableTask.Core: EventIds](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/Logging/EventIds.cs)
- [DurableTask.Core: LogEvents](https://github.com/Azure/durabletask/blob/main/src/DurableTask.Core/Logging/LogEvents.cs)
- [CancellationTokenSource.CancelAsync](https://learn.microsoft.com/en-us/dotnet/api/system.threading.cancellationtokensource.cancelasync)
- [CancellationTokenSource source (CancelAsync scheduling)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Private.CoreLib/src/System/Threading/CancellationTokenSource.cs)
- [Regex.MatchTimeout](https://learn.microsoft.com/en-us/dotnet/api/system.text.regularexpressions.regex.matchtimeout)
- [Regular expression options (NonBacktracking)](https://learn.microsoft.com/en-us/dotnet/standard/base-types/regular-expression-options)
- [Regex generator: NonBacktracking falls back (RegexNode.SupportsCompilation)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Text.RegularExpressions/src/System/Text/RegularExpressions/RegexNode.cs)
- [Regex generator emitter (Timeout.Infinite becomes Regex.InfiniteMatchTimeout)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Text.RegularExpressions/gen/RegexGenerator.Emitter.cs)

Verified against Durable Task .NET SDK and DurableTask.Core 3.11 sources on 2026-12-05.
