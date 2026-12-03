# no_std and embedded Rust

Writing `#![no_std]` crates and firmware: core/alloc, panic handlers, allocators, embedded-hal 1.0, runtimes and tooling.

Applies to: Rust 1.85-1.100.1, edition 2024; embedded-hal 1.0.0, cortex-m-rt 0.7.7, heapless 0.9.4, defmt 1.2.0,
embassy-executor 0.10.0, probe-rs 0.32.0. Optional add-on reference.

## Contents

- Layers: core, alloc, std
- Library crates that work with and without std
- Panic handler and allocator
- embedded-hal 1.0
- Runtime, linking and flashing
- embassy
- Logging and debugging
- Fixed-capacity collections and atomics
- Testing on the host
- Targets
- Pitfalls
- Sources

## Layers: core, alloc, std

| Layer | Needs | Provides |
|---|---|---|
| `core` | nothing | primitives, `Option`/`Result`, iterators, `fmt`, atomics, `mem`, slices, `str`, `Cell`/`RefCell` |
| `alloc` | a `#[global_allocator]` | `Vec`, `String`, `Box`, `Rc`, `Arc`, `BTreeMap`, `format!` |
| `std` | an OS | files, threads, `HashMap`, `Mutex`, time, I/O, `env` |

`#![no_std]` links `core` only; add `extern crate alloc;` for heap types. Default: stay in `core` and use fixed-capacity
types (`heapless`) unless a heap is genuinely needed. `HashMap`, `Mutex`, `Instant` and `println!` do not exist in
`core`/`alloc`.

## Library crates that work with and without std

Default pattern: a crate usable from firmware and host, with std as an additive feature.

```text
# Cargo.toml: [features] default = ["std"]; std = []; alloc = []   (features stay additive)
#![cfg_attr(not(feature = "std"), no_std)]
#[cfg(feature = "alloc")]
extern crate alloc;
```

Dependencies need `default-features = false` (or they re-enable std). Use `core::error::Error` (since 1.81) so one
error type serves both worlds; implement `std::error::Error` only behind `std`.

## Panic handler and allocator

A `no_std` binary must provide exactly one panic handler (a crate such as `panic-halt` 1.0.0 or `panic-probe` 1.0.0 does it
by being linked) and, for `alloc`, exactly one `#[global_allocator]`. Edition 2024: exported symbols use
`#[unsafe(no_mangle)]`; accessing `static mut` by reference is denied (`&raw mut`/atomics/`critical-section` instead).

```rust,ignore
// Bare-metal targets only.
use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    loop {} // or log and reset; never return
}
```

```rust,ignore
// embedded-alloc 0.7.0 (feature `llff` or `tlsf`) plus a critical-section implementation
// (Cortex-M single core: `critical-section-single-core` feature of `cortex-m`).
use embedded_alloc::LlffHeap as Heap;

#[global_allocator]
static HEAP: Heap = Heap::empty();

fn init_heap() {
    unsafe { embedded_alloc::init!(HEAP, 4096) }; // SAFETY: once, before any allocation
}
```

Prefer no heap in firmware that must not fail on OOM; otherwise size it from measurements.

Since 1.100 the allocator API is stable: take `A: alloc::alloc::Allocator` and use `Vec<T, A>`/`Box<T, A>` (`new_in`,
`with_capacity_in`) to place a subsystem in an arena or static pool, not the global heap. `Rc`/`Arc`/`BTreeMap` in a
custom allocator are still unstable. The arena is an `unsafe impl Allocator` (example in
`references/std/smart-pointers.md`); below MSRV 1.100 use a crate.

```rust
#![no_std]
extern crate alloc;

use alloc::alloc::Allocator;
use alloc::vec::Vec;

/// Copies `src` into memory from `alloc` (an arena or static pool), not the global heap.
pub fn copy_in<A: Allocator>(src: &[u8], alloc: A) -> Vec<u8, A> {
    let mut v = Vec::with_capacity_in(src.len(), alloc);
    v.extend_from_slice(src);
    v
}
```

