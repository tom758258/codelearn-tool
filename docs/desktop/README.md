# CodeLearn Tool Desktop

## Quick navigation

- [Development and build](#development-and-build)
- [Tauri backend integration](#tauri-backend-integration)
- [Courses and Notebook](#courses-and-notebook)
- [Closing and removal](#closing-and-removal)
- [Testing and verification](#testing-and-verification)

## Purpose and architecture

React/TypeScript/Vite owns interaction and presentation; Tauri hosts the local UI and delegates compiler/debugger work to the independent Core. Workspace, catalog, editor and compile state are Desktop-owned. No CLI, Worker or remote service is involved.

## Development environment and installation

Use Node.js **24**, npm, and stable Rust with rustfmt and Clippy (**Rust 1.94 or newer for Desktop**). Target Windows x64 or Linux x64. Install the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) for your platform before building.

- **Windows:** MSVC Rust toolchain, Visual Studio C++ Build Tools with the Windows SDK, and Microsoft Edge WebView2 Runtime.

- **Linux:** Ubuntu 24.04 x64 is the packaging baseline. Install the development packages below to build the desktop shell. Core compilation features require a separately available GCC; the desktop does not install toolchains.

```sh
sudo apt-get update
sudo apt-get install --no-install-recommends -y libwebkit2gtk-4.1-dev build-essential curl wget file libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev libfuse2t64
```

## Development and build

From the repository root:

```sh
cargo build --workspace --locked
cd apps/desktop
npm ci
npm run tauri -- dev
```

`npm run dev` starts only the frontend preview at `http://127.0.0.1:5173`; `npm run tauri -- dev` starts the desktop window as well.

After `npm ci` in `apps/desktop`:

| Platform | Command | Output |
| --- | --- | --- |
| Windows x64 | `npm run tauri -- build --no-bundle -- --locked` | `src-tauri/target/release/CodeLearn Tool.exe` |
| Linux x64 | `npm run tauri -- build --bundles appimage -- --locked` | `src-tauri/target/release/bundle/appimage/*.AppImage` |

These commands build the frontend automatically. Windows produces a standalone EXE without an installer; Linux produces an AppImage without a `.deb` package.

The Windows x64 EXE requires Microsoft Edge WebView2 Runtime on the destination machine; it does not install or bundle that runtime. Use a supported Windows environment with a working WebView2 installation.

The Linux AppImage is built on **Ubuntu 24.04 x64**. It is not guaranteed to run on older distributions or every Linux desktop; glibc, graphics, WebKitGTK-related libraries, and AppImage/FUSE support affect compatibility. Grant execute permission with `chmod +x <file>.AppImage` before launching. See [Tauri's AppImage notes](https://v2.tauri.app/distribute/appimage/).

A successful build or an uploaded artifact does not establish desktop runtime compatibility. Validate the GUI on each intended platform. AppImage packaging is not a security sandbox.

Open **Actions → Build Windows Desktop** or **Build Linux Desktop → Run workflow**. Each workflow independently provides **build** (default, ordinary build) and **release-acceptance** (complete applicable automated checks, native packaged startup/close smoke, and same-candidate verification). No release or tag is created.

| Download | Artifact name |
| --- | --- |
| Ordinary build | `codelearn-tool-<platform>-<short-sha>` |
| Accepted candidate | `codelearn-tool-release-acceptance-<platform>-<short-sha>` |
| Acceptance evidence | `codelearn-tool-acceptance-evidence-<platform>-<short-sha>-<run-id>-<attempt>` |

Platform is `windows-x64` or `linux-x64`; short SHA is the actual Git HEAD (at least seven characters). All downloads request **30 days** retention. The candidate contains the original EXE/AppImage and `checksums.txt`; evidence contains `report.json` and `summary.md`, including the full source commit. Failed/blocked acceptance never uploads a candidate. Automatic acceptance does not replace full native GUI verification or publication approval.

From the repository root, use `python -B scripts/build_desktop.py` (or `scripts/build-desktop.ps1` on Windows) for ordinary builds. Release acceptance requires Python 3.11+ (Actions uses 3.12), isolated Help dependencies, Node 24, Rust and a native GUI environment. On Linux, set the trusted absolute `CODELEARN_TEST_GCC` and `CODELEARN_TEST_GDB` paths and run `python -B scripts/release_acceptance.py`. Full Windows acceptance must start on a disposable GitHub-hosted runner: provision UCRT64 GCC, verify the read-only MSYS2 query with GDB absent, then provision GDB. It does not install tools on a normal local system or use existing student data. The Windows `scripts/release-acceptance.ps1` entry forwards Python arguments and exit status. Linux uses a native Xvfb/Openbox window with AppImage extract-and-run (the FUSE-less launch of the same artifact bytes). Follow the testing guidelines separately for full GUI operations.

## Packages and entry points

Tauri depends on Core through a local path. The root and Tauri each have their own tracked `Cargo.lock`; frontend dependencies use `apps/desktop/package-lock.json`.

| Path | Purpose |
| --- | --- |
| [src/main.tsx](../../apps/desktop/src/main.tsx) | Application routing, state and close flows |
| [src-tauri/src/main.rs](../../apps/desktop/src-tauri/src/main.rs) | Native command entry points |
| [src-tauri/tauri.conf.json](../../apps/desktop/src-tauri/tauri.conf.json) | WebView, build and bundle configuration |
| [package.json](../../apps/desktop/package.json) | Frontend and Tauri CLI scripts |

## Frontend modules

| Module | Responsibility |
| --- | --- |
| `CourseText.tsx` | Local Markdown reading and images |
| `Editor.tsx`, `Workbench.tsx` | Monaco tabs, source controls, Build/Run/Debug |
| `SettingsPanel.tsx`, `ToolchainSetup.tsx` | Workspace and toolchain settings |
| `appearance-init.ts`, `theme.ts`, `i18n/` | Language, theme and localized UI |

## Tauri backend integration

| Modules | Representative commands |
| --- | --- |
| `workspace`, `bundled_course` | `get_library`, `import_learning`, `remove_learning`, `ensure_builtin_course`, `get_course_content`, `get_course_image` |
| `compile` | `open_unit`, `read_authored_file`, `save_authored_file`, `set_editor_dirty`, `set_compile_targets`, `compile_sources`, `prepare_close` |
| `toolchain_setup` | `assess_toolchain_setup`, alongside discovery/validation commands |
| `run`, `debug` | `run_program`, `stop_run`, `debug_program`, `debug_action`, `stop_debug` |

The main-window capability allows native file selection, event listening and unlistening, window close and destroy operations, and setting the window theme. The application handles unsaved-change confirmation as part of its close flow. The dialog plugin brings `tauri-plugin-fs` transitively; Desktop does not expose frontend filesystem permissions or use it for workspace operations. Monaco and its worker are bundled locally without a CDN. Its styles require inline styles in the content security policy; script sources remain restricted. Monaco is MIT-licensed; exact dependency versions are recorded in the Rust and npm lockfiles.

The filename transport uses `percent-encoding` for native filename bytes; settings and workspace operations use `serde`, `serde_json`, `tempfile`, and `same-file`. `pulldown-cmark` validates Markdown image references on import.

## Courses and Notebook

In **Courses**, choose **Import course** and select a complete folder containing `course.json`. Choose a course and chapter to read its text and images in order; **Open exercise** creates a working copy only when needed. Reading does not require GCC/GDB. Markdown HTML and remote images are not executed or loaded. Code snippets in lesson text are read-only.

The same course ID and version cannot be imported twice. Different versions and exercises keep separate student files. **Reset exercise** asks before restoring only that exercise's supplied files from the same original version. It keeps extra files and other exercises. Reset is unavailable until an active program or debugger finishes cleanup. See the format guide for file and path requirements and partial-failure behavior.

The Windows standalone EXE and Linux AppImage contain **C 語言完整入門**, an offline Traditional Chinese beginner course with English technical terms and 17 chapters. Version 1.0 includes **68 core practice questions, 6 optional challenges, and 74 detailed solutions**. Each chapter follows Concepts → Guided Exercise → Practice → Review & Solutions; answer independently before checking solutions. There is no automatic grading or progress tracking. The original program block remains one per chapter. This arrangement is specific to the bundled course; imported courses do not need the same question counts or block order. On startup and after changing the workspace, the app makes this course available in that workspace if its course ID and version are not already present. Existing course versions, projects, and student edits are not replaced. During development, the bundled course stays at version 1.0. To read the latest bundled materials, choose a new empty workspace; an existing copy with the same ID and version is retained, not refreshed or migrated. **Courses → Import course** continues to accept other complete course folders. Reading lessons does not require a compiler; Build/Run requires a separately installed, validated GCC, and Debug requires GDB. No toolchain is installed automatically.

See [Course format](../course-format.md) for manifests, image and path restrictions and isolation.

## Projects

In **Projects**, choose **Import project** to copy an ordinary C project folder. No CodeLearn configuration file is required in the source. Under **Compile sources**, select the main `.c`, additional `.c` files, and include folders. A project with one C file selects it automatically. Choices are saved in workspace management data, outside the copied source folder. Makefile/CMake and multiple build targets are not supported.

## Workspace and settings

**Settings** contains workspace, temporary folder, GCC, and GDB choices. Enter or browse absolute folders and choose **Apply folders**. **Use default** stages a default until applied. Defaults are `LearningWorkspace` under Tauri's `appDataDir` and `CodeLearnTemp` under `appCacheDir`. Preferences live in `workspace-settings.json` under `appConfigDir`, separate from both data roots. Invalid saved settings display errors without silently falling back. Changing folders keeps old data and never clears temporary files.

Use **Find installed tools**, or enter an absolute executable path and choose **Check tool**, then explicitly **Use GCC** or **Use GDB**. GCC must pass a real compile/link check. GDB validation checks the executable and a successful GNU GDB `--version` response; Debug checks actual MI3 session startup and compatibility. Saved paths are revalidated when the app starts. An invalid GDB does not prevent a valid GCC from building or running. Changing workspace keeps tool selections. Tools are never installed, replaced, or selected automatically, and the system PATH is not changed.

See [Toolchain setup](../toolchain-setup.md) for MSYS2 read-only assessment and manual installation.

## Language and appearance

Open **Settings → Appearance** to choose English or Traditional Chinese and System, Light or Dark. The first launch uses the system locale (Traditional Chinese when detected, otherwise English) and follows system color mode. Both preferences are saved independently of workspace and toolchain settings. Course language, program source, and original GCC/GDB and program output are unchanged. Monaco's built-in menus and find controls use the offline language resource selected on startup; restart the application after changing language to refresh those controls. Native window appearance and system dialog language depend on platform support.

The header **Help → User Guide** opens the separate bilingual offline [User Guide](USER_GUIDE.md). Reopening with the same language/theme focuses it and preserves reading position; changed preferences apply on the next click. Closing Help does not stop Run/Debug. Actual main-window destruction closes Help, while cancellation retains it. Vite copies both HTML pages and CSS from `public/help/` to `dist/help/` for Tauri packaging; a normal build and application launch need no Python. See [Help maintenance](../help/README.md) and [testing guidelines](../testing-guidelines.md).

## Editing and saving

Each file tab keeps its own unsaved changes. Selecting a header does not change compile sources. **Save** saves all changed tabs. Leaving an exercise/project, changing workspace, or closing offers **Save / Discard / Cancel**. Save compares disk content with the last opened or saved content; conflicts and write failures retain your buffer. **Reload file** can discard it after confirmation. Files must be UTF-8; saves replace the destination through a temporary file in the same folder. These checks do not prevent every race with external writers.

## Build, Run and Debug

**Build**, **Run**, and **Debug** first save all changed files in the current exercise/project. Run and Debug build automatically when the current compilation is missing or no longer valid. Saving or compilation failures stop the action; an older successful program is never substituted. There is only one current compilation. Switching units or changing source files, compile settings, GCC, or workspace invalidates it. Known source contents and the selected GCC file are checked before reuse; there is no file watcher or complete indirect-header tracking.

**Standard input** supplies text once at startup, then closes. **Program output** shows final stdout/stderr, outcome, exit code, and errors. Run does not stream output or accept interactive input. Only one program or debugger is active; during Run the editor is read-only. **Stop** remains available during startup and execution. Apart from closing the current course or project, other operations remain locked until waiting and cleanup finish. Running time is limited to **30 seconds**, with **25 MiB combined** stdout/stderr. Inputs and results stay in memory without history or uploads. Temporary working directories may disappear when their compilation is discarded; runtime input-file selection is not provided.

Choose **Debug** to stop at `main`. Click beside a line number to add/remove a breakpoint. Use **Continue**, **Step into**, **Step over**, **Step out**, or **Pause**. Variables and the call stack are available while paused; selecting a stack frame shows its variables and source when available. Program output and debugger messages are displayed separately. Editing during debugging requests Stop, preserves your input, and waits for cleanup before other operations resume.

## Closing and removal

Use **Close course** in the course heading or **Close project** in the project toolbar to return to that page's welcome screen without exiting the app. Courses, project files, saved exercise copies, and compile settings remain available to reopen. If Run or Debug is active, Close requests Stop and waits for cleanup, then protects unsaved edits with Save / Discard / Cancel. Cancel keeps your work open; a stopped program or debugger does not restart. Close is unavailable during a standalone build, save, cleanup, or unresolved removal. If a close reply is lost and the original open files cannot be confirmed, other workspace operations stay blocked; **Retry closing** repeats only the already-approved close. It does not repeat saving, removal, or navigation.

Use **Remove** next to an imported course or project to permanently delete that item's workspace copies, including saved student edits and project compile settings. The current bundled course ID and version are protected; older versions can be removed. Save or discard the target's unsaved edits first, and wait for any compile/run/debug or other operation to finish. Cancel is the default. The external source remains unchanged, and re-importing creates fresh workspace copies. If removal cannot finish, the application reports the failure or the location of retained data; a committed removal with cleanup warnings still allows re-import. Removal is not a crash-safe transaction. If the removal result is unknown, **Retry checking the workspace** only refreshes the list. Already-open files from another item remain editable and savable; other workspace actions stay blocked. Closing still protects unsaved changes and requires confirmation of the unresolved result.

Closing the current course/project or application window during execution or debugging requests Stop and waits for completion. Unresolved cleanup problems require **Keep open / Close anyway** confirmation, followed by unsaved-change protection. Closing anyway acknowledges the warning; it does not repair cleanup or prove that every process exited. These controls cover ordinary window closing, not forced OS termination. Student programs have ordinary OS access: process supervision is **not a sandbox**.

## Safety and privacy

Imports preserve the external source and reject symlinks, Windows junctions, and special files. Workspace and temporary folders cannot overlap, including physical aliases. Failed copies attempt cleanup only for entries created by that operation whose filesystem identities still match. Unexpected entries and cleanup errors are retained and reported. Copies are not transactions; crashes may leave partial data. Checks cannot prevent another process actively replacing entries during an operation.

Student code and results remain local. No telemetry, cloud services or learning-record storage is provided. Programs retain ordinary OS access; process supervision and AppImage packaging are not a security sandbox.

## Testing and verification

From `apps/desktop`:

```sh
npm ci
npm run typecheck
npm run build
cargo fmt --manifest-path src-tauri/Cargo.toml --check
cargo clippy --locked --manifest-path src-tauri/Cargo.toml --all-targets -- -D warnings
cargo test --locked --manifest-path src-tauri/Cargo.toml
cargo build --locked --manifest-path src-tauri/Cargo.toml
```

Build the frontend before direct Cargo checks of Tauri. No general frontend test suite or npm test script is currently defined. Desktop workspace tests cover persistence, root and link boundaries, import/copy protection, New File restrictions, and failed-copy cleanup using synthetic temporary files. Default Core tests cover path boundaries, artifact cleanup errors (Windows), and compiler process supervision without requiring GCC/GDB. The Windows path-alias test creates temporary junctions and requires an environment permitting that operation.

Desktop tests also cover UTF-8 read/save, external-change conflicts, unsaved edits, source boundaries, and rejection of conflicting operations. A separate opt-in Desktop compilation test uses an existing GCC to check single/multiple sources, warnings, failed builds, and result invalidation without running compiled programs. From `apps/desktop`, set `CODELEARN_TEST_GCC` to an absolute GCC path and run `cargo test --locked --manifest-path src-tauri/Cargo.toml desktop_compile_tracks -- --ignored --nocapture`; optionally provide `CODELEARN_TEST_GDB` to check GDB selection too. Native editor interactions still require GUI validation on Windows and Linux.

Course/project tests cover manifest validation, version separation, exercise copies/reset, local image boundaries, and saved project sources. To check the Desktop execution/debug connection with synthetic programs, set both `CODELEARN_TEST_GCC` and `CODELEARN_TEST_GDB` to existing absolute executable paths and run `cargo test --locked --manifest-path src-tauri/Cargo.toml desktop_ -- --ignored --nocapture` from `apps/desktop`. These tests execute local synthetic programs. GUI validation still requires a representative course and project flow on each platform; build success does not confirm GUI compatibility.

The existing standalone appearance checks can be run with `node --test tests/appearance.test.mjs` in `apps/desktop`. No npm test script or general frontend test suite is defined.

`CI` runs on pushes to `main` and pull requests: frontend install/typecheck/build once on Ubuntu, plus Core and Tauri Clippy/test/build on Windows and Linux. Format checks run only on Linux. The frontend build is shared with Tauri jobs as a one-day internal artifact; CI does not publish desktop downloads.

## Related documentation

- [Project README](../../README.md)
- [Core](../core/README.md)
- [Course format](../course-format.md)
- [Toolchain setup](../toolchain-setup.md)
