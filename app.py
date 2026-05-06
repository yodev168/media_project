"""
遊戲新聞後台

執行: streamlit run app.py
"""
import html
import importlib.util
import io
import math
import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

import crawler
import review_crawler
import social_crawler
import youtube_crawler


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data/news.db"

LANG_FLAGS = {"en": "🇬🇧", "ja": "🇯🇵", "zh-tw": "🇹🇼", "zh-cn": "🇨🇳", "ko": "🇰🇷"}
SCREENING_SHEET_CSV_URL = os.getenv("SCREENING_SHEET_CSV_URL", "")
DETAIL_SHEET_CSV_URL = os.getenv("DETAIL_SHEET_CSV_URL", "")

st.set_page_config(
    page_title="遊戲新聞後台",
    page_icon="🎮",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ==================== DB helpers ====================
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_columns():
    if not DB_PATH.exists():
        return
    conn = get_conn()
    crawler.ensure_columns(conn)
    conn.commit()
    conn.close()


def ensure_social_table():
    social_crawler.init_db().close()


def ensure_review_table():
    review_crawler.init_db().close()


def ensure_youtube_table():
    youtube_crawler.init_db().close()


def table_exists(conn, name):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone() is not None


def get_stats():
    if not DB_PATH.exists():
        return {
            "total": 0,
            "today": 0,
            "picked": 0,
            "unmarked": 0,
            "hot": 0,
            "social": 0,
            "reviews": 0,
            "youtube": 0,
        }

    conn = get_conn()
    total = today = picked = unmarked = hot = 0
    if table_exists(conn, "news"):
        total = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]
        today = conn.execute("SELECT COUNT(*) FROM news WHERE date(crawled_at) = date('now')").fetchone()[0]
        picked = conn.execute("SELECT COUNT(*) FROM news WHERE picked = 1").fetchone()[0]
        unmarked = conn.execute("SELECT COUNT(*) FROM news WHERE picked = 0 AND skipped = 0").fetchone()[0]
        hot = conn.execute("""
            SELECT COUNT(*)
            FROM news
            WHERE COALESCE(canonical_id, id) = id
              AND COALESCE(hotness_score, 1) >= 2
        """).fetchone()[0]

    social = 0
    if table_exists(conn, "social_posts"):
        social = conn.execute("SELECT COUNT(*) FROM social_posts").fetchone()[0]
    reviews = 0
    if table_exists(conn, "game_reviews"):
        reviews = conn.execute("SELECT COUNT(*) FROM game_reviews").fetchone()[0]
    youtube = 0
    if table_exists(conn, "youtube_videos"):
        youtube = conn.execute("SELECT COUNT(*) FROM youtube_videos").fetchone()[0]
    conn.close()
    return {
        "total": total,
        "today": today,
        "picked": picked,
        "unmarked": unmarked,
        "hot": hot,
        "social": social,
        "reviews": reviews,
        "youtube": youtube,
    }


def mark_picked(news_id):
    conn = get_conn()
    conn.execute("UPDATE news SET picked = 1, skipped = 0 WHERE id = ?", (news_id,))
    conn.commit()
    conn.close()


def mark_skipped(news_id):
    conn = get_conn()
    conn.execute("UPDATE news SET skipped = 1, picked = 0 WHERE id = ?", (news_id,))
    conn.commit()
    conn.close()


def reset_mark(news_id):
    conn = get_conn()
    conn.execute("UPDATE news SET picked = 0, skipped = 0 WHERE id = ?", (news_id,))
    conn.commit()
    conn.close()


def save_note(news_id, note):
    conn = get_conn()
    conn.execute("UPDATE news SET note = ? WHERE id = ?", (note, news_id))
    conn.commit()
    conn.close()


def rebuild_topics_now():
    conn = get_conn()
    stats = crawler.rebuild_topics(conn)
    conn.close()
    return stats


def ensure_topics_ready():
    if not DB_PATH.exists():
        return
    conn = get_conn()
    if not table_exists(conn, "news"):
        conn.close()
        return
    missing = conn.execute("""
        SELECT COUNT(*)
        FROM news
        WHERE canonical_id IS NULL OR topic_id IS NULL OR hotness_score IS NULL
    """).fetchone()[0]
    if missing:
        crawler.rebuild_topics(conn)
    conn.close()


# ==================== formatting ====================
def format_time(value):
    if not value:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%m/%d %H:%M")
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).strftime("%m/%d %H:%M")
    except Exception:
        return str(value)[:16]


def clean_summary(value):
    return re.sub(r"<[^>]+>", "", value or "").strip()


def language_label(lang):
    return f"{LANG_FLAGS.get(lang, '🌐')} {lang}"


def group_key(row):
    return row["topic_id"] or row["id"]


# ==================== crawler panel ====================
def run_crawler_panel():
    st.subheader("爬蟲面板")

    st.markdown("#### RSS 新聞爬蟲")
    c1, c2 = st.columns([1, 3])
    with c1:
        start = st.button("🕷️ 開始 RSS 爬蟲", type="primary", use_container_width=True)
    with c2:
        st.caption("逐一抓取 RSS、寫入 SQLite，完成後會自動更新熱度分群。")

    if start:
        progress = st.progress(0, text="準備開始爬取 RSS")
        status_box = st.empty()
        log_box = st.empty()
        result_box = st.empty()
        logs = []

        def on_event(event):
            if event["type"] == "start":
                logs.append(f"開始爬取，共 {event['total_feeds']} 個 RSS 來源")
            elif event["type"] == "language":
                logs.append(f"[{event['lang']}]")
            elif event["type"] == "feed_start":
                progress.progress(
                    (event["current"] - 1) / event["total"],
                    text=f"正在爬取 {event['source']} ({event['current']}/{event['total']})",
                )
                status_box.info(f"正在爬取：{event['source']}")
            elif event["type"] == "feed_done":
                result = event["result"]
                progress.progress(
                    event["current"] / event["total"],
                    text=f"完成 {result['source']} ({event['current']}/{event['total']})",
                )
                if result["error"]:
                    logs.append(f"  失敗 {result['source']}: {result['error']}")
                else:
                    logs.append(
                        f"  {result['source']}: 新增 {result['new_count']} / "
                        f"重複 {result['duplicate_count']} / 過舊 {result['old_count']}"
                    )
            elif event["type"] == "done":
                summary = event["summary"]
                topic_stats = summary.get("topic_stats", {})
                status_box.success(
                    f"爬取完成：新增 {summary['total_new']} 則，"
                    f"資料庫共 {summary['total']} 則，"
                    f"更新 {topic_stats.get('groups', 0)} 個新聞群組"
                )
            log_box.code("\n".join(logs), language="text")

        summary = crawler.crawl_all(on_event=on_event)
        st.session_state["last_crawl_summary"] = summary

        if summary["new_articles"]:
            result_box.dataframe(
                pd.DataFrame([
                    {
                        "時間": format_time(article["published"]),
                        "語言": article["lang"],
                        "來源": article["source"],
                        "標題": article["title"],
                        "連結": article["url"],
                    }
                    for article in summary["new_articles"]
                ]),
                use_container_width=True,
                hide_index=True,
            )
        else:
            result_box.info("這次沒有新增新聞，通常代表 RSS 內容之前已經抓過。")

        st.toast("爬蟲完成", icon="✅")

    last_summary = st.session_state.get("last_crawl_summary")
    if last_summary:
        st.divider()
        st.subheader("上次爬蟲結果")

        s1, s2, s3, s4 = st.columns(4)
        s1.metric("本次新增", last_summary["total_new"])
        s2.metric("資料庫總數", last_summary["total"])
        s3.metric("待 LLM 處理", last_summary["unprocessed"])
        s4.metric("新聞群組", last_summary.get("topic_stats", {}).get("groups", 0))

        source_rows = [
            {
                "語言": item["lang"],
                "來源": item["source"],
                "新增": item["new_count"],
                "重複": item["duplicate_count"],
                "過舊": item["old_count"],
                "狀態": "失敗" if item["error"] else "成功",
                "錯誤": item["error"] or "",
            }
            for item in last_summary["source_results"]
        ]
        st.dataframe(pd.DataFrame(source_rows), use_container_width=True, hide_index=True)

        failed = [row for row in source_rows if row["狀態"] == "失敗"]
        if failed:
            with st.expander(f"失敗來源 {len(failed)} 個"):
                st.dataframe(pd.DataFrame(failed), use_container_width=True, hide_index=True)

    st.divider()
    run_reddit_crawler_panel()


def run_reddit_crawler_panel():
    st.markdown("#### Reddit 社群 RSS 爬蟲")
    c1, c2 = st.columns([1, 3])
    with c1:
        start = st.button("🔎 開始 Reddit 爬蟲", use_container_width=True)
    with c2:
        st.caption("使用公開 subreddit RSS 抓 hot / new / top 貼文，不需要 Reddit API key。")

    if start:
        progress = st.progress(0, text="準備讀取 Reddit RSS")
        status_box = st.empty()
        log_box = st.empty()
        result_box = st.empty()
        logs = []

        def on_event(event):
            if event["type"] == "start":
                logs.append(f"開始抓 Reddit，共 {event['total_subreddits']} 個 subreddit")
            elif event["type"] == "subreddit_start":
                progress.progress(
                    (event["current"] - 1) / event["total"],
                    text=f"正在抓 r/{event['subreddit']} ({event['current']}/{event['total']})",
                )
                status_box.info(f"正在抓：r/{event['subreddit']}")
            elif event["type"] == "listing_done":
                result = event["result"]
                progress.progress(
                    event["current"] / event["total"],
                    text=f"完成 r/{result['subreddit']} {result['listing']}",
                )
                if result["error"]:
                    logs.append(f"  失敗 r/{result['subreddit']} {result['listing']}: {result['error']}")
                else:
                    logs.append(
                        f"  r/{result['subreddit']} {result['listing']}: "
                        f"抓到 {result['fetched_count']} / 新增 {result['new_count']} / "
                        f"重複 {result['duplicate_count']} / 略過 {result['skipped_count']}"
                    )
            elif event["type"] == "error":
                status_box.error(event["error"])
                logs.append(f"設定錯誤：{event['error']}")
            elif event["type"] == "done":
                summary = event["summary"]
                if summary["error"]:
                    status_box.error(summary["error"])
                else:
                    status_box.success(
                        f"Reddit 完成：新增 {summary['total_new']} 則，"
                        f"重複 {summary['total_duplicate']} 則，略過 {summary['total_skipped']} 則"
                    )
            log_box.code("\n".join(logs), language="text")

        summary = social_crawler.crawl_reddit(on_event=on_event)
        st.session_state["last_reddit_summary"] = summary

        if summary["error"]:
            result_box.info("Reddit RSS 讀取失敗，通常是暫時性網路或 Reddit rate limit。稍後再試即可。")
        elif summary["results"]:
            result_box.dataframe(
                pd.DataFrame([
                    {
                        "subreddit": f"r/{item['subreddit']}",
                        "來源": item["listing"],
                        "抓到": item["fetched_count"],
                        "新增": item["new_count"],
                        "重複": item["duplicate_count"],
                        "略過": item["skipped_count"],
                        "錯誤": item["error"] or "",
                    }
                    for item in summary["results"]
                ]),
                use_container_width=True,
                hide_index=True,
            )

    last_summary = st.session_state.get("last_reddit_summary")
    if last_summary:
        with st.expander("查看上次 Reddit 爬蟲結果", expanded=False):
            if last_summary["error"]:
                st.error(last_summary["error"])
            else:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("新增", last_summary["total_new"])
                c2.metric("重複", last_summary["total_duplicate"])
                c3.metric("略過", last_summary["total_skipped"])
                c4.metric("社群總數", last_summary["total_posts"])


