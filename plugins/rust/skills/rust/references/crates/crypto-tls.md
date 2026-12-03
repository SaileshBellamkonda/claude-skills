# Cryptography and TLS crates

rustls provider and trust-store selection, tokio-rustls, rcgen for tests, RustCrypto primitives, constant-time
comparison, and key-material hygiene.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12. Related:
`references/cargo/supply-chain-security.md`.

## Contents

- Defaults
- rustls and tokio-rustls
- Trust roots and certificates
- RustCrypto primitives
- Constant time, zeroize, secrets
- FIPS and provider notes
- Feature flags
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

## Defaults

Default: `rustls` with an explicitly chosen provider (`aws-lc-rs`) and the platform certificate verifier; high-level
AEAD APIs for encryption, `argon2` for password hashing, `ed25519-dalek` for signatures, `subtle` for comparisons,
`zeroize` for key material. Never implement a primitive or a protocol yourself. Project conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| rustls | 0.23.47 | 1.71 | TLS 1.2/1.3 (0.24 is dev-only; do not depend on it) |
| tokio-rustls | 0.26.6 | 1.71 | async `TlsAcceptor`/`TlsConnector` |
| rustls-platform-verifier | 0.7.1 | 1.85 | OS trust store and verification |
| webpki-roots | 1.0.12 | 1.71 | embedded Mozilla roots (containers without a trust store) |
| aws-lc-rs / ring | 1.19.0 / 0.17.14 | 1.71 / 1.66 | crypto providers (`ring` is maintained by the rustls team) |
| rcgen | 0.14.10 | 1.88 | generate test certificates |
| sha2 / hmac | 0.11.3 / 0.13.0 | 1.88 / 1.85 | hashing, MAC (0.11.2 of sha2 is yanked) |
| aes-gcm / chacha20poly1305 | 0.11.1 / 0.11.0 | 1.85 | AEAD |
| argon2 | 0.6.0 | 1.85 | password hashing |
| ed25519-dalek | 3.0.0 | 1.85 | signatures |
| zeroize / subtle / secrecy | 1.9.2 / 2.6.1 / 0.10.3 | 1.85 / none / 1.60 | wipe memory / constant time / secret wrappers |

`rustls-pemfile` is unmaintained (RUSTSEC-2025-0134): parse PEM with `rustls-pki-types`' `PemObject` trait.

## rustls and tokio-rustls

Build configs with `builder_with_provider(..)` rather than relying on a process-wide default: the choice is visible in
code and cannot silently depend on which crate enabled which provider feature. Pick
`with_safe_default_protocol_versions` (TLS 1.3 and 1.2). Share one `Arc<ClientConfig>`/`Arc<ServerConfig>` for the
process.

```rust
use std::sync::Arc;

use rustls::crypto::aws_lc_rs;
use rustls::pki_types::pem::PemObject;
use rustls::pki_types::{CertificateDer, PrivateKeyDer};
use rustls::{ClientConfig, RootCertStore, ServerConfig};
use tokio_rustls::{TlsAcceptor, TlsConnector};

fn client_config() -> Result<ClientConfig, rustls::Error> {
    let provider = Arc::new(aws_lc_rs::default_provider());
    let roots = RootCertStore { roots: webpki_roots::TLS_SERVER_ROOTS.to_vec() };
    Ok(ClientConfig::builder_with_provider(provider)
        .with_safe_default_protocol_versions()?
        .with_root_certificates(roots)
        .with_no_client_auth())
}

fn server_config(cert_pem: &str, key_pem: &str) -> Result<ServerConfig, Box<dyn std::error::Error>> {
    let certs = CertificateDer::pem_slice_iter(cert_pem.as_bytes()).collect::<Result<Vec<_>, _>>()?;
    let key = PrivateKeyDer::from_pem_slice(key_pem.as_bytes())?;
    let provider = Arc::new(aws_lc_rs::default_provider());
    Ok(ServerConfig::builder_with_provider(provider)
        .with_safe_default_protocol_versions()?
        .with_no_client_auth()
        .with_single_cert(certs, key)?)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    // rcgen: test-only self-signed certificate.
    let ck = rcgen::generate_simple_self_signed(vec!["localhost".to_owned()])?;
    let server = server_config(&ck.cert.pem(), &ck.signing_key.serialize_pem())?;
    let _acceptor = TlsAcceptor::from(Arc::new(server));
    let _connector = TlsConnector::from(Arc::new(client_config()?));
    Ok(())
}
```

For mutual TLS, replace `with_no_client_auth()` with a client-certificate verifier built from a trusted CA store, and
authorize on the verified identity, not merely on "a certificate was presented". Set handshake and I/O timeouts around
`accept`/`connect` calls; tokio-rustls does not add any.

## Trust roots and certificates

