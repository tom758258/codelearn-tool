# 07｜函式與作用域｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** 函式、參數、回傳值、區域變數、函式呼叫。

### Q1｜追蹤函式回傳

```c
#include <stdio.h>
int add(int a, int b)
{
    int result = a + b;
    return result;
}
int main(void)
{
    int value = add(4, 5);
    printf("%d\n", value * 2);
    return 0;
}
```

請推導輸出，並說明 `add` 回傳的值如何被 `main` 使用。

### Q2｜理解值傳遞

```c
#include <stdio.h>
void increase(int value)
{
    value = value + 1;
    (void)value;  // 刻意不使用這個副本
}
int main(void)
{
    int score = 5;
    increase(score);
    printf("%d\n", score);
    return 0;
}
```

請問輸出是 5 還是 6？說明原因。

### Q3｜檢查函式呼叫參數

```c
#include <stdio.h>
int add(int a, int b)
{
    return a + b;
}

int main(void)
{
    int total = add(3);
    printf("%d\n", total);
    return 0;
}
```

這段程式的函式定義與呼叫有什麼不一致？請修正呼叫，並說明函式呼叫時參數數量及型態必須符合函式介面。

### Q4｜實作矩形面積函式

請撰寫
`int rectangle_area(int width, int height);`，接收長與寬並回傳矩形面積。在
`main` 中使用長 5、寬 3 呼叫函式，輸出 `Area: 15`。長與寬為非負整數，乘積須可用 `int` 表示。

**自行核對：** `rectangle_area(5, 3)` 必須回傳 15；改以 `rectangle_area(0, 3)` 或 `rectangle_area(5, 0)` 呼叫，均回傳 0。回傳值由參數計算，不得固定回傳 15。