# ==================== dashboard queries ====================
def load_filter_options():
    if not DB_PATH.exists():
        return [], []
    conn = get_conn()
    if not table_exists(conn, "news"):
        conn.close()
        return [], []
    langs = [r[0] for r in conn.execute("SELECT DISTINCT lang FROM news ORDER BY lang").fetchall()]
    sources = [r[0] for r in conn.execute("SELECT DISTINCT source FROM news ORDER BY source").fetchall()]
    conn.close()
    return langs, sources


def social_table_exists(conn):
    return table_exists(conn, "social_posts")


def load_social_filter_options():
    if not DB_PATH.exists():
        return []
    conn = get_conn()
    if not social_table_exists(conn):
        conn.close()
        return []
    subreddits = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT subreddit FROM social_posts ORDER BY subreddit"
        ).fetchall()
    ]
    conn.close()
    return subreddits


def load_dashboard_rows(view_mode, filter_langs, filter_sources, days, keyword, only_hot, sort_mode):
    if not DB_PATH.exists():
        return []

    conn = get_conn()
    if not table_exists(conn, "news"):
        conn.close()
        return []
    conn.close()

    query = """
        SELECT *
        FROM news n
        WHERE COALESCE(n.canonical_id, n.id) = n.id
    """
    params = []

    if view_mode == "未處理":
        query += " AND n.picked = 0 AND n.skipped = 0"
    elif view_mode == "已挑選":
        query += " AND n.picked = 1"
    elif view_mode == "已略過":
        query += " AND n.skipped = 1"

    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    query += " AND date(n.crawled_at) >= ?"
    params.append(cutoff)

    if only_hot:
        query += " AND COALESCE(n.hotness_score, 1) >= 2"

    if filter_langs:
        query += """
            AND EXISTS (
                SELECT 1 FROM news m
                WHERE COALESCE(m.topic_id, m.id) = COALESCE(n.topic_id, n.id)
                  AND m.lang IN ({})
            )
        """.format(",".join("?" * len(filter_langs)))
        params.extend(filter_langs)

    if filter_sources:
        query += """
            AND EXISTS (
                SELECT 1 FROM news m
                WHERE COALESCE(m.topic_id, m.id) = COALESCE(n.topic_id, n.id)
                  AND m.source IN ({})
            )
        """.format(",".join("?" * len(filter_sources)))
        params.extend(filter_sources)

    if keyword:
        query += """
            AND EXISTS (
                SELECT 1 FROM news m
                WHERE COALESCE(m.topic_id, m.id) = COALESCE(n.topic_id, n.id)
                  AND (m.title LIKE ? OR m.summary LIKE ?)
            )
        """
        params.extend([f"%{keyword}%", f"%{keyword}%"])

    if sort_mode == "熱度優先":
        query += " ORDER BY COALESCE(n.hotness_score, 1) DESC, datetime(COALESCE(n.published, n.crawled_at)) DESC"
    elif sort_mode == "最早發布":
        query += " ORDER BY datetime(COALESCE(n.published, n.crawled_at)) ASC"
    else:
        query += " ORDER BY datetime(COALESCE(n.published, n.crawled_at)) DESC"

    query += " LIMIT 200"

    conn = get_conn()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return rows


def load_social_rows(filter_subreddits, days, keyword, sort_mode):
    if not DB_PATH.exists():
        return []

    query = "SELECT * FROM social_posts WHERE 1=1"
    params = []

    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    query += " AND date(created_utc) >= ?"
    params.append(cutoff)

    if filter_subreddits:
        query += f" AND subreddit IN ({','.join('?' * len(filter_subreddits))})"
        params.extend(filter_subreddits)

    if keyword:
        query += " AND (title LIKE ? OR selftext LIKE ?)"
        params.extend([f"%{keyword}%", f"%{keyword}%"])

    if sort_mode == "最早發布":
        query += " ORDER BY datetime(created_utc) ASC"
    else:
        query += " ORDER BY datetime(created_utc) DESC"

    query += " LIMIT 200"

    conn = get_conn()
    if not social_table_exists(conn):
        conn.close()
        return []
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return rows


def find_related_news_for_social(row, limit=5):
    if not DB_PATH.exists():
        return []

    conn = get_conn()
    if not table_exists(conn, "news"):
        conn.close()
        return []
    candidates = conn.execute("""
        SELECT id, source, lang, title, url, published, crawled_at, topic_key
        FROM news
        WHERE date(crawled_at) >= date('now', '-14 days')
        ORDER BY datetime(COALESCE(published, crawled_at)) DESC
        LIMIT 200
    """).fetchall()
    conn.close()

    scored = []
    social_topic = row["topic_key"] or ""
    for candidate in candidates:
        score = 0.0
        if social_topic and social_topic == (candidate["topic_key"] or ""):
            score = 1.0
        else:
            score = crawler.title_similarity(row["title"], candidate["title"])
        if score >= 0.45:
            scored.append((score, candidate))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [candidate for _score, candidate in scored[:limit]]


def load_topic_articles(row):
    conn = get_conn()
    if not table_exists(conn, "news"):
        conn.close()
        return []
    articles = conn.execute("""
        SELECT id, source, lang, title, summary, url, published, crawled_at, picked, skipped, note
        FROM news
        WHERE COALESCE(topic_id, id) = ?
        ORDER BY datetime(COALESCE(published, crawled_at)) DESC
    """, (group_key(row),)).fetchall()
    conn.close()
    return articles


def row_status_label(row):
    if row["picked"]:
        return "已選"
    if row["skipped"]:
        return "已略過"
    return "待審"


def row_time_value(row):
    return row["published"] or row["crawled_at"] or ""


def load_news_topics_for_export(scope, days=7):
    if not DB_PATH.exists():
        return []
    conn = get_conn()
    if not table_exists(conn, "news"):
        conn.close()
        return []

    query = """
        SELECT *
        FROM news n
        WHERE COALESCE(n.canonical_id, n.id) = n.id
    """
    params = []

    if scope == "today":
        query += " AND date(n.crawled_at) = ?"
        params.append(datetime.now().strftime("%Y-%m-%d"))
    else:
        query += " AND date(n.crawled_at) >= ?"
        params.append((datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d"))

    query += """
        ORDER BY COALESCE(n.hotness_score, 1) DESC,
                 datetime(COALESCE(n.published, n.crawled_at)) DESC
        LIMIT 500
    """
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return rows


def load_topic_articles_by_key(topic_key):
    conn = get_conn()
    if not table_exists(conn, "news"):
        conn.close()
        return []
    articles = conn.execute("""
        SELECT id, source, lang, title, summary, url, published, crawled_at, picked, skipped, note
        FROM news
        WHERE COALESCE(topic_id, id) = ?
        ORDER BY datetime(COALESCE(published, crawled_at)) DESC
    """, (topic_key,)).fetchall()
    conn.close()
    return articles


def build_news_export_tables(topic_rows):
    screening_rows = []
    detail_rows = []
    seen_topics = set()

    for row in topic_rows:
        topic_id = group_key(row)
        if topic_id in seen_topics:
            continue
        seen_topics.add(topic_id)

        articles = load_topic_articles_by_key(topic_id)
        if not articles:
            articles = [row]

        sources = sorted({article["source"] for article in articles if article["source"]})
        langs = sorted({article["lang"] for article in articles if article["lang"]})
        source_urls = "\n".join(article["url"] for article in articles if article["url"])
        original_summaries = "\n\n".join(
            f"[{article['source']}] {clean_summary(article['summary'])}"
            for article in articles
            if clean_summary(article["summary"])
        )

        screening_rows.append({
            "topic_id": topic_id,
            "priority": "",
            "topic_title_zh": "",
            "summary_zh": "",
            "key_points": "",
            "social_angle": "",
            "content_format": "",
            "why_it_matters": "",
            "risk_notes": "",
            "recommended_action": "",
            "source_count": len(sources),
            "sources": ", ".join(sources),
            "languages": ", ".join(langs),
            "published_time": row_time_value(row),
            "representative_title": row["title"],
            "representative_summary": clean_summary(row["summary"]),
            "original_summaries": original_summaries,
            "source_urls": source_urls,
            "status": row_status_label(row),
            "note": row["note"] or "",
            "hotness_score": row["hotness_score"] or 1,
        })

        for article in articles:
            detail_rows.append({
                "topic_id": topic_id,
                "article_id": article["id"],
                "source": article["source"],
                "lang": article["lang"],
                "published_time": article["published"] or "",
                "crawled_at": article["crawled_at"] or "",
                "title": article["title"],
                "summary": clean_summary(article["summary"]),
                "url": article["url"],
                "topic_source_count": len(sources),
                "topic_sources": ", ".join(sources),
                "topic_status": row_status_label(row),
                "topic_note": row["note"] or "",
            })

    return pd.DataFrame(screening_rows), pd.DataFrame(detail_rows)


def news_export_markdown(screening_df, detail_df):
    lines = [
        "# 新聞 AI 分析素材包",
        "",
        f"產出時間：{datetime.now():%Y-%m-%d %H:%M}",
        f"篩選主表：{len(screening_df)} 個主題",
        f"素材明細表：{len(detail_df)} 則來源文章",
        "",
        "## 篩選主表",
        "",
    ]
    if screening_df.empty:
        lines.append("沒有資料。")
    else:
        for index, row in screening_df.iterrows():
            lines.extend([
                f"### {index + 1}. {row['representative_title']}",
                "",
                f"- topic_id: {row['topic_id']}",
                f"- priority: {row['priority']}",
                f"- source_count: {row['source_count']}",
                f"- sources: {row['sources']}",
                f"- languages: {row['languages']}",
                f"- published_time: {row['published_time']}",
                f"- status: {row['status']}",
                f"- source_urls: {row['source_urls']}",
                "",
                "原始摘要：",
                row["representative_summary"] or row["original_summaries"] or "",
                "",
            ])

    lines.extend(["", "## 素材明細表", ""])
    if detail_df.empty:
        lines.append("沒有資料。")
    else:
        for index, row in detail_df.iterrows():
            lines.extend([
                f"### {index + 1}. [{row['source']}] {row['title']}",
                "",
                f"- topic_id: {row['topic_id']}",
                f"- lang: {row['lang']}",
                f"- published_time: {row['published_time']}",
                f"- url: {row['url']}",
                "",
                row["summary"] or "",
                "",
            ])
    return "\n".join(lines)


def news_export_excel(screening_df, detail_df):
    if importlib.util.find_spec("openpyxl") is None:
        return None
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        screening_df.to_excel(writer, index=False, sheet_name="篩選主表")
        detail_df.to_excel(writer, index=False, sheet_name="素材明細表")
    return output.getvalue()


def render_news_export_pack(news_rows, days):
    with st.expander("AI 分析素材包：輸出兩張表", expanded=False):
        st.caption("篩選主表給 GPT/Claude 產出判斷欄位；素材明細表保留每則原文來源與摘要，方便追資料。")

        export_cols = st.columns([1.4, 1, 1])
        with export_cols[0]:
            scope = st.radio(
                "輸出範圍",
                ["目前篩選結果", "今天新爬", "近 N 天全部"],
                horizontal=True,
                key="news_export_scope",
            )
        with export_cols[1]:
            export_days = st.selectbox(
                "近 N 天",
                [1, 3, 7, 14, 30],
                index=[1, 3, 7, 14, 30].index(days) if days in [1, 3, 7, 14, 30] else 2,
                format_func=lambda x: f"近 {x} 天",
                key="news_export_days",
            )
        with export_cols[2]:
            st.write("")
            st.write("")
            st.caption("欄位可直接貼到 Google Sheets。")

        if scope == "目前篩選結果":
            topic_rows = news_rows
            filename_scope = "filtered"
        elif scope == "今天新爬":
            topic_rows = load_news_topics_for_export("today", days=export_days)
            filename_scope = "today_new"
        else:
            topic_rows = load_news_topics_for_export("recent", days=export_days)
            filename_scope = f"recent_{export_days}d"

        screening_df, detail_df = build_news_export_tables(topic_rows)
        st.caption(f"將輸出 {len(screening_df)} 個主題、{len(detail_df)} 則來源文章")

        preview_tabs = st.tabs(["篩選主表預覽", "素材明細表預覽"])
        with preview_tabs[0]:
            st.dataframe(screening_df.head(50), use_container_width=True, hide_index=True)
        with preview_tabs[1]:
            st.dataframe(detail_df.head(100), use_container_width=True, hide_index=True)

        today = datetime.now().strftime("%Y-%m-%d")
        download_cols = st.columns(4)
        with download_cols[0]:
            excel_bytes = news_export_excel(screening_df, detail_df)
            if excel_bytes is None:
                st.caption("Excel 需安裝 openpyxl；可先下載 CSV。")
            else:
                st.download_button(
                    "下載雙表 Excel",
                    excel_bytes,
                    f"news_ai_pack_{filename_scope}_{today}.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    disabled=screening_df.empty and detail_df.empty,
                )
        with download_cols[1]:
            screening_csv = screening_df.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "下載篩選主表 CSV",
                screening_csv,
                f"news_screening_{filename_scope}_{today}.csv",
                "text/csv",
                use_container_width=True,
                disabled=screening_df.empty,
            )
        with download_cols[2]:
            detail_csv = detail_df.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "下載素材明細 CSV",
                detail_csv,
                f"news_details_{filename_scope}_{today}.csv",
                "text/csv",
                use_container_width=True,
                disabled=detail_df.empty,
            )
        with download_cols[3]:
            markdown = news_export_markdown(screening_df, detail_df)
            st.download_button(
                "下載 GPT/Claude Markdown",
                markdown,
                f"news_ai_pack_{filename_scope}_{today}.md",
                "text/markdown",
                use_container_width=True,
                disabled=screening_df.empty and detail_df.empty,
            )


