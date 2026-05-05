# 遊戲自媒體 AI Agent 系統 - 專案交接文件

> 這份文件是給接手 AI（或新工程師）看的完整脈絡。讀完這份你就能無縫接續開發。

---

## 1. 專案目標

經營兩個 Instagram 遊戲自媒體帳號(中文 + 英文),內容主軸 70% 遊戲、30% 動漫/玩具/次文化。透過 AI agent 系統實現:

1. **多國遊戲新聞爬取**:美、日、歐、中、韓、台
2. **AI 篩選 + 雙語撰寫**:中英分開,不是直譯而是在地化
3. **AI 短影音腳本產出**:可直接給剪輯師執行
4. **人工審核節點**:Discord 或網頁後台,使用者按 ✅/❌
5. **自動發佈到 IG**:中英雙帳號獨立發佈
6. **遊戲試玩心得彙整**:抓多篇心得 → AI 綜合產出新文

---

## 2. 設計核心原則

### 2.1 「省 token」是第一原則

使用者考量過 Claude 訂閱方案,但 API 跟訂閱是分開計費的。所以系統設計刻意把「規則性工作」交給程式碼,只把「需要判斷力的工作」交給 LLM。

**原則:**
- ✅ 抓 RSS、去重、過濾時間、存資料庫 → **純 Python**
- ✅ 排程、檔案搬運、Discord 通知 → **純 Python**
- 🧠 判斷新聞值不值得發、寫有風格的貼文、寫腳本 → **LLM**

### 2.2 「先人工,再 AI」的開發節奏

不要一開始就讓 AI 全自動跑。**讓使用者先當一週「人肉 filter agent」**,這個過程在累積:

1. 哪些 RSS 來源品質好/差(調整 `FEEDS` 清單)
2. 使用者的選稿偏好(以後拿來寫 LLM filter 的 prompt)
3. 發文角度筆記(每則挑選的新聞都附 note)

累積 50–100 則人工標記之後,把這些資料丟給 Claude 分析,產出的 system prompt 會比憑空想的精準 10 倍。

### 2.3 解耦設計

每個模組獨立可跑、獨立可測:

- `crawler.py` 跑完只負責把資料寫進 SQLite
- `app.py` 只負責 UI 和標記
- 未來的 agent 透過 SQL 查 `picked = 1` 的資料,完全不需要知道前面流程怎麼跑的

---

## 3. 目前進度

```
[1. 爬蟲]      [2. 挑稿後台]    [3. AI 寫]     [4. 審核]      [5. 發佈]
  ✅ 完成        ✅ 完成          ⏳ 未開始      ⏳ 未開始       ⏳ 未開始
crawler.py     app.py
```

### 3.1 已完成 - 爬蟲 (`crawler.py`)

**功能:**
- 從 10+ 個各國遊戲媒體 RSS 抓最新新聞
- 用 URL 的 MD5 hash 自動去重
- 存進 SQLite (`data/news.db`)
- 提供 `get_unprocessed_news()` 和 `mark_processed()` 介面給未來的 agent 用

**目前涵蓋來源:**
| 語言 | 來源 |
|------|------|
| en   | IGN, GameSpot, Polygon, Kotaku, PC Gamer, Eurogamer |
| ja   | Famitsu, 4Gamer, 電撃Online |
| zh-tw | 巴哈姆特 |
| ko   | Inven |

**還沒加的(待擴充):**
- 中國大陸:機核、36氪遊戲
- Reddit: r/gaming, r/Games, r/JRPG 等
- X (Twitter): 關鍵 KOL 監控
- 微博:中國地區 KOL

**資料表 schema:**
```sql
CREATE TABLE news (
    id TEXT PRIMARY KEY,         -- URL 的 md5 hash
    source TEXT NOT NULL,
    lang TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT,
    url TEXT NOT NULL,
    published TIMESTAMP,
    crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    processed BOOLEAN DEFAULT 0,  -- 已被 LLM 處理過
    score INTEGER,                -- LLM 篩選分數
    posted BOOLEAN DEFAULT 0,     -- 已發佈到 IG
    -- 由 app.py 動態新增的欄位:
    picked INTEGER DEFAULT 0,     -- 使用者手動標記要發
    skipped INTEGER DEFAULT 0,    -- 使用者手動略過
    note TEXT                     -- 使用者寫的發文角度筆記
);
```

