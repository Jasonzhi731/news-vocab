# News Vocab — 新聞英文單字 SRS App

把「全球半導體代工產業快報」每期的字彙（`foundry-weekly-web/data/en/*.json` 的 `vocab`）
做成可加到手機主畫面的閃卡 App：翻牌、間隔重複、AI 科技例句。

```
english-vocab-app/
├── gas/                 # Google Apps Script 後端（貼進試算表的 Apps Script 編輯器）
│   ├── Code.gs
│   └── appsscript.json
├── tools/
│   ├── export_vocab.py  # 從快報 JSON 彙整單字 → CSV / 推上 Sheet
│   ├── make_icons.py    # 產生 docs/icons/ 的 App 圖示
│   └── test_gas.mjs     # 離線測試 Code.gs（node tools/test_gas.mjs）
├── data/words_seed.csv  # 匯出結果（2,426 字，可直接檢視）
└── docs/                # 前端 PWA（GitHub Pages 從 /docs 發布）
    ├── index.html  app.css  app.js
    ├── config.js        # 預設 API 網址
    ├── sw.js  manifest.webmanifest  icons/
```

## 前端已搬到快報網站（2026-11-27）

前端現在放在 news-wab repo 的 `study/`：<https://jasonzhi731.github.io/news-wab/study/>，和快報合成一個可加到主畫面的 App。
本 repo 只留 Apps Script 後端（`gas/`）與匯入工具（`tools/`）；`docs/` 只剩轉址頁，讓舊網址自動跳到新網址。

- 單字本共用：快報網站按 ☆ 收藏、單字複習裡按 ☆ 收藏，都寫進 Words 的 `saved`／`saved_at` 欄（`POST saveWords`、`GET ?action=saved`，時間較新的一方為準）。收藏的新字會優先出題。
- 字典共用：閃卡讀快報網站的 `data/en/glossary.json`，缺中文時用它補，新聞原句每個字都能點來看中文。
- 出刊自動補字：快報的 `publish_report.py` 上線後會跑 `export_vocab.py --push`（token 放在 `foundry-weekly-web/tools/vocab_api.json`，不進 git）。

## 前端 App（舊說明，現位於 news-wab/study/）

| 頁面 | 功能 |
|---|---|
| 今日 | 待複習／今日新字／已學／熟練；可只練「財經用語」或「一般」；開始練習 |
| 練習 | 正面英文＋🔊發音 → 翻面看中文、新聞原句（單字標黃）、出處期別；✨ AI 科技例句；答錯／答對／很簡單（按鈕上顯示下次複習間隔）。答錯的卡同一輪會再出現一次練習，但只有第一次作答算進排程 |
| 單字庫 | 搜尋中英文、篩選財經／已學／常錯、依最新／次數／複習日／字母排序，點開看原句與複習紀錄 |
| 設定 | API 網址、token、每天新字數、自動發音、測試連線 |

- 作答先存在裝置上（右上角「N 筆待同步」），每答一題約 1.5 秒後整批送出；離線時累積，連上網路自動補送。
- 桌機快捷鍵：空白鍵翻面、`1` 答錯、`2` 答對、`3` 很簡單、`S` 發音、`Esc` 結束。
- 網址加 `?demo` 是示範模式：讀真實單字，但作答與 AI 都不寫回 Sheet（測試用）。
- 本機預覽：`python -m http.server 8771 -d docs`，開 <http://localhost:8771/?demo>。
- 改了 `docs/` 的檔案後，把 `sw.js` 的 `CACHE` 版本號加 1，手機上的 App 才會換新。

## 架構

| 層 | 做法 | 理由 |
|---|---|---|
| 前端 | 純 HTML + 原生 JS（ES modules），無建置流程；manifest + service worker 做 PWA | 跟快報網站同一套寫法，GitHub Pages 直接放 |
| API | GAS Web App：`doGet` 讀、`doPost` 寫 | 免費、免伺服器 |
| 資料 | Google Sheets 三張表：內容／進度／紀錄分開 | 重新匯入單字不會蓋掉複習進度 |
| SRS | **在後端計算**（SM-2 變體），前端只送「答對／答錯」 | 排程規則只存在一處；多裝置一致 |
| 離線 | 前端把作答排進佇列，有網路時整批 POST；每筆帶 `rid` 防重送 | 捷運上也能刷 |
| AI | GAS 代為呼叫 Claude API，結果快取在 Sheet | API key 只在 Script Properties，不進前端、不進 repo |

## Google Sheets 欄位

### `Words`（單字內容：匯入工具與 AI 快取寫入，可手動編修）

| 欄 | 說明 | 範例 |
|---|---|---|
| `id` | 主鍵＝單字小寫、空白壓成一格 | `gross margin` |
| `word` | 原始寫法 | `gross margin` |
| `meaning_zh` | 中文解釋（重新匯入時**不覆蓋**你手改過的內容） | `毛利率` |
| `category` | `fin`＝財經用語；空白＝一般 | `fin` |
| `first_seen` / `last_seen` | 第一次／最近一次出現在哪一期（期間起訖日） | `2026-09-02` |
| `freq` | 在所有期別中出現的次數 | `23` |
| `context_en` | 原新聞中含這個字的那一句（閃卡背面的情境例句） | |
| `source` | 出處：`檔名#新聞序號` | `全球半導體代工產業快報_20261125-20261127#1` |
| `ai_examples` | AI 產生的例句（JSON：`[{en, zh, field}]`） | |
| `ai_model` / `ai_updated_at` | 產生例句的模型與時間 | |
| `added_at` | 加入 Sheet 的時間 | |
| `active` | 改成 `FALSE` 就不再出題 | `TRUE` |

### `Progress`（複習狀態：只由 App 寫入；沒有列＝新字）