def render_action_buttons(row):
    is_picked = row["picked"] == 1
    is_skipped = row["skipped"] == 1

    if not is_picked and not is_skipped:
        if st.button("⭐ 要發", key=f"p_{row['id']}", type="primary", use_container_width=True):
            mark_picked(row["id"])
            st.rerun()
        if st.button("🚫 略過", key=f"s_{row['id']}", use_container_width=True):
            mark_skipped(row["id"])
            st.rerun()
    else:
        if st.button("↩️ 取消", key=f"u_{row['id']}", use_container_width=True):
            reset_mark(row["id"])
            st.rerun()


def render_news_card(row):
    is_picked = row["picked"] == 1
    is_skipped = row["skipped"] == 1
    marker = "⭐ " if is_picked else ("🚫 " if is_skipped else "")
    hotness = row["hotness_score"] or 1
    articles = load_topic_articles(row)
    sources = sorted({article["source"] for article in articles})
    langs = sorted({article["lang"] for article in articles})

    with st.container(border=True):
        main, actions = st.columns([5, 1])
        with main:
            st.markdown(f"### {marker}{row['title']}")
            st.caption(
                f"🔥 熱度 {hotness} · {len(sources)} 個來源 · "
                f"{', '.join(language_label(lang) for lang in langs)} · "
                f"代表來源 {row['source']} · {format_time(row['published'] or row['crawled_at'])}"
            )
            st.caption(f"[原文 ↗]({row['url']})")

            summary = clean_summary(row["summary"])
            if summary:
                with st.expander("看摘要"):
                    st.write(summary[:800])

            if len(articles) > 1:
                with st.expander(f"同新聞其他來源 ({len(articles) - 1})"):
                    for article in articles:
                        if article["id"] == row["id"]:
                            continue
                        st.markdown(
                            f"- **{article['source']}** · {language_label(article['lang'])} · "
                            f"{format_time(article['published'] or article['crawled_at'])} · "
                            f"[{article['title']}]({article['url']})"
                        )

            if is_picked:
                note = st.text_input(
                    "📝 發文角度筆記",
                    value=row["note"] or "",
                    key=f"note_{row['id']}",
                    placeholder="想用什麼角度發?要強調什麼?",
                )
                if note != (row["note"] or ""):
                    save_note(row["id"], note)

        with actions:
            st.metric("熱度", hotness)
            render_action_buttons(row)


def render_social_card(row):
    related_news = find_related_news_for_social(row)

    with st.container(border=True):
        main, meta_col = st.columns([5, 1])
        with main:
            st.markdown(f"### r/{row['subreddit']} · {row['title']}")
            st.caption(
                f"Reddit · {format_time(row['created_utc'])} · "
                f"作者 {row['author'] or 'unknown'}"
            )
            links = [f"[Reddit 原文 ↗]({row['permalink']})"]
            if row["url"] and row["url"] != row["permalink"]:
                links.append(f"[外部連結 ↗]({row['url']})")
            st.caption(" · ".join(links))

            body = clean_summary(row["selftext"])
            if body:
                with st.expander("看貼文內容"):
                    st.write(body[:800])

            if related_news:
                with st.expander(f"可能相關新聞 ({len(related_news)})"):
                    for article in related_news:
                        st.markdown(
                            f"- **{article['source']}** · {language_label(article['lang'])} · "
                            f"{format_time(article['published'] or article['crawled_at'])} · "
                            f"[{article['title']}]({article['url']})"
                        )

        with meta_col:
            st.caption("RSS")
            st.write(row["source_listing"] or "")


def render_social_table(rows):
    table = pd.DataFrame([
        {
            "時間": format_time(row["created_utc"]),
            "subreddit": f"r/{row['subreddit']}",
            "來源": row["source_listing"] or "",
            "標題": row["title"],
            "Reddit": row["permalink"],
            "外部連結": row["url"],
        }
        for row in rows
    ])
    st.dataframe(table, use_container_width=True, hide_index=True)


# ==================== game review panel ====================
REVIEW_SOURCE_LABELS = {
    review_crawler.SOURCE_STEAM: "Steam 玩家評論",
    review_crawler.SOURCE_REDDIT: "Reddit 搜尋",
    review_crawler.SOURCE_MEDIA: "媒體 RSS 評測",
}


def load_review_filter_options():
    if not DB_PATH.exists():
        return [], []
    conn = get_conn()
    if not table_exists(conn, "game_reviews"):
        conn.close()
        return [], []
    games = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT game_query FROM game_reviews ORDER BY game_query"
        ).fetchall()
    ]
    sources = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT source FROM game_reviews ORDER BY source"
        ).fetchall()
    ]
    conn.close()
    return games, sources


def load_game_review_rows(game_query, filter_sources, days, keyword, sort_mode):
    if not DB_PATH.exists():
        return []

    conn = get_conn()
    if not table_exists(conn, "game_reviews"):
        conn.close()
        return []
    conn.close()

    query = "SELECT * FROM game_reviews WHERE 1=1"
    params = []

    if game_query and game_query != "全部":
        query += " AND game_query = ?"
        params.append(game_query)

    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    query += " AND date(COALESCE(published_at, crawled_at)) >= ?"
    params.append(cutoff)

    if filter_sources:
        query += f" AND source IN ({','.join('?' * len(filter_sources))})"
        params.extend(filter_sources)

    if keyword:
        query += " AND (title LIKE ? OR body LIKE ? OR author LIKE ?)"
        params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])

    if sort_mode == "最早發布":
        query += " ORDER BY datetime(COALESCE(published_at, crawled_at)) ASC"
    elif sort_mode == "來源":
        query += " ORDER BY source ASC, datetime(COALESCE(published_at, crawled_at)) DESC"
    else:
        query += " ORDER BY datetime(COALESCE(published_at, crawled_at)) DESC"

    query += " LIMIT 500"

    conn = get_conn()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return rows


def review_rows_to_dataframe(rows):
    return pd.DataFrame([
        {
            "遊戲": row["game_query"],
            "時間": format_time(row["published_at"] or row["crawled_at"]),
            "來源": row["source"],
            "平台": row["platform"],
            "類型": row["review_type"] or "",
            "傾向": row["sentiment_hint"] or "",
            "作者": row["author"] or "",
            "標題": row["title"],
            "內文片段": clean_summary(row["body"])[:500],
            "連結": row["url"] or "",
        }
        for row in rows
    ])


