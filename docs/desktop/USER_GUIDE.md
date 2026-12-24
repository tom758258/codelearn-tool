# CodeLearn Tool Help

Learn C by reading the course, editing a working copy, building it, running it, and observing its behavior with a debugger. This guide describes the current Desktop, not a full IDE. Use trusted source folders and trusted installed tools only.

## 01. Introduction

### Start the application

On Windows x64, extract the downloaded archive and open the standalone CodeLearn Tool EXE. It requires an installed Microsoft Edge WebView2 Runtime; the EXE does not install it. Obtain the runtime from Microsoft's official site if needed: `https://developer.microsoft.com/microsoft-edge/webview2/#download-section`.

On Linux x64, extract the download if necessary, make the AppImage executable and open it:

```sh
chmod +x "./CodeLearn Tool.AppImage"
./"CodeLearn Tool.AppImage"
```

Replace the example filename with your downloaded filename. The AppImage is built on Ubuntu 24.04 x64; older systems or different graphics, libraries and FUSE environments may be incompatible. Use the supported platform and consult your distribution's AppImage support if launching fails.

### What is required?

| Activity | Required |
| --- | --- |
| Read lessons, edit and save files | No GCC or GDB |
| Build and Run C source | A selected, validated GCC |
| Debug a C program | A selected, validated GCC and GDB |

The compiler and debugger are separate installations. There is no automatic installation, execution on opening a lesson, or online account.

## 02. Getting Started

### Run the first exercise

1. Launch CodeLearn and select **Courses**. Choose **C 語言完整入門：從第一個程式到多檔實作**, version 1.0, then **01｜第一個 C 程式**. Read the concepts and the guided example.
2. Choose **Open exercise**. The editable `main.c` belongs to your working copy; the lesson text is read-only. Without GCC you can still read, edit and save.
3. In **Settings → Compiler and debugger**, select **Find installed tools**. Review candidates and click **Use GCC** on a valid GCC, or follow the setup instructions in chapter 04.
4. Return to the exercise and select **Build**. Check **Build succeeded** and review any compiler warnings. Select **Run**. **Program output** should show `Hello, C!` and exit code 0.
5. Change the text inside the quotes in the editor, for example to `Hello, learner!`. Select **Save**, then **Run**. It builds again if needed, and displays your new text.
6. Select **Close course**, then reopen the course and exercise. Your saved work is still there. If you have not saved, choose Save, Discard or Cancel when prompted.

If Build fails, read **Build output** and its technical details before retrying. A failed build or save does not execute a previous binary.

## 03. Interface and Basic Concepts

### Orient yourself

The header shows the application name and version, with **User Guide** under **Help**. The navigation switches between **Courses**, **Projects**, and **Settings**. Courses show chapter navigation and a Notebook with reading and exercise blocks. Projects show imported working copies. Settings controls appearance, folder locations, and tool selection. The status line shows current work; error notices can include **Technical details**. An open exercise or project shows file tabs, compile sources, editing controls, and results.

| Concept | Meaning |
| --- | --- |
| Source file | A C implementation, typically a `.c` file |
| Header file | Declarations, commonly in a `.h` file |
| Workspace | Your local course/project and exercise copies |
| Breakpoint | A selected source line where a debugger can pause |
| Standard input / output | Text sent to a program and text it returns |

Gray controls are not necessarily broken. A missing selected GCC disables building/running; Debug also requires GDB. While an operation, Run/Debug, or cleanup is active, conflicting controls are disabled. An unresolved close/removal can temporarily block workspace actions. Wait for completion or read the displayed error; Help is independent of ordinary working operations, but disabled while exiting the main application.

## 04. Compiler and Debugger Setup

### Discover and select an installed tool

Open **Settings → Compiler and debugger**. Press **Find installed tools**; inspect paths, versions, and validation details. A found candidate is not yet selected. Click **Use GCC** or **Use GDB** beside a usable candidate. Their selected paths are displayed and saved, then checked again at startup. GCC must compile and link a probe. GDB validation checks the executable and its successful `--version` response identifying GNU GDB. The actual MI3 session startup and compatibility are checked when you select Debug.

