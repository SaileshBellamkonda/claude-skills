# Security and Cryptography

Hashing, HMAC, password hashing, authenticated encryption, asymmetric keys, random numbers, constant-time helpers, X.509, post-quantum algorithms and secret handling.
Applies to: .NET 5–11

## Contents

- [Ground rules](#ground-rules)
- [Hashing and HMAC](#hashing-and-hmac)
- [Password hashing](#password-hashing)
- [Symmetric encryption](#symmetric-encryption)
- [Asymmetric cryptography](#asymmetric-cryptography)
- [Random numbers](#random-numbers)
- [CryptographicOperations helpers](#cryptographicoperations-helpers)
- [X.509 certificates and PEM](#x509-certificates-and-pem)
- [Post-quantum cryptography](#post-quantum-cryptography)
- [Platform support](#platform-support)
- [Secrets handling](#secrets-handling)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

## Ground rules

- Use the platform primitives in `System.Security.Cryptography`; never invent algorithms, modes, padding or key derivation.
- Prefer authenticated encryption (AES-GCM, ChaCha20-Poly1305). Avoid unauthenticated modes (AES-CBC, ECB) unless an existing format forces them, and then add a MAC.
- Prefer one-shot static methods (`SHA256.HashData`, `HMACSHA256.HashData`): fewer allocations, no disposal, no state bugs.
- Check `IsSupported` on algorithms that depend on the OS crypto library (`AesGcm`, `ChaCha20Poly1305`, SHA-3, KMAC, every post-quantum type) and fall back or fail clearly.
- Dispose key objects (`RSA`, `ECDsa`, `Aes`, `X509Certificate2`); they hold native handles.
- Never roll your own token or session scheme; use ASP.NET Core Identity and Data Protection (see [../aspnetcore/security-auth.md](../aspnetcore/security-auth.md)).
- Do not compare secrets with `==` or `SequenceEqual`; use `CryptographicOperations.FixedTimeEquals`.
- General secure-coding rules for this skill: [../style/security.md](../style/security.md).

## Hashing and HMAC

| Need | API | Version |
|---|---|---|
| SHA-2 hash, one shot | `SHA256.HashData(ReadOnlySpan<byte>)`, `SHA512.HashData` | `.NET 5` |
| Hash a stream | `SHA256.HashDataAsync(Stream, CancellationToken)` | `.NET 7` |
| HMAC, one shot | `HMACSHA256.HashData(key, data)` | `.NET 6` |
| Algorithm chosen at runtime | `CryptographicOperations.HashData(HashAlgorithmName, data)` (also HMAC) | `.NET 9` |
| Incremental or multi-part | `IncrementalHash.CreateHash` / `CreateHMAC` | |
| SHA-3 (`SHA3_256`, `SHA3_384`, `SHA3_512`, `HMACSHA3_*`) | check `SHA3_256.IsSupported` | `.NET 8` |
| KMAC (`Kmac128`, `Kmac256`, `KmacXof128`, `KmacXof256`) | check `Kmac128.IsSupported` | `.NET 9` |

```csharp
byte[] digest = SHA256.HashData(payload);
string hex = Convert.ToHexString(digest);   // upper case; ToHexStringLower for lower case (.NET 9)

byte[] mac = HMACSHA256.HashData(key, payload);
bool ok = CryptographicOperations.FixedTimeEquals(mac, receivedMac);
```

- MD5 and SHA-1 are broken for security purposes (signatures, integrity against attackers); use them only for legacy interop or non-security checksums. Use SHA-256 or stronger.
- A plain hash is not a MAC and not a password hash. Authenticate with HMAC or a signature; store passwords with a slow KDF.
- HMAC keys should be random bytes of at least the hash output length; never reuse an encryption key as an HMAC key.
- Hex and Base64 helpers (including UTF-8 span overloads `.NET 10`): [text-strings-regex-globalization.md](text-strings-regex-globalization.md).

## Password hashing

Never store passwords encrypted or with a fast hash. Use a salted, deliberately slow, memory- or CPU-hard KDF.

```csharp
byte[] salt = RandomNumberGenerator.GetBytes(16);
byte[] hash = Rfc2898DeriveBytes.Pbkdf2(
    password: password,                 // string or ReadOnlySpan<char> overloads exist
    salt: salt,
    iterations: 600_000,
    hashAlgorithm: HashAlgorithmName.SHA256,
    outputLength: 32);                  // Rfc2898DeriveBytes.Pbkdf2: .NET 6
// store: algorithm id, iterations, salt, hash (so parameters can be raised later)
bool valid = CryptographicOperations.FixedTimeEquals(
    hash,
    Rfc2898DeriveBytes.Pbkdf2(candidate, salt, 600_000, HashAlgorithmName.SHA256, 32));
```

- Prefer ASP.NET Core Identity's `IPasswordHasher<TUser>` for web apps; it versions its format and rehashes on login.
- Prefer a vetted Argon2id library when memory-hard hashing is required; the BCL ships PBKDF2 only.
- Iteration counts rise over time; check the current OWASP password-storage guidance (600,000 for PBKDF2-HMAC-SHA256 at the time of writing) and store the parameters with each hash so you can migrate.
- A fresh 16-byte random salt per password; never a global or username-derived salt.
- A "pepper" (secret key mixed in, held in a key vault, not in the database) is an optional extra layer.

## Symmetric encryption

```csharp
public static byte[] Encrypt(byte[] key, ReadOnlySpan<byte> plaintext, ReadOnlySpan<byte> associatedData)
{
    byte[] nonce = RandomNumberGenerator.GetBytes(12);
    byte[] ciphertext = new byte[plaintext.Length];
    byte[] tag = new byte[16];

    using AesGcm aes = new(key, tagSizeInBytes: 16);   // tag size ctor: .NET 8 (single-argument ctor is obsolete)
    aes.Encrypt(nonce, plaintext, ciphertext, tag, associatedData);

    byte[] result = new byte[nonce.Length + ciphertext.Length + tag.Length];
    nonce.CopyTo(result, 0);
    ciphertext.CopyTo(result, nonce.Length);
    tag.CopyTo(result, nonce.Length + ciphertext.Length);
    return result;
}
// Decrypt: split nonce | ciphertext | tag, call aes.Decrypt(...); it throws
// AuthenticationTagMismatchException when data or associated data were altered.
```

- Never reuse a nonce with the same key; with random 96-bit nonces rotate keys long before about 2^32 messages. Use a counter nonce where you can persist state.
- Keys: 256-bit from `RandomNumberGenerator.GetBytes(32)` or a KDF; never from a password directly (derive with PBKDF2 or HKDF `HKDF.DeriveKey`).
- `ChaCha20Poly1305` has the same shape; check `ChaCha20Poly1305.IsSupported`. On Apple platforms `AesGcm` accepts only 16-byte tags.
- Treat decryption failures as hostile input: fail closed, do not reveal which check failed.
- `Aes` with CBC needs a random IV per message plus a separate MAC (encrypt-then-MAC); prefer AES-GCM instead.
- Zero key material when finished: `CryptographicOperations.ZeroMemory(keySpan)` (best effort; the GC may have copied it).
- AES key wrap, instance methods on `Aes`: padded (RFC 5649) `EncryptKeyWrapPadded`, `DecryptKeyWrapPadded`, `TryDecryptKeyWrapPadded`, `GetKeyWrapPaddedLength` `.NET 10`; unpadded (RFC 3394) `EncryptKeyWrap`, `DecryptKeyWrap`, `TryDecryptKeyWrap`, `GetKeyWrapLength` `.NET 11`. Set the key-encryption key with `SetKey` first.

## Asymmetric cryptography

| Task | API |
|---|---|
| Signatures (modern) | `ECDsa` (P-256/384/521), `RSA` with `RSASignaturePadding.Pss` |
| Encryption of small secrets | `RSA` with `RSAEncryptionPadding.OaepSHA256` (never PKCS#1 v1.5 encryption) |
| Key agreement | `ECDiffieHellman`; `X25519DiffieHellman` `.NET 11` |
| Post-quantum | `MLKem`, `MLDsa`, `SlhDsa` `.NET 10` (below) |

```csharp
using ECDsa key = ECDsa.Create(ECCurve.NamedCurves.nistP256);
byte[] signature = key.SignData(payload, HashAlgorithmName.SHA256);
bool valid = key.VerifyData(payload, signature, HashAlgorithmName.SHA256);

using RSA rsa = RSA.Create(3072);
byte[] sig = rsa.SignData(payload, HashAlgorithmName.SHA256, RSASignaturePadding.Pss);
```

- RSA keys: 2048 bits minimum, 3072 for long-lived keys; ECC P-256 or better.
- Import and export keys as PKCS#8 or SubjectPublicKeyInfo, or PEM (`ImportFromPem` `.NET 5`; `ExportPkcs8PrivateKeyPem` and the other `Export*Pem` methods `.NET 7`). Password-protect private key exports (`ExportEncryptedPkcs8PrivateKey` with `PbeParameters` using AES and PBKDF2 or higher).
- Keys created by the OS key store (CNG, Keychain, OpenSSL providers `.NET 9`) can be non-exportable; prefer them for long-lived private keys. Windows virtualization-based security key flags exist on `CngKeyCreationOptions` `.NET 9`.
- `X25519DiffieHellman` (`.NET 11`): `GenerateKey()`, `DeriveRawSecretAgreement(...)`, import and export via PKCS#8, SubjectPublicKeyInfo, PEM or raw bytes. Run the raw secret through a KDF before use.

## Random numbers

| Purpose | API |
|---|---|
| Keys, nonces, salts, tokens | `RandomNumberGenerator.GetBytes(int)`, `Fill(Span<byte>)` |
| Unbiased integer in range | `RandomNumberGenerator.GetInt32(toExclusive)` / `(fromInclusive, toExclusive)` |
| Pick items | `RandomNumberGenerator.GetItems(choices, count)` `.NET 8` |
| Shuffle | `RandomNumberGenerator.Shuffle(span)` `.NET 8` |
| Random string from alphabet, or hex | `RandomNumberGenerator.GetString(choices, length)`, `GetHexString(length)` `.NET 8` |

```csharp
string token = Base64Url.EncodeToString(RandomNumberGenerator.GetBytes(32));   // Base64Url: .NET 9
string code = RandomNumberGenerator.GetString("ABCDEFGHJKMNPQRSTUVWXYZ23456789", 8);   // .NET 8
```

- Never use `Random`, `Random.Shared` or `Guid.NewGuid()` for secrets, tokens or session ids; `Random` is predictable. Use at least 128 bits of entropy for tokens.
- `GetInt32` avoids the modulo bias of `next % n`.
- Non-security randomness (shuffling a UI list, jitter): [numerics-dates.md](numerics-dates.md).

## CryptographicOperations helpers

- `FixedTimeEquals(ReadOnlySpan<byte>, ReadOnlySpan<byte>)`: constant-time compare for MACs, tokens, password hashes. Length differences still return quickly (lengths are not secret). `FixedTimeEquals(ReadOnlySpan<byte>, byte)` compares against a single byte `.NET 11`.
- `ZeroMemory(Span<byte>)`: clears a buffer without the compiler eliding it.
- `HashData`, `HmacData` for runtime-selected algorithms (`.NET 9`).
- Do not use `SecureString` in new code: Microsoft does not recommend it for new development, and on .NET (Core) its contents are not encrypted in memory, so it gives false assurance. Use `byte[]` or `char[]` buffers you clear promptly, and keep secrets short-lived in memory.

## X.509 certificates and PEM

```csharp
X509Certificate2 cert = X509CertificateLoader.LoadPkcs12FromFile(pfxPath, password);   // .NET 9
X509Certificate2 pub = X509CertificateLoader.LoadCertificateFromFile(cerPath);         // .NET 9
X509Certificate2 fromPem = X509Certificate2.CreateFromPem(certPem, keyPem);            // .NET 5
```

- `X509CertificateLoader` `.NET 9`: "one method, one purpose" loading (`LoadCertificate*`, `LoadPkcs12*`) instead of the content-sniffing `X509Certificate2` constructors, which are obsolete for loading from bytes or files (SYSLIB0057). It narrows input to formats that work on every OS and accepts `Pkcs12LoaderLimits`. Prefer it in all new code and migrate callers.
- PEM: `PemEncoding.Find` and `PemEncoding.Parse` (`.NET 5`), `PemEncoding.FindUtf8(ReadOnlySpan<byte>)` for ASCII or UTF-8 bytes without a string round trip (`.NET 10`).
- Thumbprints: `X509Certificate2Collection.FindByThumbprint(HashAlgorithmName.SHA256, thumbprint)` `.NET 10` (the old `Find(X509FindType.FindByThumbprint, ...)` is SHA-1 only and ambiguous for same-length hashes).
- PKCS#12 export: `ExportPkcs12(Pkcs12ExportPbeParameters.Pbes2Aes256Sha256, password)` `.NET 10` selects AES and SHA-256 instead of the 3DES default; use `Pkcs12ExportPbeParameters.Pkcs12TripleDesSha1` only for readers that need it, or pass `PbeParameters` for full control.
- Validate chains with `X509Chain` and an explicit `X509ChainPolicy` (revocation mode, trust mode `CustomRootTrust` for private CAs). Chain building does not check the host name; `SslStream` and `HttpClient` do. See [networking-http.md](networking-http.md).
- Self-signed test certificates: `CertificateRequest`; never ship them.
- Keep private keys out of source control and images; load PFX passwords from a secret store.
- Use `X509KeyStorageFlags.EphemeralKeySet` for server-side processing where persisting keys is not wanted.

## Post-quantum cryptography

`.NET 10` adds NIST post-quantum algorithms: ML-KEM (FIPS 203), ML-DSA (FIPS 204), SLH-DSA (FIPS 205). The types do not derive from `AsymmetricAlgorithm`; keys are created through static methods and expose a static `IsSupported`.

| Type | Role |
|---|---|
| `MLKem` (`MLKemAlgorithm.MLKem768`) | Key encapsulation: derive a shared secret (use `Encapsulate` and `Decapsulate`) |
| `MLDsa` | Lattice-based signatures |
| `SlhDsa` | Hash-based signatures |
| `CompositeMLDsa`, `CompositeMLDsaAlgorithm` | Hybrid ML-DSA plus classical signature (IETF draft; draft 8 at .NET 10 GA) |
| `CompositeMLKem` `.NET 11`, experimental (SYSLIB5006) | Hybrid KEM; check `CompositeMLKem.IsAlgorithmSupported` |
| `Hpke`, `HpkeSuite` `.NET 11`, experimental (SYSLIB5009) | Hybrid Public Key Encryption |

```csharp
if (!MLDsa.IsSupported)
{
    throw new PlatformNotSupportedException("ML-DSA requires OpenSSL 3.5 or newer, or Windows CNG with PQC support.");
}

using MLDsa key = MLDsa.ImportFromPem(privateKeyPem);
byte[] signature = key.SignData(data);                 // allocating overload
bool valid = key.VerifyData(data, signature);

using MLKem kem = MLKem.GenerateKey(MLKemAlgorithm.MLKem768);
string publicKeyPem = kem.ExportSubjectPublicKeyInfoPem();
```

- Availability: OpenSSL 3.5 or newer, or Windows CNG with PQC support. Always branch on `IsSupported`; there is no managed fallback.
- `MLKem` itself is not marked experimental, but some members are, and so are HashML-DSA ("PreHash": `SignPreHash`, `VerifyPreHash` take a dotted OID string) and external-mu signing (`SignMu`, `VerifyMu`) until the standards settle. Expect experimental-diagnostic warnings and API churn.
- Composite and hybrid types track IETF drafts that can change; do not persist their wire formats long term.
- `EnvelopedCms` can encrypt to pure ML-KEM recipients on non-Windows platforms only `.NET 11`.
- Start with hybrid schemes and crypto-agility (algorithm identifiers stored with data) rather than a hard switch; plan certificates and protocols (TLS, X.509) separately because library support lags.

## Platform support

| Feature | Requirement |
|---|---|
| SHA-3 | Linux with OpenSSL 1.1.1 or newer; Windows 11 build 25324 or newer |
| KMAC | Linux with OpenSSL 3.0 or newer; Windows 11 build 26016 or newer |
| ML-KEM, ML-DSA, SLH-DSA | OpenSSL 3.5 or newer; Windows CNG with PQC support |
| `AesGcm` and `ChaCha20Poly1305` on Apple | iOS and tvOS 13 and newer, Mac Catalyst; GCM tag fixed at 16 bytes |
| OpenSSL providers (`SafeEvpPKeyHandle.OpenKeyFromProvider`) | OpenSSL 3 (`tpm2`, `pkcs11` providers) `.NET 9` |

## Secrets handling

- No secrets in source, config committed to git, container layers, logs, exception messages or URLs.
- Development: `dotnet user-secrets` (unencrypted, per-user; see [hosting-di-configuration.md](hosting-di-configuration.md)).
- Production: a key vault or platform secret store with managed identity; inject through environment variables or a configuration provider; rotate regularly.
- ASP.NET Core Data Protection is for protecting cookies, antiforgery tokens and short-lived payloads, not for long-term data encryption or as a general vault: [../aspnetcore/security-auth.md](../aspnetcore/security-auth.md).
- Log redaction and classification for sensitive values: [logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md).
- Validate untrusted input sizes before hashing or decrypting; unbounded input is a denial-of-service vector.

## Additions by release

| Release | Cryptography |
|---|---|
| .NET 5 | `SHA256.HashData` one-shot, PEM import, `PemEncoding`, `X509Certificate2.CreateFromPem` |
| .NET 6 | `Rfc2898DeriveBytes.Pbkdf2`, one-shot HMAC |
| .NET 7 | `Export*Pem` methods, `HashDataAsync` |
| .NET 8 | SHA-3, `RandomNumberGenerator.GetItems/Shuffle/GetString/GetHexString`, `AesGcm` tag-size constructor, OpenSSL engine APIs |
| .NET 9 | `X509CertificateLoader`, `CryptographicOperations.HashData`, KMAC, OpenSSL provider keys, CNG VBS flags |
| .NET 10 | `MLKem`, `MLDsa`, `SlhDsa`, `CompositeMLDsa`, `FindByThumbprint`, `PemEncoding.FindUtf8`, `ExportPkcs12` encryption choice, AES-KWP (padded key wrap) |
| .NET 11 | `X25519DiffieHellman`, unpadded AES key wrap, `FixedTimeEquals(span, byte)`, `CompositeMLKem` and `Hpke` (experimental), ML-KEM CMS recipients |

## Sources

- [What's new in .NET libraries for .NET 8 (runtime page)](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-8/runtime)
- [What's new in .NET libraries for .NET 9](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries)
- [What's new in .NET libraries for .NET 10](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries)
- [What's new in .NET libraries for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries)
- [.NET cryptography model](https://learn.microsoft.com/en-us/dotnet/standard/security/cryptography-model)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