### 3.2 已完成 - 挑稿後台 (`app.py`)

**為什麼選 Streamlit:** 使用者選擇「網頁後台 + 主要看新聞挑要發的」用途。Streamlit 一個 Python 檔就是完整網頁,跟現有爬蟲程式無縫整合,不用碰 HTML/CSS。

**頁面結構(單頁式):**
- 頂部:統計數字 + 立即爬取按鈕
- 篩選列:顯示模式(未處理/已挑選/已略過/全部) + 語言 + 時間範圍 + 關鍵字搜尋
- 主體:新聞卡片列表
  - 每張卡片有「⭐ 要發」「🚫 略過」兩個按鈕
  - 標記為「要發」後出現「📝 發文角度筆記」輸入框
- 底部:已挑選清單可匯出成 JSON / CSV(這個 JSON 就是未來 agent 的輸入)

**重要的小細節:**
- `ensure_columns()` 函式會自動幫舊 DB 新增 picked/skipped/note 欄位,向後相容
- 摘要預設縮起來(避免畫面爆炸)
- 「已挑選」狀態才顯示筆記欄(挑了才需要記角度)

---

## 4. 檔案結構

```
game-media-agent/
├── crawler.py              ✅ 完成 - 多國 RSS 爬蟲
├── app.py                  ✅ 完成 - Streamlit 挑稿後台
├── requirements.txt        ✅ 完成
├── data/
│   └── news.db            ⚙️  自動產生 - SQLite 資料庫
├── PROJECT_HANDOVER.md    📄 本文件
│
└── (未來會新增的部分)
    ├── agents/
    │   ├── base.py             ⏳ 待做 - Agent 基底類別
    │   ├── filter_agent.py     ⏳ 待做 - 篩選 agent
    │   ├── writer_agent.py     ⏳ 待做 - 撰寫 agent
    │   └── script_agent.py     ⏳ 待做 - 短影音腳本 agent
    ├── tools/
    │   ├── web_fetcher.py      ⏳ 待做 - 抓全文工具
    │   ├── discord_bot.py      ⏳ 待做 - Discord 審核
    │   └── ig_publisher.py     ⏳ 待做 - IG 發佈
    └── .claude/
        └── agents/             ⏳ 替代方案 - Claude Code subagent 設定
            ├── news-filter.md
            ├── post-writer.md
            └── script-writer.md
```

---

## 5. 環境設定

### 5.1 依賴套件 (`requirements.txt`)

```
feedparser>=6.0.0
streamlit>=1.30.0
pandas>=2.0.0
```

未來會加上:
```
anthropic>=0.40.0       # AI agent
httpx>=0.25.0           # 抓網頁
beautifulsoup4>=4.12.0  # 解析 HTML
discord.py>=2.3.0       # Discord 審核 bot
python-dotenv>=1.0.0    # 環境變數
```

### 5.2 啟動方式

```bash
# 第一次設定
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 跑爬蟲(建議排程每天 8:00)
python crawler.py

# 開啟挑稿後台
streamlit run app.py
# 自動開啟 http://localhost:8501
```

### 5.3 排程建議

**選項 A:本機 cron**
```cron
0 8 * * * cd /path/to/project && python crawler.py >> logs/crawler.log 2>&1
```

**選項 B:GitHub Actions(免費、不需自己有伺服器)**

把專案放 GitHub,在 `.github/workflows/crawler.yml` 加排程。已驗證可行。

---

## 6. 使用者背景與決策脈絡

### 6.1 使用者技術背景

- 熟悉 Claude Code(終端機版),已在研究 multi-agent 架構
- 對 subagent 的 markdown 設定格式、`description` 欄位的自動觸發機制有基本認識
- 接受度:Python、SQLite、命令列工具都 OK
- 偏好:簡單直接的工具,不喜歡太複雜的框架

### 6.2 已討論過、有結論的決策