| 欄 | 說明 |
|---|---|
| `id` | 對應 Words.id |
| `due` | 下次複習日 `yyyy-MM-dd`（台北時間） |
| `interval` | 目前間隔天數 |
| `ease` | 難易係數（預設 2.5，最低 1.3） |
| `reps` | 連續答對次數 |
| `lapses` | 累計答錯（遺忘）次數 |
| `last_review` / `last_grade` | 最近一次作答時間與評分 |
| `total_reviews` | 總作答次數 |
| `created` | 第一次學這個字的日期（用來控制每日新字上限） |

### `Log`（作答紀錄，只追加）

`ts, id, grade, prev_interval, new_interval, due, client_ts, rid`

日期類欄位一律存成純文字，避免 Sheets 自動轉日期造成時區偏移。

## SRS 規則（`nextSchedule_`）

評分：`0` 答錯／`1` 有點難／`2` 答對／`3` 很簡單（前端可以只做「答錯／答對」兩顆鈕）

| 情況 | 新間隔 | ease |
|---|---|---|
| 答錯 | 1 天，連續答對歸零 | −0.20 |
| 第 1 次答對 | 1 天（很簡單 4 天） | 難 −0.15／易 +0.15 |
| 第 2 次答對 | 6 天（難 3、易 8） | 同上 |
| 之後 | 間隔 × ease（難 ×1.2、易 ×ease×1.3），至少 +1 天，上限 365 | 同上 |

每日新字預設 20 個（`?action=due&newLimit=`）。當次答錯的卡要在同一輪再出一次，由前端處理。

## API

`GET {WEB_APP_URL}?action=...`

| action | 回傳 |
|---|---|
| `ping` | `{ok, today}` |
| `words` | 全部單字＋各自的 `progress`（`&all=1` 含停用字） |
| `due` | 今日佇列 `{due:[...], new:[...], counts}`；參數 `limit`、`newLimit` |
| `stats` | 總數、已學、到期、熟練（間隔 ≥ 21 天）、各分類數 |

POST 另有 `auth`（只驗證 token）；`upsertWords` 的字帶 `context_refresh: true` 時會覆蓋新聞原句
（`export_vocab.py --push --refresh-context`）。

`POST {WEB_APP_URL}`，**`Content-Type: text/plain;charset=utf-8`**，body 為 JSON：

```jsonc
{ "token": "…", "action": "review",
  "reviews": [{ "id": "tariff", "grade": 2, "ts": "2026-11-27T08:00:00Z", "rid": "uuid" }] }
{ "token": "…", "action": "upsertWords", "words": [{ "word": "…", "meaning_zh": "…", … }] }
{ "token": "…", "action": "aiExamples", "id": "tariff", "force": false }
```

所有回應都是 `{ok: true, ...}` 或 `{ok: false, code, error}`（GAS 不能設 HTTP 狀態碼，錯誤碼放在 body）。

> 為什麼用 `text/plain`：`application/json` 會觸發 CORS preflight（OPTIONS），GAS 不處理 OPTIONS，
> 瀏覽器會直接擋下。`text/plain` 是「簡單請求」，GAS 照樣能從 `e.postData.contents` 讀到 JSON。

## 部署步驟

1. 新增一份 Google 試算表（例如「News Vocab DB」）→「擴充功能 → Apps Script」。
2. 把 `gas/Code.gs` 整份貼進 `Code.gs`。顯示 `appsscript.json`：專案設定 → 勾「在編輯器中顯示 appsscript.json」，貼上 `gas/appsscript.json`。
3. 函式選 `setup` → 執行 → 授權。執行記錄會印出 `API_TOKEN`（之後在 專案設定 → 指令碼屬性 也看得到）。
4. 選 `testSchedule` 執行一次，確認記錄裡的間隔是 1 → 6 → 15 → 1 → 1 → 8。
5. 部署 → 新增部署作業 → 類型「網頁應用程式」：執行身分「我」、存取權「所有人」→ 複製 `/exec` 網址。
   之後改程式碼要「管理部署作業 → 編輯 → 版本選『新版本』」，網址才會吃到新程式。
6. 匯入單字（在本機 PowerShell）：
   ```powershell
   $env:VOCAB_API_URL = "https://script.google.com/macros/s/XXXX/exec"
   $env:VOCAB_API_TOKEN = "setup 印出的 token"
   & "C:\Users\derek.huang\AppData\Local\Programs\Python\Python312\python.exe" tools\export_vocab.py --push
   ```
   以後每出一期快報，再跑一次同一行就會補上新字（舊字只更新出現期間與次數，不動進度）。
7. 驗證：瀏覽器開 `…/exec?action=stats`，應看到 `total: 2426`。
8. （選用）AI 例句：指令碼屬性加 `ANTHROPIC_API_KEY`，執行 `testAi` 看例句。
   預設模型 `claude-opus-5-5`、effort `low`；想省成本可加屬性 `AI_MODEL = claude-haiku-5-5`。
   例句產生一次就存回 Sheet，同一個字之後不會重複計費（`force: true` 才會重產）。

## 安全說明

- 讀取預設不需 token（單字來自公開新聞）；要鎖起來就把指令碼屬性 `READ_TOKEN_REQUIRED` 設為 `true`。
- 寫入一律要 token。前端不把 token 寫進程式碼，而是第一次開 App 時在設定頁輸入、存在該裝置。
- Anthropic API key 只放在 Script Properties，由 GAS 代為呼叫。

## 測試

```powershell
node tools\test_gas.mjs
```

以假的 SpreadsheetApp 等物件在本機跑完整流程：setup、token 驗證、匯入／重匯入不蓋手改、今日佇列排序、
作答與 `rid` 去重、每日新字上限、隔日到期、stats、未設 key 時 AI 回 501。
