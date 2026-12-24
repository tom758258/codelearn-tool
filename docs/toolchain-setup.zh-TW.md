# 工具鏈設定

請先使用 **設定 → 編譯器與除錯器 → 尋找已安裝的工具**。可用的
GCC/GDB 可以來自 MSYS2 或其他安裝來源，只有明確按 **使用 GCC** 或 **使用 GDB**
才選用並保存。啟動時會重新驗證已保存的工具；環境檢查不會自動改選其他工具。

MSYS2 檢查失敗時，工作階段中的工具選擇與候選清單保持原狀。檢查完成後，確實
未通過驗證的工具仍依既有規則失效；不同路徑若指向同一執行檔，會保留目前選擇。
這些結果都不覆寫已保存路徑，仍須明確按 **使用 GCC** 或 **使用 GDB** 才保存新選擇。

Windows 的 **工具鏈設定（Windows） → 檢查 MSYS2** 預設檢查 `C:\msys64`，可用
**瀏覽** 或輸入另一個 MSYS2 根目錄的絕對路徑，不會掃描整碟。指定根目錄內須有
UCRT64 目錄、pacman 執行檔、MSYS runtime、pacman 設定及本機套件資料庫。
網路／裝置路徑、解析至根目錄外的元件、不完整環境及已存在的套件資料庫鎖都會被拒絕。
目錄結構與版本檢查只能檢查一致性，不是執行檔官方身分的密碼學證明；請選擇可信的安裝。

結果會區分這個 MSYS2 的已安裝套件，以及 CodeLearn 已知的可用工具；兩者皆無時
才預設勾選該工具。可個別選擇 GCC/GDB，再按 **重新整理套件預覽**。
供檢視的表格會列出套件來源、版本、新增相依及既有套件；任何既有套件變更均標示為
禁止，包含相同版本重裝。修改路徑或選項會使舊預覽失效，錯誤提供詳細資訊及重試入口。

**目前沒有 Install 操作。** 即使預覽全部是新套件，也不足以授權實際安裝。程式
不會同步套件資料庫、下載、安裝、更新、替換、移除、修復、自行升權或變更系統 PATH。
僅子程序會使用該 MSYS2 的 PATH 與 UCRT64 環境。唯讀查詢設有 30 秒上限，沿用
既有程序監督；這不代表中止真正的套件安裝是安全的。

若 MSYS2 未安裝或過舊，請將 Settings 中的官方網址複製至瀏覽器，依
[安裝說明](https://www.msys2.org/)與[更新說明](https://www.msys2.org/docs/updating/)
手動處理，再回程式重新檢查。程式會沿用既有搜尋與驗證，顯示指定 UCRT64 目錄的候選。
GCC 須通過實際編譯／連結探測；GDB 須通過版本／啟動檢查。套件存在不代表工具可用，
仍須明確按 **使用 GCC／使用 GDB** 才保存選擇。Linux 維持既有手動工具選擇；
MSYS2 環境檢查僅提供於 Windows。

Settings 也提供手動套件指令。依官方說明完成更新後，在 **MSYS2 UCRT64** 終端機
執行所需工具的指令：

```sh
pacman -S --needed mingw-w64-ucrt-x86_64-gcc
pacman -S --needed mingw-w64-ucrt-x86_64-gdb
```

確認前須自行檢視 pacman 提出的變更，因為手動操作可能修改既有套件。
上述指令僅供參考，程式不會執行它們。

## 安裝安全界線

CLI 預覽無法建立必要的「只新增」交易保證：`--print` 會啟用 `NOCONFLICTS`／
`NOLOCK`，檢查方式與真正安裝不同，且無法將已檢視狀態鎖定至另一個安裝命令；
`sync` 只輸出交易的新增清單，隨後釋放交易，不是完整且可機器判讀的移除／替換計畫。
`--needed` 只略過最新套件，不能禁止升級舊套件。MSYS2 僅支援完整系統更新，
快取資料庫也不能證明目前版本一致性；安裝 scripts/hooks 與其他程序並行變更
亦需要額外保證。

因此本實作停在唯讀評估與手動引導，沒有為尚不可用的安裝操作新增安裝生命週期、
取消或關閉控制。未來若要啟用安裝，須另外驗證能可靠執行禁止更新／替換／移除，
以及事前確認新增相依的交易機制；成功解析預覽或自動回答 pacman 提示都不足以放行。

其他方式亦有評估：`IgnorePkg`、固定版本、本機套件檔案（`-U`）或僅下載模式，都
無法將使用者已檢視的相依清單綁定至不變且只新增的交易。對執行中的 pacman 輸入
確認可以保留交易鎖，但提示／表格是給人閱讀的協定，不是完整的具型別交易契約；
MSYS2 另有將提問預設答案改為 yes 的修補。因此自動回答提示或等待逾時都不能取代
安裝政策。

libalpm 並非完全無法達成：其 `alpm_trans_init/prepare/commit`、
`alpm_trans_get_add/remove` 可以在同一筆持鎖交易內檢查完整套件集合並取得同意。
API 也提供 `NOHOOKS`／`NOSCRIPTLET`，但略過安裝動作不代表工具已正確且受支援地
安裝。要用於目前程式，仍須建立受支援的 Windows/MSYS runtime 接線、設定／簽章
處理、提問 callback、完整套件檔案與 hooks 檢查，以及不會強制終止提交中交易的
生命週期；目前的 CLI 查詢尚未建立這些保證。

理論上，完整驗證、全部為新套件且無必要 scripts/hooks 的集合，可在上述持鎖交易內
被允許。但僅看套件名稱與預覽無法可靠辨識該情境。因此目前程式不放行任何安裝情境，
也不宣稱半自動安裝已完成。

### 上游參考來源

- [`--print` implementation](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/src/pacman/pacman.c)
- [`sync` implementation](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/src/pacman/sync.c)
- [`--needed`](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/doc/pacman.8.asciidoc)
- [supports full system upgrades](https://www.msys2.org/docs/updating/)
- [patches question defaults to yes](https://github.com/msys2/MSYS2-packages/blob/1937b3b0268881eea0e687e824c52c97432aa667/pacman/0016-Change-default-answer-of-all-queries-to-yes.patch)
- [`alpm_trans_init/prepare/commit`, `alpm_trans_get_add/remove`](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/lib/libalpm/alpm.h)
