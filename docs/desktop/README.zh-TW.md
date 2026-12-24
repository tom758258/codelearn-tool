# CodeLearn Tool Desktop

## 快速導覽

- [開發與建置](#開發與建置)
- [Tauri Backend 整合](#tauri-backend-整合)
- [課程與 Notebook](#課程與-notebook)
- [關閉與移除](#關閉與移除)
- [測試與驗證](#測試與驗證)

## 用途與架構

React／TypeScript／Vite 負責互動與呈現；Tauri 宿主承載本機介面，並委派編譯與除錯給獨立 Core。工作區、清單、編輯器與編譯狀態由 Desktop 管理，不涉及 CLI、Worker 或遠端服務。

## 開發環境與安裝

使用 Node.js **24**、npm，以及含 rustfmt 和 Clippy 的 stable Rust（**Desktop 需要 Rust 1.94 或更新版本**），目標平台為 Windows x64 或 Linux x64。建置前請安裝對應平台的 [Tauri 必要元件](https://v2.tauri.app/start/prerequisites/)。

- **Windows：** MSVC Rust 工具鏈、包含 Windows SDK 的 Visual Studio C++ Build Tools，以及 Microsoft Edge WebView2 Runtime。

- **Linux：** 封裝基準為 Ubuntu 24.04 x64。請安裝下列開發套件以建置桌面程式。Core 編譯功能需另有可用的 GCC；桌面程式不安裝工具鏈。

```sh
sudo apt-get update
sudo apt-get install --no-install-recommends -y libwebkit2gtk-4.1-dev build-essential curl wget file libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev libfuse2t64
```

## 開發與建置

由專案根目錄執行：

```sh
cargo build --workspace --locked
cd apps/desktop
npm ci
npm run tauri -- dev
```

`npm run dev` 僅啟動位於 `http://127.0.0.1:5173` 的前端預覽；`npm run tauri -- dev` 會一併啟動桌面視窗。

在 `apps/desktop` 完成 `npm ci` 後：

| 平台 | 指令 | 產物 |
| --- | --- | --- |
| Windows x64 | `npm run tauri -- build --no-bundle -- --locked` | `src-tauri/target/release/CodeLearn Tool.exe` |
| Linux x64 | `npm run tauri -- build --bundles appimage -- --locked` | `src-tauri/target/release/bundle/appimage/*.AppImage` |

這些指令會自動建置前端。Windows 產生無安裝程式的獨立 EXE；Linux 產生 AppImage，不產生 `.deb`。

Windows x64 EXE 需要目標電腦已安裝 Microsoft Edge WebView2 Runtime；EXE 不包含或安裝此執行環境。請使用具備可正常運作 WebView2 的受支援 Windows 環境。

Linux AppImage 以 **Ubuntu 24.04 x64** 建置，不保證適用舊版發行版或所有 Linux 桌面；相容性受 glibc、圖形環境、WebKitGTK 相關函式庫及 AppImage/FUSE 支援影響。啟動前請執行 `chmod +x <file>.AppImage` 賦予執行權限。請參閱 [Tauri AppImage 說明](https://v2.tauri.app/distribute/appimage/)。

建置成功或 Artifact 上傳成功不代表桌面執行相容性已驗證；仍須在各目標平台實際啟動 GUI。AppImage 封裝不是安全沙箱。

開啟 **Actions → Build Windows Desktop** 或 **Build Linux Desktop → Run workflow**。各平台獨立執行，皆提供 **build**（預設，普通建置）與 **release-acceptance**（完整適用自動檢查、原生封裝啟動／關閉 Smoke，以及同一候選成品校驗）。不建立 Release 或 Tag。

| 下載類型 | Artifact 名稱 |
| --- | --- |
| 普通建置 | `codelearn-tool-<platform>-<short-sha>` |
| 通過驗收的候選成品 | `codelearn-tool-release-acceptance-<platform>-<short-sha>` |
| 驗收證據 | `codelearn-tool-acceptance-evidence-<platform>-<short-sha>-<run-id>-<attempt>` |

平台為 `windows-x64` 或 `linux-x64`；短 SHA 取自實際 Git HEAD（至少七碼）。全部要求保留 **30 天**。候選成品包含原 EXE／AppImage 及 `checksums.txt`；證據包含 `report.json`、`summary.md`，記錄完整來源 Commit。驗收失敗或受阻不會上傳候選成品。自動驗收不取代完整原生 GUI 驗證或人工發布批准。

從儲存庫根目錄可使用 `python -B scripts/build_desktop.py`（Windows 也可用 `scripts/build-desktop.ps1`）進行普通建置。Release Acceptance 需 Python 3.11+（Actions 固定 3.12）及隔離的 Help 依賴、Node 24、Rust 工具鏈與原生 GUI 環境；Linux 可先設定真實 GCC/GDB 的絕對路徑 `CODELEARN_TEST_GCC`、`CODELEARN_TEST_GDB` 再執行 `python -B scripts/release_acceptance.py`。Windows 完整驗收必須從拋棄式 GitHub Runner 開始，先安裝 UCRT64 GCC、驗證 GDB 尚未安裝的唯讀查詢、再安裝 GDB；不在一般本機修改系統工具鏈或使用既有學生工作區。Windows 入口 `scripts/release-acceptance.ps1` 轉交 Python 參數與結束碼。Linux 採 Xvfb／Openbox 原生視窗及 AppImage extract-and-run（同成品位元組的 FUSE-less 方式）。完整 GUI 操作仍須另依測試規範驗收。

## 套件與進入點

Tauri 透過本機路徑依賴 Core。根目錄與 Tauri 各自追蹤獨立的 `Cargo.lock`；前端使用 `apps/desktop/package-lock.json`。

| 路徑 | 用途 |
| --- | --- |
| [src/main.tsx](../../apps/desktop/src/main.tsx) | 頁面、狀態與關閉流程 |
| [src-tauri/src/main.rs](../../apps/desktop/src-tauri/src/main.rs) | 原生命令入口 |
| [src-tauri/tauri.conf.json](../../apps/desktop/src-tauri/tauri.conf.json) | WebView、建置與封裝設定 |
| [package.json](../../apps/desktop/package.json) | 前端及 Tauri CLI 指令 |

## 前端模組分工

| 模組 | 責任 |
| --- | --- |
| `CourseText.tsx` | 本機 Markdown 閱讀及圖片 |
| `Editor.tsx`、`Workbench.tsx` | Monaco 分頁、來源設定、Build／Run／Debug |
| `SettingsPanel.tsx`、`ToolchainSetup.tsx` | 工作區與工具鏈設定 |
| `appearance-init.ts`、`theme.ts`、`i18n/` | 語言、主題及介面翻譯 |

## Tauri Backend 整合

| 模組 | 代表性命令 |
| --- | --- |
| `workspace`、`bundled_course` | `get_library`、`import_learning`、`remove_learning`、`ensure_builtin_course`、`get_course_content`、`get_course_image` |
| `compile` | `open_unit`、`read_authored_file`、`save_authored_file`、`set_editor_dirty`、`set_compile_targets`、`compile_sources`、`prepare_close` |
| `toolchain_setup` | `assess_toolchain_setup` 及探索／驗證命令 |
| `run`、`debug` | `run_program`、`stop_run`、`debug_program`、`debug_action`、`stop_debug` |

主視窗權限允許原生檔案選擇、事件監聽與取消監聽、視窗關閉與銷毀，以及設定視窗主題。未儲存內容的確認由應用程式關閉流程處理。Dialog Plugin 間接依賴 `tauri-plugin-fs`；Desktop 未開放前端檔案系統權限，也不用它處理 Workspace 操作。Monaco 及其背景工作程式隨應用程式於本機載入，不使用 CDN；其樣式需要內容安全政策允許行內樣式，腳本來源仍受限制。Monaco 採 MIT 授權；確切相依版本記錄於 Rust 與 npm Lockfile。

檔名傳遞使用 `percent-encoding` 保留原始檔名位元組；設定與工作區操作使用 `serde`、`serde_json`、`tempfile` 和 `same-file`。`pulldown-cmark` 於匯入時驗證 Markdown 圖片引用。

## 課程與 Notebook

在 **課程** 選擇 **匯入課程**，匯入包含 `course.json` 的完整資料夾。選擇課程與章節，即可依序閱讀文字與圖片；按 **開啟練習** 才會在需要時建立練習副本。閱讀不需要 GCC/GDB；Markdown 中的 HTML 與遠端圖片不會執行或載入，教材內的程式片段僅供閱讀。

相同課程 ID 與版本不可重複匯入；不同版本及練習各自保存學生檔案。**重設練習** 會先確認，再從同版本原始教材恢復該練習提供的檔案，保留額外檔案與其他練習。活動程式或除錯程序尚未完成清理時不能重設。檔案、路徑要求及部分失敗的處理方式請見格式說明。

Windows 單檔 EXE 與 Linux AppImage 內含離線的 **C 語言完整入門** 教材，以繁體中文為主、英文術語輔助，共 17 章。v1.0 包含 **68 題核心練習、6 題選做挑戰及 74 份詳細解答**。每章依觀念、引導實作、課後練習、回顧與詳解排列；先自行作答，再閱讀參考解答。不提供自動判分或學習紀錄。每章仍只有原本的一個 Program Block。此安排僅適用內建課程，其他匯入課程不須遵循相同題數或區塊順序。啟動程式及切換工作區時，若該工作區尚無相同課程 ID＋版本，就會加入內建課程；不覆寫既有課程版本、Projects 或學生修改。開發期間內建教材固定為 1.0 版。若要閱讀最新的內建教材，請選擇全新的空白工作區；既有相同 ID＋版本的副本會保留，不會自動更新或遷移。仍可透過 **課程 → 匯入課程** 匯入其他完整課程資料夾。閱讀課文不需要編譯器，Build／Run 需要另行安裝並驗證的 GCC，Debug 需要 GDB；程式不會自行安裝工具鏈。

課程描述檔、圖片與路徑限制及隔離請見[課程格式](../course-format.zh-TW.md)。

## 專案

在 **專案** 選擇 **匯入專案**，複製一般 C 專案資料夾；來源不需要 CodeLearn 設定檔。在 **編譯來源** 選定主要 `.c`、其他 `.c` 與 Include 資料夾；只有一個 C 檔案的專案會自動選定。選擇保存於工作區管理資料，不寫入專案來源副本。不支援 Makefile/CMake 或多組建置目標。

## 工作區與設定

**設定** 集中設定工作區、暫存目錄、GCC 與 GDB。輸入或瀏覽絕對目錄後按 **套用資料夾**；**使用預設值** 需套用才生效。預設分別是 Tauri `appDataDir` 下的 `LearningWorkspace` 與 `appCacheDir` 下的 `CodeLearnTemp`。偏好保存在 `appConfigDir` 的 `workspace-settings.json`，與資料目錄分離。無效設定會顯示錯誤，不會默默改用預設；切換目錄保留舊資料，也不清空暫存檔。

使用 **尋找已安裝的工具**，或輸入執行檔絕對路徑後按 **檢查工具**，再明確選擇 **使用 GCC** 或 **使用 GDB**。GCC 須通過真實編譯／連結檢查；GDB 先驗證執行檔及成功回傳的 GNU GDB `--version` 結果；啟動除錯時才實際建立 MI3 工作階段並檢查相容性。保存的路徑會在啟動時重新驗證；GDB 無效不影響有效 GCC 的建置與執行。切換工作區保留工具選擇，不自動安裝、更換或選定工具，也不修改系統 PATH。

MSYS2 唯讀評估及手動安裝請見[工具鏈設定](../toolchain-setup.zh-TW.md)。

## 語言與外觀

開啟 **設定 → 外觀**，選擇英文或繁體中文，以及跟隨系統、亮色或暗色。首次啟動會偵測系統語言（繁中環境預設繁中，其餘為英文），並跟隨系統主題。兩項偏好獨立保存，不影響工作區及工具鏈設定。教材語言、程式碼、GCC/GDB 與學生程式的原始輸出保持不變。Monaco 的內建選單及搜尋控制項於啟動時載入離線語言資源；切換介面語言後需重新啟動程式以更新這些控制項。原生視窗外觀與系統對話框語言依平台支援而定。

標題列的**說明 → 使用說明**開啟獨立的雙語離線手冊（[使用說明](USER_GUIDE.zh-TW.md)）。已有相同語言與主題視窗時僅聚焦並保留閱讀位置；再次點擊才套用變更偏好。關閉 Help 不停止 Run／Debug；主視窗實際銷毀時關閉 Help，取消退出則保留。Vite 複製 `public/help/` 的兩頁 HTML 及 CSS 到 `dist/help/`，由 Tauri 封裝；正常建置和使用不需 Python。維護與驗證請見 [Help 維護說明](../help/README.md) 及 [測試規範](../testing-guidelines.md)。

## 編輯與儲存

每個檔案分頁各自保留未儲存內容；選擇 Header 不會改變編譯來源。**儲存** 儲存所有修改過的分頁。離開練習／專案、切換工作區或關閉時，提供 **儲存／放棄／取消**。儲存前比較磁碟與上次開啟或保存的內容；衝突及寫入失敗時保留編輯內容。**重新載入檔案** 可在確認後放棄編輯。檔案須為 UTF-8，儲存透過同資料夾的暫存檔替換目的檔；無法防止所有外部寫入競合。

## 編譯、執行與除錯

**建置**、**執行**、**除錯** 先儲存目前練習／專案所有修改過的檔案。Run 與 Debug 在沒有有效編譯結果時自動建置；儲存或編譯失敗即停止，不會改執行舊的成功結果。同時只保留一份目前有效的編譯結果；切換操作單元、修改來源、編譯選擇、GCC 或工作區時使其失效。重用前會核對已掌握來源內容與選定的 GCC 檔案；不提供檔案監看或完整間接 Header 追蹤。

**標準輸入** 於啟動時一次送出文字後關閉。**程式輸出** 顯示最終 stdout/stderr、結果、結束代碼及錯誤。Run 不即時串流輸出，也不接受互動輸入。同時僅允許一個執行或除錯程序；Run 期間編輯器唯讀。啟動及執行期間仍可按 **停止**，除關閉目前課程或專案外，其他操作須等候程序與清理完成才恢復。執行限制為 **30 秒**，stdout/stderr **合計 25 MiB**。輸入與結果僅留於記憶體，不建立歷史或上傳；編譯結果釋放後，暫存執行目錄可能消失，不提供執行輸入檔選擇。

選擇 **除錯** 會停在 `main`。點擊行號旁可新增／移除斷點，並使用 **繼續**、**逐步進入**、**逐步略過**、**逐步跳出** 或 **暫停**。暫停時可查看變數及呼叫堆疊，選擇堆疊項目可查看該層變數與可用來源。程式輸出與除錯訊息分開顯示。除錯期間編輯會要求停止、保留輸入，並等候清理完成才恢復其他操作。

## 關閉與移除

使用課程標題列的 **關閉課程** 或專案工具列的 **關閉專案**，可返回該頁面的歡迎畫面，不退出應用程式。課程、專案檔案、已儲存的練習副本及編譯設定保留，可直接重新開啟。若正在執行或除錯，關閉會要求停止並等待清理，再透過儲存／放棄／取消保護未儲存修改。取消會保留工作畫面；已停止的程式或除錯程序不會自動重啟。獨立建置、儲存、清理或移除結果未確認期間，暫時不能關閉課程或專案。若關閉回覆遺失而無法確認原本開啟的檔案，其他工作區操作暫停；**重試關閉**只重試已確認的關閉，不會重複儲存、移除或切換頁面。

使用匯入課程或專案旁的 **移除**，可永久刪除該項目的工作區副本、已儲存的學生修改及專案編譯設定。現行內建教材 ID 與版本受到保護，舊版本仍可移除。請先儲存或放棄目標的未儲存修改，等待編譯、執行、除錯或其他操作完成；確認視窗預設取消。外部來源不變，重新匯入建立全新工作副本。移除未完成時，程式會回報失敗或殘留資料的位置；已更新清單但有清理警告的項目仍可重新匯入。移除不保證當機時的交易原子性。 若移除結果不明，**重試檢查工作區**只重新取得清單，不會重新移除；仍可編輯及儲存其他項目已開啟的檔案，其他工作區操作暫停。關閉程式仍會保護未儲存修改，且需確認尚未釐清的移除結果。

執行或除錯期間關閉目前課程／專案或應用程式視窗，會先要求停止並等待完成。尚未解決的清理問題須經 **保持開啟／仍然關閉** 確認，之後才處理未儲存內容。仍要關閉僅代表確認警告，不會修復清理或證明所有程序已退出。此保護適用一般關閉，不涵蓋作業系統強制終止。學生程式具有一般作業系統存取權，程序管理**不是沙箱**。

## 安全與隱私

匯入保留外部來源，拒絕符號連結、Windows Junction 及特殊檔案。工作區與暫存目錄不可重疊，包括實體路徑別名。複製失敗時，僅清理該次建立且檔案系統身分仍相符的項目；意外新增內容與清理錯誤會保留並回報。複製不是交易，崩潰可能留下部分資料；檢查無法防止其他程序在操作期間持續替換項目。

學生程式及結果保留本機，不提供遙測、雲端服務或學習紀錄儲存。程式保有一般作業系統權限；程序管理及 AppImage 封裝都不是安全沙箱。

## 測試與驗證

由 `apps/desktop` 執行：

```sh
npm ci
npm run typecheck
npm run build
cargo fmt --manifest-path src-tauri/Cargo.toml --check
cargo clippy --locked --manifest-path src-tauri/Cargo.toml --all-targets -- -D warnings
cargo test --locked --manifest-path src-tauri/Cargo.toml
cargo build --locked --manifest-path src-tauri/Cargo.toml
```

直接執行 Tauri 的 Cargo 檢查前，請先建置前端。目前未建立通用前端測試套件或 npm test 指令。Desktop Workspace 測試使用暫存合成檔案，涵蓋設定保存、根目錄與連結邊界、匯入／複製保護、New File 限制，以及複製失敗清理。Core 預設測試涵蓋路徑邊界、產物清理錯誤（Windows）及編譯程序管理，不需要 GCC/GDB。Windows 路徑別名測試會建立暫存 Junction，執行環境須允許此操作。

Desktop 測試也涵蓋 UTF-8 讀寫、外部修改衝突、未儲存編輯、來源邊界，以及衝突操作的拒絕。另有需明確啟用的 Desktop 編譯測試，使用既有 GCC 驗證單檔／多檔、警告、失敗編譯及結果失效，不執行編譯產出的程式。在 `apps/desktop` 設定 `CODELEARN_TEST_GCC` 為 GCC 絕對路徑，再執行 `cargo test --locked --manifest-path src-tauri/Cargo.toml desktop_compile_tracks -- --ignored --nocapture`；亦可提供 `CODELEARN_TEST_GDB` 檢查 GDB 選擇。原生編輯器互動仍須於 Windows 與 Linux 進行 GUI 驗證。

課程／專案測試涵蓋格式驗證、版本隔離、練習副本／重設、本機圖片邊界及編譯來源保存。若要以合成程式驗證 Desktop 執行／除錯接線，設定 `CODELEARN_TEST_GCC` 與 `CODELEARN_TEST_GDB` 為既有執行檔絕對路徑，再於 `apps/desktop` 執行 `cargo test --locked --manifest-path src-tauri/Cargo.toml desktop_ -- --ignored --nocapture`。這些測試會執行本機合成程式。兩個平台仍須各完成代表性的課程與專案 GUI 流程，建置成功不代表介面相容性已驗證。

可於 `apps/desktop` 使用 `node --test tests/appearance.test.mjs` 執行既有的外觀檢查。未提供 npm test 指令或通用前端測試套件。

`CI` 在 Push 至 `main` 或 Pull Request 時執行：前端安裝、型別檢查及建置只在 Ubuntu 執行一次，Core 與 Tauri 的 Clippy／Test／Build 分別在 Windows 及 Linux 執行。Format 僅在 Linux 檢查。前端產物透過保留一天的內部 Artifact 供 Tauri Job 使用；CI 不發布桌面下載產物。

## 相關文件

- [專案 README](../../README.zh-TW.md)
- [Core](../core/README.zh-TW.md)
- [課程格式](../course-format.zh-TW.md)
- [工具鏈設定](../toolchain-setup.zh-TW.md)