def review_rows_to_markdown(rows):
    if not rows:
        return "# 遊戲評測/心得貼文\n\n目前沒有符合條件的貼文。\n"

    grouped = {}
    for row in rows:
        grouped.setdefault(row["source"], []).append(row)

    lines = ["# 遊戲評測/心得貼文", ""]
    game_names = sorted({row["game_query"] for row in rows})
    lines.append(f"遊戲：{', '.join(game_names)}")
    lines.append(f"匯出時間：{datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")

    for source, source_rows in grouped.items():
        lines.append(f"## {source}")
        lines.append("")
        for row in source_rows:
            title = row["title"] or "(無標題)"
            url = row["url"] or ""
            meta = [
                format_time(row["published_at"] or row["crawled_at"]),
                row["platform"],
                row["review_type"] or "",
                row["sentiment_hint"] or "",
                row["author"] or "",
            ]
            meta_text = " · ".join(item for item in meta if item)
            body = clean_summary(row["body"])[:700]
            lines.append(f"### {title}")
            if meta_text:
                lines.append(meta_text)
            if url:
                lines.append(url)
            if body:
                lines.append("")
                lines.append(body)
            lines.append("")
    return "\n".join(lines)


def render_review_card(row):
    body = clean_summary(row["body"])
    sentiment = row["sentiment_hint"] or ""
    badge = ""
    if sentiment == "recommended":
        badge = " ✅ 推薦"
    elif sentiment == "not_recommended":
        badge = " ⚠️ 不推薦"

    with st.container(border=True):
        left, right = st.columns([5, 1])
        with left:
            st.markdown(f"### {row['title']}{badge}")
            st.caption(
                f"{row['source']} · {row['platform']} · {row['review_type'] or 'review'} · "
                f"{format_time(row['published_at'] or row['crawled_at'])}"
            )
            if row["author"]:
                st.caption(f"作者：{row['author']}")
            if row["url"]:
                st.caption(f"[開啟原文]({row['url']})")
            if body:
                st.write(body[:1200])
        with right:
            st.caption(row["lang"] or "")
            if row["score"] is not None:
                st.metric("score", row["score"])


def run_reviews_panel():
    st.subheader("遊戲評測/心得蒐集")

    with st.container(border=True):
        st.markdown("#### 新增抓取")
        top = st.columns([2, 1, 2, 1])
        with top[0]:
            game_query = st.text_input("遊戲名稱", placeholder="Monster Hunter Wilds, Hades II, GTA VI")
        with top[1]:
            crawl_days = st.selectbox("抓取範圍", [7, 14, 30, 60, 90], index=2, format_func=lambda x: f"近 {x} 天")
        with top[2]:
            selected_sources = st.multiselect(
                "來源",
                review_crawler.DEFAULT_SOURCES,
                default=review_crawler.DEFAULT_SOURCES,
                format_func=lambda key: REVIEW_SOURCE_LABELS.get(key, key),
            )
        with top[3]:
            start = st.button("開始抓評測", type="primary", use_container_width=True)

        if start:
            if not game_query.strip():
                st.warning("請先輸入遊戲名稱。")
            elif not selected_sources:
                st.warning("請至少選一個來源。")
            else:
                progress = st.progress(0, text="準備抓取")
                status_box = st.empty()
                log_box = st.empty()
                logs = []
                total_sources = max(len(selected_sources), 1)
                completed = 0

                def on_event(event):
                    nonlocal completed
                    if event["type"] == "start":
                        logs.append(f"開始抓取：{event['game_query']} / 來源 {', '.join(event['sources'])}")
                    elif event["type"] == "source_start":
                        label = REVIEW_SOURCE_LABELS.get(event["source"], event["source"])
                        status_box.info(f"正在抓取 {label}")
                    elif event["type"] == "source_done":
                        completed += 1
                        result = event["result"]
                        label = REVIEW_SOURCE_LABELS.get(event["source"], event["source"])
                        progress.progress(completed / total_sources, text=f"完成 {label}")
                        warning_text = ""
                        if result.get("warning_count"):
                            warning_text = f" / 警告 {result['warning_count']}"
                        logs.append(
                            f"{label}: 抓到 {result['fetched_count']} / 新增 {result['new_count']} / "
                            f"重複 {result['duplicate_count']}{warning_text} / 錯誤 {result['error'] or '-'}"
                        )
                        for warning in result.get("warnings", [])[:3]:
                            logs.append(f"  警告：{warning}")
                    elif event["type"] == "done":
                        summary = event["summary"]
                        status_box.success(
                            f"完成：新增 {summary['total_new']} 則，重複 {summary['total_duplicate']} 則，"
                            f"目前此遊戲共 {summary['query_reviews']} 則"
                        )
                    log_box.code("\n".join(logs), language="text")

                summary = review_crawler.crawl_game_reviews(
                    game_query,
                    days=crawl_days,
                    sources=selected_sources,
                    on_event=on_event,
                )
                st.session_state["last_review_query"] = summary["game_query"]
                st.toast("遊戲評測抓取完成", icon="✅")

    st.divider()
    st.markdown("#### 貼文列表")

    games, sources = load_review_filter_options()
    if not games:
        st.info("還沒有評測資料。先輸入遊戲名稱並執行抓取。")
        return

    default_game = st.session_state.get("last_review_query")
    game_options = ["全部"] + games
    default_index = game_options.index(default_game) if default_game in game_options else 0

    filters = st.columns([1.4, 1.2, 1.8, 1.2, 1.6])
    with filters[0]:
        selected_game = st.selectbox("遊戲", game_options, index=default_index)
    with filters[1]:
        days = st.selectbox("顯示時間", [7, 14, 30, 60, 90, 180], index=2, format_func=lambda x: f"近 {x} 天")
    with filters[2]:
        filter_sources = st.multiselect("來源", sources, default=[])
    with filters[3]:
        sort_mode = st.selectbox("排序", ["最新優先", "最早發布", "來源"], index=0)
    with filters[4]:
        keyword = st.text_input("關鍵字", placeholder="difficulty, performance, 劇情...")

    rows = load_game_review_rows(selected_game, filter_sources, days, keyword, sort_mode)
    st.caption(f"顯示 {len(rows)} 則評測/心得貼文")

    display_mode = st.radio("檢視", ["卡片", "表格"], horizontal=True, key="review_display_mode")
    if not rows:
        st.info("沒有符合條件的評測/心得貼文。")
        return

    df = review_rows_to_dataframe(rows)
    if display_mode == "表格":
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        for row in rows:
            render_review_card(row)

    st.divider()
    export_cols = st.columns(3)
    filename_base = re.sub(r"[^0-9A-Za-z\u3400-\u9fff_-]+", "_", selected_game if selected_game != "全部" else "game_reviews")
    with export_cols[0]:
        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("下載 CSV", csv, f"{filename_base}.csv", "text/csv", use_container_width=True)
    with export_cols[1]:
        json_str = df.to_json(orient="records", force_ascii=False, indent=2)
        st.download_button("下載 JSON", json_str, f"{filename_base}.json", "application/json", use_container_width=True)
    with export_cols[2]:
        markdown = review_rows_to_markdown(rows)
        st.download_button("下載 Markdown", markdown, f"{filename_base}.md", "text/markdown", use_container_width=True)


# ==================== YouTube panel ====================
DEFAULT_YOUTUBE_CSV_PATH = r"D:\OHOToNight00\Downloads\YOUTUBE - 工作表1.csv"
DEFAULT_YOUTUBE_CLIENT_SECRETS_PATH = str(youtube_crawler.DEFAULT_YOUTUBE_CLIENT_SECRETS_PATH)
DEFAULT_YOUTUBE_TOKEN_PATH = str(youtube_crawler.DEFAULT_YOUTUBE_TOKEN_PATH)


def load_youtube_filter_options():
    if not DB_PATH.exists():
        return [], []
    conn = get_conn()
    if not table_exists(conn, "youtube_channels"):
        conn.close()
        return [], []
    channels = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT name FROM youtube_channels ORDER BY name"
        ).fetchall()
    ]
    statuses = []
    if table_exists(conn, "youtube_videos"):
        statuses = [
            r[0] for r in conn.execute(
                "SELECT DISTINCT analysis_status FROM youtube_videos ORDER BY analysis_status"
            ).fetchall()
        ]
    conn.close()
    return channels, statuses


def load_youtube_videos(filter_channels, filter_statuses, days, keyword, sort_mode):
    if not DB_PATH.exists():
        return []

    conn = get_conn()
    if not table_exists(conn, "youtube_videos"):
        conn.close()
        return []
    conn.close()

    query = """
        SELECT
            v.*,
            t.language AS transcript_language,
            t.char_count AS transcript_char_count,
            t.error AS transcript_error
        FROM youtube_videos v
        LEFT JOIN youtube_transcripts t ON t.video_id = v.video_id
        WHERE 1=1
    """
    params = []

    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    query += " AND date(COALESCE(published_at, crawled_at)) >= ?"
    params.append(cutoff)

    if filter_channels:
        query += f" AND channel_name IN ({','.join('?' * len(filter_channels))})"
        params.extend(filter_channels)

    if filter_statuses:
        query += f" AND analysis_status IN ({','.join('?' * len(filter_statuses))})"
        params.extend(filter_statuses)

    if keyword:
        query += " AND (title LIKE ? OR channel_name LIKE ? OR game_name LIKE ? OR summary_short LIKE ?)"
        params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])

    if sort_mode == "最早發布":
        query += " ORDER BY datetime(COALESCE(published_at, crawled_at)) ASC"
    elif sort_mode == "頻道":
        query += " ORDER BY channel_name ASC, datetime(COALESCE(published_at, crawled_at)) DESC"
    else:
        query += " ORDER BY datetime(COALESCE(published_at, crawled_at)) DESC"

    query += " LIMIT 500"

    conn = get_conn()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return rows


def load_youtube_dashboard_stats():
    empty = {
        "total_videos": 0,
        "transcript_ready": 0,
        "transcript_pending": 0,
        "transcript_failed": 0,
        "transcript_total": 0,
    }
    if not DB_PATH.exists():
        return empty

    conn = get_conn()
    if not table_exists(conn, "youtube_videos"):
        conn.close()
        return empty

    row = conn.execute("""
        SELECT
            COUNT(*) AS total_videos,
            SUM(CASE WHEN transcript_status = 'ready' THEN 1 ELSE 0 END) AS transcript_ready,
            SUM(CASE WHEN transcript_status = 'failed' THEN 1 ELSE 0 END) AS transcript_failed,
            SUM(CASE WHEN transcript_status != 'ready' THEN 1 ELSE 0 END) AS transcript_pending
        FROM youtube_videos
    """).fetchone()
    conn.close()
    total = row["total_videos"] or 0
    return {
        "total_videos": total,
        "transcript_ready": row["transcript_ready"] or 0,
        "transcript_pending": row["transcript_pending"] or 0,
        "transcript_failed": row["transcript_failed"] or 0,
        "transcript_total": total,
    }