| Source | Use when |
|---|---|
| `rustls-platform-verifier` (`BuilderVerifierExt::with_platform_verifier()`) | default for clients: honors the OS store, enterprise roots, and revocation policy |
| `webpki-roots` (`TLS_SERVER_ROOTS`) | minimal/scratch containers with no CA bundle; roots update only with crate releases |
| custom `RootCertStore` | private PKI: add only your CA, not the whole public store |

Platform verifier (trait `rustls_platform_verifier::BuilderVerifierExt`, compile-checked): replace
`with_root_certificates(..)` in the builder chain with `.with_platform_verifier()?`.

Never use `ClientConfig::dangerous()` verifiers (accept-all, skip hostname) outside a test double, and never enable
`KeyLogFile` / set `key_log` in production: it writes session secrets to disk. Set `ServerName` from the configured
hostname, not from the response. Keep key files mode 0600 and rotate before expiry.

## RustCrypto primitives

Use high-level, misuse-resistant APIs: AEAD (`aes-gcm`, `chacha20poly1305`) rather than raw block ciphers or manual MAC
composition; `argon2` (Argon2id) for password hashes; `hmac` for keyed MACs; `sha2` for digests. The 2026 generation
(`digest` 0.11, `aead` 0.6, edition 2024) changed several APIs: digest outputs no longer implement `LowerHex`, and key
and nonce generation use the `Generate` trait.

```rust
use hmac::{Hmac, KeyInit, Mac};
use sha2::{Digest, Sha256};

type HmacSha256 = Hmac<Sha256>;

fn main() {
    let digest = Sha256::digest(b"hello");
    let hex: String = digest.iter().map(|b| format!("{b:02x}")).collect(); // `{:x}` on the array was removed
    println!("{hex}");

    let mut mac = <HmacSha256 as KeyInit>::new_from_slice(b"key").expect("any key length");
    mac.update(b"message");
    let tag = mac.finalize().into_bytes();

    let mut check = <HmacSha256 as KeyInit>::new_from_slice(b"key").unwrap();
    check.update(b"message");
    assert!(check.verify_slice(&tag).is_ok()); // constant-time verification; never compare tags with `==`
}
```

```rust
use aes_gcm::aead::{Aead, Generate, Key, KeyInit, Payload};
use aes_gcm::{Aes256Gcm, Nonce};

fn main() -> Result<(), aes_gcm::Error> {
    let key = Key::<Aes256Gcm>::generate();
    let cipher = Aes256Gcm::new(&key);
    let nonce = Nonce::generate(); // MUST be unique per message under one key: random 96-bit or a counter
    let aad = b"header"; // authenticated, not encrypted: bind context such as user id and format version
    let ct = cipher.encrypt(&nonce, Payload { msg: b"secret", aad })?;
    assert_eq!(cipher.decrypt(&nonce, Payload { msg: &ct, aad })?, b"secret");
    Ok(())
}
```

`chacha20poly1305` has the same API (`ChaCha20Poly1305`) and is faster without AES hardware. Random 96-bit nonces are
safe for about 2^32 messages per key; beyond that use a counter nonce, a rotating key, or XChaCha20. Store the nonce
with the ciphertext (it is not secret) and return one generic error on decryption failure.

```rust
use argon2::password_hash::phc::PasswordHash;
use argon2::password_hash::{PasswordHasher, PasswordVerifier};
use argon2::Argon2;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let argon2 = Argon2::default(); // Argon2id; raise memory/time cost to your latency budget
    let phc = argon2.hash_password(b"correct horse")?.to_string(); // random salt, PHC string
    let parsed = PasswordHash::new(&phc)?;
    assert!(argon2.verify_password(b"correct horse", &parsed).is_ok());
    Ok(())
}
```

Hash passwords on `spawn_blocking`: Argon2 deliberately takes tens of milliseconds and megabytes. `ed25519-dalek` 3.0
(`SigningKey::from_bytes`, `Signer`, `Verifier`) has no `std` feature and an opt-in `rand_core`: derive the seed from
`rand::rng()` or `getrandom` yourself.

## Constant time, zeroize, secrets

```rust
use ed25519_dalek::{Signature, Signer, SigningKey, Verifier};
use rand::RngExt;
use subtle::ConstantTimeEq;
use zeroize::{Zeroize, Zeroizing};

fn main() {
    let seed: Zeroizing<[u8; 32]> = Zeroizing::new(rand::rng().random()); // wiped on drop
    let signing_key = SigningKey::from_bytes(&seed);
    let sig: Signature = signing_key.sign(b"message");
    assert!(signing_key.verifying_key().verify(b"message", &sig).is_ok());

    let (a, b) = ([1u8; 32], [1u8; 32]);
    assert!(bool::from(a.ct_eq(&b))); // constant-time equality for secrets, MACs, tokens

    let mut buf = Vec::with_capacity(64); // size once: growth leaves stale copies that zeroize cannot reach
    buf.extend_from_slice(b"key bytes");
    buf.zeroize();
}
```

