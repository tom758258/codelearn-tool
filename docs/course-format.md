# Course folders

A course is a complete folder containing `course.json`, Markdown reading sections, raster images, and C source files. Import it from **Courses → Import course**. Start with [the sample course](../examples/first-steps/course.json). The [JSON schema](course.schema.json) describes the file format; the app also checks referenced files, unique identities, compile sources, and path boundaries.

## Structure

`id` and `version` identify a course version. Importing the same pair twice is rejected. Different versions keep separate original materials and student work. Course, chapter, and block IDs use 1–48 lowercase ASCII letters, digits, hyphens, or underscores. Chapter IDs are unique within a course; block IDs are unique within a chapter. Array order defines chapter and block order. Titles are for display and can contain Unicode.

- A `content` block has an `id` and `markdown`, relative to the course folder. Each block references a separate physical `.md` file, including across chapters. Fenced code is for reading only.
- A `program` block has an `id`, `title`, `directory`, `files`, and `targets`. `directory` is relative to the course folder; `files` and compile paths are relative to that directory. Files must be UTF-8 `.c` or `.h` files. List every file needed by that exercise.
- `targets.primary` is one listed `.c` file. `targets.additional` lists other distinct `.c` files to link into the same program. `targets.includes` lists include directories containing exercise files; `.` means the exercise directory. Use empty arrays when no additional sources or include directories are needed.

Paths in `course.json` use `/` and must stay inside their specified folder. Absolute paths, `..`, links, junctions, special files, and Windows-incompatible path characters are rejected. The imported original is validated before registration; an incomplete import is never listed as a course. Failed copies remove only entries created by that copy when their identities still match. If registration fails after copying, the unregistered copy is retained and its location is reported. Existing files are never overwritten by import.

## Reading and exercises

Markdown uses CommonMark through `react-markdown`. Raw HTML is ignored. Images are resolved relative to the Markdown file and must remain within the same course; PNG, JPEG, GIF, and WebP are supported. Inline and reference-style images are checked during import using the same path and format rules as reading; an invalid image reference rejects the import and identifies the Markdown file, line, and image destination. Remote images, SVG, scripts, and automatic navigation are not supported. Links display their text and destination without opening a website. Reading a course never compiles or executes its code.

Opening an exercise for the first time copies only its listed source files into independent student work. Later opens reuse that saved work. Course exercises do not provide file creation, deletion, or renaming. **Reset exercise** restores those supplied files from the same course version after confirmation; extra files, other exercises, and other versions remain untouched. A reset failure is reported and can leave some supplied files already restored. It does not clear editor buffers on failure.

## Ordinary projects

Import a complete ordinary C folder from **Projects → Import project**. It needs no CodeLearn manifest. The app edits its copied files, preserving the external folder. If there is exactly one `.c` file, it is selected as the main source; otherwise choose the main and additional C files under **Compile sources**. Include folders are optional. Choices are stored in the workspace's `Library/catalog.json`, outside project sources; no `.codelearn-project.json` is created. Makefile and CMake builds are not supported.

## Removing workspace copies

Choose **Remove** beside an imported course or project. Confirming permanently deletes the course's original workspace copy and all student exercise copies (including saved changes), or the project's working copy and compile settings. The external source and other items/versions are unchanged. The current bundled ID/version is protected, while earlier versions can be removed. Removal is refused for a dirty target or while busy. A missing registered copy is explicitly identified before confirmation; a successful catalog update with incomplete cleanup reports retained locations. Re-importing the same version or project creates fresh copies. The staged operation is not a crash-recovery system. If the removal result is unknown, **Retry checking the workspace** only refreshes the list. Already-open files from another item remain editable and savable; other workspace actions stay blocked. Closing still protects unsaved changes and requires confirmation of the unresolved result.

## Bundled C course

The Windows standalone EXE and Linux AppImage contain **C 語言完整入門**, an offline Traditional Chinese beginner course with English technical terms and 17 chapters. Version 1.1 adds **68 core practice questions, 6 optional challenges, and 74 detailed solutions**. Each chapter follows Concepts → Guided Exercise → Practice → Review & Solutions; answer independently before checking solutions. There is no automatic grading or progress tracking. The original program block remains one per chapter. This arrangement is specific to the bundled course; imported courses do not need the same question counts or block order. On startup and after changing the workspace, the app makes this course available in that workspace if its course ID and version are not already present. Existing course versions, projects, and student edits are not replaced. Workspaces containing v1.0 retain that version and its independent student work when v1.1 is added. **Courses → Import course** continues to accept other complete course folders. Reading lessons does not require a compiler; Build/Run requires a separately installed, validated GCC, and Debug requires GDB. No toolchain is installed automatically.
