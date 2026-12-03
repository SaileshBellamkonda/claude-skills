# CLI and configuration crates

clap 4 derive, shell completions, layered configuration, fail-fast validation, secrets in config, progress/prompts, and
exit codes.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Defaults
- clap derive
- Completions
- Config layering
- Fail-fast validation and secrets
- Progress and prompts
- Exit codes
- Feature flags
- Pitfalls
- Performance notes
- Sources

## Defaults

Default: `clap` (derive) for arguments; layer config as defaults < file < environment < CLI flags; validate once at
startup and exit non-zero with every problem listed; wrap secrets in `secrecy`. `gumdrop` is unmaintained
(RUSTSEC-2026-0214). Project conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| clap | 4.6.10 | 1.85 | argument parsing (derive), env fallbacks, help/version |
| clap_complete | 4.6.12 | 1.85 | shell completion scripts |
| figment | 0.10.19 | none declared | typed layered config (providers merged in order) |
| config | 0.15.27 | 1.88 | layered config builder (file/env sources) |
| secrecy | 0.10.3 | 1.60 | secret wrappers with redacted `Debug` and zeroize-on-drop |
| indicatif | 0.18.6 | 1.85 | progress bars and spinners |
| dialoguer | 0.12.0 | 1.66 | confirm/select/input prompts |

## clap derive

`clap = { version = "=4.6.10", features = ["derive", "env"] }`. `Parser` on the top struct, `Subcommand` on the command
enum, `Args` for a reusable group, `ValueEnum` for closed choices. Doc comments become help text. `global = true` makes
a flag valid after any subcommand.

```rust
use std::path::PathBuf;

use clap::{Args, CommandFactory, Parser, Subcommand, ValueEnum};

#[derive(Debug, Parser)]
#[command(version, about = "Example tool", propagate_version = true)]
struct Cli {
    /// Config file (also read from APP_CONFIG).
    #[arg(long, short, env = "APP_CONFIG", global = true)]
    config: Option<PathBuf>,
    /// Increase log verbosity (-v, -vv).
    #[arg(short, long, action = clap::ArgAction::Count, global = true)]
    verbose: u8,
    #[command(subcommand)]
    command: Command,
}

#[derive(Debug, Subcommand)]
enum Command {
    /// Start the server.
    Serve(ServeArgs),
    /// Print the effective configuration.
    Show {
        #[arg(long, value_enum, default_value_t = Format::Text)]
        format: Format,
    },
}

#[derive(Debug, Args)]
struct ServeArgs {
    #[arg(long, env = "APP_PORT", default_value_t = 8080, value_parser = clap::value_parser!(u16).range(1024..))]
    port: u16,
}

#[derive(Debug, Clone, Copy, ValueEnum)]
enum Format {
    Text,
    Json,
}

fn main() {
    let cli = Cli::parse_from(["app", "-v", "serve", "--port", "9000"]);
    println!("{cli:?}");
}

#[test]
fn cli_is_well_formed() {
    Cli::command().debug_assert();
}
```

Precedence is flag > env > `default_value`; validate with `value_parser` (ranges, parse fns) instead of post-hoc
checks; keep the `debug_assert()` test so malformed definitions fail in CI. Parse errors exit with code 2 and
`--help`/`--version` exit 0; `Cli::try_parse()` returns the error when you need to control output. `Command::Show {
format }` and `Json` are unused in the example only because it is trimmed.

## Completions

`clap_complete::generate` prints a script for `bash`, `zsh`, `fish`, `elvish`, or `powershell`; `Shell` implements
`ValueEnum`, so it works directly as an argument type.

```rust
use clap::{CommandFactory, Parser};
use clap_complete::{generate, Shell};

#[derive(Parser)]
#[command(name = "app")]
struct Cli {
    #[arg(long)]
    shell: Option<Shell>,
}

fn main() {
    let cli = Cli::parse_from(["app", "--shell", "bash"]);
    if let Some(shell) = cli.shell {
        generate(shell, &mut Cli::command(), "app", &mut std::io::stdout());
    }
}
```

## Config layering

Order, lowest to highest: built-in defaults, config file, environment variables, command-line flags. Keep one typed
`Config` struct as the only thing the rest of the program sees.

| Option | Pick when | Notes |
|---|---|---|
| `figment` | default for typed layering | `Figment::from(Serialized::defaults(..)).merge(Toml::file(..)).merge(Env::prefixed(..))`; features `toml`, `env` |
| `config` | existing use, many file formats | `Config::builder().add_source(..)`; default features pull json/yaml/ini/ron/json5, so use `default-features = false, features = ["toml"]` |
| hand-rolled | one file + a few env vars | `serde` + `toml::from_str`, then overlay `std::env::var` and CLI `Option<T>` fields |

