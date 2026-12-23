# 17｜綜合練習：商品清單｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** `struct`、陣列、迴圈、函式、`size_t`、多檔程式及資料流。

### Q1｜計算另一組商品資料

- Monitor：數量 2、單價 1250 cents。
- Mouse：數量 3、單價 450 cents。

請分別計算兩項商品的小計，以及全部商品的總額。

### Q2｜理解 const 對商品資料的保護

假設使用原本 `inventory.h` 的 `Product` 型別。以下違反 `const` 的指定只需分析，不需執行。

目前函式介面使用：

```c
int total_cents(const Product products[], size_t count);
```

若在函式內嘗試 `products[0].quantity = 0;`，會有什麼問題？`const`
在這裡保護的是什麼？

### Q3｜找出總額計算錯誤

```c
int total_cents(const Product products[], size_t count)
{
    int total = 0;
    for (size_t i = 0; i < count; ++i) {
        total += products[i].unit_cents;
    }
    return total;
}
```

請指出少了哪個資料欄位，並說明為什麼結果不一定是正確總額；數量大於 1 時會漏算該商品部分金額，數量等於 0 時也應注意。

### Q4｜新增總件數計算函式

在既有 `inventory.h`、`inventory.c`、`main.c` 中新增
`int total_units(const Product products[], size_t count);`，計算所有商品的數量總和，保留既有
`total_cents`，不新增檔案，並在 `main.c` 輸出 `Total units`。

測試資料：

```c
const Product products[] = {
    {"Pencil", 3, 15},
    {"Notebook", 2, 60}
};
```

預期新增輸出：`Total units: 5`，且原明細與 `Total: 165 cents` 保持正確。題目使用非負數量、單價及 `int` 可表示的總件數與總金額。

**自行核對：** 三個案例彼此獨立，從原始資料調整：原始 3 件 Pencil、2 件 Notebook，總件數 5、總額 165 cents；Pencil 改 4 件得 6 件、180 cents；Notebook 改 0 件得 3 件、45 cents。原 `total_cents` 的計算與明細仍須正確。保留三個既有檔案，新增件數計算不需要單價。

### Challenge｜處理空資料

若 `total_cents` 收到
`count == 0`，且呼叫端提供有效的陣列起始位置，函式應回傳什麼？請說明為什麼迴圈不會執行，以及累加器初值的重要性。
