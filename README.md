[繁體中文](README.zh-TW.md)

# CodeLearn Tool

A Windows and Linux desktop application for learning programming, starting with C. It is intended for focused learning, rather than replacing a full IDE.

## Features

- Notebook-style offline Markdown lessons with local images; bundled Traditional Chinese C foundations v1.0 with 17 chapters, 68 core practice questions, 6 optional challenges and 74 detailed solutions. Reading does not require GCC/GDB.
- Import complete courses and ordinary C project folders; independent student copies and exercise Reset.
- Monaco multi-file editing, explicit compile-source selection, Build, Run, Stop and GDB/MI3 Debug with breakpoints, stepping, variables and call stack.
- Close courses or projects without exiting the app or deleting saved data; Remove is separate and permanently deletes the selected workspace copy after confirmation.
- Workspace, Temp, GCC and GDB settings; English and Traditional Chinese UI, System/Light/Dark themes.
- Bilingual offline Help, opened independently via the header’s **User Guide** button with the current language and theme; see the [User Guide](docs/desktop/USER_GUIDE.md).
- Windows read-only MSYS2 UCRT64 setup check and package preview; automatic toolchain installation is not available.
- Files and settings remain local; no telemetry, cloud services, course authoring, automatic grading or learning-progress storage. Student program execution is not sandboxed.

## Components

| Component | Responsibility |
| --- | --- |
| Core | Independent Rust toolchain exploration, validation, compilation, execution, debugging and process supervision |
| Desktop | React UI, Tauri integration, courses, projects, workspace and editor |
| Bundled course | Offline C learning materials |
| External toolchains | User-installed and selected GCC and GDB |

## Project structure

```text
crates/codelearn-tool-core/
apps/desktop/
  src-tauri/
courses/c-foundations/
docs/
examples/first-steps/
scripts/
.github/workflows/
Cargo.toml
Cargo.lock
```

The root Cargo workspace owns Core and excludes the separate Tauri Cargo package. Tauri depends on Core through a local path; root Cargo, Desktop Cargo and npm each have a tracked lockfile. No CLI or Worker is provided.

## Key dependencies

| Component | Dependencies and purpose |
| --- | --- |
| Core | Rust, `same-file`, `tempfile`, Linux `libc`, Windows `windows-sys` |
| Desktop host | Tauri 2.13, native dialog plugin, Serde and local workspace handling |
| Desktop UI | React 19, TypeScript, Vite, Monaco Editor, `react-markdown` |
| Markdown validation | `pulldown-cmark` |
| Development | Node.js 24, npm, stable Rust |
| External tools | GCC and GDB, not bundled or automatically installed |

Exact versions are recorded in the three lockfiles.

## Quick start

### Users

Obtain the Windows standalone EXE or Linux AppImage from the manual build workflow below. Open a course, select a chapter, and open an exercise. To build or run, select a validated GCC in Settings; select GDB to debug. See [Toolchain setup](docs/toolchain-setup.md) and [Desktop](docs/desktop/README.md) for details.

### Developers