| 議題 | 結論 |
|------|------|
| n8n 還是純 Python | **純 Python**,因為使用者願意寫程式,且 Claude Code 訂閱可以協助開發 |
| Claude 訂閱能不能跑 agent | **不能直接拿訂閱跑 API**,但可以用 Claude Code 當 agent runtime,排程觸發 `claude` CLI |
| 用 Gemma 4 本地 LLM 嗎 | **建議混用**:Gemma 4 跑簡單篩選/翻譯(免費),Claude 跑創意工作(寫貼文、腳本) |
| GUI 形式 | **網頁後台(Streamlit)**,瀏覽器打開,主要用來看爬到的新聞、手動挑要發的 |
| 何時開始接 LLM | **先累積一週人工挑稿資料**,再用這些資料反推 agent 的 system prompt |

### 6.3 還沒決定、需要使用者確認的事

- IG 自動發佈用 Meta Graph API 還是用第三方排程工具(Buffer/Later)
- 短影音剪輯素材從哪來(自錄遊戲畫面?用官方素材?授權問題)
- 試玩心得彙整的版權處理(怎麼避免被檢舉抄襲)
- 中英帳號的 IG handle 是什麼

---

## 7. 下一步開發路線圖

### 階段 1:LLM Filter Agent(預估 1–2 天)

**前提**:使用者已累積至少 30–50 則人工挑稿 + 筆記

**步驟:**
1. 寫一個分析腳本 `analyze_picks.py`,讀 `picked = 1` 的資料,丟給 Claude 分析,產出:
   - 使用者選稿偏好總結
   - 推薦的 filter agent system prompt
2. 用這個 prompt 建 `filter_agent.py`
3. 測試:給 agent 看新的一批新聞,看它的選擇跟使用者實際會挑的重合度
4. 重合度 >= 70% 才算可用,否則繼續迭代 prompt

**成本估算:** 用 Haiku 跑篩選,一天 200 則新聞 ≈ 台幣 1–2 元

### 階段 2:Writer Agent(預估 2–3 天)

1. 寫 `writer_agent.py`,輸入「使用者標記要發 + 筆記」的新聞,輸出中英雙語 IG caption
2. 加上 `WebFetch` 工具讓 agent 自己抓全文
3. 在 `app.py` 加一個「✍️ 待審核貼文」頁面,顯示 agent 寫的內容,可編輯、通過、退回
4. 通過的存進 `posts` 資料表

**關鍵設計:** Writer agent 的 system prompt 要從使用者過去的「角度筆記」歸納而來,確保產出符合使用者風格

**成本估算:** 用 Sonnet 跑撰寫,一天 5–10 篇 ≈ 台幣 10–30 元

### 階段 3:Script Agent + Discord 審核(預估 2–3 天)

1. 寫 `script_agent.py`,把 video_potential >= 7 的貼文轉成 30–45 秒短影音腳本
2. 寫 `discord_bot.py`,把腳本送到 Discord 審核頻道
3. 使用者按 ✅ 自動轉發到剪輯師頻道,附素材清單
4. 也可以選擇做在 `app.py` 裡(看使用者偏好)

### 階段 4:IG 自動發佈(預估 1–2 天)

1. 註冊 Meta for Developers,拿 Instagram Graph API 權限(需 IG 商業帳號)
2. 寫 `ig_publisher.py`,審核通過的貼文按排程自動發
3. 發完更新資料庫的 `posted = 1`

### 階段 5:心得彙整 Agent(預估 3–5 天,最複雜)

這是最棘手的部分,涉及版權問題:

1. 爬多個來源的試玩心得
2. AI 提取觀點、優缺點、評分傾向
3. **必須注入使用者個人觀點**(不能純抄襲彙整)
4. 明確標註資料來源
5. 建議審核流程更嚴格,人工確認原創性比例

### 階段 6:效果回饋學習

發佈後爬 IG insights,看哪些貼文 engagement 高,把這個訊號回饋給 filter agent。等於系統會慢慢學會「使用者實際發出去後表現好的內容特徵」。

---

## 8. 給接手 AI 的關鍵叮嚀

### 8.1 不要做這些事

**❌ 不要一次寫完所有 agent**
使用者明確要求一步步來。每個階段做完要驗證,確認品質再進下一步。

**❌ 不要把規則性工作丟給 LLM**
任何能用 if/else、SQL、字串處理解決的事,用 Python 寫死,不要叫 LLM 做。token 是錢。

**❌ 不要直接翻譯**
中英版本要「在地化」不是「翻譯」。英文圈玩家關心的(Soulslike、speedrun、indie game)和中文圈(手遊、二次元、JRPG)重疊但不完全一樣。Agent 的 prompt 要分開設計。

