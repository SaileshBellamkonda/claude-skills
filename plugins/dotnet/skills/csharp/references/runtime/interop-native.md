# Native Interop

P/Invoke with LibraryImport, marshalling rules, SafeHandle, function pointers and UnmanagedCallersOnly, NativeLibrary, source-generated COM, disabled runtime marshalling, struct layout and platform checks.
Applies to: .NET 5–11

## Contents

- [Choosing an interop mechanism](#choosing-an-interop-mechanism)
- [LibraryImport](#libraryimport)
- [Marshalling rules](#marshalling-rules)
- [SafeHandle and native memory](#safehandle-and-native-memory)
- [Callbacks and function pointers](#callbacks-and-function-pointers)
- [NativeLibrary and probing](#nativelibrary-and-probing)
- [Source-generated COM](#source-generated-com)
- [DisableRuntimeMarshalling](#disableruntimemarshalling)
- [Struct layout](#struct-layout)
- [Platform checks](#platform-checks)
- [Native AOT and trimming](#native-aot-and-trimming)
- [Testing and design](#testing-and-design)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

## Choosing an interop mechanism

| Need | Use |
|---|---|
| Call a C-style native function | `[LibraryImport]` `.NET 7` (source generated) |
| Legacy code you cannot change yet | `[DllImport]` (runtime IL stub; not Native AOT friendly) |
| Native code calls into managed | `[UnmanagedCallersOnly]` static method plus function pointer |
| COM objects | `[GeneratedComInterface]` `.NET 8`; built-in `ComImport` only on Windows and not AOT |
| Load a library dynamically or resolve names yourself | `NativeLibrary` and `DllImportResolver` |
| Win32 API surface | A generator such as CsWin32, or hand-written `LibraryImport` |

Interop is unsafe by nature: every signature is a promise the compiler cannot check. Keep the native surface in one small internal class and wrap it in a safe managed API.

## LibraryImport

The generator rewrites a `static partial` method into marshalling code at compile time: no runtime IL stub, inlinable, debuggable, trim and AOT safe. The project must allow unsafe code.

```xml
<PropertyGroup>
  <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
</PropertyGroup>
```

```csharp
internal static partial class NativeMethods
{
    [LibraryImport("nativelib", EntryPoint = "to_lower", StringMarshalling = StringMarshalling.Utf16)]
    internal static partial string ToLower(string input);

    [LibraryImport("nativelib", EntryPoint = "add")]
    [UnmanagedCallConv(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvCdecl)])]
    internal static partial int Add(int left, int right);

    [LibraryImport("kernel32", EntryPoint = "CloseHandle", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    internal static partial bool CloseHandle(nint handle);
}
```

Differences from `DllImport` (intentional):

| `DllImport` | `LibraryImport` |
|---|---|
| `CallingConvention` | `[UnmanagedCallConv(CallConvs = ...)]` |
| `CharSet` (including ANSI) | `StringMarshalling`: `Utf8`, `Utf16`, `Custom`; no ANSI |
| `BestFitMapping`, `ThrowOnUnmappableChar`, `ExactSpelling`, `PreserveSig` | no equivalent; behaves like best-fit off and the exact entry point name |
| `extern` | `partial` |
| runtime IL stub | compile-time generated code |

- Analyzers and fixers ship with the SDK (SYSLIB1050 to SYSLIB1069 range); SYSLIB1054 converts `DllImport` to `LibraryImport`. Fix the warnings rather than suppressing them.
- `SetLastError = true` then read `Marshal.GetLastPInvokeError()` (`.NET 6`) immediately after the call, before any other P/Invoke or GC-visible work.
- Library names: omit the platform prefix and extension (`"nativelib"` resolves to `nativelib.dll`, `libnativelib.so`, `libnativelib.dylib`); use `OperatingSystem` checks or a resolver when names differ per OS.
- Custom marshallers: `[MarshalUsing(typeof(MyMarshaller))]` with a `[CustomMarshaller]` type; arrays can use `[MarshalUsing(CountElementName = "count")]`. Prefer blittable pointer-and-length signatures on hot paths.

## Marshalling rules

Blittable types have identical managed and native layouts and need no conversion: `byte`, `sbyte`, `short`, `ushort`, `int`, `uint`, `long`, `ulong`, `float`, `double`, `nint`, `nuint`, pointers, and `unmanaged` structs composed of them.

| C# type | Native | Notes |
|---|---|---|
| `bool` | `BOOL` (4 bytes) by default | Not blittable. Use `[MarshalAs(UnmanagedType.Bool)]` for Win32 `BOOL`, `UnmanagedType.U1` for C `bool`/1 byte |
| `char` | 16-bit UTF-16 | Not a C `char` |
| `string` | needs `StringMarshalling` | `Utf8` for most Unix and cross-platform APIs, `Utf16` for Win32 wide functions |
| arrays and spans | pointer | Pin through the generator; declare direction (`[In]`, `[Out]`) and count explicitly |
| `enum` | underlying integer type | Specify the underlying type to match the native enum width |
| `delegate` | function pointer | Keep the delegate alive (below); prefer function pointers |
| `nint` and `nuint` | `intptr_t`, `size_t` | Use them for handles, sizes and `size_t` instead of `int` or `long` |

- `long` is 64-bit in .NET but `long` in C is 32-bit on Windows and 64-bit on 64-bit Linux and macOS. Map C `long` carefully (`CLong` and `CULong` types exist for this).
- Native `char*` strings you receive: read with `Marshal.PtrToStringUTF8`; ownership matters (below).
- Avoid `Marshal.PtrToStructure` and `StructureToPtr` on hot paths (reflection based); prefer `unsafe` pointers, `MemoryMarshal.Read`, or blittable structs passed by `ref`/pointer. Unsafe and pointer syntax: [../language/memory-ref-and-unsafe.md](../language/memory-ref-and-unsafe.md).
- Mismatched signatures corrupt the stack or heap silently. Read the C header, match widths and calling convention, and test on every target OS and architecture.
- `.NET 11` fixes incorrect values and unexpected exceptions in array marshalling to native code; do not rely on the old behavior.

## SafeHandle and native memory

Wrap every native resource handle in a `SafeHandle`. It is released by the finalizer if you forget, is safe against races with `Dispose`, and prevents handle recycling bugs.

```csharp
internal sealed class SafeWidgetHandle : SafeHandleZeroOrMinusOneIsInvalid
{
    public SafeWidgetHandle() : base(ownsHandle: true)
    {
    }

    protected override bool ReleaseHandle()
    {
        NativeMethods.WidgetFree(handle);
        return true;
    }
}

internal static partial class NativeMethods
{
    [LibraryImport("widget", EntryPoint = "widget_open")]
    internal static partial SafeWidgetHandle WidgetOpen(int id);

    [LibraryImport("widget", EntryPoint = "widget_free")]
    internal static partial void WidgetFree(nint handle);
}
```

- Return and accept the `SafeHandle` type directly in `LibraryImport` signatures; avoid `IntPtr` for owned resources and avoid `DangerousGetHandle`.
- Memory ownership: whoever allocates frees, with the matching allocator. Free `Marshal.AllocHGlobal` with `FreeHGlobal`, COM task memory with `FreeCoTaskMem`, `NativeMemory.Alloc` (`.NET 6`) with `NativeMemory.Free`; never free native-library memory with managed APIs unless the library documents it.
- Pin managed memory only for the duration of the call (`fixed`, `Memory<T>.Pin()`); long-lived pins use `GCHandle` and must be freed. Span, pooling and pinning patterns: [memory-spans-performance.md](memory-spans-performance.md).
- Wrap native resources in classes that implement `IDisposable`; see [../style/code-quality.md](../style/code-quality.md).

## Callbacks and function pointers

Managed to native callback (preferred, `.NET 5`+ with C# 9 function pointers):

```csharp
internal static unsafe partial class NativeMethods
{
    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvCdecl)])]
    private static void OnEvent(int code, nint userData)
    {
        try
        {
            // handle the event
        }
        catch (Exception)
        {
            // never let an exception propagate into native frames
        }
    }

    [LibraryImport("widget", EntryPoint = "widget_set_callback")]
    private static partial void SetCallback(delegate* unmanaged[Cdecl]<int, nint, void> callback);

    internal static void Register() => SetCallback(&OnEvent);
}
```

- `[UnmanagedCallersOnly]` methods are `static`, non-generic, cannot be called from managed code, and may only use blittable parameter and return types.
- Exceptions must not cross the managed and native boundary; catch everything inside the callback and report errors through a return code.
- If you use a delegate instead, store it in a field (`static` or instance) for as long as native code can call it; a collected delegate crashes the process. Use `[UnmanagedFunctionPointer]` for the calling convention.
- Calling native function pointers: `delegate* unmanaged[Cdecl]<int, int> fn = (delegate* unmanaged[Cdecl]<int, int>)NativeLibrary.GetExport(lib, "name");` then `fn(1)`. Syntax and rules: [../language/memory-ref-and-unsafe.md](../language/memory-ref-and-unsafe.md).
- Pass managed state to native callbacks through a `GCHandle` (as the `nint userData`), freed when the registration ends.

## NativeLibrary and probing

`System.Runtime.InteropServices.NativeLibrary` (since .NET Core 3.0): `Load`, `TryLoad`, `GetExport`, `TryGetExport`, `Free`, `SetDllImportResolver`.

```csharp
NativeLibrary.SetDllImportResolver(
    typeof(NativeMethods).Assembly,
    static (string name, Assembly assembly, DllImportSearchPath? path) =>
    {
        if (name != "widget")
        {
            return IntPtr.Zero;   // fall back to default probing
        }

        string file = OperatingSystem.IsWindows() ? "widget.dll"
            : OperatingSystem.IsMacOS() ? "libwidget.dylib" : "libwidget.so";
        return NativeLibrary.Load(Path.Combine(AppContext.BaseDirectory, "native", file));
    });
```

- Register the resolver once, early (module initializer or static constructor), before the first P/Invoke into that library.
- Restrict probing to safe locations: `[DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.SafeDirectories)]` on the assembly or class, and load absolute paths; a writable search directory allows library planting.
- Runtime identifier assets: ship natives under `runtimes/<rid>/native/` in NuGet packages so the host resolves them per RID; see [deployment-publishing.md](deployment-publishing.md).
- `DllNotFoundException` and `EntryPointNotFoundException` are the two classic failures: wrong RID or architecture, missing dependency of the native library, or a typo in `EntryPoint`.

## Source-generated COM

`.NET 8`. `[GeneratedComInterface]` generates managed-to-COM and COM-to-managed code (no runtime IL stubs), and integrates with `LibraryImport`.

```csharp
[GeneratedComInterface]
[Guid("5401c312-ab23-4dd3-aa40-3cb4b3a4683e")]
internal partial interface IWidgetService
{
    void DoWork();
}

[GeneratedComClass]
internal sealed partial class WidgetService : IWidgetService
{
    public void DoWork()
    {
    }
}
```

- `[GeneratedComClass]` lets managed objects implementing generated interfaces be passed to native code.
- Wrappers are created through `StrategyBasedComWrappers`; customize it for advanced scenarios.
- Not supported: apartment affinity, `new` activation of a coclass, `IDispatch` and `IInspectable` based interfaces, COM properties and events. Use built-in `ComImport` (Windows only, not AOT) for those.
- Visual Studio analyzers offer a fix that converts `ComImport` interfaces to generated ones.
- Built-in COM interop is Windows only and can be switched off by a feature switch; do not use it in new cross-platform or AOT code.

## DisableRuntimeMarshalling

`.NET 7`. `[assembly: System.Runtime.CompilerServices.DisableRuntimeMarshalling]` turns off most built-in marshalling for P/Invokes, delegates and function-pointer calls declared in that assembly (other assemblies are unaffected; built-in COM is not affected).

- Effects on runtime-marshalled `DllImport`: `SetLastError = true`, `BestFitMapping`, `ThrowOnUnmappableChar`, `LCIDConversion`, varargs and `in`/`ref`/`out` parameters have no effect or throw. Only blittable parameter types are accepted: primitives, `nint`, `bool` (as a native `bool`), `char` (as UTF-16 `char16_t`), and `unmanaged` structs without `LayoutKind.Auto` fields.
- Why: smaller, faster, AOT-friendly interop; no hidden conversions. Use it in new interop assemblies together with `LibraryImport`, and let the SYSLIB analyzers (for example SYSLIB1054) show what needs rewriting.
- Pair it with explicit conversions in managed wrappers (`byte` for booleans, pointer plus length for strings).

## Struct layout

- Structs default to `LayoutKind.Sequential`; native structs usually match that, with `Pack` set when the native header uses `#pragma pack`.
- `LayoutKind.Explicit` plus `[FieldOffset]` models unions; overlapping reference fields are illegal.
- `LayoutKind.Auto` (the runtime reorders fields) is for managed-only types; it cannot be marshalled.
- Fixed-size native arrays inside structs: C# `[InlineArray(N)]` struct (language feature, see [../language/memory-ref-and-unsafe.md](../language/memory-ref-and-unsafe.md)) or `unsafe` `fixed` buffers.
- `.NET 11` adds `System.Runtime.InteropServices.ExtendedLayoutAttribute` (struct-only; constructor takes `ExtendedLayoutKind`, whose members are `CStruct` and `CUnion`). The API reference pages are marked prerelease and carry no member descriptions; treat the attribute as experimental and check its documentation and diagnostics before using it. Until then, model C structs with `Sequential` or `Explicit` layout and verify sizes with `Marshal.SizeOf` or `sizeof` in tests.
- Always assert layout in a unit test: compare `sizeof(MyStruct)` and field offsets (`Marshal.OffsetOf`) with the native header values per platform.

## Platform checks

```csharp
if (OperatingSystem.IsWindows())
{
    // Windows-only P/Invoke
}
else if (OperatingSystem.IsLinux() || OperatingSystem.IsMacOS())
{
    // libc path
}

if (OperatingSystem.IsWindowsVersionAtLeast(10, 0, 19041))
{
    // API introduced in that Windows version
}
```

- `OperatingSystem.IsWindows()`, `IsLinux()`, `IsMacOS()`, `IsAndroid()`, `IsIOS()`, `IsBrowser()` are JIT and trimmer friendly guard checks; `RuntimeInformation.IsOSPlatform` is the dynamic variant.
- Annotate platform-specific members with `[SupportedOSPlatform("windows")]` and `[UnsupportedOSPlatform("browser")]`; the CA1416 analyzer then flags unguarded calls.
- `RuntimeInformation.ProcessArchitecture` and `RuntimeInformation.OSArchitecture` select architecture-specific native binaries.
- Compile-time symbols and multi-targeting by OS (`net10.0-windows`): [versions.md](versions.md).

## Native AOT and trimming

- Native AOT cannot generate IL stubs at runtime: `DllImport` with non-blittable marshalling fails or warns; use `LibraryImport` and blittable signatures. See [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md) and [../aot/overview-and-setup.md](../aot/overview-and-setup.md).
- Built-in COM interop and `Marshal.GetDelegateForFunctionPointer` with generic delegates are not AOT compatible; use `[GeneratedComInterface]` and function pointers.
- `.NET 11`: Native AOT rejects `[UnmanagedCallersOnly]` signatures that are not blittable, and Native AOT shared-library outputs get the `lib` prefix on Unix; fix the signatures rather than relying on earlier leniency.
- Native libraries must be shipped (or statically linked at publish) per RID; self-contained and single-file publishing need `IncludeNativeLibrariesForSelfExtract` to bundle them (see [deployment-publishing.md](deployment-publishing.md)).
- Trimming warnings (IL2xxx and IL3xxx) around marshalling are explained in [../aot/trimming-annotations-and-warnings.md](../aot/trimming-annotations-and-warnings.md).

## Testing and design

- Hide native calls behind an interface so managed logic is testable without the library.
- Test layout and signatures on every supported OS and architecture in CI; interop bugs are platform specific.
- Never trust sizes and pointers returned by native code: validate lengths and null before building spans over them.
- Make wrappers thread-safe or document thread affinity; some native libraries require calls from one thread.
- Do not call native code from `Dispose` after the library is unloaded; finalizers run late and in unspecified order.

## Additions by release

| Release | Interop |
|---|---|
| .NET 5 | Function pointers with `[UnmanagedCallersOnly]` (C# 9) |
| .NET 6 | `Marshal.GetLastPInvokeError`, `NativeMemory` |
| .NET 7 | `[LibraryImport]` generator, `DisableRuntimeMarshalling` |
| .NET 8 | `[GeneratedComInterface]`, `[GeneratedComClass]`, `StrategyBasedComWrappers` |
| .NET 11 | `ExtendedLayoutAttribute` and `ExtendedLayoutKind` (prerelease API pages), array marshalling fixes |

## Sources

- [P/Invoke source generation](https://learn.microsoft.com/en-us/dotnet/standard/native-interop/pinvoke-source-generation)
- [Disabled runtime marshalling](https://learn.microsoft.com/en-us/dotnet/standard/native-interop/disabled-marshalling)
- [What's new in .NET 8 runtime (source-generated COM)](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-8/runtime)
- [What's new in .NET 11 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/runtime)
- [ExtendedLayoutKind enum](https://learn.microsoft.com/en-us/dotnet/api/system.runtime.interopservices.extendedlayoutkind)
- [Native interoperability best practices](https://learn.microsoft.com/en-us/dotnet/standard/native-interop/best-practices)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
