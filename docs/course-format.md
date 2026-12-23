# Course folders / 課程資料夾

A course is a complete folder containing `course.json`, Markdown reading sections, raster images, and C source files. Import it from **Courses → Import course**. Start with [the sample course](../examples/first-steps/course.json). The [JSON schema](course.schema.json) describes the file format; the app also checks referenced files, unique identities, compile sources, and path boundaries.

課程是完整資料夾，包含 `course.json`、Markdown 閱讀內容、點陣圖片與 C 原始碼。透過 **Courses → Import course** 匯入，可從[範例課程](../examples/first-steps/course.json)開始。[JSON Schema](course.schema.json)描述檔案格式；應用程式另會檢查引用檔案、識別碼唯一性、編譯來源與路徑邊界。

## Structure / 結構

`id` and `version` identify a course version. Importing the same pair twice is rejected. Different versions keep separate original materials and student work. Course, chapter, and block IDs use 1–48 lowercase ASCII letters, digits, hyphens, or underscores. Chapter IDs are unique within a course; block IDs are unique within a chapter. Array order defines chapter and block order. Titles are for display and can contain Unicode.

`id` 與 `version` 識別課程版本，不允許重複匯入相同組合。不同版本保留各自的原始教材與學生作業。課程、章節與區塊 ID 使用 1–48 個 ASCII 小寫字母、數字、連字號或底線。章節 ID 在課程內不可重複；區塊 ID 在同一章節內不可重複。陣列順序就是章節與區塊順序。標題用於顯示，可包含 Unicode。

- A `content` block has an `id` and `markdown`, relative to the course folder. Each block references a separate physical `.md` file, including across chapters. Fenced code is for reading only.
- A `program` block has an `id`, `title`, `directory`, `files`, and `targets`. `directory` is relative to the course folder; `files` and compile paths are relative to that directory. Files must be UTF-8 `.c` or `.h` files. List every file needed by that exercise.
- `targets.primary` is one listed `.c` file. `targets.additional` lists other distinct `.c` files to link into the same program. `targets.includes` lists include directories containing exercise files; `.` means the exercise directory. Use empty arrays when no additional sources or include directories are needed.

- `content` 區塊包含 `id` 與相對於課程資料夾的 `markdown`。每個區塊必須引用獨立的實體 `.md` 檔案，跨章節也不可共用；程式碼區塊只供閱讀。
- `program` 區塊包含 `id`、`title`、`directory`、`files` 與 `targets`。`directory` 相對於課程資料夾；`files` 與編譯路徑相對於該目錄。檔案必須是 UTF-8 `.c` 或 `.h`，並列出練習需要的所有檔案。
- `targets.primary` 指定一個已列出的 `.c`；`targets.additional` 列出其他不重複的 `.c`，共同連結成同一個程式；`targets.includes` 列出含練習檔案的 Include 目錄，`.` 表示練習目錄。不需要額外來源或目錄時使用空陣列。

Paths in `course.json` use `/` and must stay inside their specified folder. Absolute paths, `..`, links, junctions, special files, and Windows-incompatible path characters are rejected. The imported original is validated before registration; an incomplete import is never listed as a course. Failed copies remove only entries created by that copy when their identities still match. If registration fails after copying, the unregistered copy is retained and its location is reported. Existing files are never overwritten by import.

`course.json` 的路徑使用 `/`，且必須位於指定資料夾內。絕對路徑、`..`、連結、Junction、特殊檔案與 Windows 不相容的路徑字元會被拒絕。複製後會再次驗證，再加入課程清單；不完整匯入不會被列為課程。複製失敗時，只在檔案身分仍相符時清理本次建立的項目。若複製完成後登記失敗，保留未登記的副本並回報位置。匯入不覆寫既有檔案。

## Reading and exercises / 閱讀與練習

Markdown uses CommonMark through `react-markdown`. Raw HTML is ignored. Images are resolved relative to the Markdown file and must remain within the same course; PNG, JPEG, GIF, and WebP are supported. Inline and reference-style images are checked during import using the same path and format rules as reading; an invalid image reference rejects the import and identifies the Markdown file, line, and image destination. Remote images, SVG, scripts, and automatic navigation are not supported. Links display their text and destination without opening a website. Reading a course never compiles or executes its code.

Markdown 透過 `react-markdown` 使用 CommonMark，忽略原始 HTML。圖片相對於 Markdown 所在位置解析，且必須留在同一課程內；支援 PNG、JPEG、GIF 與 WebP。匯入時會檢查行內及參照式圖片，使用與閱讀時相同的路徑及格式規則；圖片引用不合法時拒絕匯入，並指出 Markdown 檔案、行號與圖片目的位置。不支援遠端圖片、SVG、腳本或自動導覽。連結顯示文字與目的位置，不開啟網站。閱讀課程不會編譯或執行程式。

Opening an exercise for the first time copies only its listed source files into independent student work. Later opens reuse that saved work. Course exercises do not provide file creation, deletion, or renaming. **Reset exercise** restores those supplied files from the same course version after confirmation; extra files, other exercises, and other versions remain untouched. A reset failure is reported and can leave some supplied files already restored. It does not clear editor buffers on failure.