## embedded-hal 1.0

Write drivers and application logic against the `embedded-hal` 1.0 traits (`digital::OutputPin`/`InputPin`,
`delay::DelayNs`, `i2c::I2c`, `spi::SpiDevice`, `pwm`, `adc` via `embedded-hal` or companion crates), never a vendor HAL
directly: the same code then runs on any chip and on the host with mocks. Async variants live in `embedded-hal-async`.
The 0.2 -> 1.0 redesign is not source compatible; use a compatibility shim only when mixing 0.2 drivers.

```rust
#![cfg_attr(not(test), no_std)]

use embedded_hal::delay::DelayNs;
use embedded_hal::digital::OutputPin;

/// Blinks `pin` `n` times. Generic over the traits, so it runs on any HAL and on the host.
pub fn blink<P: OutputPin, D: DelayNs>(pin: &mut P, delay: &mut D, n: u32) -> Result<(), P::Error> {
    for _ in 0..n {
        pin.set_high()?;
        delay.delay_ms(100);
        pin.set_low()?;
        delay.delay_ms(100);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::convert::Infallible;

    #[derive(Default)]
    struct MockPin(u32);
    impl embedded_hal::digital::ErrorType for MockPin {
        type Error = Infallible;
    }
    impl OutputPin for MockPin {
        fn set_low(&mut self) -> Result<(), Infallible> {
            self.0 += 1;
            Ok(())
        }
        fn set_high(&mut self) -> Result<(), Infallible> {
            self.0 += 1;
            Ok(())
        }
    }

    struct NoDelay;
    impl DelayNs for NoDelay {
        fn delay_ns(&mut self, _ns: u32) {}
    }

    #[test]
    fn blinks_twice() {
        let mut pin = MockPin::default();
        blink(&mut pin, &mut NoDelay, 2).unwrap();
        assert_eq!(pin.0, 4);
    }
}
```

## Runtime, linking and flashing

On Cortex-M, `cortex-m-rt` 0.7.7 supplies the vector table, startup code and `#[entry]`. You provide `memory.x`
(`FLASH` and `RAM` regions) and link with `-Tlink.x`; a peripheral access crate (PAC) or HAL for the chip supplies
interrupts (`device` feature of `cortex-m-rt`).

```toml
# .cargo/config.toml
[build]
target = "thumbv7em-none-eabihf"

[target.thumbv7em-none-eabihf]
rustflags = ["-C", "link-arg=-Tlink.x"]
runner = "probe-rs run --chip <CHIP_NAME>"   # `cargo run` flashes and attaches
```

```rust,ignore
#![no_std]
#![no_main]
use cortex_m_rt::entry;
use panic_halt as _; // links a panic handler

#[entry]
fn main() -> ! {
    loop {}
}
```

`probe-rs` 0.32.0 flashes, runs and debugs over SWD/JTAG probes (`probe-rs run`, `cargo embed`). Run `rustup target add
thumbv7em-none-eabihf` first; prefer `--release` for firmware (debug builds are often too big/slow).
RISC-V and ESP parts have their own runtimes and templates: follow the chip vendor's guide.

## embassy

`embassy` provides async/await for microcontrollers: `embassy-executor` 0.10.0 (cooperative executor, no heap),
`embassy-time` (timers), per-chip HALs (`embassy-stm32`, `embassy-nrf`, `embassy-rp`), and `embassy-sync` channels. Enable
the executor's platform feature (e.g. Cortex-M architecture) and a time driver. Default: use embassy for async I/O-heavy
firmware, RTIC or a plain interrupt/main loop for simple hard-real-time designs.

The entry is `#[embassy_executor::main] async fn main(spawner: Spawner)`; wait with
`Timer::after(Duration::from_millis(500))`. Tasks are `#[embassy_executor::task]` functions with static storage: no `Box`. Never block (busy-wait) in a task.

## Logging and debugging

