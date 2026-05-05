"""
遊戲新聞後台

執行: streamlit run app.py
"""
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


def youtube_rows_to_dataframe(rows):
    return pd.DataFrame([
        {
            "發布時間": format_time(row["published_at"] or row["crawled_at"]),
            "頻道": row["channel_name"],
            "標題": row["title"],
            "分析狀態": row["analysis_status"],
            "字幕狀態": row["transcript_status"],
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


def render_youtube_card(row):
    with st.container(border=True):
        main, meta = st.columns([5, 1])
        with main:
            st.markdown(f"### {row['title']}")
            st.caption(
                f"{row['channel_name']} · {format_time(row['published_at'] or row['crawled_at'])} · "
                f"分析：{row['analysis_status']} · 字幕：{row['transcript_status']}"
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

            youtube_crawler.crawl_youtube_channels(days=crawl_days, on_event=on_crawl_event)
            st.toast("YouTube RSS 抓取完成", icon="✅")

        st.markdown("#### 抓取字幕")
        transcript_cols = st.columns([1, 1, 1.6])
        with transcript_cols[0]:
            transcript_limit = st.number_input("最多處理", min_value=1, max_value=50, value=10, step=1)
        with transcript_cols[1]:
            retry_failed = st.checkbox("重試失敗字幕", value=False)
        with transcript_cols[2]:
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
                    else:
                        logs.append(f"FAIL {result['channel']} / {result['title']} / {result['error']}")
                elif event["type"] == "transcript_done":
                    summary = event["summary"]
                    status_box.success(f"字幕完成：成功 {summary['ready']}，失敗 {summary['failed']}")
                log_box.code("\n".join(logs), language="text")

            youtube_crawler.fetch_missing_transcripts(
                days=crawl_days,
                limit=int(transcript_limit),
                retry_failed=retry_failed,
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

    rows = load_youtube_videos(filter_channels, filter_statuses, days, keyword, sort_mode)
    st.caption(f"顯示 {len(rows)} 支影片")
    if not rows:
        st.info("沒有符合條件的 YouTube 影片。")
        return

    display_mode = st.radio("檢視", ["卡片", "表格"], horizontal=True, key="youtube_display_mode")
    df = youtube_rows_to_dataframe(rows)
    if display_mode == "表格":
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        for row in rows:
            render_youtube_card(row)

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

crawl_tab, dashboard_tab, reviews_tab, youtube_tab = st.tabs(["🕷️ 爬蟲", "📊 Dashboard", "📝 遊戲評測", "▶️ YouTube"])

with crawl_tab:
    run_crawler_panel()

with dashboard_tab:
    render_dashboard_panel()

with reviews_tab:
    run_reviews_panel()

with youtube_tab:
    run_youtube_panel()