首次開啟練習時，只複製列出的來源檔案，建立獨立學生副本；之後開啟會使用已保存的作業。課程練習不提供新增、刪除或更名檔案。確認 **Reset exercise** 後，從同版本教材恢復這些檔案；保留額外檔案、其他練習與其他版本。重設失敗會明確回報，部分教材檔案可能已恢復，但不會清除尚留在編輯器中的內容。

## Ordinary projects / 一般專案

Import a complete ordinary C folder from **Projects → Import project**. It needs no CodeLearn manifest. The app edits its copied files, preserving the external folder. If there is exactly one `.c` file, it is selected as the main source; otherwise choose the main and additional C files under **Compile sources**. Include folders are optional. Choices are stored in the workspace's `Library/catalog.json`, outside project sources; no `.codelearn-project.json` is created. Makefile and CMake builds are not supported.

透過 **Projects → Import project** 匯入完整的一般 C 資料夾，不需要 CodeLearn 專用描述檔。程式只編輯複製後的檔案，保留外部資料夾。若只有一個 `.c`，會選為主要來源；否則在 **Compile sources** 選擇主要與其他 C 檔案，也可選擇 Include 目錄。設定保存在工作區的 `Library/catalog.json`，位於專案來源之外，不會建立 `.codelearn-project.json`。不支援 Makefile 或 CMake 建置。

## Removing workspace copies / 移除工作區副本

Choose **Remove** beside an imported course or project. Confirming permanently deletes the course's original workspace copy and all student exercise copies (including saved changes), or the project's working copy and compile settings. The external source and other items/versions are unchanged. The current bundled ID/version is protected, while earlier versions can be removed. Removal is refused for a dirty target or while busy. A missing registered copy is explicitly identified before confirmation; a successful catalog update with incomplete cleanup reports retained locations. Re-importing the same version or project creates fresh copies. The staged operation is not a crash-recovery system. If the removal result is unknown, **Retry checking the workspace** only refreshes the list. Already-open files from another item remain editable and savable; other workspace actions stay blocked. Closing still protects unsaved changes and requires confirmation of the unresolved result.

在匯入課程或專案旁選擇 **移除**。確認後會永久刪除課程原始教材副本、所有學生練習副本及已儲存的修改，或專案工作副本及編譯設定。外部來源及其他項目／版本不變。現行內建教材 ID 與版本受保護，舊版可移除。目標有未儲存修改或程式忙碌時禁止移除。已登記副本遺失時在確認前明確提示；清單已更新但清理不完整時回報殘留位置。重新匯入同版本教材或專案會建立全新副本。暫存改名流程不是當機復原系統。 若移除結果不明，**重試檢查工作區**只重新取得清單，不會重新移除；仍可編輯及儲存其他項目已開啟的檔案，其他工作區操作暫停。關閉程式仍會保護未儲存修改，且需確認尚未釐清的移除結果。

## Bundled C course / 內建 C 課程

The Windows standalone EXE and Linux AppImage contain **C 語言完整入門**, an offline Traditional Chinese beginner course with English technical terms and 17 chapters. Version 1.1 adds **68 core practice questions, 6 optional challenges, and 74 detailed solutions**. Each chapter follows Concepts → Guided Exercise → Practice → Review & Solutions; answer independently before checking solutions. There is no automatic grading or progress tracking. The original program block remains one per chapter. This arrangement is specific to the bundled course; imported courses do not need the same question counts or block order. On startup and after changing the workspace, the app makes this course available in that workspace if its course ID and version are not already present. Existing course versions, projects, and student edits are not replaced. Workspaces containing v1.0 retain that version and its independent student work when v1.1 is added. **Courses → Import course** continues to accept other complete course folders. Reading lessons does not require a compiler; Build/Run requires a separately installed, validated GCC, and Debug requires GDB. No toolchain is installed automatically.

Windows 單檔 EXE 與 Linux AppImage 內含離線的 **C 語言完整入門** 教材，以繁體中文為主、英文術語輔助，共 17 章。 v1.1 新增 **68 題核心練習、6 題選做挑戰及 74 份詳細解答**。每章依觀念、引導實作、課後練習、回顧與詳解排列；先自行作答，再閱讀參考解答。不提供自動判分或學習紀錄。每章仍只有原本的一個 Program Block。此安排僅適用內建課程，其他匯入課程不須遵循相同題數或區塊順序。啟動程式及切換工作區時，若該工作區尚無相同課程 ID＋版本，就會加入內建課程；不覆寫既有課程版本、Projects 或學生修改。已有 v1.0 的工作區加入 v1.1 後，兩個版本及各自學生副本仍分開保留。仍可透過 **Courses → Import course** 匯入其他完整課程資料夾。閱讀課文不需要編譯器，Build／Run 需要另行安裝並驗證的 GCC，Debug 需要 GDB；程式不會自行安裝工具鏈。