def youtube_transcript_badge(status: str) -> str:
    label = youtube_transcript_label(status)
    if status == "ready":
        color = "#0f8a3b"
        background = "#e7f7ed"
    else:
        color = "#c62828"
        background = "#fdeaea"
    return (
        f"<span style='color:{color}; background:{background}; "
        "font-weight:700; padding:2px 8px; border-radius:999px;'>"
        f"{html.escape(label)}</span>"
    )


def youtube_transcript_label(status: str) -> str:
    labels = {
        "ready": "已抓取",
        "not_started": "未抓取",
        "failed": "抓取失敗",
    }
    return labels.get(status or "", status or "未知")


def style_youtube_dataframe(df):
    def transcript_color(value):
        return "color: #0f8a3b; font-weight: 700" if value == "已抓取" else "color: #c62828; font-weight: 700"

    def new_color(value):
        return "color: #ffffff; background-color: #e53935; font-weight: 800" if value == "NEW" else ""

    return df.style.map(transcript_color, subset=["字幕狀態"]).map(new_color, subset=["本次新增"])


def render_youtube_dashboard(rows, new_video_ids):
    stats = load_youtube_dashboard_stats()
    filtered_total = len(rows)
    filtered_ready = sum(1 for row in rows if row["transcript_status"] == "ready")
    filtered_pending = sum(1 for row in rows if row["transcript_status"] != "ready")
    filtered_new = sum(1 for row in rows if row["video_id"] in new_video_ids)
    transcript_total = max(filtered_total, 1)
    transcript_ratio = filtered_ready / transcript_total

    metric_cols = st.columns(4)
    metric_cols[0].metric("影片總數", stats["total_videos"])
    metric_cols[1].metric("本次新增", len(new_video_ids), delta=f"目前篩選 {filtered_new}")
    metric_cols[2].metric("字幕已抓取", filtered_ready)
    metric_cols[3].metric("字幕未完成", filtered_pending)

    st.progress(
        transcript_ratio,
        text=f"字幕抓取進度：{filtered_ready}/{filtered_total} ({transcript_ratio:.0%})",
    )

    chart_cols = st.columns([1, 1])
    with chart_cols[0]:
        st.caption("字幕狀態分布")
        st.bar_chart(pd.DataFrame([
            {"狀態": "已抓取", "影片數": filtered_ready},
            {"狀態": "未完成", "影片數": filtered_pending},
        ]), x="狀態", y="影片數", height=180)
    with chart_cols[1]:
        st.caption("目前篩選頻道 Top 8")
        channel_counts = {}
        for row in rows:
            channel_counts[row["channel_name"]] = channel_counts.get(row["channel_name"], 0) + 1
        top_channels = sorted(channel_counts.items(), key=lambda item: item[1], reverse=True)[:8]
        if top_channels:
            st.bar_chart(pd.DataFrame([
                {"頻道": channel, "影片數": count}
                for channel, count in top_channels
            ]), x="頻道", y="影片數", height=180)
        else:
            st.info("目前沒有可視覺化的影片。")


def load_youtube_channels():
    conn = get_conn()
    if not table_exists(conn, "youtube_channels"):
        conn.close()
        return []
    rows = conn.execute("""
        SELECT channel_id, name, url, handle, enabled, resolved_at
        FROM youtube_channels
        ORDER BY name
    """).fetchall()
    conn.close()
    return rows


def youtube_rows_to_dataframe(rows, new_video_ids=None):
    new_video_ids = new_video_ids or set()
    return pd.DataFrame([
        {
            "本次新增": "NEW" if row["video_id"] in new_video_ids else "",
            "發布時間": format_time(row["published_at"] or row["crawled_at"]),
            "頻道": row["channel_name"],
            "標題": row["title"],
            "分析狀態": row["analysis_status"],
            "字幕狀態": youtube_transcript_label(row["transcript_status"]),
            "字幕語言": row["transcript_language"] or "",
            "字幕字數": row["transcript_char_count"] or 0,
            "遊戲": row["game_name"] or "",
            "評價": row["verdict"] or "",
            "摘要": row["summary_short"] or "",
            "連結": row["url"],
            "video_id": row["video_id"],
        }
        for row in rows
    ])


def youtube_rows_to_markdown(rows):
    if not rows:
        return "# YouTube 遊戲評測影片\n\n目前沒有符合條件的影片。\n"

    grouped = {}
    for row in rows:
        grouped.setdefault(row["channel_name"], []).append(row)

    lines = ["# YouTube 遊戲評測影片", "", f"匯出時間：{datetime.now():%Y-%m-%d %H:%M}", ""]
    for channel, channel_rows in grouped.items():
        lines.append(f"## {channel}")
        lines.append("")
        for row in channel_rows:
            meta = " · ".join([
                format_time(row["published_at"] or row["crawled_at"]),
                row["analysis_status"],
                row["transcript_status"],
            ])
            lines.append(f"### {row['title']}")
            lines.append(meta)
            lines.append(row["url"])
            if row["summary_short"]:
                lines.append("")
                lines.append(row["summary_short"])
            lines.append("")
    return "\n".join(lines)


def load_youtube_transcript_export_rows(video_ids):
    if not video_ids:
        return []
    conn = get_conn()
    if not table_exists(conn, "youtube_transcripts"):
        conn.close()
        return []
    placeholders = ",".join("?" * len(video_ids))
    rows = conn.execute(f"""
        SELECT
            v.video_id,
            v.channel_name,
            v.title,
            v.url,
            v.published_at,
            t.language,
            t.source,
            t.char_count,
            t.text
        FROM youtube_videos v
        JOIN youtube_transcripts t ON t.video_id = v.video_id
        WHERE v.video_id IN ({placeholders})
          AND length(t.text) > 0
        ORDER BY datetime(COALESCE(v.published_at, v.crawled_at)) DESC
    """, video_ids).fetchall()
    conn.close()
    return rows


def youtube_transcripts_to_markdown(rows):
    if not rows:
        return "# YouTube 整合字幕\n\n目前篩選結果裡沒有已抓好的字幕。\n"

    lines = [
        "# YouTube 整合字幕",
        "",
        f"匯出時間：{datetime.now():%Y-%m-%d %H:%M}",
        f"影片數：{len(rows)}",
        "",
    ]
    for index, row in enumerate(rows, start=1):
        lines.extend([
            f"## {index}. {row['title']}",
            "",
            f"- 頻道：{row['channel_name']}",
            f"- 發布時間：{format_time(row['published_at'])}",
            f"- 影片連結：{row['url']}",
            f"- 字幕語言：{row['language'] or '-'}",
            f"- 字幕來源：{row['source'] or '-'}",
            f"- 字數：{row['char_count'] or len(row['text'] or '')}",
            "",
            "### 字幕",
            "",
            row["text"] or "",
            "",
        ])
    return "\n".join(lines)


def youtube_transcripts_to_text(rows):
    if not rows:
        return "目前篩選結果裡沒有已抓好的字幕。\n"
    chunks = []
    for index, row in enumerate(rows, start=1):
        chunks.append(
            "\n".join([
                f"[{index}] {row['title']}",
                f"頻道: {row['channel_name']}",
                f"URL: {row['url']}",
                f"字幕語言: {row['language'] or '-'}",
                "",
                row["text"] or "",
                "",
                "-" * 80,
                "",
            ])
        )
    return "\n".join(chunks)


def render_youtube_card(row, is_new=False):
    with st.container(border=True):
        main, meta = st.columns([5, 1])
        with main:
            new_badge = (
                "<span style='display:inline-block; margin-left:8px; color:#ffffff; "
                "background:#e53935; font-size:13px; font-weight:800; "
                "padding:2px 8px; border-radius:999px;'>NEW</span>"
                if is_new else ""
            )
            st.markdown(
                f"### {html.escape(row['title'])} {new_badge}",
                unsafe_allow_html=True,
            )
            transcript_badge = youtube_transcript_badge(row["transcript_status"])
            st.markdown(
                f"<div style='color:#8a8f99; font-size:13px; margin-bottom:8px;'>"
                f"{html.escape(row['channel_name'])} · "
                f"{html.escape(format_time(row['published_at'] or row['crawled_at']))} · "
                f"分析：{html.escape(row['analysis_status'] or '-')} · 字幕：{transcript_badge}"
                "</div>",
                unsafe_allow_html=True,
            )
            st.caption(f"[開啟影片]({row['url']})")
            if row["summary_short"]:
                st.write(row["summary_short"])
            if row["transcript_error"]:
                with st.expander("字幕錯誤"):
                    st.write(row["transcript_error"])
        with meta:
            st.caption(row["game_name"] or "")
            st.write(row["verdict"] or "")
            if row["transcript_status"] == "ready":
                st.metric("字幕字數", row["transcript_char_count"] or 0)
                st.caption(row["transcript_language"] or "")