To use another trusted installation, select GCC or GDB, browse or enter the absolute executable path, press **Check tool**, and then explicitly use the validated candidate. If GCC is valid but GDB fails, Build and Run can still work; Debug cannot. Review errors rather than replacing tools blindly.

### Install manually on Linux

If a compiler is missing, use your distribution's own package manager. For Ubuntu 24.04, open a Linux terminal. Administrator privileges are required for package installation; review the proposed changes before confirming. Install the build tools and, if needed, GDB:

```sh
sudo apt update
sudo apt install build-essential
sudo apt install gdb
gcc --version
gdb --version
command -v gcc
command -v gdb
```

Ubuntu package references: `https://packages.ubuntu.com/noble/build-essential` and `https://packages.ubuntu.com/noble/gdb`. Other distributions use different packages and package managers. Do not use the Windows MSYS2 commands on Linux. Return to Settings and validate/select the executables. Version output alone is not proof of compatibility.

## 05. Windows MSYS2 Toolchain Setup

### Read-only assessment

Prefer existing working GCC/GDB. For a missing Windows toolchain, open **Settings → Toolchain setup (Windows)**. **Check MSYS2** examines the default `C:\msys64`, or enter/browse a different absolute installation root. It expects a valid UCRT64 installation with pacman, MSYS runtime, configuration and local package database. The app does not scan drives; links outside the selected root, incomplete layouts or a locked package database are rejected. Trust the installation source; this is not a signature check.

The result separates installed GCC/GDB packages from previously known usable tools. A tool is checked by default only when neither a usable tool nor that installed package is known. Select GCC/GDB as needed and press **Refresh package preview**. Changing the path or selection invalidates the old preview. It shows package versions, resolved dependencies and existing packages (whose changes are prohibited). Its cached data may be stale; the preview cannot guarantee no removals/replacements, so there is no automatic Install action. If the database is locked, wait for the other MSYS2 operation to finish; do not delete its lock blindly. Review the error and retry.

### Manual installation

Use the official MSYS2 instructions at `https://www.msys2.org/` and `https://www.msys2.org/docs/updating/`. Complete any required full MSYS2 update there first. Open an **MSYS2 UCRT64** terminal, not PowerShell or a MINGW64 terminal. Run only for the tools you need:

```sh
pacman -S --needed mingw-w64-ucrt-x86_64-gcc
pacman -S --needed mingw-w64-ucrt-x86_64-gdb
gcc --version
gdb --version
```

Review pacman's proposed transactions; manual installation can change existing dependencies. Return to CodeLearn, check MSYS2 again and inspect validated candidates above. Click **Use GCC**/**Use GDB** as appropriate. The default executable paths are `C:\msys64\ucrt64\bin\gcc.exe` and `C:\msys64\ucrt64\bin\gdb.exe`; adapt for your root. CodeLearn never installs, updates, repairs, elevates privileges or changes the system PATH.

## 06. Courses and Lessons

### Built-in C foundations

Choose the built-in Traditional Chinese course (English interface does not translate its text). Version 1.0 has 17 chapters, 51 reading blocks, 17 independent program blocks, 68 core practice questions, 6 optional challenges and 74 detailed solutions. Each chapter has concepts, a guided exercise, practice and review/solutions. The program block is not one editor per question. Read the text, code and any local illustrations; open the exercise only when ready to edit. Try practice questions independently before consulting the explanation. During development, the bundled course stays at version 1.0. To read the latest bundled materials, choose a new empty workspace; an existing copy with the same ID and version is retained, not refreshed or migrated.