```rust
use figment::providers::{Env, Format, Serialized, Toml};
use figment::Figment;
use serde::{Deserialize, Serialize};

#[derive(Debug, Serialize, Deserialize)]
struct Config {
    host: String,
    port: u16,
}

// Later providers override earlier ones: defaults < file < environment.
fn load() -> Result<Config, Box<figment::Error>> {
    Figment::from(Serialized::defaults(Config { host: "127.0.0.1".into(), port: 8080 }))
        .merge(Toml::file("app.toml"))
        .merge(Env::prefixed("APP_"))
        .extract()
        .map_err(Box::new)
}

fn main() {
    println!("{:?}", load().unwrap());
}
```

Merge CLI flags last as a `Serialized` of only the flags the user passed (`Option<T>` + `skip_serializing_if =
"Option::is_none"`), so an absent flag never overwrites the file value. Use `deny_unknown_fields` on the config type so
typos fail loudly. `figment` 0.10.19 depends on `toml` 0.8, so a project also using `toml` 1.x links both.

## Fail-fast validation and secrets

Deserialize into a raw type, then validate into the checked config (`TryFrom` or a function); collect every error,
print them, and exit non-zero before opening sockets or databases. Use `secrecy::SecretString`: its `Debug` prints
`[REDACTED]`, the value is zeroized on drop, and the only way to read it is `expose_secret()`, so every use is
greppable. Feature `serde` enables `Deserialize` for it.

```rust
use secrecy::{ExposeSecret, SecretString};
use serde::Deserialize;

#[derive(Deserialize)]
struct RawConfig {
    listen: String,
    workers: usize,
    api_token: SecretString,
}

fn validate(raw: &RawConfig) -> Result<std::net::SocketAddr, Vec<String>> {
    let mut errs = Vec::new();
    let listen = raw.listen.parse().map_err(|e| errs.push(format!("listen: {e}"))).ok();
    if raw.workers == 0 {
        errs.push("workers must be at least 1".into());
    }
    listen.filter(|_| errs.is_empty()).ok_or(errs)
}

fn main() -> std::process::ExitCode {
    let json = r#"{"listen":"127.0.0.1:8080","workers":2,"api_token":"s3cret"}"#;
    let raw: RawConfig = serde_json::from_str(json).expect("fixture");
    match validate(&raw) {
        Ok(addr) => {
            println!("{addr} {}", raw.api_token.expose_secret().len());
            std::process::ExitCode::SUCCESS
        }
        Err(errs) => {
            eprintln!("invalid configuration: {}", errs.join("; "));
            std::process::ExitCode::from(78)
        }
    }
}
```

Never derive `Debug`/`Serialize` on a raw `String` secret, never format `expose_secret()` into logs, and never take
secrets as flags (they show in process listings).

## Progress and prompts

`indicatif::ProgressBar` draws only when stderr is a terminal: `ProgressBar::new(len)`, `pb.inc(1)` per item,
`pb.finish_with_message("done")`. `dialoguer::{Confirm, Select, Input}` read the terminal: never prompt when stdin is
not interactive (check `std::io::IsTerminal`), and offer `--yes` for scripts.

## Exit codes

`fn main() -> ExitCode` returning `ExitCode::SUCCESS` / `ExitCode::from(n)`; avoid `std::process::exit` (skips
destructors). Convention: 0 success, 1 runtime failure, 2 usage error (clap's own), 64-78 `sysexits` for distinct
causes (78 = configuration). Errors to stderr, results to stdout.

## Feature flags

- `clap`: `derive` and `env` are opt-in; defaults are `std`, `color`, `help`, `usage`, `error-context`, `suggestions`.
  Add `wrap_help` (terminal-width help) or `string` (owned-string attributes) only when needed.
- `config`: disable default features and enable only the formats you read. `secrecy`: `serde` for `Deserialize`.
- Keep argument parsing in the binary crate; libraries should not depend on `clap`.

## Pitfalls

- A flag with both `env` and `default_value` hides whether the user set it; use `Option<T>` when layering with files.
- Environment variables are strings: parse with `value_parser`; libraries should not read `std::env::var`.

## Performance notes

- Parsing and config loading run once at startup; optimize for clarity (clap derive adds compile time).

## Sources

- https://docs.rs/clap/4.6.10/clap/
- https://docs.rs/clap_complete/4.6.12/clap_complete/
- https://docs.rs/figment/0.10.19/figment/
- https://docs.rs/config/0.15.27/config/
- https://docs.rs/secrecy/0.10.3/secrecy/
- https://docs.rs/indicatif/0.18.6/indicatif/
- https://docs.rs/dialoguer/0.12.0/dialoguer/
- https://rustsec.org/advisories/RUSTSEC-2026-0214

Verified against Rust 1.100.1, clap 4.6.10, clap_complete 4.6.12, figment 0.10.19, config 0.15.27, secrecy 0.10.3, indicatif 0.18.6, dialoguer 0.12.0 on 2026-12-03.
