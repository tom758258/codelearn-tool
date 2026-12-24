[English](README.md)

# CodeLearn Tool

面向 Windows 與 Linux 的程式學習桌面應用程式，從 C 語言開始，以學習為主，不以取代完整 IDE 為目標。

## 主要功能

- Notebook 式離線 Markdown 教材及本機圖片；內建繁體中文 C 語言入門 v1.0，共 17 章、68 題核心練習、6 題選做挑戰及 74 份詳細解答。閱讀不需要 GCC/GDB。
- 匯入完整課程與一般 C 專案資料夾；獨立學生副本及重設練習。
- Monaco 多檔案編輯、明確選擇編譯來源、Build／Run／Stop 及 GDB/MI3 Debug，支援斷點、單步、變數與呼叫堆疊。
- 關閉課程或專案不退出程式、不刪除已儲存資料；移除是獨立操作，確認後永久刪除指定工作區副本。
- 工作區、暫存、GCC 與 GDB 設定；英文及繁體中文介面、跟隨系統／亮色／暗色主題。
- 雙語離線使用說明，從標題列的**使用說明**按鈕開啟獨立視窗，跟隨目前語言與主題；見[使用說明](docs/desktop/USER_GUIDE.zh-TW.md)。
- Windows MSYS2 UCRT64 唯讀設定檢查及套件預覽；不提供自動安裝工具鏈。
- 檔案與設定保留本機；不提供遙測、雲端服務、課程編製、自動判分或學習進度儲存。學生程式執行不是沙箱。

## 元件分工

| 元件 | 責任 |
| --- | --- |
| Core | 獨立 Rust 工具鏈探索、驗證、編譯、執行、除錯及程序管理 |
| Desktop | React 介面、Tauri 整合、課程、專案、工作區及編輯器 |
| 內建課程 | 離線 C 語言教材 |
| 外部工具鏈 | 使用者自行安裝及選用的 GCC、GDB |

## 專案結構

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

根目錄 Cargo Workspace 管理 Core，排除獨立的 Tauri Cargo 套件。Tauri 透過本機路徑相依 Core；根目錄 Cargo、Desktop Cargo 及 npm 各自追蹤 Lockfile。不提供 CLI 或 Worker。

## 主要相依技術

| 元件 | 相依與用途 |
| --- | --- |
| Core | Rust、`same-file`、`tempfile`、Linux `libc`、Windows `windows-sys` |
| Desktop 宿主 | Tauri 2.13、原生 Dialog Plugin、Serde 及本機工作區處理 |
| Desktop 介面 | React 19、TypeScript、Vite、Monaco Editor、`react-markdown` |
| Markdown 驗證 | `pulldown-cmark` |
| 開發 | Node.js 24、npm、stable Rust |
| 外部工具 | GCC 與 GDB，不隨程式內建或自動安裝 |

確切版本記錄於三份 Lockfile。

## 快速開始

### 一般使用者

由下述手動建置流程取得 Windows 單檔 EXE 或 Linux AppImage。開啟課程、選擇章節並開啟練習。要建置或執行，請於設定選用已驗證的 GCC；除錯須另選 GDB。詳見[工具鏈設定](docs/toolchain-setup.zh-TW.md)及 [Desktop](docs/desktop/README.zh-TW.md)。

### 開發者

