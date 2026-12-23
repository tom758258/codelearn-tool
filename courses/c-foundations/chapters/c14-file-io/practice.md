# 14｜檔案處理｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：**
`FILE *`、`fopen`、`fputs`、`fgets`、`fclose`、檔案錯誤檢查。

### Q1｜理解 fgets 的讀取結果

假設已成功以讀取模式開啟檔案，且 `char buffer[64];` 足以容納第一行及終止字元。若檔案內容為 `First line` 換行 `Second line`，程式第一次成功執行
`fgets(buffer, sizeof buffer, file);` 後再
`printf("%s", buffer);`，會輸出哪一行？換行字元是否可能仍保留在 `buffer`
中？

### Q2｜分析檔案操作順序

為什麼建議先以 `"w"` 開啟檔案、寫入並 `fclose`，再以 `"r"`
重新開啟讀取？為什麼不能假設寫入內容在所有操作尚未完成時都已可安全讀取？

### Q3｜檢查寫入與關閉結果

假設程式已確認 `fopen` 成功，以下程式仍缺少哪些錯誤檢查？

```c
FILE *file = fopen("report.txt", "w");
if (file == NULL) {
    return 1;
}
fputs("Report\n", file);
fclose(file);
```

請說明 `fputs` 與 `fclose` 的回傳值分別可以協助檢查什麼。

### Q4｜同次執行寫入兩行並讀回

請寫出完整程式：開啟 `report.txt` 寫入 `Name: C` 與 `Level: Beginner`
兩行；檢查寫入與關閉結果；再以讀取模式開啟檔案，使用 `fgets`
逐行讀取並輸出；所有開檔、讀取錯誤及關閉結果都必須檢查。寫入與讀回應在同一次 Run
完成，不依賴不同 Run 之間的暫存檔案。

**自行核對：** 正常同一次 Run 必須讀回 `Name: C` 與 `Level: Beginner` 兩行；若任何一次開檔、必要檔案 I/O 或關閉失敗，應輸出明確錯誤並回傳非零。開檔失敗可人工核對，或僅在自行建立的隔離測試目錄中將 `report.txt` 設為一個同名目錄再測，勿改動真實文件或系統權限。