def run_youtube_panel():
    st.subheader("YouTube 評測影片")

    with st.container(border=True):
        st.markdown("#### 頻道清單")
        sync_cols = st.columns([2, 2, 1])
        with sync_cols[0]:
            client_secrets_path = st.text_input("OAuth client JSON", value=DEFAULT_YOUTUBE_CLIENT_SECRETS_PATH)
        with sync_cols[1]:
            token_path = st.text_input("Token 儲存位置", value=DEFAULT_YOUTUBE_TOKEN_PATH)
        with sync_cols[2]:
            account_label = st.text_input("帳號標籤", value="")

        sync_options = st.columns([1, 1])
        with sync_options[0]:
            disable_missing = st.checkbox("停用已退訂頻道", value=False)
        with sync_options[1]:
            sync_start = st.button("同步我的訂閱頻道", use_container_width=True)

        if sync_start:
            progress = st.progress(0, text="準備同步訂閱頻道")
            status_box = st.empty()
            log_box = st.empty()
            logs = []

            def on_subscription_event(event):
                if event["type"] == "oauth_start":
                    status_box.info("等待 Google 帳號授權")
                    logs.append(f"OAuth client: {event['client_secrets_path']}")
                elif event["type"] == "oauth_refresh":
                    status_box.info("更新 Google 授權 token")
                elif event["type"] == "oauth_done":
                    logs.append(f"Token saved: {event['token_path']}")
                elif event["type"] == "subscriptions_page":
                    fetched = event["fetched"]
                    progress.progress(0.35, text=f"已讀取 {fetched} 個訂閱")
                    status_box.info(f"正在讀取訂閱清單：{fetched} 個")
                elif event["type"] == "subscription_upsert":
                    if len(logs) < 80:
                        logs.append(f"同步：{event['name']} ({event['channel_id']})")
                    progress.progress(0.65, text="正在更新頻道清單")
                elif event["type"] == "subscriptions_done":
                    summary = event["summary"]
                    progress.progress(1.0, text="同步完成")
                    status_box.success(
                        f"同步完成：新增 {summary['imported']}，更新 {summary['updated']}，"
                        f"停用 {summary['disabled']}，目前共 {summary['total_channels']} 個頻道"
                    )
                log_box.code("\n".join(logs), language="text")

            try:
                summary = youtube_crawler.sync_subscribed_channels(
                    client_secrets_path=client_secrets_path,
                    token_path=token_path,
                    account_label=account_label.strip(),
                    disable_missing=disable_missing,
                    on_event=on_subscription_event,
                )
                if summary["failures"]:
                    with st.expander("同步失敗項目"):
                        st.write("\n".join(summary["failures"]))
            except Exception as exc:
                st.error(f"同步訂閱失敗：{exc}")

        st.divider()
        cols = st.columns([3, 1, 1])
        with cols[0]:
            csv_path = st.text_input("CSV 路徑", value=DEFAULT_YOUTUBE_CSV_PATH)
        with cols[1]:
            import_start = st.button("匯入頻道 CSV", use_container_width=True)
        with cols[2]:
            crawl_days = st.selectbox("抓取範圍", [1, 2, 7, 14, 30], index=2, format_func=lambda x: f"近 {x} 天")

        if import_start:
            logs = []

            def on_import_event(event):
                if event["type"] == "resolve_start":
                    logs.append(f"解析：{event['name']} / {event['url']}")

            try:
                summary = youtube_crawler.import_channels_from_csv(csv_path, on_event=on_import_event)
                st.success(
                    f"匯入完成：新增 {summary['imported']}，更新 {summary['updated']}，"
                    f"未解析 {summary['failed']}，目前共 {summary['total_channels']} 個頻道"
                )
                if logs:
                    st.code("\n".join(logs), language="text")
                if summary["failures"]:
                    with st.expander("未解析項目"):
                        st.write("\n".join(summary["failures"]))
            except Exception as exc:
                st.error(f"匯入失敗：{exc}")

        channel_rows = load_youtube_channels()
        if channel_rows:
            with st.expander(f"目前追蹤頻道 {len(channel_rows)} 個", expanded=False):
                st.dataframe(
                    pd.DataFrame([
                        {
                            "頻道": row["name"],
                            "channel_id": row["channel_id"],
                            "handle": row["handle"] or "",
                            "enabled": row["enabled"],
                            "resolved_at": format_time(row["resolved_at"]),
                            "url": row["url"] or "",
                        }
                        for row in channel_rows
                    ]),
                    use_container_width=True,
                    hide_index=True,
                )

        st.markdown("#### 抓取新影片")
        crawl_start = st.button("抓 YouTube RSS", type="primary", use_container_width=True)
        if crawl_start:
            progress = st.progress(0, text="準備抓取 YouTube RSS")
            status_box = st.empty()
            log_box = st.empty()
            logs = []
            total = 1

            def on_crawl_event(event):
                nonlocal total
                if event["type"] == "start":
                    total = max(event["total_channels"], 1)
                    logs.append(f"開始抓取：{event['total_channels']} 個頻道 / 近 {event['days']} 天")
                elif event["type"] == "channel_start":
                    status_box.info(f"正在抓取 {event['channel']}")
                    progress.progress((event["current"] - 1) / total, text=f"{event['current']}/{total}")
                elif event["type"] == "transcript_wait":
                    status_box.info(f"等待 {event['delay_seconds']} 秒，降低 YouTube 封鎖風險")
                elif event["type"] == "channel_done":
                    result = event["result"]
                    progress.progress(event["current"] / total, text=f"完成 {result['channel']}")
                    logs.append(
                        f"{result['channel']}: 抓到 {result['fetched_count']} / 新增 {result['new_count']} / "
                        f"重複 {result['duplicate_count']} / 略過 {result['skipped_count']} / 錯誤 {result['error'] or '-'}"
                    )
                elif event["type"] == "done":
                    summary = event["summary"]
                    status_box.success(
                        f"完成：新增 {summary['total_new']}，重複 {summary['total_duplicate']}，"
                        f"目前共 {summary['total_videos']} 支影片"
                    )
                log_box.code("\n".join(logs), language="text")

            summary = youtube_crawler.crawl_youtube_channels(days=crawl_days, on_event=on_crawl_event)
            st.session_state["youtube_last_new_video_ids"] = set(summary.get("new_video_ids", []))
            st.session_state["youtube_last_new_count"] = summary.get("total_new", 0)
            st.toast("YouTube RSS 抓取完成", icon="✅")

        st.markdown("#### 抓取字幕")
        transcript_cols = st.columns([1, 1, 1, 1.6])
        with transcript_cols[0]:
            transcript_limit = st.number_input("最多處理", min_value=1, max_value=50, value=10, step=1)
        with transcript_cols[1]:
            retry_failed = st.checkbox("重試失敗字幕", value=False)
        with transcript_cols[2]:
            transcript_delay = st.number_input("每支間隔秒數", min_value=0, max_value=300, value=20, step=5)
        with transcript_cols[3]:
            fetch_transcripts = st.button("抓待處理字幕", use_container_width=True)

        if fetch_transcripts:
            progress = st.progress(0, text="準備抓取字幕")
            status_box = st.empty()
            log_box = st.empty()
            logs = []
            total = 1

            def on_transcript_event(event):
                nonlocal total
                if event["type"] == "transcript_start":
                    total = max(event["total_videos"], 1)
                    logs.append(f"開始抓字幕：{event['total_videos']} 支 / 近 {event['days']} 天 / 上限 {event['limit']}")
                    if event["total_videos"] == 0:
                        status_box.info("沒有待處理字幕的影片。")
                elif event["type"] == "transcript_video_start":
                    status_box.info(f"正在抓字幕：{event['title']}")
                    progress.progress((event["current"] - 1) / total, text=f"{event['current']}/{total}")
                elif event["type"] == "transcript_video_done":
                    result = event["result"]
                    progress.progress(event["current"] / total, text=f"完成 {event['current']}/{total}")
                    if result["status"] == "ready":
                        logs.append(
                            f"OK {result['channel']} / {result['title']} / "
                            f"{result['language'] or '-'} / {result['char_count']} 字"
                        )
                    elif result["status"] == "blocked":
                        logs.append(f"BLOCKED {result['channel']} / {result['title']} / {result['error']}")
                    else:
                        logs.append(f"FAIL {result['channel']} / {result['title']} / {result['error']}")
                elif event["type"] == "transcript_blocked":
                    status_box.error("YouTube 暫時封鎖字幕請求，已停止本批次；等冷卻後再繼續。")
                elif event["type"] == "transcript_done":
                    summary = event["summary"]
                    if summary.get("stopped_by_block"):
                        status_box.warning(
                            f"字幕抓取已暫停：成功 {summary['ready']}，失敗 {summary['failed']}，封鎖 {summary.get('blocked', 0)}"
                        )
                    else:
                        status_box.success(f"字幕完成：成功 {summary['ready']}，失敗 {summary['failed']}")
                log_box.code("\n".join(logs), language="text")

            youtube_crawler.fetch_missing_transcripts(
                days=crawl_days,
                limit=int(transcript_limit),
                retry_failed=retry_failed,
                delay_seconds=float(transcript_delay),
                on_event=on_transcript_event,
            )
            st.toast("字幕抓取完成", icon="✅")

    st.divider()
    st.markdown("#### 影片列表")
    channels, statuses = load_youtube_filter_options()
    if not channels:
        st.info("還沒有 YouTube 頻道。先匯入 CSV。")
        return

    filters = st.columns([1.5, 1.4, 1.2, 1.2, 1.6])
    with filters[0]:
        filter_channels = st.multiselect("頻道", channels, default=[])
    with filters[1]:
        filter_statuses = st.multiselect("分析狀態", statuses, default=[])
    with filters[2]:
        days = st.selectbox("顯示時間", [1, 2, 7, 14, 30, 90], index=2, format_func=lambda x: f"近 {x} 天")
    with filters[3]:
        sort_mode = st.selectbox("排序", ["最新優先", "最早發布", "頻道"], index=0)
    with filters[4]:
        keyword = st.text_input("關鍵字", placeholder="review, 評測, HELLCARD...")

    new_video_ids = st.session_state.get("youtube_last_new_video_ids", set())
    if not isinstance(new_video_ids, set):
        new_video_ids = set(new_video_ids)

    rows = load_youtube_videos(filter_channels, filter_statuses, days, keyword, sort_mode)
    render_youtube_dashboard(rows, new_video_ids)
    st.caption(f"顯示 {len(rows)} 支影片")
    if not rows:
        st.info("沒有符合條件的 YouTube 影片。")
        return

    pagination_cols = st.columns([1, 1, 3])
    with pagination_cols[0]:
        page_size = st.selectbox("每頁顯示", [10, 25, 50, 100], index=1)
    total_pages = max(1, math.ceil(len(rows) / page_size))
    with pagination_cols[1]:
        page = st.number_input("頁數", min_value=1, max_value=total_pages, value=1, step=1)
    with pagination_cols[2]:
        start_index = (int(page) - 1) * page_size
        end_index = min(start_index + page_size, len(rows))
        st.caption(f"第 {int(page)} / {total_pages} 頁，顯示第 {start_index + 1}-{end_index} 支")
    page_rows = rows[start_index:end_index]

    display_mode = st.radio("檢視", ["卡片", "表格"], horizontal=True, key="youtube_display_mode")
    df = youtube_rows_to_dataframe(rows, new_video_ids)
    if display_mode == "表格":
        page_df = youtube_rows_to_dataframe(page_rows, new_video_ids)
        st.dataframe(style_youtube_dataframe(page_df), use_container_width=True, hide_index=True)
    else:
        for row in page_rows:
            render_youtube_card(row, is_new=row["video_id"] in new_video_ids)

    st.divider()
    export_cols = st.columns(3)
    with export_cols[0]:
        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("下載 CSV", csv, "youtube_videos.csv", "text/csv", use_container_width=True)
    with export_cols[1]:
        json_str = df.to_json(orient="records", force_ascii=False, indent=2)
        st.download_button("下載 JSON", json_str, "youtube_videos.json", "application/json", use_container_width=True)
    with export_cols[2]:
        markdown = youtube_rows_to_markdown(rows)
        st.download_button("下載 Markdown", markdown, "youtube_videos.md", "text/markdown", use_container_width=True)

    transcript_rows = load_youtube_transcript_export_rows([row["video_id"] for row in rows])
    st.markdown("#### 整合字幕輸出")
    st.caption(f"目前篩選結果中有 {len(transcript_rows)} 支影片已抓好字幕，可輸出成一份檔案給 Claude 或其他 AI 使用。")
    transcript_cols = st.columns(2)
    with transcript_cols[0]:
        transcript_md = youtube_transcripts_to_markdown(transcript_rows)
        st.download_button(
            "下載整合字幕 Markdown",
            transcript_md,
            "youtube_transcripts_combined.md",
            "text/markdown",
            use_container_width=True,
            disabled=not transcript_rows,
        )
    with transcript_cols[1]:
        transcript_txt = youtube_transcripts_to_text(transcript_rows)
        st.download_button(
            "下載整合字幕 TXT",
            transcript_txt,
            "youtube_transcripts_combined.txt",
            "text/plain",
            use_container_width=True,
            disabled=not transcript_rows,
        )