安裝 Node.js 24、npm 及含 rustfmt／Clippy 的 stable Rust（Desktop 需 **Rust 1.94 或更新版本**）。目標為 Windows x64 MSVC（Visual Studio C++ Build Tools／Windows SDK 及 WebView2）或 Linux x64（Ubuntu 24.04 封裝基準）。安裝 [Tauri 必要元件](https://v2.tauri.app/start/prerequisites/)，Linux 套件見 [Desktop 開發環境](docs/desktop/README.zh-TW.md#開發環境與安裝)。從專案根目錄執行：

```sh
cargo build --workspace --locked
cd apps/desktop
npm ci
npm run tauri -- dev
```

於 `apps/desktop`，`npm ci` 安裝鎖定相依、`npm run dev` 僅啟動前端預覽、`npm run tauri -- dev` 啟動完整桌面開發環境、`npm run build` 建置前端資源。

## 建置

在 `apps/desktop` 完成 `npm ci` 後：

| 平台 | 指令 | 產物 |
| --- | --- | --- |
| Windows x64 | `npm run tauri -- build --no-bundle -- --locked` | `src-tauri/target/release/CodeLearn Tool.exe` |
| Linux x64 | `npm run tauri -- build --bundles appimage -- --locked` | `src-tauri/target/release/bundle/appimage/*.AppImage` |

Windows 產生無安裝程式的單檔 EXE，目標電腦須具備 Microsoft Edge WebView2 Runtime。Linux 採 Ubuntu 24.04 x64 建置 AppImage，不產生 .deb；執行前以 `chmod +x <file>.AppImage` 賦予執行權限。不保證相容舊版發行版或所有 Linux 桌面。

開啟 **Actions → Build Windows Desktop** 或 **Build Linux Desktop → Run workflow**。各平台獨立執行，皆提供 **build**（預設，普通建置）與 **release-acceptance**（完整適用自動檢查、原生封裝啟動／關閉 Smoke，以及同一候選成品校驗）。不建立 Release 或 Tag。

| 下載類型 | Artifact 名稱 |
| --- | --- |
| 普通建置 | `codelearn-tool-<platform>-<short-sha>` |
| 通過驗收的候選成品 | `codelearn-tool-release-acceptance-<platform>-<short-sha>` |
| 驗收證據 | `codelearn-tool-acceptance-evidence-<platform>-<short-sha>-<run-id>-<attempt>` |

平台為 `windows-x64` 或 `linux-x64`；短 SHA 取自實際 Git HEAD（至少七碼）。全部要求保留 **30 天**。候選成品包含原 EXE／AppImage 及 `checksums.txt`；證據包含 `report.json`、`summary.md`，記錄完整來源 Commit。驗收失敗或受阻不會上傳候選成品。自動驗收不取代完整原生 GUI 驗證或人工發布批准。

## 測試與驗證

| 層級 | 驗證 |
| --- | --- |
| 前端 | 型別檢查與前端建置；獨立外觀檢查 |
| Core | Format、Clippy、Test、Build |
| Desktop Backend | Tauri Format、Clippy、Test、Build |
| 課程 | 內建 C 教材一致性 |
| 工具鏈 | 條件式選用 GCC/GDB 整合及 Windows MSYS2 唯讀檢查 |
| GUI | 實際 Windows／Linux Desktop 互動 |
| 封裝 | 手動 EXE／AppImage 建置及發布驗收，與完整 GUI 驗證分開 |

由專案根目錄執行：

```sh
cargo test --workspace --locked
python3 scripts/check_c_foundations.py
cd apps/desktop
npm ci
npm run typecheck
npm run build
```

CI 在 main Push 及 Pull Request 執行：Frontend Quality 在 Ubuntu 執行一次，Core／Tauri 在 Windows 及 Linux 檢查。Format 僅 Linux 執行；Core 工具鏈整合依路徑篩選。前端 dist 作為內部產物保存一天。CI 不發布桌面下載，也不代表原生 GUI 或正式發布驗收。完整指令與選用測試條件請見元件文件。

## 文件導覽

### 主要文件

- [Core](docs/core/README.zh-TW.md)
- [Desktop](docs/desktop/README.zh-TW.md)
- [工具鏈設定](docs/toolchain-setup.zh-TW.md)

### 工程文件

- [課程格式](docs/course-format.zh-TW.md)
- [課程 JSON Schema](docs/course.schema.json)
- [範例課程](examples/first-steps/course.json)
- [AGENTS.md（英文）](AGENTS.md)

## 參與開發

請保持修改集中於原需求，提出 Pull Request 前先閱讀 [AGENTS.md](AGENTS.md) 與適用的[課程格式文件](docs/course-format.zh-TW.md)。保留元件及安全界線。不得將 CI 或封裝檢查宣稱為未實際執行的編譯器、除錯器或 Desktop GUI 行為驗證。遵循適用的工具鏈及學生程式執行安全要求。

## 授權與免責聲明

Copyright (c) 2026 tom758258。CodeLearn Tool 採 [MIT License](LICENSE) 授權。第三方元件保留各自授權條款，請參閱 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。

CodeLearn Tool 應用程式圖示透過 ChatGPT 的 OpenAI 圖像生成功能產生，並由專案維護者審閱、選定。

CodeLearn Tool 是獨立非官方專案，不宣稱與編譯器、除錯器或第三方廠商具有隸屬、贊助或背書關係。GCC、GDB 及其他外部工具鏈為獨立專案與發行套件；本儲存庫不內建或重新散布這些工具。第三方名稱及商標屬各自權利人。使用者必須遵循適用的軟體、工具鏈及文件授權條款。

編譯、執行或除錯不受信任的程式可能影響系統及檔案。請遵循工具鏈及系統安全要求。程序管理不提供安全沙箱。MIT License 不提供任何擔保。