**❌ 不要重新發明輪子**
專案核心追求簡單。能用 SQLite 就不用 PostgreSQL,能用 Streamlit 就不用 Next.js,能用 cron 就不用 Airflow。

### 8.2 一定要做這些事

**✅ 保持「人在迴圈內」**
任何發到 IG 的內容、發給剪輯師的腳本,都必須有使用者按過 ✅。

**✅ 累積訓練素材**
使用者的每個動作(挑稿、寫筆記、編輯 AI 產出、按通過/退回)都是學習訊號,要存下來,之後用來迭代 prompt。

**✅ 控制成本**
- 篩選類任務用 Haiku
- 創意類任務用 Sonnet
- 不要動不動就用 Opus(除非品質真的不夠)
- 每個 agent 加 token 監控,超過閾值自動 alert

**✅ 版權意識**
試玩心得彙整這塊風險最高。任何彙整類產出都要:
- 標註資料來源
- 確保改寫程度足夠(不只是換詞)
- 注入個人觀點段落

### 8.3 跟使用者溝通的方式

從對話歷史可以看出使用者:
- 喜歡具體可執行的步驟,不喜歡抽象理論
- 會問「這樣行不行」「會不會」這種驗證型問題,代表他想確認方向再做
- 有預算意識,會問「要不要付 API」「能不能省 token」
- 中文溝通,但專業術語混用英文 OK

回應時:
- **直接給結論再給理由**,不要先鋪陳一堆背景
- **給程式碼要可以馬上跑**,不要只給片段
- **講成本要給具體數字**(如「一天台幣 20-30 元」而不是「不會太貴」)

---

## 9. 關鍵檔案內容

完整的 `crawler.py` 和 `app.py` 程式碼附在專案資料夾。重點摘要:

### `crawler.py` 重點
- `FEEDS` dict 是來源清單,要加新來源改這裡就好
- `init_db()` 自動建表,不會破壞已有資料
- `url_hash()` 是去重的關鍵,改變 hash 演算法會讓所有資料變新的(不要動)
- `get_unprocessed_news()` 和 `mark_processed()` 是給未來 agent 用的乾淨介面

### `app.py` 重點
- 用 Streamlit 的 `st.rerun()` 實現按按鈕後重新整理
- `ensure_columns()` 處理 schema 演進,新增欄位不會破壞舊 DB
- 「已挑選」清單可下載 JSON,**這就是未來 agent 的標準輸入格式**

---

## 10. 常見問題快速回答

**Q: 為什麼用 SQLite 不用其他資料庫?**
單機、零設定、Python 內建、夠快。每天幾百則新聞用一輩子都不會撞到效能瓶頸。

**Q: 為什麼不用 LangChain / LangGraph?**
過度抽象,學習曲線陡。對這個規模的專案,直接用 Anthropic SDK + Python function 就夠,debug 也容易。

**Q: 為什麼不用 n8n?**
討論過了。n8n 視覺化很好,但 LLM 還是要付 API 錢,且使用者已經在用 Claude Code,直接寫 Python 反而更熟悉。

**Q: Claude Code subagent 路線還在嗎?**
保留為替代方案。如果使用者後來想完全用訂閱跑,可以把 agent 改寫成 `.claude/agents/*.md` 的 subagent 形式。架構是相容的。

**Q: 為什麼要先做爬蟲和挑稿後台,不直接做 AI agent?**
這是核心決策(見 §2.2)。先讓使用者人工跑一週,累積標記資料,然後用這些資料產出 agent 的 system prompt,品質會比憑空寫好很多。

---

## 11. 聯絡上下文

使用者習慣用 Claude Code 開發,有用 multi-agent 經驗。如果接手 AI 是 Claude,建議:

1. 先讀完這份 `PROJECT_HANDOVER.md`
2. 跑 `python crawler.py` 看資料庫狀態
3. 跑 `streamlit run app.py` 看 UI
4. 根據使用者當下的需求,從「§7 路線圖」對應的階段開始

如果使用者問「現在這個專案在幹嘛」,可以引用 §3 進度區塊回答。

---

**最後更新:** 2026-05
**目前里程碑:** 完成爬蟲 + 挑稿後台,等使用者累積人工挑稿資料以進入階段 1
