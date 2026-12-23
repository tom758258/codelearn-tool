# 13｜動態記憶體｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：**
`malloc`、`NULL`、`sizeof`、初始化、記憶體生命週期、`free`。

### Q1｜計算配置大小

```c
size_t count = 5;
int *values = malloc(count * sizeof *values);
```

請用 C 表達式說明配置了多少個 `int` 的空間。為什麼不建議直接假設一個
`int` 永遠是 4 bytes？

### Q2｜追蹤動態陣列內容

```c
size_t count = 3;
int *values = malloc(count * sizeof *values);
if (values == NULL) {
    return 1;
}
for (size_t i = 0; i < count; ++i) {
    values[i] = (int)(i + 1) * 10;
}
printf("%d %d %d\n", values[0], values[1], values[2]);
free(values);
```

請推導輸出，並依序列出配置、初始化、使用、釋放四個階段。

### Q3｜找出記憶體洩漏路徑

此為故意漏掉資源清理的片段，只需分析路徑，不要反覆執行原片段。

假設 `some_error` 是已宣告的錯誤旗標：

```c
int *values = malloc(3 * sizeof *values);
if (values == NULL) {
    return 1;
}
if (some_error) {
    return 2;
}
free(values);
```

若 `some_error` 為真，程式會發生什麼問題？請修正這條錯誤路徑。

### Q4｜配置三個數值並找最大值

請完成程式：動態配置 3 個 `int`、檢查 `malloc`、寫入
12、7、20、找出最大值並輸出 `Max: 20`，最後釋放記憶體。

**自行核對：** 原資料輸出 `Max: 20`；把三個元素改成 `-12`、`-7`、`-20` 應輸出 `Max: -7`。若配置失敗，須顯示 `Allocation failed`、回傳非零，且不解參照 `NULL`；此路徑可先人工核對，不要為此耗盡系統記憶體。正常路徑須釋放配置。
