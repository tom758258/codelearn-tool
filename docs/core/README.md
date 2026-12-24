# CodeLearn Tool Core

## Purpose and responsibilities

The independent Rust library owns toolchain discovery, compilation, execution, debugging and process supervision. It has no Tauri or frontend dependency. Desktop uses it through a local path dependency; Core has no CLI or Worker.

## Package contents

The root Cargo workspace owns `crates/codelearn-tool-core` and excludes the independent Desktop package.

| Module | Responsibility |
| --- | --- |
| `build` | Build requests, compile/link and artifact ownership |
| `run` | Run requests, raw I/O, cancellation and results |
| `debug` | GDB/MI3 sessions, events, breakpoints and inspection |
| `toolchain` | Discovery and validation |
| `toolchain_setup` | Read-only MSYS2 assessment |
| Private support | Process, temporary directory and runtime-file handling |

## Public API and entry points

| Entry point | Contract |
| --- | --- |
| `toolchain::discover(&DiscoveryRequest)`, `validate` | Returns candidates or individual validation; caller selects a tool |
| `toolchain_setup::locate`, `tool_paths`, `assess` | Read-only MSYS2 path checks and assessment |
| `build::compile(&BuildRequest)` | Returns `BuildResult`, with artifact only on success |
| `run::start(RunRequest)` | Starts a `RunSession` or returns `RunStartError` |
| `debug::start(DebugRequest)` | Starts a `DebugSession` or returns `DebugStartError` |

## Toolchain discovery and validation

Core callers explicitly select an absolute GCC executable path and provide existing, separate Workspace and CodeLearnTemp directories. Selected `.c` files, logical source directories, and include directories must resolve inside the Workspace. Text input is compiled from a private snapshot and may link additional selected `.c` files. GCC is validated by a real compile/link; GDB is checked independently for version/startup only. Discovery suggests usable candidates in explicit-path, PATH, then common-location order and never selects one automatically.

GDB validation is a version/startup check, not an MI3 capability guarantee; Debug checks MI3 when launched.

## Toolchain setup

Windows MSYS2 UCRT64 is assessed through read-only queries. No install, update or PATH change is performed; see [Toolchain setup](../toolchain-setup.md).

## Build

Construct `BuildRequest::new(workspace_root, temp_root, gcc, source)` and pass it to `build::compile`. Select the primary and additional C files and include directories explicitly.

Each build uses C11 with `-Wall -Wextra -g -O0 -fdiagnostics-color=never`, preserves raw output and source paths, and has a configurable timeout (60 seconds by default). Only success returns a `BuildArtifact`; clones retain its executable and snapshot until the final drop. Keep a clone of `BuildResult.cleanup` to inspect directory cleanup errors after release. Core deletes only its own build subdirectory. Crashes may leave files; no startup scavenging or build cache is provided.

## Build artifacts and cleanup

The successful artifact exposes `executable()` and `directory()`; retain its lifetime while consuming the executable. Cleanup is observable through the shared report, including after final drop.

## Run

Core callers can run a `BuildArtifact` with `run::start(RunRequest::new(artifact, workspace_root))`, request cancellation through `session.stop()` or a shareable `stop_handle()`, and collect the result with `session.wait()`. Dropping a session requests stop without waiting for cleanup. Stdin is pre-supplied bytes and closes after writing; stdout/stderr are drained concurrently as raw bytes and returned after cleanup. Timeout defaults to 30 seconds and accepts any positive `Duration`. Output is limited to a fixed **25 MiB combined** across stdout/stderr; exceeding it terminates the controlled processes and retains only the allowed bytes. Nonzero exit codes remain normal process exits. Start errors, execution errors, and process cleanup errors are reported separately.

Each run uses a fresh working directory within its artifact. Optionally select an `input_root` inside the Workspace and explicit relative `input_files`; only those files are copied, preserving their directory structure. Changes to the copies do not overwrite the source files. Successful runs keep their directories until the final artifact reference is released; `RunResult.artifact` retains them while the result is alive. Files in these directories are temporary. Failed preparation/startup removes only the partial run directory where possible and reports cleanup failures.

If process cleanup fails, Core retries once using the existing finite waits. Recovery also removes a failed startup's partial run directory. If cleanup still cannot be confirmed, the supervisor stops retrying and releases its process handles; the entire artifact directory, including its other run directories, remains on disk after the final reference is released. The start error or run result and `BuildResult.cleanup` report the failures, retained path, and manual cleanup requirement. Confirm that all processes using that artifact have terminated before deleting it. There is no later automatic cleanup; OS failures may leave processes running or unreaped.

