# 15｜標頭檔與多檔程式｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** `.h` 宣告、`.c` 實作、函式原型、include
guard、編譯與連結。

### Q1｜判斷編譯與連結階段

`main.c` 已經 `#include "utils.h"`，而標頭中有 `larger_value`
的函式原型，且 `main.c` 確實有呼叫該函式；但建置時只把 `main.c` 交給編譯器，沒有把提供函式實作的
`utils.c` 一起納入。

請判斷問題較可能出現在編譯階段還是連結階段，並說明為什麼看到函式原型仍不代表函式實作已經存在。

### Q2｜找出函式型別不一致

`utils.h`：`int multiply(int a, int b);`\
`utils.c` 已包含 `utils.h`：

```c
#include "utils.h"
double multiply(int a, int b)
{
    return a * b;
}
```

請指出問題，並說明宣告與定義為什麼必須一致。

### Q3｜理解 include guard

```c
#ifndef UTILS_H
#define UTILS_H
int larger_value(int a, int b);
#endif
```

請說明 `#ifndef`、`#define`、`#endif` 的用途，以及 include guard
可以避免什麼問題。

### Q4｜新增一個模組函式

在既有 `utils.h`、`utils.c`、`main.c` 中增加
`int larger_value(int first, int second);`。在標頭宣告、來源檔實作回傳較大值，並在主程式呼叫輸出。測試
`larger_value(4, 7)`，預期 `Larger: 7`。不可新增或重新命名檔案。

**自行核對：** 原有 `Combined: 15` 保留，另顯示 `Larger: 7`。在呼叫端改測 `larger_value(7, 4)` 仍是 7、`larger_value(4, 4)` 為 4；三個既有檔案名稱不變，Build 的來源須包含 `utils.c`。
