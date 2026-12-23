# 02｜變數與資料型態｜課後練習（Practice）

請先自行作答，再向下閱讀本章 Review 中的詳細解答。未要求提交答案或計分；選做挑戰不影響核心題。Markdown 的程式碼僅供閱讀，題目中的故意錯誤片段不要直接執行。需要編譯時，可使用合適的既有學生練習副本（不必覆寫引導練習），或從 **Projects → Import project** 匯入自己的完整練習資料夾。程式片段可放入適當的函式，依需要包含對應標頭。

## 題目

**本章重點：** `int`、`double`、`char`、變數指定、格式指定符。

### Q1｜替資料選擇型態

請為以下資料選擇適當的 C 型態，並簡短說明：

1.  一個人的年齡，例如 28。
2.  電池電壓，例如 3.7。
3.  單一等級字母，例如 `B`。
4.  一個計數器，目前為 100。

可選型態：`int`、`double`、`char`。

### Q2｜追蹤變數變化

請推導以下程式的輸出，並逐一寫出三個變數最後的值：

```c
#include <stdio.h>
int main(void)
{
    int count = 4;
    double voltage = 3.3;
    char status = 'A';
    count = count + 3;
    voltage = voltage * 2;
    status = 'B';
    printf("%d\n", count);
    printf("%.1f\n", voltage);
    printf("%c\n", status);
    return 0;
}
```

### Q3｜修正格式指定符

原始錯誤片段可能造成未定義行為（undefined behavior），只供分析，請勿直接執行。

以下程式有格式指定符使用錯誤，請修正每一行，並說明變數應搭配哪一種格式指定符：

```c
#include <stdio.h>
int main(void)
{
    int attempts = 3;
    double temperature = 25.5;
    char grade = 'B';
    printf("%f\n", attempts);
    printf("%d\n", temperature);
    printf("%s\n", grade);
    return 0;
}
```

不要把格式不匹配的程式當成可以依賴的正常輸出。

### Q4｜建立資料並輸出

宣告
`temperature`（`double`，26.5）、`attempts`（`int`，3）、`grade`（`char`，`'B'`），並輸出：

```text
Temperature: 26.5
Attempts: 3
Grade: B
```

**自行核對：** 原資料須輸出三行指定文字。另把溫度改為 `-2.5`、次數為 `0`、等級為 `'C'`，應依序輸出 `Temperature: -2.5`、`Attempts: 0`、`Grade: C`；標籤及格式不變。
