# 15｜標頭檔與多檔程式｜結果與回顧

## 起始程式的參考輸出

```text
Combined: 15
```

## 建議修改後的參考輸出

```text
Combined: 21
```

> 注意：上面是教材設計的參考結果，執行時需使用本章指定的起始資料或 `Standard input`。如果修改了其他程式碼，輸出也可能不同。

## 為什麼會得到這個結果？

`main.c` 提供參數 4、5、6，`utils.c` 將三個值相加得到 15。若把第三個參數乘 2，結果為 4+5+12=21（不是 20）。請以實際觀察修正自己的預測；教學重點是追蹤跨檔函式定義。

## 常見錯誤

- 誤以為只寫 `#include "utils.h"` 就等於把 `utils.c` 的函式實作自動連結進來。
- 在 `main.c` 宣告一個與 `utils.h` 不一致的函式原型。
- 在 Courses 模式嘗試新增或改名檔案，而不是使用預先提供的程式檔。

## 自我檢查

1. `utils.h` 和 `utils.c` 分別負責什麼？
2. 為何編譯時需要列入 `utils.c`？
3. 如果第三個參數乘 2，結果應是 21 還是 20？

你可以回到本章的 Program Block 修改程式、保存、執行並核對預測。需要恢復起始檔案時，使用 **Reset exercise** 並閱讀確認訊息；此操作只針對目前練習的教材檔案，不會修改其他章節或原始教材。

## 詳細解答（Detailed Solutions）

先完成 Practice 再核對。以下為參考解法與推導；只要符合題意的必要條件、輸出、資料及資源處理要求，其他正確寫法也可以。

### Q1｜判斷編譯與連結階段

**答案：** 通常會在連結階段出現未定義參照（undefined
reference）一類錯誤。

**推導：** `utils.h`
的原型讓編譯器知道函式名稱、回傳型態與參數介面，因此 `main.c`
可以先通過編譯；但函式實際定義位於
`utils.c`。沒有將該來源檔納入連結，就找不到函式實作。

**常見錯誤：** 以為 `#include` 標頭檔就會自動把對應 `.c`
的函式實作加入程式。

### Q2｜找出函式型別不一致

**答案：** 宣告回傳 `int`，定義卻回傳
`double`，兩者型別不一致。若設計上只需要整數結果，可將定義改為：

```c
int multiply(int a, int b)
{
    return a * b;
}
```

若確實需要 `double`，則必須同步修改標頭宣告。

**推導：**
編譯器會依函式原型檢查呼叫端。在 `utils.c` 包含 `utils.h` 時，編譯器能看到宣告與定義不一致並診斷型別衝突，不能期待連結器替程式設計者推測意圖。

**常見錯誤：** 只改 `.c`，忘記同步修改 `.h`。

### Q3｜理解 include guard

**答案：** `#ifndef UTILS_H` 在尚未定義 `UTILS_H`
時才處理內容；`#define UTILS_H` 標記此標頭已處理；`#endif`
結束條件區塊。

**推導：** 同一標頭透過不同 include 路徑重複進入時，include guard
可以避免同一份內容在同一個翻譯單元重複展開。

**常見錯誤：** 忘記 `#endif`，或在不同標頭重複使用同一個 guard 名稱。

### Q4｜新增一個模組函式

**`utils.h`：**

```c
#ifndef CODELEARN_UTILS_H
#define CODELEARN_UTILS_H
int sum_three(int first, int second, int third);
int larger_value(int first, int second);
#endif
```

**`utils.c`：**

```c
#include "utils.h"
int sum_three(int first, int second, int third)
{
    return first + second + third;
}
int larger_value(int first, int second)
{
    if (first > second) {
        return first;
    }
    return second;
}
```

**`main.c`：**

```c
#include <stdio.h>
#include "utils.h"
int main(void)
{
    printf("Combined: %d\n", sum_three(4, 5, 6));
    printf("Larger: %d\n", larger_value(4, 7));
    return 0;
}
```

原有 `sum_three` 與 `Combined` 輸出保留；這份解答是在起始程式中加入功能，而不是刪除原有功能。

**推導：** 呼叫端只需要 include 標頭取得函式宣告；編譯與連結時仍須包含
`utils.c` 的實作。

**常見錯誤：** 只新增函式定義，沒有在標頭宣告；或忘記將 `utils.c`
納入編譯來源。

**自行核對：** 原有 `Combined: 15` 保留，另顯示 `Larger: 7`。在呼叫端改測 `larger_value(7, 4)` 仍是 7、`larger_value(4, 4)` 為 4；三個既有檔案名稱不變，Build 的來源須包含 `utils.c`。