| Chapter in the course | Learning objective |
| --- | --- |
| 01｜第一個 C 程式 | Execute and change the first output program. |
| 02｜變數與資料型態 | Choose types for storing data. |
| 03｜運算子與型別轉換 | Interpret precedence and conversions. |
| 04｜標準輸入與輸出 | Read input and check the output. |
| 05｜條件判斷 | Choose a path based on a condition. |
| 06｜迴圈 | Trace repetition and accumulation. |
| 07｜函式與作用域 | Understand parameters, return values and scope. |
| 08｜陣列 | Process values by index. |
| 09｜字元與字串 | Recognize characters, strings and terminators. |
| 10｜指標基礎 | Understand addresses and indirect access. |
| 11｜陣列與指標的關係 | Compare array and pointer use. |
| 12｜結構、列舉與 typedef | Organize related data with types. |
| 13｜動態記憶體 | Manage allocation and free memory. |
| 14｜檔案處理 | Open, read, write and close files. |
| 15｜標頭檔與多檔程式 | Distinguish declarations, implementation and separate sources. |
| 16｜系統化除錯 | Find logic errors by observing intermediate values. |
| 17｜綜合練習：商品清單 | Combine multiple files and product data. |

### Import an external course

Select **Import course** and choose the complete trusted directory containing `course.json`. It copies the course into the workspace and checks referenced resources and manifest consistency. A duplicate course ID and version is rejected; another version has separate course/exercise copies. Paths must be valid and internal; links, junctions, special files and unsupported image references are rejected. Local PNG, JPEG, GIF and WebP can appear; raw HTML and remote images do not run or load. A course's code examples do not automatically execute. If import fails, follow the reported path/details; a failed copy or registration can leave retained data rather than listing an incomplete course.

## 07. Exercises, Working Copies, and Reset

Click **Open exercise** to edit its supplied source files. First opening creates a separate student copy; reopening preserves saved changes. The original course material is not edited. Each version and exercise is independent.

**Reset exercise overwrites the supplied files in the current exercise with originals from that same course version.** Save a backup outside the workspace before resetting if you want to preserve your changes. Extra files and other exercises stay untouched; a multi-file reset can partially complete before reporting failure. It does not promise transaction recovery.

Try changing chapter 01's message, saving, running, and then resetting the exercise. After confirmation, reopen/run to see `Hello, C!` again. A saved change in another chapter is unaffected. Reset is unavailable while an operation or program is busy or cleaning up; wait and read any error. If reset fails, inspect the files instead of assuming all were restored.

## 08. Importing and Using Projects

### Course or project?

Courses have structured content and defined exercises; projects are ordinary C source folders. In **Projects**, select **Import project** and a complete folder. CodeLearn copies it; subsequent edits do not write back to the external source. Select the imported project by name (use distinct names for distinct projects). An existing same-name copy is not overwritten. Paths, UTF-8 and file format restrictions apply; symbolic links, Windows junctions and special files are not accepted.

### Two small project examples

Make a trusted test directory `Hello` with one file `main.c`:

```c
#include <stdio.h>
int main(void) {
    puts("Hello, project!");
    return 0;
}
```

Import Hello, choose it, and Build/Run. A single C file is selected automatically. Expect `Hello, project!` and exit code 0.

For a multi-file project, create a new `Calculator` folder with the following three files.

`calculator.h`:

```c
#ifndef CALCULATOR_H
#define CALCULATOR_H
int add(int a, int b);
#endif
```

`calculator.c`:

```c
#include "calculator.h"
int add(int a, int b) {
    return a + b;
}
```

`main.c`:

```c
#include <stdio.h>
#include "calculator.h"
int main(void) {
    printf("%d\n", add(2, 3));
    return 0;
}
```

Import Calculator and choose the sources as described in chapter 10. The program prints `5`. Neither Makefile/CMake nor multiple build targets are supported. If import fails, check the selected directory, names and links; the external folder remains unchanged.

## 09. Editing and Saving Files

Select a file tab to edit a UTF-8 source or header in the Monaco editor. Use Ctrl+F to find text. Selecting a file for editing does not change compile sources. Each tab retains its unsaved buffer.