`zeroize` wipes the memory it owns; it cannot scrub copies left by `Vec` reallocation, moves, swap, or core dumps, so
size buffers up front and keep secrets in `Zeroizing<..>`/`secrecy` wrappers with redacted `Debug`. Use `subtle`
(`ct_eq`) for comparing secrets, tags, and tokens; `==` short-circuits and leaks timing. Randomness for keys, nonces,
and tokens comes from the OS CSPRNG (`rand::rng()`, `getrandom`), never from a seeded or time-based generator.

## FIPS and provider notes

rustls 0.23's default provider is `aws-lc-rs`; `ring` is an opt-in alternative (`default-features = false`, features
`ring`, `std`, `tls12`). Both are fine; pick one and name it in `builder_with_provider`. For FIPS, enable `aws-lc-rs`'s
`fips` feature (links `aws-lc-fips-sys`; the build needs CMake and Go) and rustls' `fips` feature, then use
`rustls::crypto::default_fips_provider()` and assert `ClientConfig::fips()`/`ServerConfig::fips()` at startup. Cargo
features are additive: if one crate uses `aws-lc-rs` default features and another enables `fips`, the build links both
modules and `aws-lc-rs` compiles under the FIPS cfg for every consumer. Find the enablers with `cargo tree -e features
-i aws-lc-rs`, and build FIPS artifacts from a graph where nothing else pulls the default module. rustls 0.24 (dev)
splits providers into separate crates.

## Feature flags

- rustls defaults: `aws_lc_rs`, `logging`, `prefer-post-quantum`, `std`, `tls12`; other features: `ring`, `fips`,
  `brotli`, `zlib`, `custom-provider`.
- aes-gcm defaults include `getrandom` (needed for `generate`); argon2 defaults: `alloc`, `getrandom`, `password-hash`;
  ed25519-dalek defaults: `fast`, `zeroize` (add `rand_core`, `pkcs8`, `pem`, `serde` as needed).

## Pitfalls

- Reusing a nonce under one key; comparing MACs/tokens with `==`; hashing passwords with plain SHA-2.
- Disabling certificate verification "temporarily"; logging keys, tokens, or plaintext.

## Recent breaking changes

| Change | Migration |
|---|---|
| sha2 0.10 -> 0.11, hmac 0.13: `digest` 0.11; type aliases became newtypes; features `asm`/`soft`/`std` removed | update imports; format digests manually |
| aes-gcm 0.10 -> 0.11, chacha20poly1305 0.11: `aead` 0.6, `AeadInOut`, `Generate` for keys and nonces | replace `generate_key`/`generate_nonce` helpers |
| argon2 0.6: feature `simple` is now `password-hash`; `PasswordHash` lives at `password_hash::phc` | import from `phc` |
| ed25519-dalek 2 -> 3: edition 2024, `std` feature removed, `signature` 3 | adjust features; supply RNG yourself |

## Performance notes

- Share configs and session caches (one `ServerConfig` per process keeps resumption working); reuse connections.
- Argon2 cost is intentional: tune it to your latency budget and keep it off the async executor.

## Sources

- https://docs.rs/rustls/0.23.47/rustls/ ; https://github.com/rustls/rustls/blob/main/CHANGELOG.md
- https://docs.rs/tokio-rustls/0.26.6/tokio_rustls/ ; https://docs.rs/rustls-platform-verifier/0.7.1/rustls_platform_verifier/
- https://docs.rs/webpki-roots/1.0.12/webpki_roots/ ; https://docs.rs/rcgen/0.14.10/rcgen/
- https://docs.rs/aws-lc-rs/1.19.0/aws_lc_rs/ ; https://docs.rs/ring/0.17.14/ring/
- https://docs.rs/sha2/0.11.3/sha2/ ; https://docs.rs/hmac/0.13.0/hmac/ ; https://docs.rs/aes-gcm/0.11.1/aes_gcm/
- https://docs.rs/chacha20poly1305/0.11.0/chacha20poly1305/ ; https://docs.rs/argon2/0.6.0/argon2/
- https://docs.rs/ed25519-dalek/3.0.0/ed25519_dalek/ ; https://docs.rs/zeroize/1.9.2/zeroize/ ; https://docs.rs/subtle/2.6.1/subtle/
- https://rustsec.org/advisories/RUSTSEC-2025-0134

Verified against Rust 1.100.1, rustls 0.23.47, tokio-rustls 0.26.6, rustls-platform-verifier 0.7.1, webpki-roots 1.0.12, rcgen 0.14.10, aws-lc-rs 1.19.0, ring 0.17.14, sha2 0.11.3, hmac 0.13.0, aes-gcm 0.11.1, chacha20poly1305 0.11.0, argon2 0.6.0, ed25519-dalek 3.0.0, zeroize 1.9.2, subtle 2.6.1, secrecy 0.10.3 on 2026-12-03.
