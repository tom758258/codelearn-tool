# CodeLearn Tool Core

## 用途與責任

獨立 Rust 函式庫負責工具鏈探索、編譯、執行、除錯及程序管理，不依賴 Tauri 或前端。Desktop 透過本機路徑相依呼叫 Core；Core 不提供 CLI 或 Worker。

## 套件內容

根目錄 Cargo Workspace 管理 `crates/codelearn-tool-core`，排除獨立的 Desktop 套件。

| 模組 | 責任 |
| --- | --- |
| `build` | 建置請求、編譯／連結及產物所有權 |
| `run` | 執行請求、原始 I/O、取消及結果 |
| `debug` | GDB/MI3 工作階段、事件、斷點及檢查 |
| `toolchain` | 探索與驗證 |
| `toolchain_setup` | MSYS2 唯讀評估 |
| 私有支援模組 | 程序、暫存目錄及執行檔案處理 |

## 公開 API 與主要入口

| 入口 | 契約 |
| --- | --- |
| `toolchain::discover(&DiscoveryRequest)`、`validate` | 回傳候選或個別驗證結果，由呼叫端選用 |
| `toolchain_setup::locate`、`tool_paths`、`assess` | MSYS2 唯讀路徑檢查及評估 |
| `build::compile(&BuildRequest)` | 回傳 `BuildResult`，僅成功時附產物 |
| `run::start(RunRequest)` | 啟動 `RunSession` 或回傳 `RunStartError` |
| `debug::start(DebugRequest)` | 啟動 `DebugSession` 或回傳 `DebugStartError` |

## 工具鏈探索與驗證

Core 呼叫端須明確選定 GCC 執行檔的絕對路徑，並提供已存在、互不包含的 Workspace 與 CodeLearnTemp 目錄。選定的 `.c`、邏輯來源目錄與 Include 目錄，解析後必須位於 Workspace 內。文字來源會建立私有快照，亦可連結其他明確選定的 `.c`。GCC 以真實編譯／連結驗證；GDB 僅獨立檢查版本與可啟動性。候選建議順序先列可用工具，再依手動路徑、PATH、常見位置排序，不自動選定。

GDB 驗證僅檢查版本及啟動能力，不保證 MI3 相容；啟動除錯時才檢查 MI3。

## 工具鏈設定

Windows MSYS2 UCRT64 透過唯讀查詢評估，不安裝、更新或修改 PATH；請見[工具鏈設定](../toolchain-setup.zh-TW.md)。

## 編譯

建立 `BuildRequest::new(workspace_root, temp_root, gcc, source)` 並傳給 `build::compile`，明確選擇主要及額外 C 檔與 Include 目錄。

每次建置使用 C11 與 `-Wall -Wextra -g -O0 -fdiagnostics-color=never`，保留原始輸出與來源路徑，並提供可配置的逾時（預設 60 秒）。成功時才回傳 `BuildArtifact`；複製的引用會保留執行檔與快照，直到最後一份釋放。若要在釋放後檢查目錄清理錯誤，須保留 `BuildResult.cleanup` 的複本。Core 只刪除自己建立的建置子目錄。異常崩潰可能留下檔案；不提供啟動掃描清理或建置快取。

## 建置產物與清理

成功產物提供 `executable()` 與 `directory()`；使用執行檔時需保留產物生命週期。共享報告可觀察清理結果，包含最後引用釋放後。

## 執行

Core 呼叫端可透過 `run::start(RunRequest::new(artifact, workspace_root))` 執行 `BuildArtifact`，使用 `session.stop()` 或可共享的 `stop_handle()` 要求停止，再以 `session.wait()` 取得結果。釋放 Session 會要求停止，但不會同步等待清理。stdin 預先提供原始 Bytes，寫完即關閉；stdout/stderr 同時排空，完成清理後統一回傳原始 Bytes。逾時預設 30 秒，可指定任意正值 `Duration`。stdout/stderr 的**合計上限固定為 25 MiB**；實際超限才終止受控程序，並保留額度內資料。非零 Exit Code 仍屬一般程序退出。啟動、執行與程序清理錯誤分開回報。

每次執行均在 Artifact 內建立新的工作目錄。需要輸入檔時，指定 Workspace 內的 `input_root` 與明確列出的相對 `input_files`；僅複製這些檔案並保留目錄結構。修改副本不會覆寫來源檔。成功啟動的執行目錄保留至最後一份 Artifact 引用釋放；`RunResult.artifact` 會在結果存活期間保留它們。這些檔案是暫存資料。準備或啟動失敗時會盡可能只刪除當次部分目錄，並回報清理失敗。

程序清理失敗時，Core 會沿用既有的有限等待再試一次；重試成功也會刪除啟動失敗所建立的部分 Run 目錄。若仍無法確認清理完成，監督執行緒會停止重試並釋放持有的程序控制代碼；整個 Artifact 目錄（包含其下其他 Run 目錄）會在最後引用釋放後繼續保留於磁碟。啟動錯誤或執行結果，以及 `BuildResult.cleanup`，都會回報失敗原因、保留路徑與手動清理要求。刪除前必須確認所有使用該 Artifact 的程序均已終止。之後不會自動清理；OS 故障仍可能留下執行中或未回收的程序。

執行流程沿用 Windows Job Object 與 Linux Process Group，在正常退出、停止、逾時或輸出超限後清理受控後代。管線收集有清理等待期限，未關閉的管線會回報錯誤。若 OS 拒絕取消 I/O，既有管線執行緒仍可能阻塞並持有管線與 Artifact 引用；此情況會回報為清理失敗。這**不是沙箱**：學生程式仍有一般作業系統權限，可透過絕對路徑或 `..` 存取其他檔案，也可能逃離程序群組控制。輸出上限不限制程式記憶體、產生的檔案或多個 Session 的總記憶體。

