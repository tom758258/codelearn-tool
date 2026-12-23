# 12｜結構、列舉與 typedef｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** `struct`、成員存取、`enum`、`typedef`。

### Q1｜追蹤結構成員

```c
#include <stdio.h>
typedef struct {
    int channel;
    double voltage;
} Measurement;

int main(void)
{
    Measurement data = {2, 3.3};
    data.voltage = 5.0;
    printf("%d %.1f\n", data.channel, data.voltage);
    return 0;
}
```

請推導輸出，並指出哪些資料屬於同一筆 `Measurement`。

### Q2｜理解 enum 的值

```c
typedef enum {
    OFF,
    IDLE,
    RUNNING
} Mode;
Mode current = RUNNING;
```

在沒有指定明確數值時，三個列舉項目的預設整數值為何？`current == RUNNING`
是否成立？

### Q3｜辨認型別名稱與物件

```c
#include <stdio.h>
typedef struct {
    int id;
} Record;

int main(void)
{
    Record item;
    item.id = 100;
    printf("%d\n", item.id);
    return 0;
}
```

請說明 `Record`、`item`、`id` 各自代表什麼，並指出 `typedef`
是否會自動建立一筆資料。

### Q4｜建立感測資料結構

請定義 `typedef struct { int channel; double voltage; } Sensor;`，在
`main` 建立一筆 channel 1、voltage 3.3 的資料，並輸出 `Channel: 1` 及
`Voltage: 3.3`。

**自行核對：** 原資料輸出 `Channel: 1` 與 `Voltage: 3.3`；替換成 channel 2、voltage 0.0，應輸出 `Channel: 2` 與 `Voltage: 0.0`，確認是透過成員取值，而非固定輸出文字。