**Save** saves all modified tabs in the open unit. **Reload file** reloads the selected file after handling its unsaved edits. If the disk content was changed externally, Save reports the conflict; your unsaved buffer remains available. Back up your changes before using Reload and compare against the external file. A save can partially succeed across multiple tabs; check each affected file and correct the cause before retrying. Save, Discard and Cancel protect unsaved work before leaving the unit. Discard means losing the affected unsaved changes; Cancel retains them.

The workbench supports these fixed shortcuts. The second line of each corresponding button shows the shortcut; it follows the same availability as clicking the button.

| Operation | Shortcut |
| --- | --- |
| Save modified files | Ctrl + S |
| Build | Ctrl + Shift + B |
| Run | Ctrl + F5 |
| Start Debug / Continue when paused | F5 |
| Step into | F11 |
| Step over | F10 |
| Step out | Shift + F11 |
| Pause while debugging | F6 |
| Stop Run / Debug | Shift + F5 |
| Toggle breakpoint on the cursor line | F9 |

Shortcuts work in the focused application workbench, including while editing code. F9 requires text focus in the current editor, not the Find field or another input. Commands unavailable in the current state, repeated keydown events, IME composition and open confirmation dialogs do not trigger operations. The separate Help window does not operate the workbench. Regular editing shortcuts such as Ctrl+C, Ctrl+V, Ctrl+Z and Ctrl+F remain available.

During Run the editor is read-only. Editing during Debug requests Stop and retains the edit while cleanup completes. Do not assume stopping reverses the program's effects.

## 10. Compile Sources and Build

A course exercise has predefined sources. For Calculator in **Projects → Compile sources**, choose `main.c` as **Main C file**, `calculator.c` in **Additional C files**, and the project root in **Include folders**. The header is included, not compiled as a separate translation unit. Select Build; the application saves modified files, invokes GCC, and reports success or failure. On success, Run should print `5`; if you omit the implementation source, a linker error is expected. Restore it and build again.

Read **Build output**, warning and error messages, and technical details. A warning can accompany a successful build. Correct and save the affected sources before retrying. Source files, selected GCC, compile settings, active unit or workspace changes invalidate the current result. There is no complete dependency watcher for indirectly included headers; manually Build after editing an indirect header. A failed latest build cannot be replaced with an older binary.

## 11. Running Programs and Handling Input and Output

Select Run or Debug to save the current unit and automatically build if there is no valid result. If saving or compiling fails, execution does not start. Open **Standard input** and enter all required input *before* Run. The program receives that text once, then input closes. There is no interactive terminal or real-time Run output stream.

Use chapter **04｜標準輸入與輸出**: open its exercise with original source, enter:

```text
10 20
```

Run: `Sum: 30`, exit code 0. Try `abc` instead; `Invalid input`, exit code 1. The output and standard error are shown separately after completion; an exit code other than zero is a program result, not necessarily an application error.

Only one Run/Debug session is allowed. Run limits execution to 30 seconds and combined stdout/stderr to 25 MiB. **Stop** requests termination; wait for the final status and cleanup. Runtime working files may disappear when a compilation is discarded; the app has no runtime input-file picker. The program has ordinary OS access. Stop and timeout do not undo writes or other side effects.

## 12. Debugging and Inspecting Variables

Select a valid GCC and GDB. Open chapter **16｜系統化除錯**. With the original file Run prints `Observed total: 15`. Click beside a line number in `total_values` or place the cursor on that line and press F9 to set a breakpoint (for example, at the accumulation), then select **Debug** or press F5. The debugger first pauses at `main`. **Continue** (F5 while paused) reaches the breakpoint. **Step into** enters a called function, **Step over** advances without stepping into a call, **Step out** returns to the caller, and **Pause** requests a stop while running. Click the glyph margin or press F9 on the cursor line to remove/change breakpoints while paused. F5 starts a new debug session after the previous one ends; while running or handling a debug command, it does not start another one.