## 除錯

Core 呼叫端可使用 `debug::start(DebugRequest::new(artifact, gdb, workspace_root))` 除錯 `BuildArtifact`，並明確選定 GDB 絕對路徑。啟動時停用 GDB 初始化檔與自動載入、確認 MI3 能力，再要求執行至 `main`。操作斷點、繼續／步進、暫停、呼叫堆疊與指定 Frame 變數時，須持續讀取 `session.take_events()`。命令接受與稍後的 `Stopped` 事件分開；只有實際停止才能確認進入 main 或完成步進／暫停。首版僅支援單一本機 Inferior 與 All-stop，不提供重新啟動、Attach、遠端除錯、Watch Expression 或互動式 stdin。

除錯沿用 Run 的指定輸入檔邊界，使用獨立工作目錄、預先 stdin 與增量原始 stdout/stderr 事件，**合計上限固定為 25 MiB**。結果保留 Artifact 與錯誤，不重複保存完整輸出。事件接收端過慢／中斷或 MI 回覆過長，會以可觀察的錯誤結束 Session。啟動、命令與 Running 逾時預設分別為 15、10、30 秒，接受正值 Duration，不能停用；每次進入 Running 重新計時，不計入停止等待時間。Stop 與 Drop 會要求非同步清理。

Windows 上，Core 會在可用時採用同一除錯工作目錄既有的短名稱路徑。若 Windows 未提供可用的短名稱，GDB 仍可能無法從其 Code Page 無法表示的路徑啟動程序。

除錯清理沿用 Windows Job Object；Linux 因 GDB 會另建 Inferior 程序群組，改用獨立 Session 與 pidfd，需支援 `/proc` 與 pidfd（Ubuntu 24.04 目標具備）。孤兒程序退出後由宿主 Init／Reaper 回收；Core 不改動應用程式的全域 Subreaper 設定。有限清理後若仍有殘留，包含等待宿主回收的 Zombie，會回報清理錯誤並保留 Artifact。此機制是程序管理，不是沙箱。

## 程序管理與安全

編譯程序透過 Windows Job Object 或 Linux Process Group 管理，在逾時與編譯器正常退出時清理受控衍生程序。輸出擷取至私有檔案以避免管線死鎖。GCC 繼承程序環境，並自行管理中間檔位置。程序管理與實際路徑核對不是作業系統沙箱，無法涵蓋刻意逃離管理群組的程序或所有間接 Header／Library 存取。

## 錯誤與限制

區分建置失敗、Run／Debug 啟動錯誤、執行結果與清理報告。程序成功不代表清理成功；保留原錯誤及殘留產物路徑以供手動確認。Core 不是安全沙箱。

## 開發與測試

由專案根目錄執行：

```sh
cargo fmt --all --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo test --workspace --locked
cargo build --workspace --locked
```

預設測試涵蓋路徑邊界、Windows 產物清理及編譯程序管理，不需要 GCC/GDB。Windows 路徑別名案例需要建立暫存 Junction 的權限。

真實 GCC 檢查須明確啟用：將 `CODELEARN_TEST_GCC` 設為既有 GCC 的絕對路徑，再執行 `cargo test --workspace --locked --test build -- --ignored --nocapture`。可選擇設定 `CODELEARN_TEST_GDB` 以檢查真實 GDB；設定 `CODELEARN_TEST_REQUIRE_PATH=1` 則要求選定的 GCC 亦可從目前 PATH 偵測到。這些檢查只編譯合成來源，不執行產出的程式，也不會自動安裝工具。

若要以合成 C 程式驗證執行功能，依上述方式設定 `CODELEARN_TEST_GCC`，再執行 `cargo test --workspace --locked --test run -- --ignored --nocapture`。三組整合測試涵蓋原始 I/O 與指定輸入檔、路徑／啟動失敗與 Artifact 生命週期、停止／逾時／釋放與後代程序，以及共用輸出額度的邊界。Linux 清理檢查另使用會自行結束、刻意離開程序群組的合成後代。既有條件式 Core 整合步驟會使用原有工具鏈，在 Windows 與 Linux 執行這些檢查；純文件或 UI 修改不會啟用它們。

真實除錯檢查須同時選定 `CODELEARN_TEST_GCC` 與 `CODELEARN_TEST_GDB`，再執行 `cargo test --workspace --locked --test debug -- --ignored --nocapture`。三組測試涵蓋 Session 操作、I/O 與限制，以及程序／資源生命週期，並整合至兩平台既有的條件式 Core 工具鏈步驟。Linux 容器需如一般桌面宿主般，具備可回收已退出孤兒程序的 Init；本機測試環境的 Reaper 不是 Core 相依，也不能取代 Core 終止程序的責任。

若要在 Windows 執行唯讀 MSYS2 整合檢查，將 `CODELEARN_TEST_MSYS2` 設為既有 MSYS2 根目錄，再執行 `cargo test --workspace --locked --test toolchain_setup -- --ignored --nocapture`。CI 僅於 Core 整合路徑篩選命中時執行。

## 相關文件

- [專案 README](../../README.zh-TW.md)
- [Desktop](../desktop/README.zh-TW.md)
- [課程格式](../course-format.zh-TW.md)
- [工具鏈設定](../toolchain-setup.zh-TW.md)
