# 04｜標準輸入與輸出｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** `stdin`、`stdout`、`scanf`、位址運算子
`&`、回傳成功讀取項目數。

### Q1｜輸入中的空白與換行

程式使用 `scanf("%d %d", &first, &second);`。以下兩種 Standard input
是否都能讀取兩個整數？

輸入 A：`18 5`\
輸入 B：`18` 後換行再輸入 `5`

請說明原因。

### Q2｜判斷 scanf 轉換項目數

```c
int first;
int second;
int result = scanf("%d %d", &first, &second);
```

若 Standard input 是 `12 8 99`，`result` 會是 2 還是
3？第三個數字會如何處理？請說明 `scanf`
回傳的是成功轉換的項目數，不是輸入中所有 token 的數量。

### Q3｜找出輸入程式的錯誤

以下錯誤片段僅供分析，勿直接執行。

```c
int number;
scanf("%d", number);
```

請指出錯誤並寫出正確形式。說明 `scanf` 為什麼需要取得變數的位址。

### Q4｜讀取兩數並計算差值

請完成程式：使用 `scanf` 讀取兩個整數；若沒有成功讀取兩個整數，輸出
`Invalid input` 並回傳非零狀態；若成功，輸出第一個數減第二個數。例如輸入
`12 5`，輸出 `Difference: 7`。請提供完整程式。本題限定合法整數及其差值均可用 `int` 表示。用 `Standard input` 在 Run 前輸入資料；不要求檢查多餘 token 或完整輸入剖析。

**自行核對：** `12 5` 應輸出 `Difference: 7` 並正常結束；`5 12` 應輸出 `Difference: -7`。只輸入 `12`（之後輸入結束）或 `abc`、`12 abc`，均須輸出 `Invalid input` 並回傳非零，不得使用未成功讀取的變數。