def render_dashboard_panel():
    st.subheader("新聞 Dashboard")

    if not DB_PATH.exists():
        st.info("還沒有資料庫。先到「爬蟲」面板按開始爬蟲。")
        return

    all_langs, all_sources = load_filter_options()
    all_subreddits = load_social_filter_options()

    top = st.columns([1.2, 1.2, 1.2, 1.2, 1.2, 1.2])
    with top[0]:
        content_mode = st.radio("資料", ["新聞", "社群", "全部"], horizontal=True)
    with top[1]:
        days = st.selectbox("時間", [1, 3, 7, 14, 30], index=2, format_func=lambda x: f"近 {x} 天")
    with top[2]:
        sort_options = ["最新優先", "最早發布"] if content_mode == "社群" else ["最新優先", "熱度優先", "最早發布"]
        sort_mode = st.selectbox("排序", sort_options, index=0)
    with top[3]:
        display_mode = st.radio("檢視", ["卡片", "表格"], horizontal=True)
    with top[4]:
        only_hot = st.checkbox("只看熱門", value=False)
    with top[5]:
        keyword = st.text_input("關鍵字", placeholder="Nintendo, GTA, Monster Hunter...")

    show_news = content_mode in {"新聞", "全部"}
    show_social = content_mode in {"社群", "全部"}

    news_rows = []
    social_rows = []
    filter_langs = all_langs
    filter_sources = []
    view_mode = "全部"

    if show_news:
        news_filters = st.columns([1.4, 1.6, 1.6, 1])
        with news_filters[0]:
            view_mode = st.radio("新聞狀態", ["未處理", "已挑選", "已略過", "全部"], horizontal=True)
        with news_filters[1]:
            filter_langs = st.multiselect("新聞語言", all_langs, default=all_langs, format_func=language_label)
        with news_filters[2]:
            filter_sources = st.multiselect("新聞來源", all_sources, default=[])
        with news_filters[3]:
            if st.button("更新熱度分群", use_container_width=True):
                stats = rebuild_topics_now()
                st.toast(f"已更新 {stats['groups']} 個新聞群組", icon="✅")
                st.rerun()

        news_rows = load_dashboard_rows(
            view_mode=view_mode,
            filter_langs=filter_langs,
            filter_sources=filter_sources,
            days=days,
            keyword=keyword,
            only_hot=only_hot,
            sort_mode=sort_mode,
        )

    if show_social:
        social_filters = st.columns([2, 3])
        with social_filters[0]:
            filter_subreddits = st.multiselect("subreddit", all_subreddits, default=[])
        with social_filters[1]:
            st.caption("RSS 模式不需要 API key。顯示 hot/new/top 來源，不估算社群熱度。")
        social_rows = load_social_rows(
            filter_subreddits=filter_subreddits,
            days=days,
            keyword=keyword,
            sort_mode=sort_mode,
        )

    if show_news and show_social:
        st.caption(f"顯示 {len(news_rows)} 個新聞主題 · {len(social_rows)} 則社群貼文")
    elif show_news:
        st.caption(f"顯示 {len(news_rows)} 個新聞主題")
    else:
        st.caption(f"顯示 {len(social_rows)} 則社群貼文")

    if show_news:
        render_news_export_pack(news_rows, days)

    if show_news:
        st.markdown("#### 新聞")
        if not news_rows:
            st.info("沒有符合條件的新聞")
        elif display_mode == "表格":
            table = pd.DataFrame([
                {
                    "熱度": row["hotness_score"] or 1,
                    "時間": format_time(row["published"] or row["crawled_at"]),
                    "語言": row["lang"],
                    "來源": row["source"],
                    "標題": row["title"],
                    "狀態": "要發" if row["picked"] else ("略過" if row["skipped"] else "未處理"),
                    "連結": row["url"],
                }
                for row in news_rows
            ])
            st.dataframe(table, use_container_width=True, hide_index=True)
        else:
            for row in news_rows:
                render_news_card(row)

    if show_social:
        st.markdown("#### 社群")
        if not social_rows:
            st.info("沒有符合條件的社群貼文。可以先到爬蟲面板執行 Reddit RSS 爬蟲。")
        elif display_mode == "表格":
            render_social_table(social_rows)
        else:
            for row in social_rows:
                render_social_card(row)

    stats = get_stats()
    if stats["picked"] > 0:
        st.divider()
        with st.expander(f"📋 查看已挑選的 {stats['picked']} 則(可匯出給 agent 處理)"):
            conn = get_conn()
            picked_df = pd.read_sql(
                """
                SELECT title, source, lang, url, note, published, hotness_score
                FROM news
                WHERE picked = 1
                ORDER BY datetime(COALESCE(published, crawled_at)) DESC
                """,
                conn,
            )
            conn.close()
            st.dataframe(picked_df, use_container_width=True, hide_index=True)

            c1, c2 = st.columns(2)
            with c1:
                csv = picked_df.to_csv(index=False).encode("utf-8-sig")
                st.download_button("📥 下載 CSV", csv, "picked_news.csv", "text/csv", use_container_width=True)
            with c2:
                json_str = picked_df.to_json(orient="records", force_ascii=False, indent=2)
                st.download_button(
                    "📥 下載 JSON(給 agent 用)",
                    json_str,
                    "picked_news.json",
                    "application/json",
                    use_container_width=True,
                )


# ==================== AI decision dashboard ====================
AI_SCREENING_REQUIRED_COLUMNS = [
    "topic_id",
    "優先級",
    "主題標題_繁中",
    "摘要_繁中",
    "重點條列",
    "社群切角",
    "內容形式",
    "值得發原因",
    "風險/待查證",
    "建議動作",
    "來源數",
    "來源",
    "語言",
    "發布時間",
    "代表標題_原文",
    "代表摘要_原文",
    "全部原始摘要",
    "來源連結",
    "狀態",
    "人工備註",
    "熱度分數",
]


def normalize_google_sheet_csv_url(url):
    """Accept a published CSV URL or a normal Google Sheets edit URL."""
    url = str(url or "").strip()
    if not url:
        return ""
    if "docs.google.com/spreadsheets" not in url:
        return url
    if "tqx=out:csv" in url or "format=csv" in url or "output=csv" in url:
        return url

    match = re.search(r"/spreadsheets/d/([^/]+)", url)
    if not match:
        return url

    spreadsheet_id = match.group(1)
    gid_match = re.search(r"(?:[?#&]gid=)(\d+)", url)
    csv_url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/gviz/tq?tqx=out:csv"
    if gid_match:
        csv_url += f"&gid={gid_match.group(1)}"
    return csv_url


def validate_ai_decision_table(df, table_name, required_columns):
    missing_columns = [column for column in required_columns if column not in df.columns]
    if missing_columns:
        available_columns = "、".join([str(column) for column in df.columns[:12]])
        raise ValueError(
            f"{table_name} 缺少必要欄位：{', '.join(missing_columns)}。"
            f"目前讀到的欄位：{available_columns or '無'}。"
            "請確認網址是已發布/可公開讀取的 Google Sheet CSV，或貼上正確分頁的連結。"
        )


@st.cache_data(ttl=300)
def load_ai_decision_tables(screening_csv_url, detail_csv_url):
    screening_csv_url = normalize_google_sheet_csv_url(screening_csv_url)
    detail_csv_url = normalize_google_sheet_csv_url(detail_csv_url)

    screening_df = pd.read_csv(screening_csv_url).fillna("")
    detail_df = pd.read_csv(detail_csv_url).fillna("") if detail_csv_url else pd.DataFrame()
    validate_ai_decision_table(screening_df, "篩選主表", ["topic_id", "優先級", "主題標題_繁中"])
    if detail_csv_url:
        validate_ai_decision_table(detail_df, "素材明細表", ["topic_id", "標題_原文", "連結"])
    for column in AI_SCREENING_REQUIRED_COLUMNS:
        if column not in screening_df.columns:
            screening_df[column] = ""
    if "topic_id" not in detail_df.columns:
        detail_df["topic_id"] = ""
    return screening_df, detail_df


def split_multiline_links(value):
    return [item.strip() for item in str(value or "").splitlines() if item.strip()]


def render_distribution_chart(df, column, title):
    st.caption(title)
    if df.empty or column not in df.columns:
        st.info("沒有資料")
        return
    counts = (
        df[column]
        .replace("", "未填")
        .value_counts()
        .rename_axis(column)
        .reset_index(name="數量")
    )
    st.bar_chart(counts, x=column, y="數量", height=220)


def add_editorial_sort_columns(df):
    df = df.copy()
    df["_來源數"] = pd.to_numeric(df.get("來源數", 0), errors="coerce").fillna(0)
    df["_熱度分數"] = pd.to_numeric(df.get("熱度分數", 0), errors="coerce").fillna(0)
    df["_優先級排序"] = df.get("優先級", "").map({"S": 0, "A": 1, "B": 2, "Skip": 3}).fillna(9)
    return df


def filter_editorial_rows(df, keyword):
    if not keyword or df.empty:
        return df
    target_columns = [
        "主題標題_繁中",
        "摘要_繁中",
        "社群切角",
        "值得發原因",
        "風險/待查證",
        "來源",
        "代表標題_原文",
        "代表摘要_原文",
    ]
    mask = pd.Series(False, index=df.index)
    for column in target_columns:
        if column in df.columns:
            mask = mask | df[column].astype(str).str.contains(keyword, case=False, na=False)
    return df[mask]


def render_topic_table(title, df, empty_message, limit=80):
    st.markdown(f"#### {title}")
    if df.empty:
        st.info(empty_message)
        return
    columns = [
        "優先級",
        "主題標題_繁中",
        "摘要_繁中",
        "社群切角",
        "內容形式",
        "建議動作",
        "風險/待查證",
        "來源數",
        "來源",
        "topic_id",
    ]
    st.dataframe(
        df.head(limit)[[c for c in columns if c in df.columns]],
        use_container_width=True,
        hide_index=True,
    )