At `total += values[i] + 1;`, observe `i` and `total` in **Variables**. Step past the statement at the matching observation point on each iteration. The values 2, 4, 6 cause totals 3, 8, 15. **Call stack** lists available frames; choose one to see its variables, arguments and source when available. A value may be unavailable outside its scope; this does not mean zero.

Stop (Shift + F5) and wait for cleanup. Remove the extra `+ 1` from your working copy (not the original course). Save and Run; the corrected sums are 2, 6, 12 and final output `Observed total: 12`, exit code 0. Use **Program output** and **Debugger messages** to distinguish program data and debugger diagnostics. If GDB cannot start, inspect its selected path and technical details; do not keep retrying an invalid debugger. Editing during Debug stops the session and retains the edit.

## 13. Workspace and Temporary Files

In **Settings → Workspace and temporary files**, view the resolved paths. The default learning data folder is `LearningWorkspace` under the platform application data directory (Windows normally Roaming AppData, Linux normally XDG data home, within the application identifier); `CodeLearnTemp` is under the application cache directory (Windows Local AppData, Linux XDG cache home). Use the displayed resolved values, as platform settings can redirect these locations. Workspace contains catalog, original imported copies and student/project copies; Temp stores compile artifacts and runtime temporary work. Settings are separate in the application configuration directory.

Use **Browse** or enter an absolute workspace/temporary folder. **Use default** stages the default; **Apply folders** actually changes settings. The two roots cannot overlap or alias each other. Save/discard/cancel any open edits before applying. Changing roots does not copy, move or clear the old data; change back to access it. Tool and appearance selections are independent. Resolve invalid paths rather than assuming an automatic fallback.

Close the app before backing up the *entire* workspace, including catalog and student files. Do not delete an active temporary directory or treat it as persistent project storage.

## 14. Closing, Removing, and Protecting Your Work

| Action | Effect |
| --- | --- |
| Close course / Close project | Returns to that page's welcome screen; retains saved work and settings. |
| Reset exercise | Overwrites the current exercise's supplied files; keeps extra files and other exercises. |
| Remove | Permanently deletes registered workspace copies and their saved work/settings. |
| Close the app (X) | Stops active Run/Debug, waits for cleanup, protects unsaved work, then exits with Help. |

**Remove is permanent.** Use the Remove button beside an imported course or project, check the name, version and workspace copy path in the confirmation. For a course this deletes its course copy and all its student exercise copies; for a project, its copy and compile settings. The original external source is unchanged. The current built-in course/version is protected; old versions can be removed. Cancel is the default. Back up first, save or discard target edits, and wait for busy/cleanup to finish. A missing registered copy is identified; confirm only if you intend to remove the remaining registered data.

A failed or partly cleaned removal can report retained paths; inspect them. If the result is unknown, **Retry checking the workspace** only refreshes the list, not repeats deletion. Already-open files from another item can still be edited and saved while other workspace actions are blocked. Reimporting creates fresh copies; it does not recover deleted edits.

Choose **Close course** or **Close project** to return to its welcome page without deleting anything or closing the app. If the reply is lost and the close cannot be confirmed, **Retry closing** repeats only the authorized close, not unrelated saves/navigation or removal. Main window X follows the existing Stop/wait/cleanup flow. With unresolved cleanup, **Keep open** or **Close anyway**; then **Save**, **Discard**, or **Cancel** for unsaved work. If removal remains unknown, an additional confirmation is required. Cancel keeps your work and Help open; a stopped program does not restart. Review saved content on reopening; do not force quit unless you understand the risk, as an OS termination bypasses these protections.

## 15. Language, Appearance, and Help

In **Settings → Appearance**, select English or Traditional Chinese and System, Light or Dark. The default language is Traditional Chinese for a detected Traditional Chinese system locale, otherwise English. Theme initially follows the system. Both choices are saved independently; if storage fails, expect a session-only warning. Main UI changes immediately, but Monaco built-in menus/search use the startup language; restart to update them. The course, source and raw tool/program output are not translated.

