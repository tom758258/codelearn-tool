# Testing and validation guidelines

These guidelines supplement [AGENTS.md](../AGENTS.md). Choose tests for the implemented behavior and directly affected paths. Prefer a focused positive case, representative invalid/boundary/cleanup cases and faults through the actual entry point. Continue independent checks after a failure and rerun only the affected checks after correction. Do not automatically create a permanent regression framework. Use synthetic local inputs and isolated workspace, configuration and temporary directories. Never commit private paths, screenshots, raw logs or student work.

## Existing checks

Core (repository root):

```sh
cargo fmt --all --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo test --workspace --locked
cargo build --workspace --locked
```

Desktop (Node 24, from `apps/desktop`):

```sh
npm ci
npm run typecheck
npm run build
node --test tests/appearance.test.mjs
```

There is no general npm test script. Build the frontend before direct Tauri checks (repository root):

```sh
cargo fmt --manifest-path apps/desktop/src-tauri/Cargo.toml --check
cargo clippy --locked --manifest-path apps/desktop/src-tauri/Cargo.toml --all-targets -- -D warnings
cargo test --locked --manifest-path apps/desktop/src-tauri/Cargo.toml
```

For execution changes use existing opt-in real compiler/debugger tests with trusted absolute `CODELEARN_TEST_GCC` and `CODELEARN_TEST_GDB` paths, only with synthetic programs and appropriate platform permissions. Default tests do not require installing them. Follow the [Core README](core/README.md) and [Desktop README](desktop/README.md) for applicable commands. The bundled course check remains `python3 scripts/check_c_foundations.py`.

## Offline Help

Maintain the bilingual sources and three generated assets as described in the [Help maintenance guide](help/README.md). For a Help change, use an isolated Python environment at the repository root:

```sh
python -m pip install -r scripts/requirements-help.txt
python -B scripts/test_generate_help.py
python scripts/generate_help.py --check
```

The permanent Python tests exercise generation and its boundary conditions; the permanent Tauri Rust tests exercise Help target validation, navigation and session ownership. Temporary frontend/GUI tests are appropriate where needed; do not add a new permanent frontend framework merely to test Help.

| Changes | Minimum applicable verification |
| --- | --- |
| Handbook text | Bilingual review; regenerate, Python tests and sync. Reproduce the modified operations/examples. |
| Template/CSS | Generation, affected layout, interactions, language, theme and narrow viewport. Native where WebView behavior matters. |
| Generator | Positive/negative content, preview and write isolation, synchronization, representative rendered pages. |
| Button/window/close | Frontend, Rust tests and affected GUI. Cover active Build/Run/Debug/import and dirty/cancel/cleanup paths when impacted. |
| Packaging/CSP | Same-candidate standalone EXE and AppImage launch offline; both languages, navigation, copy and correct close behavior. |
| Unrelated refactor/README or tests | Only affected behavior or links; do not rerun the entire GUI or 74 exercises because Help exists. |

### Platform and evidence

CI stays at five jobs on main push and pull requests: one Ubuntu Frontend Quality (includes course check and isolated Help verification), two Core and two Tauri jobs for Windows/Linux. The separate Windows and Linux manual workflows stay separate from daily CI, with independent build and release-acceptance selections. Passing build/CI does not prove native GUI or packaged behavior.

Windows is the full first-install Desktop GUI acceptance platform (including the application's close/cleanup flow and real compiler/debugger). Linux is a first-class platform with representative native GUI coverage, including both languages/theme, Chinese navigation, copy, single-window reuse and independent/main close with a real available toolchain. The manual Linux packaging baseline is Ubuntu 24.04. A different distribution or browser/IPC simulation must be labeled as such. If native access is unavailable, record the environment, actual blocker and remaining steps; do not substitute static HTML, DOM, Rust checks or browser simulations for a native pass.

For packaged changes record the exact commit SHA, artifact identity, OS, WebView and tool versions. Move the EXE/AppImage into an isolated directory and launch without source tree, adjacent Help folder, dev server or Python. Verify offline Help and relevant lifecycle. Do not create a release or modify packaging for this verification.

Record each acceptance item as Passed, Failed, Skipped, Blocked or Not Run, and include the evidence level (source, unit test, simulation, native, package) and platform. List expected vs actual result, confirmed issues and limitations. Preserve unaffected passing evidence during focused follow-up. A failed save, data loss, unintended program stop, exit obstruction, broken offline Help, stale generated assets or incorrect primary steps requires correction before recommending merge.

## Manual Release Acceptance

The manual Windows and Linux workflows run independently for the selected checkout HEAD. Ordinary build uses the shared build script and does not install acceptance-only dependencies or run the full suite. Release acceptance requires a clean source, matching tool/package/lockfile versions and bundled course 1.0; all applicable frontend, Help, Core, Tauri, true toolchain, curriculum and release-contract checks run without changed-file filters. Reconcile ignored tests against their explicit real GCC/GDB runs (including existing opt-in Desktop tests). Windows first performs the real MSYS2 read-only check before provisioning GDB on the disposable runner. Do not provision a normal user's toolchain.

```sh
python -B scripts/test_release.py
python -B scripts/release_acceptance.py
```

Use an isolated Python environment with the locked Help dependency. Set trusted absolute GCC/GDB paths on Linux, and ensure a working native X11 display/window manager; the hosted workflow uses Xvfb/Openbox and AppImage extract-and-run of identical candidate bytes, not a browser. Windows requires a disposable hosted user with interactive native windows and no existing CodeLearn app data. The automated native smoke checks main-window responsiveness, bundled curriculum initialization and bounded normal exit/descendant cleanup under isolated settings. It does not assert visual WebView/UI completeness. Run the separate manual native scenarios on that same artifact before publication.

Reports contain only current-run `report.json` and `summary.md` (no private data or raw logs). PASS/FAIL/BLOCKED/NOT RUN distinguish actual automated checks; platform-inapplicable checks are excluded. Failures retain evidence where possible, never upload a candidate, and cannot use a previous report. A separate gate checks full HEAD, run identity, required steps and counts, exact candidate content and checksum before upload. The automatic report does not predeclare the Actions upload successful. No rebuild after smoke, no automatic release or tag. Full native GUI and the actual upload/download round trip remain independently verifiable after the workflow is available on the default branch.