Runs reuse Windows Job Objects and Linux process groups, cleaning up controlled descendants after normal exit, stop, timeout, or output overflow. Pipe collection has a bounded cleanup period and reports pipes that remain open. If the OS refuses I/O cancellation, an existing pipe worker may remain blocked while owning its pipe and an artifact reference; this is reported as a cleanup failure. This is **not a sandbox**: student programs retain ordinary OS access, can access other files with absolute paths or `..`, and may escape process-group control. The output cap does not limit program memory, generated files, or total memory across multiple sessions.

## Debug

Core callers can debug a `BuildArtifact` with `debug::start(DebugRequest::new(artifact, gdb, workspace_root))`, explicitly selecting an absolute GDB path. Startup disables GDB init files and auto-loading, checks MI3 capabilities, and requests execution to `main`. Consume `session.take_events()` while using breakpoints, continue/step, pause, call stack, and frame variables. Command acceptance and a later `Stopped` event are separate; only the actual stop confirms main entry or completion of a step/pause. One local inferior uses all-stop mode; restart, attach, remote debugging, watch expressions, and interactive stdin are not provided.

Debugging uses the same selected runtime-file boundaries as Run, a separate working directory, pre-supplied stdin, and incremental raw stdout/stderr events, with a fixed **25 MiB combined** limit. Result data retains the artifact and errors without duplicating output. A slow/disconnected event consumer or oversized MI reply ends the session with an observable error. Startup, command, and running timeouts default to 15, 10, and 30 seconds, accept positive durations, and cannot be disabled; running time resets on each transition to Running and excludes stopped time. Stop and Drop request asynchronous cleanup.

On Windows, Core uses an existing short-name path for the same debug working directory when available. If Windows provides no usable short name, GDB can still fail to launch from paths its code page cannot represent.

Debug cleanup uses the existing Windows Job Object; Linux uses an exclusive session and pidfds because GDB creates separate inferior process groups. Linux requires `/proc` and pidfd support (available on the Ubuntu 24.04 target). The host init/reaper must collect orphaned exited processes; Core does not change the application's global subreaper setting. If processes remain after finite cleanup, including zombies awaiting host reaping, cleanup errors are reported and the artifact is retained. This is process supervision, not a sandbox.

## Process supervision and safety

Compiler supervision uses Windows Job Objects or Linux process groups, including descendant cleanup on timeout and normal compiler exit. Output is captured in private files to avoid pipe deadlocks. GCC inherits the process environment and manages its own intermediate-file locations. Supervision and canonical path checks are not an OS sandbox and do not contain processes that deliberately escape their managed group, or all indirect header/library access.

## Errors and limitations

Distinguish a build failure from a Run/Debug start error, outcome and cleanup report. A successful process result does not prove cleanup succeeded; preserve both the original error and retained artifact path for manual inspection. Core is not a security sandbox.

## Development and testing

From the repository root:

```sh
cargo fmt --all --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo test --workspace --locked
cargo build --workspace --locked
```

Default tests cover path boundaries, Windows artifact cleanup and compiler process supervision without requiring GCC/GDB. The Windows path-alias case requires permission to create temporary junctions.

Real GCC checks are opt-in: set `CODELEARN_TEST_GCC` to an existing absolute GCC path, then run `cargo test --workspace --locked --test build -- --ignored --nocapture`. Optionally set `CODELEARN_TEST_GDB` to check a real GDB, and `CODELEARN_TEST_REQUIRE_PATH=1` to require the selected GCC to also be discovered through the current PATH. These checks compile synthetic sources without executing the resulting programs. Tools are never installed automatically.

To validate execution with synthetic C programs, set `CODELEARN_TEST_GCC` as above and run `cargo test --workspace --locked --test run -- --ignored --nocapture`. Three grouped integration tests cover raw I/O and selected input files, path/start failures and artifact lifetime, stop/timeout/drop and descendants, and the combined output boundary. The Linux cleanup check also uses a bounded descendant that deliberately leaves its process group. The existing conditional Core integration steps run these checks on Windows and Linux using their existing toolchains; documentation-only and UI-only changes do not enable them.

For real debug checks, select both `CODELEARN_TEST_GCC` and `CODELEARN_TEST_GDB`, then run `cargo test --workspace --locked --test debug -- --ignored --nocapture`. Three grouped tests cover session operations, I/O and limits, and process/resource lifetime. They run in the existing conditional Core toolchain steps on both platforms. A Linux container needs an init that reaps orphaned exited processes, as a normal desktop host does; a reaper used by a local test environment is not a Core dependency or a substitute for Core terminating the processes.

For the read-only MSYS2 integration check on Windows, set `CODELEARN_TEST_MSYS2` to an existing MSYS2 root and run `cargo test --workspace --locked --test toolchain_setup -- --ignored --nocapture`. CI runs this only when the Core integration path filter matches.

## Related documentation

- [Project README](../../README.md)
- [Desktop](../desktop/README.md)
- [Course format](../course-format.md)
- [Toolchain setup](../toolchain-setup.md)