Select **User Guide** under **Help** at the top right. This opens the local handbook in a separate resizable window without changing the selected page, saved or unsaved editing state, or active operation. Use Contents to jump to a heading; its active section highlights as you read. Copy a code block with its Copy button. If copying fails, the button reports failure; select the text manually. Closing Help does not stop a program or debugger. Reopening while it is already displayed focuses that window and retains reading position if language/theme are unchanged.

Changing appearance in the main app does not reload the open Help. Click **User Guide** again to apply the new language or theme preference. There is no separate preference or language switch in Help. System theme follows the system; closing and reopening does not promise to restore scroll position.

## 16. Frequently Asked Questions and Troubleshooting

| Symptom | What to check |
| --- | --- |
| App will not launch | Platform architecture and WebView2 on Windows, compatibility/executable permission/FUSE on Linux. Obtain the appropriate build from a trusted source. |
| MSYS2 check fails | Installation root, UCRT64, local database and lock; finish other package work first, follow official instructions and retry. |
| Tool found but Build/Debug unavailable | Validate and explicitly select GCC/GDB. Review version/startup/compile details; GCC may work while GDB fails. |
| Import rejected | Complete folder and manifest (course), unique ID/version or project name, readable internal files; no links/junctions/special entries. |
| Exercise reset did not complete | Back up files, wait for idle, inspect reported partial failure and compare originals before retrying. |
| Cannot save / Reload requested | UTF-8, external changes, permissions and file path. Preserve unsaved text before discarding/reloading. |
| Build fails / incorrect result | Check correct main/additional source and include folders, compiler output, save failures and indirect headers; Build again. |
| Run waits or invalid input | Enter all input before Run, including needed newlines. It is not interactive; read outcome, stderr and exit code. |
| Debug cannot pause/inspect | Valid GDB and source breakpoint, pause first, choose the correct stack frame; unavailable values may be out of scope. |
| Workspace unavailable | Inspect resolved roots, permissions and overlap; set valid absolute paths and apply. Switching folders does not move data. |
| Remove/close outcome unknown | Review retained path/errors; retry checking workspace or retry closing as appropriate. Do not repeat deletion blindly. |
| Cannot exit / cleanup warning | Wait for completion; use Keep open if unsure. Save edits and inspect cleanup errors before confirming. |
| Language or theme unchanged | Check Appearance and storage warning; restart for Monaco menus, press **User Guide** again to update its preference. |
| Help does not open / Copy fails | Read localized technical details and retry when main app is not closing. Use manual text selection if clipboard access is denied. |

## 17. Limitations, Safety, and Privacy

Student code runs with normal operating-system permissions; this is not a security sandbox. Trust the code, external course/project folder and GCC/GDB installation. Validation checks functionality, not whether an executable is safe. Processes can modify files or contact networks according to OS permissions. Stop, timeouts and packaging do not reverse side effects. Back up important work and avoid running untrusted code.

The app stores files and preferences locally; it has no built-in telemetry, cloud synchronization, accounts, grading, progress tracking or permanent program history. Program output and input are not uploaded by the application. Do not share personal files or raw diagnostic paths unknowingly.

| Boundary | Current support |
| --- | --- |
| Platforms | Windows x64 standalone EXE; Linux x64 AppImage (Ubuntu 24.04 build baseline) |
| Language and builds | C, GCC, one program target; no Makefile/CMake integration |
| Run | One session, 30 seconds, combined 25 MiB output; input sent once, no interactive terminal or live stream |
| Debug | External GDB, MI3, inspect paused variables/frames |
| Data | Local copies; reset and remove may overwrite/delete specified data; no crash-safe transaction guarantee |
| Help | Bundled, offline, two languages; follows main preference on opening; no remote resources |
