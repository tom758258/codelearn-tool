# 05｜條件判斷｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** `if`、`else if`、`else`、比較運算、`&&`、`||`、`switch`。

### Q1｜分析複合條件

已知
`int temperature = 28; int humidity = 70;`。請判斷以下條件是真或假，並逐一說明：

```c
temperature >= 25 && humidity >= 60
temperature < 20 || humidity >= 60
temperature == 28 && humidity < 60
```

### Q2｜追蹤條件分支

```c
int temperature = 12;
if (temperature < 0) {
    puts("Freezing");
} else if (temperature < 15) {
    puts("Cold");
} else if (temperature < 25) {
    puts("Warm");
} else {
    puts("Hot");
}
```

請推導 `temperature` 分別為 -2、12、20、30 時的輸出。

### Q3｜找出指定與比較的錯誤

```c
int mode = 1;
if (mode = 2) {
    puts("Active");
} else {
    puts("Inactive");
}
```

程式希望在 `mode` 等於 2 時輸出
`Active`。請說明實際發生什麼事，並修正程式。

### Q4｜實作進入資格判斷

活動規定年齡至少 18 歲，而且必須持有有效票券（`has_ticket` 為 1）。已知
`int age = 20; int has_ticket = 1;`。請寫出條件判斷，符合條件輸出
`Allowed`，否則輸出 `Denied`。

**自行核對：** `age = 20, has_ticket = 1` 及 `age = 18, has_ticket = 1` 應為 `Allowed`；`age = 17, has_ticket = 1` 或 `age = 18, has_ticket = 0` 應為 `Denied`。年齡界限與票券兩項必須同時成立。
