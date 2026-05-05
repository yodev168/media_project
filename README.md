# 🎮 遊戲自媒體 AI Agent 系統

爬取多國遊戲新聞 → 網頁後台手動挑稿 → (未來) AI 寫貼文 → (未來) 審核 → (未來) 自動發 IG

> 📖 **接手開發前請先讀** [`PROJECT_HANDOVER.md`](./PROJECT_HANDOVER.md),裡面有完整的設計脈絡和路線圖。

---

## ⚡ 快速開始

```bash
# 1. 安裝依賴
pip install -r requirements.txt

# 2. 跑爬蟲(抓新聞到 SQLite)
python crawler.py

# 3. 開啟挑稿後台(瀏覽器自動開啟)
streamlit run app.py
```

預設網址:`http://localhost:8501`

---

## 📁 檔案說明

| 檔案 | 用途 | 狀態 |
|------|------|------|
| `crawler.py` | 多國遊戲新聞 RSS 爬蟲 | ✅ 完成 |
| `app.py` | Streamlit 挑稿後台 | ✅ 完成 |
| `PROJECT_HANDOVER.md` | 完整專案交接文件 | ✅ 完成 |
| `requirements.txt` | Python 依賴 | ✅ 完成 |
| `data/news.db` | SQLite 資料庫 | ⚙️ 自動產生 |

---

## 📅 每天工作流程

1. **早上 8:00**(可排程):`python crawler.py` 自動抓最新新聞
2. **早上花 10 分鐘**:`streamlit run app.py` 打開後台,掃過新進的新聞
3. 對每則新聞:
   - **⭐ 要發** → 標起來,寫一句發文角度筆記
   - **🚫 略過** → 直接消失
4. 「已挑選」清單可下載 JSON,**這就是未來給 AI agent 的輸入**

---

## 🗺️ 路線圖

```
[1. 爬蟲]      [2. 挑稿後台]    [3. AI 寫]     [4. 審核]      [5. 發佈]
  ✅ 完成        ✅ 完成          ⏳ 待開發      ⏳ 待開發       ⏳ 待開發
```

詳細階段規劃見 [`PROJECT_HANDOVER.md` §7](./PROJECT_HANDOVER.md)

---

## 🎯 設計原則

1. **省 token**:規則性工作用 Python,只把判斷力交給 LLM
2. **先人工再 AI**:累積使用者選稿資料,反推 agent 的 prompt
3. **解耦**:每個模組獨立可跑、獨立可測

---

## 📞 給接手的 AI

讀完 `PROJECT_HANDOVER.md` 之後再開工。文件裡有:
- 為什麼這樣設計
- 已討論過、有結論的決策
- 還沒決定、需要使用者確認的事
- 跟使用者溝通的方式