def render_pending_table(df, keyword):
    pending_df = prepare_pending_rows(df, keyword)
    st.markdown("#### 待精修候選池")
    st.caption("這裡只用原始素材排序，還不是可發布判斷。適合挑下一批要請 Codex 精修的主題。")
    columns = [
        "topic_id",
        "來源數",
        "來源",
        "語言",
        "發布時間",
        "代表標題_原文",
        "代表摘要_原文",
        "熱度分數",
        "狀態",
        "人工備註",
    ]
    if pending_df.empty:
        st.info("目前沒有符合條件的待精修主題。")
        return pending_df
    st.dataframe(
        pending_df.head(120)[[c for c in columns if c in pending_df.columns]],
        use_container_width=True,
        hide_index=True,
    )
    return pending_df


def prepare_pending_rows(df, keyword):
    pending_df = filter_editorial_rows(df, keyword)
    pending_df = add_editorial_sort_columns(pending_df)
    return pending_df.sort_values(["_來源數", "_熱度分數"], ascending=[False, False])


def render_topic_detail(selected_row, detail_df):
    st.markdown("#### 主題詳細判斷")
    detail_cols = st.columns([2, 1])
    with detail_cols[0]:
        title = selected_row.get("主題標題_繁中") or selected_row.get("代表標題_原文") or "未命名主題"
        st.markdown(f"### {title}")
        if selected_row.get("摘要_繁中"):
            st.write(selected_row["摘要_繁中"])
        elif selected_row.get("代表摘要_原文"):
            st.write(selected_row["代表摘要_原文"])
        if selected_row.get("重點條列"):
            st.markdown("**重點條列**")
            st.write(selected_row["重點條列"])
        if selected_row.get("社群切角"):
            st.markdown("**社群切角**")
            st.write(selected_row["社群切角"])
        if selected_row.get("值得發原因"):
            st.markdown("**值得發原因**")
            st.write(selected_row["值得發原因"])
        st.markdown("**風險/待查證**")
        st.write(selected_row.get("風險/待查證") or "尚未精修或未標記")
    with detail_cols[1]:
        st.metric("優先級", selected_row.get("優先級") or "待精修")
        st.metric("來源數", selected_row.get("來源數") or 0)
        st.caption(f"建議動作：{selected_row.get('建議動作') or '待判斷'}")
        st.caption(f"內容形式：{selected_row.get('內容形式') or '待判斷'}")
        st.caption(f"來源：{selected_row.get('來源') or '未標示'}")

    selected_topic_id = str(selected_row.get("topic_id") or "")
    related = detail_df[detail_df["topic_id"].astype(str) == selected_topic_id].copy()
    if not related.empty:
        st.markdown("#### 素材明細")
        st.dataframe(related, use_container_width=True, hide_index=True)
    else:
        links = split_multiline_links(selected_row.get("來源連結", ""))
        if links:
            st.markdown("#### 來源連結")
            for link in links:
                st.markdown(f"- {link}")


def render_ai_decision_dashboard():
    st.subheader("編輯決策台")

    with st.expander("Google Sheet 設定", expanded=not SCREENING_SHEET_CSV_URL):
        st.caption("可貼一般 Google Sheet 編輯網址；系統會自動轉成 CSV 讀取。若讀取失敗，請把試算表設成知道連結者可檢視，或發布成 CSV。")
        c1, c2 = st.columns(2)
        with c1:
            screening_url = st.text_input("篩選主表 Google Sheet URL / CSV URL", value=SCREENING_SHEET_CSV_URL)
        with c2:
            detail_url = st.text_input("素材明細表 Google Sheet URL / CSV URL", value=DETAIL_SHEET_CSV_URL)
        if not screening_url:
            st.info("尚未設定篩選主表 URL。設定後會顯示優先級、建議動作與內容形式看板。")
            st.markdown(
                "可直接貼 Google Sheets 編輯網址；若試算表未公開，請使用：Google Sheets → 分享 → 知道連結者可檢視，或 檔案 → 分享 → 發布到網路 → CSV。"
            )
            return

    if st.button("重新整理 Google Sheet 資料", use_container_width=True):
        load_ai_decision_tables.clear()

    try:
        screening_df, detail_df = load_ai_decision_tables(screening_url, detail_url)
    except Exception as exc:
        st.error(f"讀取 Google Sheet CSV 失敗：{exc}")
        return

    analyzed_df = screening_df[screening_df["優先級"].astype(str).str.strip() != ""].copy()
    pending_df = screening_df[screening_df["優先級"].astype(str).str.strip() == ""].copy()
    analyzed_df = add_editorial_sort_columns(analyzed_df)
    pending_df = add_editorial_sort_columns(pending_df)

    publish_now_df = analyzed_df[
        (analyzed_df["優先級"] == "S")
        & (analyzed_df["建議動作"] == "發")
    ].copy()
    needs_check_df = analyzed_df[
        (analyzed_df["優先級"].isin(["S", "A"]))
        & (analyzed_df["建議動作"] == "發")
        & (analyzed_df["風險/待查證"].astype(str).str.strip() != "")
    ].copy()
    schedule_df = analyzed_df[
        (analyzed_df["優先級"] == "A")
        & (analyzed_df["建議動作"] == "發")
    ].copy()
    reserve_df = analyzed_df[
        (analyzed_df["優先級"].isin(["B"]))
        | (analyzed_df["建議動作"].isin(["補資料", "觀望"]))
    ].copy()

    for frame in [publish_now_df, needs_check_df, schedule_df, reserve_df]:
        frame.sort_values(["_優先級排序", "_來源數", "_熱度分數"], ascending=[True, False, False], inplace=True)

    metrics = st.columns(6)
    metrics[0].metric("總主題", len(screening_df))
    metrics[1].metric("已精修", len(analyzed_df))
    metrics[2].metric("待精修", len(pending_df))
    metrics[3].metric("今日可發", len(publish_now_df))
    metrics[4].metric("先查證", len(needs_check_df))
    metrics[5].metric("可排程", len(schedule_df))

    if not pending_df.empty:
        st.warning("目前只有已精修列會進入發文決策；待精修候選池只是原始素材排序，不當成正式分析。")

    control_cols = st.columns([1, 1, 1, 2])
    with control_cols[0]:
        priority_filter = st.multiselect("優先級", ["S", "A", "B", "Skip"], default=["S", "A", "B"])
    with control_cols[1]:
        action_filter = st.multiselect("建議動作", sorted([x for x in analyzed_df["建議動作"].unique() if x]), default=[])
    with control_cols[2]:
        format_filter = st.multiselect("內容形式", sorted([x for x in analyzed_df["內容形式"].unique() if x]), default=[])
    with control_cols[3]:
        keyword = st.text_input("搜尋", placeholder="遊戲、公司、來源、切角、風險...")

    filtered_analyzed = filter_editorial_rows(analyzed_df, keyword)
    if priority_filter:
        filtered_analyzed = filtered_analyzed[filtered_analyzed["優先級"].isin(priority_filter)]
    if action_filter:
        filtered_analyzed = filtered_analyzed[filtered_analyzed["建議動作"].isin(action_filter)]
    if format_filter:
        filtered_analyzed = filtered_analyzed[filtered_analyzed["內容形式"].isin(format_filter)]
    filtered_analyzed = filtered_analyzed.sort_values(
        ["_優先級排序", "_來源數", "_熱度分數"],
        ascending=[True, False, False],
    )

    st.divider()
    overview_tab, decision_tab, pending_tab, risk_tab, all_tab = st.tabs([
        "總覽",
        "今日決策",
        "待精修池",
        "查證風險",
        "全部已精修",
    ])

    with overview_tab:
        chart_cols = st.columns(3)
        with chart_cols[0]:
            render_distribution_chart(analyzed_df, "優先級", "已精修優先級")
        with chart_cols[1]:
            render_distribution_chart(analyzed_df, "建議動作", "建議動作")
        with chart_cols[2]:
            render_distribution_chart(analyzed_df, "內容形式", "內容形式")

    with decision_tab:
        lane_cols = st.columns(2)
        with lane_cols[0]:
            render_topic_table("今日必發", filter_editorial_rows(publish_now_df, keyword), "目前沒有 S 級發文題。")
            render_topic_table("可排程", filter_editorial_rows(schedule_df, keyword), "目前沒有 A 級可排程題。")
        with lane_cols[1]:
            render_topic_table("先查證再發", filter_editorial_rows(needs_check_df, keyword), "目前沒有 S/A 級查證題。")
            render_topic_table("備用/週報", filter_editorial_rows(reserve_df, keyword), "目前沒有備用題。")

    with pending_tab:
        render_pending_table(pending_df, keyword)

    with risk_tab:
        risk_df = analyzed_df[analyzed_df["風險/待查證"].astype(str).str.strip() != ""].copy()
        risk_df = filter_editorial_rows(risk_df, keyword)
        render_topic_table("風險/待查證清單", risk_df, "目前沒有已標記風險的已精修主題。", limit=120)

    with all_tab:
        render_topic_table("全部已精修主題", filtered_analyzed, "目前沒有符合篩選條件的已精修主題。", limit=180)

    selectable_df = pd.concat([filtered_analyzed, prepare_pending_rows(pending_df, keyword).head(80)], ignore_index=True)
    if selectable_df.empty:
        return

    st.divider()
    options = [
        f"{row.get('優先級') or '待精修'} | {row.get('主題標題_繁中') or row.get('代表標題_原文')} | {row.get('topic_id')}"
        for _, row in selectable_df.iterrows()
    ]
    selected = st.selectbox("選擇主題查看素材", options)
    selected_topic_id = selected.rsplit("|", 1)[-1].strip()
    selected_row = selectable_df[selectable_df["topic_id"].astype(str) == selected_topic_id].iloc[0]
    render_topic_detail(selected_row, detail_df)

# ==================== app ====================
ensure_columns()
ensure_social_table()
ensure_review_table()
ensure_youtube_table()
ensure_topics_ready()
stats = get_stats()

st.title("🎮 遊戲新聞後台")
st.caption(
    f"資料庫共 {stats['total']} 則 · 今日新增 {stats['today']} 則 · "
    f"熱門主題 {stats['hot']} 個 · 社群貼文 {stats['social']} 則 · "
    f"遊戲評測 {stats['reviews']} 則 · YouTube 影片 {stats['youtube']} 支 · "
    f"已挑選 {stats['picked']} 則 · 未處理 {stats['unmarked']} 則"
)

crawl_tab, dashboard_tab, ai_dashboard_tab, reviews_tab, youtube_tab = st.tabs([
    "🕷️ 爬蟲",
    "📊 Dashboard",
    "🧠 編輯決策台",
    "📝 遊戲評測",
    "▶️ YouTube",
])

with crawl_tab:
    run_crawler_panel()

with dashboard_tab:
    render_dashboard_panel()

with ai_dashboard_tab:
    render_ai_decision_dashboard()

with reviews_tab:
    run_reviews_panel()

with youtube_tab:
    run_youtube_panel()
