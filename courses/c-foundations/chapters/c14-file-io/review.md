# 14｜檔案處理｜結果與回顧

## 起始程式的參考輸出

```text
Read back: Stock: 4
```

## 建議修改後的參考輸出

```text
Read back: Stock: 8
```

> 注意：上面是教材設計的參考結果，執行時需使用本章指定的起始資料或 `Standard input`。如果修改了其他程式碼，輸出也可能不同。

## 為什麼會得到這個結果？

寫檔後關閉可以完成資料提交，再以唯讀方式重新開啟同一相對檔案。讀到的字串中已有換行，`printf` 不必再添加第二個換行。

## 常見錯誤

- 以為 `"w"` 模式會保留舊檔內容；它會建立或截短檔案。
- 沒有檢查 `fopen` 的結果。
- 把 Run 的暫存產物當成長期保存的學生檔案。

## 自我檢查

1. `"w"` 與 `"r"` 模式有何不同？
2. 為什麼要檢查開檔失敗？
3. 第二次 Run 能否依賴上一次留下的檔案？

你可以回到本章的 Program Block 修改程式、保存、執行並核對預測。需要恢復起始檔案時，使用 **Reset exercise** 並閱讀確認訊息；此操作只針對目前練習的教材檔案，不會修改其他章節或原始教材。

## 詳細解答（Detailed Solutions）

先完成 Practice 再核對。以下為參考解法與推導；只要符合題意的必要條件、輸出、資料及資源處理要求，其他正確寫法也可以。

### Q1｜理解 fgets 的讀取結果

**答案：** 在本題容量足夠且讀取成功的條件下，第一次會取得 `First line\n`，`printf` 輸出第一行連同換行。

**推導：** `fgets` 最多讀取 `sizeof buffer - 1`
個字元，遇到換行或讀取上限時停止，並在字串尾端放入
`\0`。讀取到的換行會保留在緩衝區；若容量不足以容納第一行與終止字元，則可能只取得部分文字。

**常見錯誤：** 認為 `fgets` 一定會自動移除換行。

### Q2｜分析檔案操作順序

**答案：**
先完成寫入並關閉檔案，再重新以讀取模式開啟，可以明確分隔寫入階段與讀取階段。

**推導：** `fclose`
會完成檔案關閉流程，並回報關閉／緩衝資料處理是否成功。重新開啟可清楚確認讀取的是已完成寫入的檔案內容。

**常見錯誤：** 忽略 `fclose`
的回傳值，或在寫入尚未完成時就假設讀取結果一定正確。

### Q3｜檢查寫入與關閉結果

**答案：** 應檢查 `fputs` 是否回傳 `EOF`，也應檢查 `fclose` 是否回傳 0。

**推導：** `fputs` 可回報寫入是否成功；`fclose`
可回報關閉時的錯誤，包括緩衝資料處理失敗。即使 `fopen`
成功，也不能保證後續寫入與關閉一定成功。

**常見錯誤：** 只檢查 `fopen`，就假設後續所有 I/O 都會成功。

### Q4｜同次執行寫入兩行並讀回

**參考解答：**

```c
#include <stdio.h>

int main(void)
{
    FILE *out = fopen("report.txt", "w");
    if (out == NULL) {
        puts("Cannot open output");
        return 1;
    }

    int wrote =
        fputs("Name: C\n", out) != EOF &&
        fputs("Level: Beginner\n", out) != EOF;
    int closed = fclose(out) == 0;
    if (!wrote || !closed) {
        puts("Cannot write report");
        return 1;
    }

    FILE *in = fopen("report.txt", "r");
    if (in == NULL) {
        puts("Cannot open input");
        return 1;
    }

    char buffer[64];
    while (fgets(buffer, sizeof buffer, in) != NULL) {
        printf("%s", buffer);
    }
    int read_error = ferror(in);
    int input_closed = fclose(in) == 0;
    if (read_error || !input_closed) {
        puts("Cannot read report");
        return 1;
    }

    return 0;
}
```

**推導：** 寫入兩行、關閉輸出檔案、重新開啟讀取檔案，再以 `fgets`
逐行讀取。`fgets` 回傳 `NULL` 可能代表 EOF 或讀取錯誤，因此用 `ferror`
區分讀取錯誤。

**常見錯誤：** 在同一個 Run 之外才嘗試讀取暫存檔案；或把 `fgets` 回傳
`NULL` 一律視為讀取錯誤。

**自行核對：** 正常同一次 Run 必須讀回 `Name: C` 與 `Level: Beginner` 兩行；若任何一次開檔、必要檔案 I/O 或關閉失敗，應輸出明確錯誤並回傳非零。開檔失敗可人工核對，或僅在自行建立的隔離測試目錄中將 `report.txt` 設為一個同名目錄再測，勿改動真實文件或系統權限。
