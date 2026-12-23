# 12｜結構、列舉與 typedef｜結果與回顧

## 起始程式的參考輸出

```text
Pencil x3: 45 cents
```

## 建議修改後的參考輸出

```text
Pencil x5: 75 cents
```

> 注意：上面是教材設計的參考結果，執行時需使用本章指定的起始資料或 `Standard input`。如果修改了其他程式碼，輸出也可能不同。

## 為什麼會得到這個結果？

`product.quantity` 和 `product.unit_cents` 分別是同一筆結構資料的數量與單價。以整數分表示價格，可避免初學者把浮點舍入問題與結構操作混在一起。

## 常見錯誤

- 把 `product.quantity` 寫成不存在的欄位。
- 把 `typedef` 理解成會配置記憶體或自動儲存資料。
- 將整數分與元混淆而產生錯誤價格。

## 自我檢查

1. 什麼情況適合將數個欄位放在同一個 `struct`？
2. `enum` 的名稱能改善什麼？
3. `product.unit_cents` 表示哪一個欄位？

你可以回到本章的 Program Block 修改程式、保存、執行並核對預測。需要恢復起始檔案時，使用 **Reset exercise** 並閱讀確認訊息；此操作只針對目前練習的教材檔案，不會修改其他章節或原始教材。

## 詳細解答（Detailed Solutions）

先完成 Practice 再核對。以下為參考解法與推導；只要符合題意的必要條件、輸出、資料及資源處理要求，其他正確寫法也可以。

### Q1｜追蹤結構成員

**答案：** 輸出 `2 5.0`。

**推導：** `data` 是一筆 `Measurement`，其中 `channel` 為 2，`voltage`
初始為 3.3，後續被指定成 5.0。

**常見錯誤：** 把結構成員當成獨立變數，忽略它們隸屬於同一個結構物件。

### Q2｜理解 enum 的值

**答案：** `OFF = 0`、`IDLE = 1`、`RUNNING = 2`；`current == RUNNING`
成立。

**推導：** 未明確指定值時，第一個列舉常數從 0 開始，後續依序加 1。

**常見錯誤：** 假設列舉名稱本身是字串，或認為第一個值預設是 1。

### Q3｜辨認型別名稱與物件

**答案：** 程式可以正常使用。`Record` 是 `typedef`
建立的型別別名，`item` 是該型別的一個變數，`id` 是結構成員。

**推導：** `typedef`
提供較簡潔的型別名稱，不會自動配置一筆資料。真正建立物件的是
`Record item;`。

**常見錯誤：** 把型別別名當成已建立的變數或資料容器。

### Q4｜建立感測資料結構

**參考解答：**

```c
#include <stdio.h>
typedef struct {
    int channel;
    double voltage;
} Sensor;

int main(void)
{
    Sensor sensor = {1, 3.3};
    printf("Channel: %d\n", sensor.channel);
    printf("Voltage: %.1f\n", sensor.voltage);
    return 0;
}
```

**推導：** `Sensor` 包含兩個不同型態的成員，透過 `.` 存取個別欄位。

**常見錯誤：**
初始化順序與結構成員宣告順序不一致，造成資料放入錯誤欄位。

**自行核對：** 原資料輸出 `Channel: 1` 與 `Voltage: 3.3`；替換成 channel 2、voltage 0.0，應輸出 `Channel: 2` 與 `Voltage: 0.0`，確認是透過成員取值，而非固定輸出文字。
