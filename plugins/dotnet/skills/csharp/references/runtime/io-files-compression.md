# I/O, Files and Compression

Paths, files, `FileStream` and `RandomAccess`, stream rules, pipelines, compression (Brotli, ZLib, GZip, Zstandard), ZIP and tar archives, file watching and temp files.
Applies to: .NET 5–11

## Contents

- [Paths](#paths)
- [File and Directory APIs](#file-and-directory-apis)
- [FileStream and RandomAccess](#filestream-and-randomaccess)
- [Stream best practices](#stream-best-practices)
- [In-memory stream adapters](#in-memory-stream-adapters)
- [System.IO.Pipelines](#systemiopipelines)
- [Compression](#compression)
- [Zstandard](#zstandard)
- [ZIP archives](#zip-archives)
- [Tar archives](#tar-archives)
- [FileSystemWatcher](#filesystemwatcher)
- [Temp files and directories](#temp-files-and-directories)
- [Sources](#sources)

## Paths

- `Path.Combine("base", "/etc/passwd")` returns `/etc/passwd`: a rooted later segment **discards** earlier ones. `Path.Join` concatenates without that behavior; neither makes untrusted input safe.
- Validate untrusted relative paths: resolve with `Path.GetFullPath(Path.Combine(root, input))`, then require the result to start with the full root plus a directory separator.

```csharp
public static string ResolveUnder(string root, string relative)
{
    string fullRoot = Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
    string full = Path.GetFullPath(Path.Combine(fullRoot, relative));
    if (!full.StartsWith(fullRoot, StringComparison.Ordinal))
    {
        throw new ArgumentException("Path escapes the root directory.", nameof(relative));
    }

    return full;
}
```

- Use `OrdinalIgnoreCase` for the prefix test on case-insensitive file systems (Windows, default macOS).
- The prefix test is lexical: it does not stop a symbolic link or junction under the root from pointing outside it. Checking `FileSystemInfo.LinkTarget` (or `ResolveLinkTarget`) narrows that, but no path check is sufficient: a link can be swapped in between the check and the open, and a hard link to an outside file is an ordinary directory entry (`LinkTarget` is `null`). When the tree is writable by someone else, confine by OS means (a dedicated account, a container or read-only mount that holds only the root) instead of by path inspection.
- Use `Path.DirectorySeparatorChar`, `Path.Combine`/`Path.Join` and `Path.GetRelativePath`; never concatenate with `"\\"` or `"/"`.
- `AppContext.BaseDirectory` is the app folder; `Environment.CurrentDirectory` is caller-dependent. `Environment.GetFolderPath(...)` for special folders.
- Span overloads (`Path.GetFileName(ReadOnlySpan<char>)`, `Path.Join(ReadOnlySpan<char>, ...)`) avoid allocations.

## File and Directory APIs

```csharp
string text = await File.ReadAllTextAsync(path, cancellationToken).ConfigureAwait(false);

await foreach (string line in File.ReadLinesAsync(path, cancellationToken).ConfigureAwait(false))   // .NET 7+
{
    Handle(line);
}

File.WriteAllText(path, text.AsSpan());                                                              // .NET 9+: span and memory overloads
File.Move(source, destination, overwrite: true);

EnumerationOptions options = new() { RecurseSubdirectories = true, IgnoreInaccessible = true };
foreach (string file in Directory.EnumerateFiles(root, "*.json", options))
{
    Handle(file);
}
```

- `ReadAllText`/`ReadAllLines` load everything: use streaming (`ReadLines`, `ReadLinesAsync`, `StreamReader`) for large files.
- Prefer `Directory.Enumerate*` (lazy) over `Get*` (array); `EnumerationOptions` controls recursion, hidden files and error handling.
- Do not `File.Exists` then open: it races. Open with the desired `FileMode` and handle `FileNotFoundException`/`IOException`.
- Atomic replace: write a temp file in the **same directory**, then `File.Move(temp, path, overwrite: true)` (or `File.Replace` to keep a backup).

```csharp
public static async Task WriteAllTextAtomicAsync(string path, string contents, CancellationToken cancellationToken = default)
{
    string directory = Path.GetDirectoryName(Path.GetFullPath(path))!;
    string temp = Path.Combine(directory, Path.GetRandomFileName());
    try
    {
        await File.WriteAllTextAsync(temp, contents, cancellationToken).ConfigureAwait(false);
        File.Move(temp, path, overwrite: true);
    }
    catch
    {
        File.Delete(temp);
        throw;
    }
}
```

- Text encoding default is UTF-8 without BOM; pass an `Encoding` for anything else ([text-strings-regex-globalization.md](text-strings-regex-globalization.md)).
- `File.CreateSymbolicLink` and `FileSystemInfo.LinkTarget`/`ResolveLinkTarget` (`.NET 6`) handle symlinks.

## FileStream and RandomAccess

```csharp
FileStreamOptions options = new()
{
    Mode = FileMode.Open,
    Access = FileAccess.Read,
    Share = FileShare.Read,
    Options = FileOptions.Asynchronous | FileOptions.SequentialScan,
    BufferSize = 4096,
};

await using FileStream stream = new(path, options);              // .NET 6+: FileStreamOptions
byte[] buffer = new byte[4096];
int read = await stream.ReadAsync(buffer.AsMemory(), cancellationToken).ConfigureAwait(false);
```

- Async I/O needs `FileOptions.Asynchronous` (or `useAsync: true`); without it `ReadAsync` runs the synchronous path on a pool thread. Since `.NET 6` the async implementation is rewritten and faster.
- `FileStreamOptions.PreallocationSize` reserves disk space up front for writes of a known size; `FileMode.CreateNew` fails if the file exists (use for exclusive creation).
- `BufferSize = 0` (or 1) disables `FileStream` buffering when you already read and write in large chunks.
- `FileShare` controls sharing with other handles. On iOS and tvOS, `.NET 11` no longer takes advisory file locks by default, so `FileShare` is not enforced there; restore with `DOTNET_SYSTEM_IO_DISABLEFILELOCKING=0`.

`.NET 6` `RandomAccess`: stateless, thread-safe positional I/O over a `SafeFileHandle`.

```csharp
using SafeFileHandle handle = File.OpenHandle(path, FileMode.Open, FileAccess.Read, FileShare.Read, FileOptions.Asynchronous);
long length = RandomAccess.GetLength(handle);                   // .NET 7+
byte[] block = new byte[8192];
int count = await RandomAccess.ReadAsync(handle, block, fileOffset: 0, cancellationToken).ConfigureAwait(false);
```

- Use it for many readers at different offsets (indexes, databases, parallel chunk processing) without shared `Position` state. It also has scatter/gather `Read`/`Write` over `IReadOnlyList<Memory<byte>>`.
- `.NET 11`: `RandomAccess.Read/Write` work with pipes and other non-seekable handles; `SafeFileHandle.Type` and `SafeFileHandle.CreateAnonymousPipe` are new.

## Stream best practices

```csharp
await using FileStream source = File.OpenRead(inputPath);
await using FileStream destination = File.Create(outputPath);
await source.CopyToAsync(destination, cancellationToken).ConfigureAwait(false);

byte[] header = new byte[16];
await source.ReadExactlyAsync(header, cancellationToken).ConfigureAwait(false);   // .NET 7+: loops until full, throws EndOfStreamException
```

- `Read`/`ReadAsync` may return fewer bytes than requested; **never assume a full buffer**. Use `ReadExactly`/`ReadExactlyAsync` (`.NET 7`) for fixed-size reads, `ReadAtLeast` for a minimum, and loop to `0` for "until end".
- Prefer `Memory<byte>`/`Span<byte>` overloads over `byte[], int, int`; they avoid copies and `ValueTask`-allocate less.
- Wrap in `await using` (`using` for sync); `StreamReader`/`StreamWriter` dispose the inner stream unless `leaveOpen: true`.
- `CopyToAsync` is the right tool for stream-to-stream copies; pick a larger buffer (81,920 bytes default) only after measuring.
- `Flush`/`FlushAsync` only when durability or visibility matters; `FileStream.Flush(flushToDisk: true)` forces a disk write.
- Dispose compression and crypto streams **before** reading the target's final contents: they write trailers on dispose.
- Streams are not thread-safe; use `RandomAccess` for concurrent positional access.
- Do not `Seek` network or compression streams; check `CanSeek`.
- `MemoryStream` can grow up to about 2 GB; use `TryGetBuffer` instead of `ToArray` to avoid a copy; large payloads belong in files or pipelines.

## In-memory stream adapters

`.NET 11` wraps in-memory data as `Stream` in `System.IO` without copying:

| Type | Wraps |
|---|---|
| `ReadOnlyMemoryStream` | `ReadOnlyMemory<byte>`, read-only |
| `WritableMemoryStream` | `Memory<byte>`, fixed size |
| `ReadOnlySequenceStream` | `ReadOnlySequence<byte>` (for example pipeline buffers) |
| `StringStream` | `string` or `ReadOnlyMemory<char>` encoded with an `Encoding` on read |

```csharp
using Stream config = new StringStream(yamlText, Encoding.UTF8);          // .NET 11
using Stream body = new ReadOnlyMemoryStream(payload);                     // payload is ReadOnlyMemory<byte>
```

- Before `.NET 11`: `new MemoryStream(array, writable: false)` over an array, or `new MemoryStream(Encoding.UTF8.GetBytes(text))` for strings (copies).
- Fixed-size writable memory streams throw when writing past the end; size the buffer first.

## System.IO.Pipelines

`PipeReader`/`PipeWriter` manage buffering and backpressure for streaming parsers. Package: `System.IO.Pipelines` (reference it unless your app model already provides it). `.NET 11` reduces reader/writer lock contention with no API change.

```csharp
public static async Task ReadLinesAsync(
    Stream stream,
    Action<ReadOnlySequence<byte>> onLine,
    CancellationToken cancellationToken = default)
{
    PipeReader reader = PipeReader.Create(stream);
    try
    {
        while (true)
        {
            ReadResult result = await reader.ReadAsync(cancellationToken).ConfigureAwait(false);
            ReadOnlySequence<byte> buffer = result.Buffer;

            SequencePosition? newline;
            while ((newline = buffer.PositionOf((byte)'\n')) is not null)
            {
                onLine(buffer.Slice(0, newline.Value));
                buffer = buffer.Slice(buffer.GetPosition(1, newline.Value));
            }

            reader.AdvanceTo(buffer.Start, buffer.End);   // consumed up to Start, examined everything
            if (result.IsCompleted)
            {
                break;
            }
        }
    }
    finally
    {
        await reader.CompleteAsync().ConfigureAwait(false);
    }
}
```

- Always call `AdvanceTo` after `ReadAsync` and `Complete`/`CompleteAsync` when done; report `consumed` and `examined` precisely so the pipe does not spin or leak.
- A `ReadOnlySequence<byte>` may span segments; use `SequenceReader<T>` ([memory-spans-performance.md](memory-spans-performance.md)).
- JSON over pipelines: `JsonSerializer` reads from `PipeReader` since `.NET 10` ([json-serialization.md](json-serialization.md)).

## Compression

| Format | Type | Notes |
|---|---|---|
| Brotli | `BrotliStream`, `BrotliEncoder`/`BrotliDecoder` | Best ratio for text and web assets; slower at high levels |
| ZLib | `ZLibStream` (`.NET 6`) | RFC 1950 wrapper; use for zlib-framed data |
| GZip | `GZipStream` | `.gz` files, HTTP `gzip` |
| Deflate | `DeflateStream` | Raw RFC 1951, no header |
| Zstandard | `ZstandardStream` (`.NET 11`) | Fast, strong ratio, dictionaries |

```csharp
await using (FileStream output = File.Create(path + ".br"))
await using (BrotliStream brotli = new(output, CompressionLevel.Optimal))
{
    await input.CopyToAsync(brotli, cancellationToken).ConfigureAwait(false);
}

await using GZipStream gzip = new(compressed, CompressionMode.Decompress);
```

- `CompressionLevel`: `Optimal`, `Fastest`, `NoCompression`, `SmallestSize` (`.NET 6`).
- `.NET 9` switched ZLib-based types (`ZipArchive`, `DeflateStream`, `GZipStream`, `ZLibStream`) to the zlib-ng library, and added `ZLibCompressionOptions` (numeric `CompressionLevel` and `ZLibCompressionStrategy`: `Default`, `Filtered`, `HuffmanOnly`, `RunLengthEncoding`, `Fixed`) and `BrotliCompressionOptions` for finer control than the `CompressionLevel` enum.
- `.NET 10`: `GZipStream` is faster for concatenated gzip members.
- `.NET 11`: span-based streamless codecs `DeflateEncoder`/`DeflateDecoder`, `ZLibEncoder`/`ZLibDecoder`, `GZipEncoder`/`GZipDecoder` with `Compress`/`Decompress` returning `OperationStatus`, and `Reset()` to reuse them. Behavior change: `DeflateStream` and `GZipStream` now always write headers and footers, even for an empty payload.
- **Decompression bombs**: cap the output size when decompressing untrusted data (count bytes while reading and abort past a limit); never `ToArray()` an unbounded decompression stream.
- HTTP response compression and `Content-Encoding` handling: [networking-http.md](networking-http.md).
- CRC32 and other checksums are in the `System.IO.Hashing` package.

## Zstandard

`.NET 11`, namespace `System.IO.Compression`, not supported on browser or WASI. Types: `ZstandardStream`, `ZstandardEncoder`, `ZstandardDecoder`, `ZstandardCompressionOptions`, `ZstandardDecompressionOptions`, `ZstandardDictionary`.

```csharp
await using (ZstandardStream zstd = new(destination, CompressionLevel.Optimal, leaveOpen: true))
{
    await source.CopyToAsync(zstd, cancellationToken).ConfigureAwait(false);
}

using ZstandardStream reader = new(compressed, CompressionMode.Decompress);
```

- `ZstandardStream` constructors take a `CompressionLevel` or `CompressionMode`, option objects, a `ZstandardEncoder`/`ZstandardDecoder`, and (for decompression) a `ZstandardDictionary`; each has a `leaveOpen` parameter.
- Dictionaries help many small similar payloads: `ZstandardDictionary.Train(...)` builds a dictionary from sample data and `ZstandardDictionary.Create(data, quality)` creates the dictionary object from dictionary bytes (check the overloads in the API reference before use). Ship the same dictionary to the decompressor.
- Guard with `#if NET11_0_OR_GREATER` when multi-targeting ([versions.md](versions.md)); earlier targets need a third-party library.

## ZIP archives

```csharp
await ZipFile.CreateFromDirectoryAsync(sourceDirectory, zipPath, cancellationToken).ConfigureAwait(false);       // .NET 10
await ZipFile.ExtractToDirectoryAsync(zipPath, destinationDirectory, overwriteFiles: false, cancellationToken)
    .ConfigureAwait(false);

await using ZipArchive archive = await ZipFile.OpenReadAsync(zipPath, cancellationToken).ConfigureAwait(false);   // .NET 10
foreach (ZipArchiveEntry entry in archive.Entries)
{
    await using Stream entryStream = await entry.OpenAsync(cancellationToken).ConfigureAwait(false);
    // read entryStream
}
```

- Async APIs (`.NET 10`): `ZipArchive.CreateAsync`, `ZipArchiveEntry.OpenAsync`, `ZipFile.CreateFromDirectoryAsync`/`ExtractToDirectoryAsync`/`OpenAsync`/`OpenReadAsync`, `ZipFileExtensions.CreateEntryFromFileAsync`/`ExtractToDirectoryAsync`/`ExtractToFileAsync`. Earlier targets use the synchronous APIs (wrap in `Task.Run` only if blocking is unacceptable).
- `.NET 10` improves `Update`-mode writes (no longer loads all entries into memory) and parallelizes extraction.
- `.NET 11`: `ZipArchiveEntry.Open(FileAccess)`/`OpenAsync(FileAccess, ct)`, `CompressionMethod` (`Stored`, `Deflate`, `Deflate64`), password overloads with `ZipEncryptionMethod`, and **CRC32 validation on read**: corrupt or truncated entries throw `InvalidDataException`.
- **Zip slip**: `ExtractToDirectory` rejects entries that escape the destination; when extracting manually, run each `entry.FullName` through the `ResolveUnder` check above. Skip entries whose `FullName` ends with `/` (directories).
- **Zip bombs**: check `entry.Length` and the compression ratio, and cap total extracted bytes and entry count before extracting untrusted archives.
- Do not trust `entry.Length` while streaming; count the bytes actually read.

## Tar archives

`.NET 7` `System.Formats.Tar`.

```csharp
TarFile.CreateFromDirectory(sourceDirectory, tarPath, includeBaseDirectory: false);
await TarFile.ExtractToDirectoryAsync(tarPath, destinationDirectory, overwriteFiles: false, cancellationToken)
    .ConfigureAwait(false);

await using FileStream file = File.Create(tgzPath);
await using GZipStream gzip = new(file, CompressionLevel.Optimal);
await TarFile.CreateFromDirectoryAsync(sourceDirectory, gzip, includeBaseDirectory: false, cancellationToken)
    .ConfigureAwait(false);
```

- Default write format is Pax; `.NET 11` adds `CreateFromDirectory`/`CreateFromDirectoryAsync` overloads taking `TarEntryFormat` (`Pax`, `Ustar`, `Gnu`, `V7`) and reads GNU sparse format 1.0.
- `TarReader`/`TarWriter` give entry-level control; `TarEntry.DataOffset` (`.NET 9`) exposes the data position in the enclosing stream for random access.
- `.tar.gz` is tar wrapped in `GZipStream`; extraction applies the same path-escape checks as ZIP.

## FileSystemWatcher

- Events can fire several times per change and in bursts; **debounce** (collect paths for a short interval, then process once) and re-check the file state.
- A busy directory overflows the internal buffer (`InternalBufferSize`) and raises `Error` with `InternalBufferOverflowException`; handle `Error` by rescanning.
- Handlers run on pool threads: do not block, and read the file with retry because the writer may still hold it.
- Set `EnableRaisingEvents = true` last; filter with `NotifyFilter` and `Filter`/`Filters`; dispose the watcher.
- Network shares and some container volumes deliver unreliable events; add a periodic rescan as a safety net.
- For configuration reload use `PhysicalFileProvider.Watch` with change tokens ([hosting-di-configuration.md](hosting-di-configuration.md)).

## Temp files and directories

```csharp
DirectoryInfo scratch = Directory.CreateTempSubdirectory("job-");    // .NET 7+: unique directory under the temp path
try
{
    string file = Path.Combine(scratch.FullName, "data.bin");
    // use file
}
finally
{
    scratch.Delete(recursive: true);
}
```

- `Path.GetTempFileName()` pitfalls: creates the empty file immediately (race and leak if you forget it), names come from a small space (about 65,535 per temp directory, then it throws `IOException`), and the files are never cleaned up.
- Prefer `Directory.CreateTempSubdirectory(prefix)` for working sets, or a random name from `Path.GetRandomFileName()` opened with `FileMode.CreateNew`; add `FileOptions.DeleteOnClose` for single-use files.
- Always delete in `finally`; do not place secrets in a shared temp directory.
- `Path.GetTempPath()` honors `TMPDIR`/`TEMP`; in containers mount it as a volume if sizes are large.

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries
- https://learn.microsoft.com/en-us/dotnet/api/system.io.compression.zstandardstream
- https://learn.microsoft.com/en-us/dotnet/api/system.io.stringstream
- https://learn.microsoft.com/en-us/dotnet/standard/io/
- https://learn.microsoft.com/en-us/dotnet/standard/io/pipelines
- https://learn.microsoft.com/en-us/dotnet/standard/io/compression
- https://learn.microsoft.com/en-us/dotnet/api/system.io.filesysteminfo.linktarget

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
