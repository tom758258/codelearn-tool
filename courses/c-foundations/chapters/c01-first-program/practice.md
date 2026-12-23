# 01｜第一個 C 程式｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** C 程式基本結構、`printf`、字串、基本語法與輸出。

### Q1｜觀察多次輸出

閱讀以下程式，寫出完整輸出：

```c
#include <stdio.h>
int main(void)
{
    printf("Code");
    printf("Learn\n");
    printf("C\n");
    return 0;
}
```

請注意每一次 `printf` 是否會自動換行。

### Q2｜辨認程式結構

以下哪一項最適合放在 `main` 函式之外？

A. `#include <stdio.h>`\
B. `printf("Hello");`\
C. `return 0;`

請說明選擇理由，並指出另外兩項應位於程式的哪個位置。

### Q3｜找出語法問題

以下是故意缺少語法的範例，只需閱讀、找錯，再執行修正後的程式。

以下程式無法正常編譯，請找出問題並修正：

```c
#include <stdio.h>
int main(void)
{
    printf("Welcome to C!")
    return 0;
}
```

請說明這是編譯階段還是執行階段的問題。

### Q4｜實作兩行歡迎訊息

請寫一個完整 C 程式，輸出：

```text
Welcome
Let's learn C!
```

要求使用 `#include <stdio.h>`、`int main(void)`，可使用一次或多次
`printf`，並正確結束程式。

**自行核對：** 原題必須恰好輸出兩行，各以換行結束，沒有多餘文字或空白行。可用一次或多次 `printf`；兩種寫法的完整輸出必須相同。
