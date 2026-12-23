# 17｜綜合練習：商品清單｜結果與回顧

## 起始程式的參考輸出

```text
Pencil x3: 45 cents
Notebook x2: 120 cents
Total: 165 cents
```

## 建議修改後的參考輸出

```text
Pencil x3: 45 cents
Notebook x3: 180 cents
Total: 225 cents
```

> 注意：上面是教材設計的參考結果，執行時需使用本章指定的起始資料或 `Standard input`。如果修改了其他程式碼，輸出也可能不同。

## 為什麼會得到這個結果？

鉛筆 3 件、每件 15 分，共 45 分；筆記本 2 件、每件 60 分，共 120 分，合計 165 分。數量改成 3 時，第二項變成 180 分、總額 225 分。這個程式仍使用原有 Course Program Block 的獨立 Build／Run／Debug，不需要進階專案系統。

## 常見錯誤

- 忘記修改資料後重新執行，仍把舊輸出當成新結果。
- 把單價與數量混用，導致總額不正確。
- 把 `.h` 的宣告誤認為已包含 `.c` 的實作，或漏看跨檔呼叫。

## 自我檢查

1. 修改第二筆商品數量後，哪兩行會改變？
2. `total_cents` 接收了哪些參數？
3. 如果未來資料筆數變動，哪些程式位置需要配合檢查？

你可以回到本章的 Program Block 修改程式、保存、執行並核對預測。需要恢復起始檔案時，使用 **Reset exercise** 並閱讀確認訊息；此操作只針對目前練習的教材檔案，不會修改其他章節或原始教材。

## 詳細解答（Detailed Solutions）

先完成 Practice 再核對。以下為參考解法與推導；只要符合題意的必要條件、輸出、資料及資源處理要求，其他正確寫法也可以。

### Q1｜計算另一組商品資料

**答案：**

- Monitor：2 × 1250 = 2500 cents。
- Mouse：3 × 450 = 1350 cents。
- 總額：2500 + 1350 = 3850 cents。

**推導：** 每筆商品的小計是數量乘以單價，再將所有小計相加。

**常見錯誤：** 只將單價相加，忘記乘上商品數量。

### Q2｜理解 const 對商品資料的保護

**答案：** 透過 `products` 參數不能修改 `Product` 元素，因此對
`products[0].quantity` 指定新值會違反 const 限定並產生編譯診斷。

**推導：** `const Product products[]`
作為函式參數時，表示函式不應透過這個參數修改陣列元素。這能讓總額計算函式表達「只讀取商品資料」的意圖；它不代表程式其他地方完全不能修改該物件。

**常見錯誤：** 把 `const`
解讀成資料在整個程式生命週期中都不可能被任何程式碼修改。

### Q3｜找出總額計算錯誤

**答案：** 少乘了 `products[i].quantity`。修正：

```c
total += products[i].quantity * products[i].unit_cents;
```

**推導：** 每筆商品總價必須由數量乘以單價得出。如果只加單價，不論數量為
0、1 或 100，程式都只會計入一次單價。因此對正單價而言，數量大於 1 的該筆小計會低估，數量為 0 時則會高估，不能假設總額一定正確。

**常見錯誤：** 把單價、數量及小計混為一談。

### Q4｜新增總件數計算函式

**`inventory.h` 增加宣告：**

```c
int total_units(const Product products[], size_t count);
```

**`inventory.c` 增加實作：**

```c
int total_units(const Product products[], size_t count)
{
    int total = 0;
    for (size_t i = 0; i < count; ++i) {
        total += products[i].quantity;
    }
    return total;
}
```

**`main.c` 呼叫（在原 `Total` 輸出後、`return 0;` 前加入）：**

```c
printf("Total units: %d\n", total_units(products, count));
```

新增輸出：`Total units: 5`；原本 `total_cents` 及其呼叫不變，仍顯示 `Total: 165 cents`。

**推導：** 件數總和只需要加總每筆商品的
`quantity`，不需要乘以單價。函式宣告、定義及呼叫端必須使用一致的名稱與參數。

**常見錯誤：** 直接把 `total_cents`
的計算複製過來，忘記件數統計不需要單價。

**自行核對：** 三個案例彼此獨立，從原始資料調整：原始 3 件 Pencil、2 件 Notebook，總件數 5、總額 165 cents；Pencil 改 4 件得 6 件、180 cents；Notebook 改 0 件得 3 件、45 cents。原 `total_cents` 的計算與明細仍須正確。保留三個既有檔案，新增件數計算不需要單價。

### Challenge｜處理空資料

**答案：** 回傳 0。

**推導：** `total` 初始化為 0。當 `count == 0`
時，迴圈條件一開始就不成立，不會讀取任何商品，最後回傳初始值 0。

**常見錯誤：** 將累加器設成未初始化的值，或在沒有任何元素時仍嘗試讀取
`products[0]`。

**自行核對：** 以原本有效的商品陣列起始位置呼叫 `total_cents(products, 0)` 回傳 0，不讀取元素；`total_units(products, 0)` 同樣為 0。
