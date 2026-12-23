# 10｜指標基礎｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** `&`、`*`、指標指向、透過指標修改資料、空指標基本安全。

### Q1｜理解兩個指標指向同一個物件

```c
int value = 5;
int *first = &value;
int *second = first;
*second += 3;
printf("%d\n", *first);
```

請推導輸出，並說明 `first` 與 `second` 是否指向不同的整數物件。

### Q2｜透過指標參數修改資料

```c
void add_bonus(int *score)
{
    if (score != NULL) {
        *score += 5;
    }
}
```

若 `main` 中有 `int score = 10; add_bonus(&score);`，函式執行後 `score`
是多少？請說明資料如何被修改。

### Q3｜追蹤指標重新指定

```c
int first = 10;
int second = 20;
int *p = &first;
p = &second;
*p = 25;
```

請寫出 `first` 與 `second` 最後的值。

### Q4｜實作安全的歸零函式

請撰寫 `void reset_value(int *value);`。若 `value` 是
`NULL`，函式直接返回；否則將指標指向的整數改為 0。在 `main`
中測試一般整數變數。

**自行核對：** 有效指標呼叫前原值 123，呼叫後須為 0，且呼叫 `reset_value(NULL)` 必須直接返回，不存取空指標；兩條路徑都能正常結束。

### Challenge｜修改陣列中的指定元素

```c
int values[] = {10, 20, 30};
int *p = values;
```

請使用指標表示法，將第二個元素改成 99，不使用 `values[1] = 99`。提示：指標加 1 會移動一個所指向型態的元素，這部分會在下一章詳細說明。