`defmt` 1.2.0 is the standard deferred logging framework (format strings stay on the host): `defmt::info!`,
`#[derive(defmt::Format)]`, transport `defmt-rtt`, link arg `-C link-arg=-Tdefmt.x`, level via `DEFMT_LOG=info` at build
time. `panic-probe` reports panics through defmt. Flash, RTT and GDB attach go through `probe-rs`.

## Fixed-capacity collections and atomics

`heapless` 0.9.4 gives `Vec<T, N>`, `String<N>`, `Deque`, `spsc::Queue`, `IndexMap`, pools: capacity is a const, a full
`push` returns `Err(item)`.

```rust
#![no_std]

use heapless::Vec;

pub fn collect() -> Result<Vec<u8, 4>, u8> {
    let mut v: Vec<u8, 4> = Vec::new();
    for i in 0..4 {
        v.push(i)?; // Err(item) when full: no allocation, no panic
    }
    Ok(v)
}
```

`cfg(target_has_atomic = "8" | "16" | "32" | "64" | "ptr")` is set only when loads, stores AND compare-and-swap exist at
that width; `thumbv6m` lacks compare-and-swap, so `fetch_add` and `Arc` are unavailable there: use the `portable-atomic`
crate, `critical-section` + `Mutex<RefCell<_>>` (`critical_section::Mutex`), or channels. Share data with interrupts
through `critical-section` or atomics, never `static mut` references.

## Testing on the host

Keep logic in a `no_std` library over `embedded-hal` traits and test it on the host with `cargo test`
(`#![cfg_attr(not(test), no_std)]`, as above). In CI also run
`cargo check --lib --target thumbv7em-none-eabihf --no-default-features` (after `rustup target add`) to catch
accidental `std` use.

## Targets

| Target | Tier | Notes |
|---|---|---|
| `thumbv6m-none-eabi` | 2 | Cortex-M0/M0+; no atomic CAS |
| `thumbv7m-none-eabi`, `thumbv7em-none-eabi(hf)` | 2 | Cortex-M3; M4/M7 (hf = hardware float) |
| `thumbv8m.main-none-eabi` (+ `hf`) | 2 | Cortex-M33/M55 |
| `thumbv7a-none-eabi(hf)`, `thumbv7r-none-eabi(hf)`, `thumbv8r-none-eabihf` | 2 | bare Cortex-A/R in Thumb mode (confirm in platform support) |

All are `no_std`-only (`core`, optionally `alloc`).

## Pitfalls

- 1.99.1 (patch) fixes a missing `wcslen` symbol on UEFI and embedded targets: update if a link error mentions it.
- 1.100 compatibility: ABI-altering `-Ctarget-feature`/`-Ctarget-cpu` values on ARM are hard errors; ARMv7-A hardfloat
  targets no longer assume `VFPv3-D32` (pass `-Ctarget-feature=+d32` if the chip has it); SSE/AVX on an x86 softfloat
  target errors; Xtensa requires the windowed ABI (and exceptions).
- `unsafe extern "custom"` + `#[unsafe(naked)]` (stable since 1.100): asm-only entry or trampoline with its own calling
  convention, callable only from inline asm.
- Stack overflow is silent on bare metal: use `flip-link` or MPU guard pages.
- Firmware default: `opt-level = "s"`/`"z"`, `lto`, `panic = "abort"`; `debug = true` costs no flash.
- Keep interrupt handlers short; avoid `unwrap`/`core::fmt` in size-sensitive code.

## Sources

- https://docs.rust-embedded.org/book/
- https://doc.rust-lang.org/rustc/platform-support.html
- https://doc.rust-lang.org/std/alloc/trait.Allocator.html
- https://docs.rs/embedded-hal/1.0.0/embedded_hal/
- https://docs.rs/embedded-alloc/0.7.0/embedded_alloc/
- https://docs.rs/heapless/0.9.4/heapless/
- https://defmt.ferrous-systems.com/
- https://probe.rs/

Verified against Rust 1.100.1, embedded-hal 1.0.0, heapless 0.9.4, cortex-m-rt 0.7.7, embedded-alloc 0.7.0 on 2026-12-03.