Install Node.js 24, npm and stable Rust with rustfmt/Clippy (Desktop requires **Rust 1.94 or newer**). Target Windows x64 MSVC with Visual Studio C++ Build Tools/Windows SDK and WebView2, or Linux x64 (Ubuntu 24.04 packaging baseline). Install the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) and see [Desktop development environment](docs/desktop/README.md#development-environment-and-installation) for Linux packages. From the repository root:

```sh
cargo build --workspace --locked
cd apps/desktop
npm ci
npm run tauri -- dev
```

In `apps/desktop`, `npm ci` installs locked dependencies, `npm run dev` starts the frontend preview only, `npm run tauri -- dev` starts the full desktop environment, and `npm run build` builds frontend resources.

## Build

After `npm ci` in `apps/desktop`:

| Platform | Command | Output |
| --- | --- | --- |
| Windows x64 | `npm run tauri -- build --no-bundle -- --locked` | `src-tauri/target/release/CodeLearn Tool.exe` |
| Linux x64 | `npm run tauri -- build --bundles appimage -- --locked` | `src-tauri/target/release/bundle/appimage/*.AppImage` |

Windows produces a standalone EXE without installer; it requires Microsoft Edge WebView2 Runtime on the destination machine. Linux produces an AppImage on Ubuntu 24.04 x64, without a .deb; grant execute permission with `chmod +x <file>.AppImage`. Older distributions and all Linux desktops are not guaranteed compatible.

Open **Actions → Build Windows Desktop** or **Build Linux Desktop → Run workflow**. Each workflow independently provides **build** (default, ordinary build) and **release-acceptance** (complete applicable automated checks, native packaged startup/close smoke, and same-candidate verification). No release or tag is created.

| Download | Artifact name |
| --- | --- |
| Ordinary build | `codelearn-tool-<platform>-<short-sha>` |
| Accepted candidate | `codelearn-tool-release-acceptance-<platform>-<short-sha>` |
| Acceptance evidence | `codelearn-tool-acceptance-evidence-<platform>-<short-sha>-<run-id>-<attempt>` |

Platform is `windows-x64` or `linux-x64`; short SHA is the actual Git HEAD (at least seven characters). All downloads request **30 days** retention. The candidate contains the original EXE/AppImage and `checksums.txt`; evidence contains `report.json` and `summary.md`, including the full source commit. Failed/blocked acceptance never uploads a candidate. Automatic acceptance does not replace full native GUI verification or publication approval.

## Testing and verification

| Layer | Verification |
| --- | --- |
| Frontend | Typecheck and frontend build; standalone appearance checks |
| Core | Format, Clippy, Test, Build |
| Desktop backend | Tauri Format, Clippy, Test, Build |
| Course | Bundled C material consistency |
| Toolchain | Conditional opt-in GCC/GDB integration and Windows MSYS2 read-only checks |
| GUI | Actual Windows/Linux Desktop interaction |
| Packaging | Manual EXE/AppImage build and release acceptance, distinct from full GUI verification |

From the repository root:

```sh
cargo test --workspace --locked
python3 scripts/check_c_foundations.py
cd apps/desktop
npm ci
npm run typecheck
npm run build
```

CI runs on pushes to main and pull requests: Frontend Quality once on Ubuntu and Core/Tauri checks on both Windows and Linux. Format checks are Linux-only; Core toolchain integration is path-filtered. Frontend dist is shared internally for one day. CI publishes no desktop downloads and does not establish native GUI or release acceptance. See the component guides for full commands and opt-in test requirements.

## Documentation

### Main documentation

- [Core](docs/core/README.md)
- [Desktop](docs/desktop/README.md)
- [Toolchain setup](docs/toolchain-setup.md)

### Engineering documentation

- [Course format](docs/course-format.md)
- [Course JSON Schema](docs/course.schema.json)
- [Sample course](examples/first-steps/course.json)
- [AGENTS.md](AGENTS.md)

## Contributing

Keep changes focused and review [AGENTS.md](AGENTS.md) and the applicable [course format documentation](docs/course-format.md) before opening a pull request. Preserve component and safety boundaries. Do not claim CI or packaging checks as verification of compiler, debugger or Desktop GUI behavior that was not exercised. Follow applicable toolchain and student program execution safety requirements.

## License and disclaimer

Copyright (c) 2026 tom758258. CodeLearn Tool is licensed under the [MIT License](LICENSE). Third-party components retain their respective license terms. See [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).

The CodeLearn Tool application icon was generated with OpenAI image generation in ChatGPT, then reviewed and selected by the project maintainer.

CodeLearn Tool is an independent, unofficial project. It does not claim affiliation, sponsorship or endorsement by compiler, debugger or third-party vendors. GCC, GDB and other external toolchains remain separate projects and distributions. This repository does not bundle or redistribute them. Third-party names and trademarks belong to their respective owners. Users must comply with applicable software, toolchain and documentation license terms.

Compiling, running or debugging untrusted code can affect your system and files. Follow applicable toolchain and system safety requirements. Process supervision does not provide a security sandbox. No warranty is provided under the MIT License.
