"""
遊戲新聞爬蟲 - 純 Python,完全不用 LLM
每天跑一次,抓各國遊戲媒體的新聞存進 SQLite

排程方式:
- macOS/Linux: crontab -e 加上 `0 9 * * * cd /path/to/project && python crawler.py`
- Windows: 工作排程器
- 雲端: GitHub Actions 排程(免費)
"""
import sqlite3
import hashlib
import feedparser
import re
from difflib import SequenceMatcher
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data/news.db"
DB_PATH.parent.mkdir(exist_ok=True)

# 各國遊戲媒體 RSS
FEEDS = {
    "en": [
        ("IGN", "https://feeds.feedburner.com/ign/games-all"),
        ("GameSpot", "https://www.gamespot.com/feeds/news/"),
        ("Polygon", "https://www.polygon.com/rss/index.xml"),
        ("Kotaku", "https://kotaku.com/rss"),
        ("PC Gamer", "https://www.pcgamer.com/rss/"),
        ("Eurogamer", "https://www.eurogamer.net/feed"),
        ("Rock Paper Shotgun", "https://www.rockpapershotgun.com/feed/news"),
        ("GamesIndustry.biz", "https://www.gamesindustry.biz/feed"),
        ("Gematsu", "https://www.gematsu.com/rss/"),
        ("Siliconera", "https://www.siliconera.com/feed/"),
        ("VGC", "https://www.videogameschronicle.com/category/news/feed/"),
        ("Destructoid", "https://www.destructoid.com/feed/"),
        ("Nintendo Life", "https://www.nintendolife.com/feeds/latest"),
        ("Push Square", "https://www.pushsquare.com/feeds/latest"),
        ("Nintendo Everything", "https://nintendoeverything.com/feed/"),
    ],
    "ja": [
        ("Famitsu", "https://www.famitsu.com/rss/news.rss"),
        ("4Gamer", "https://www.4gamer.net/rss/index.xml"),
        ("電撃Online", "https://dengekionline.com/feed/"),
        ("AUTOMATON", "https://automaton-media.com/feed/"),
        ("GAME Watch", "https://game.watch.impress.co.jp/data/rss/1.0/gmw/feed.rdf"),
        ("Gamer.ne.jp", "https://www.gamer.ne.jp/rss/"),
    ],
    "zh-tw": [
        ("巴哈姆特", "https://gnn.gamer.com.tw/rss.xml"),
        ("4Gamers", "https://www.4gamers.com.tw/rss/latest-news"),
    ],
    "ko": [
        ("Inven", "https://www.inven.co.kr/webzine/wzRss.php"),
        ("GameMeca", "https://www.gamemeca.com/rss.php"),
    ],
}

TOPIC_WINDOW_HOURS = 72

STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "into", "your", "you",
    "are", "was", "were", "has", "have", "had", "new", "news", "game", "games",
    "gaming", "video", "trailer", "trailers", "update", "updates", "announced",
    "announce", "revealed", "reveals", "release", "released", "launch", "launches",
    "launching", "available", "gets", "get", "will", "could", "would", "says",
    "said", "first", "latest", "official", "watch", "switch", "switch2", "ps5",
    "ps4", "xbox", "series", "steam", "pc", "ios", "android", "review", "guide",
}


def init_db():
    """初始化資料庫"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS news (
            id TEXT PRIMARY KEY,           -- URL 的 hash,用來去重
            source TEXT NOT NULL,
            lang TEXT NOT NULL,
            title TEXT NOT NULL,
            summary TEXT,
            url TEXT NOT NULL,
            published TIMESTAMP,
            crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            -- 後續流程用的欄位
            processed BOOLEAN DEFAULT 0,    -- 是否已被 LLM 處理過
            score INTEGER,                  -- LLM 篩選分數
            posted BOOLEAN DEFAULT 0        -- 是否已發佈
        )
    """)
    ensure_columns(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_processed ON news(processed)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_crawled ON news(crawled_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_topic ON news(topic_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_canonical ON news(canonical_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_hotness ON news(hotness_score)")
    conn.commit()
    return conn


def ensure_columns(conn):
    """向後相容舊資料庫,自動補齊後台和熱度欄位。"""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(news)").fetchall()]
    additions = {
        "picked": "INTEGER DEFAULT 0",
        "skipped": "INTEGER DEFAULT 0",
        "note": "TEXT",
        "topic_key": "TEXT",
        "topic_id": "TEXT",
        "hotness_score": "INTEGER DEFAULT 1",
        "canonical_id": "TEXT",
    }
    for name, ddl in additions.items():
        if name not in cols:
            conn.execute(f"ALTER TABLE news ADD COLUMN {name} {ddl}")


def url_hash(url: str) -> str:
    """用 URL 產生 unique ID,自動去重的關鍵"""
    return hashlib.md5(url.encode()).hexdigest()


def parse_date(entry):
    """從 RSS entry 解析日期"""
    for field in ["published_parsed", "updated_parsed"]:
        if hasattr(entry, field) and getattr(entry, field):
            try:
                return datetime(*getattr(entry, field)[:6])
            except (TypeError, ValueError):
                continue
    return None


def parse_db_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", ""))
    except ValueError:
        try:
            return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None


def clean_title(title: str) -> str:
    title = re.sub(r"<[^>]+>", " ", title or "")
    title = title.lower()
    title = re.sub(r"[\[\(].*?[\]\)]", " ", title)
    title = re.sub(r"https?://\S+", " ", title)
    title = re.sub(r"[^0-9a-z\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+", " ", title)
    return re.sub(r"\s+", " ", title).strip()


def title_tokens(title: str) -> set[str]:
    cleaned = clean_title(title)
    latin = re.findall(r"[a-z0-9][a-z0-9\-']{2,}", cleaned)
    cjk = re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]{2,}", cleaned)
    tokens = {token.strip("-'") for token in latin if token not in STOPWORDS}
    tokens.update(cjk)
    return {token for token in tokens if len(token) >= 2}


def topic_key_for(title: str) -> str:
    tokens = sorted(title_tokens(title))
    if tokens:
        return " ".join(tokens[:8])
    return clean_title(title)[:80]


def title_similarity(left: str, right: str) -> float:
    left_clean = clean_title(left)
    right_clean = clean_title(right)
    if not left_clean or not right_clean:
        return 0.0

    left_tokens = title_tokens(left)
    right_tokens = title_tokens(right)
    if left_tokens or right_tokens:
        overlap = len(left_tokens & right_tokens)
        union = len(left_tokens | right_tokens) or 1
        jaccard = overlap / union
    else:
        jaccard = 0.0

    ratio = SequenceMatcher(None, left_clean, right_clean).ratio()
    return max(ratio, jaccard)


def same_topic(left: sqlite3.Row, right: sqlite3.Row) -> bool:
    left_time = parse_db_datetime(left["published"] or left["crawled_at"])
    right_time = parse_db_datetime(right["published"] or right["crawled_at"])
    if left_time and right_time:
        delta_hours = abs((left_time - right_time).total_seconds()) / 3600
        if delta_hours > TOPIC_WINDOW_HOURS:
            return False

    left_tokens = title_tokens(left["title"])
    right_tokens = title_tokens(right["title"])
    overlap = len(left_tokens & right_tokens)
    if overlap >= 3:
        return True
    if overlap >= 2 and title_similarity(left["title"], right["title"]) >= 0.42:
        return True
    return title_similarity(left["title"], right["title"]) >= 0.72


def rebuild_topics(conn, days: int = 14) -> dict:
    """用免費規則重建近期新聞熱度分群。"""
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    rows = conn.execute("""
        SELECT id, source, lang, title, summary, url, published, crawled_at
        FROM news
        WHERE datetime(COALESCE(published, crawled_at)) >= datetime(?)
        ORDER BY datetime(COALESCE(published, crawled_at)) DESC
    """, (cutoff,)).fetchall()

    groups = []
    for row in rows:
        matched_group = None
        for group in groups:
            if any(same_topic(row, member) for member in group):
                matched_group = group
                break
        if matched_group is None:
            groups.append([row])
        else:
            matched_group.append(row)

    updated = 0
    for group in groups:
        canonical = max(
            group,
            key=lambda r: parse_db_datetime(r["published"] or r["crawled_at"]) or datetime.min,
        )
        topic_key = topic_key_for(canonical["title"])
        date_part = str(canonical["published"] or canonical["crawled_at"] or canonical["id"])[:10]
        topic_id = url_hash(topic_key + "|" + date_part)
        hotness_score = len({item["source"] for item in group})

        for item in group:
            conn.execute("""
                UPDATE news
                SET topic_key = ?, topic_id = ?, canonical_id = ?, hotness_score = ?
                WHERE id = ?
            """, (topic_key, topic_id, canonical["id"], hotness_score, item["id"]))
            updated += 1

    conn.commit()
    return {"groups": len(groups), "updated": updated}


def crawl_feed(source: str, lang: str, url: str, conn) -> dict:
    """爬一個 RSS,回傳本次處理結果"""
    result = {
        "source": source,
        "lang": lang,
        "url": url,
        "new_count": 0,
        "duplicate_count": 0,
        "old_count": 0,
        "articles": [],
        "error": None,
    }

    try:
        feed = feedparser.parse(url)
    except Exception as e:
        result["error"] = str(e)
        return result

    if (
        getattr(feed, "bozo", False)
        and getattr(feed, "bozo_exception", None)
        and not getattr(feed, "entries", [])
    ):
        result["error"] = str(feed.bozo_exception)
        return result

    cutoff = datetime.now() - timedelta(days=3)  # 只要 3 天內的

    for entry in feed.entries[:30]:
        published = parse_date(entry)
        if published and published < cutoff:
            result["old_count"] += 1
            continue

        link = entry.get("link")
        title = entry.get("title")
        if not link or not title:
            continue

        article_id = url_hash(link)

        # 已經抓過就跳過(不會重複處理)
        existing = conn.execute(
            "SELECT 1 FROM news WHERE id = ?", (article_id,)
        ).fetchone()
        if existing:
            result["duplicate_count"] += 1
            continue

        article = {
            "id": article_id,
            "source": source,
            "lang": lang,
            "title": title,
            "summary": entry.get("summary", "")[:1000],
            "url": link,
            "published": published,
        }

        conn.execute("""
            INSERT INTO news (id, source, lang, title, summary, url, published)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            article_id,
            source,
            lang,
            article["title"],
            article["summary"],
            article["url"],
            published,
        ))
        result["new_count"] += 1
        result["articles"].append(article)

    conn.commit()
    return result


def crawl_all(on_event=None) -> dict:
    """爬全部 RSS,可透過 on_event 回報進度給 UI。"""
    conn = init_db()
    started_at = datetime.now()
    feed_total = sum(len(sources) for sources in FEEDS.values())
    feed_index = 0
    source_results = []
    new_articles = []

    def emit(event_type: str, **payload):
        if on_event:
            on_event({"type": event_type, **payload})

    emit("start", started_at=started_at, total_feeds=feed_total)

    for lang, sources in FEEDS.items():
        emit("language", lang=lang)
        for source, url in sources:
            feed_index += 1
            emit(
                "feed_start",
                lang=lang,
                source=source,
                url=url,
                current=feed_index,
                total=feed_total,
            )
            result = crawl_feed(source, lang, url, conn)
            source_results.append(result)
            new_articles.extend(result["articles"])
            emit(
                "feed_done",
                current=feed_index,
                total=feed_total,
                result=result,
            )

    total_new = sum(r["new_count"] for r in source_results)
    total = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]
    unprocessed = conn.execute(
        "SELECT COUNT(*) FROM news WHERE processed = 0"
    ).fetchone()[0]
    topic_stats = rebuild_topics(conn)
    conn.close()

    summary = {
        "started_at": started_at,
        "finished_at": datetime.now(),
        "total_new": total_new,
        "total": total,
        "unprocessed": unprocessed,
        "topic_stats": topic_stats,
        "source_results": source_results,
        "new_articles": new_articles,
    }
    emit("done", summary=summary)
    return summary


def main():
    print(f"🕷️  開始爬取 - {datetime.now():%Y-%m-%d %H:%M}")

    def print_event(event):
        if event["type"] == "language":
            print(f"\n[{event['lang']}]")
        elif event["type"] == "feed_done":
            result = event["result"]
            if result["error"]:
                print(f"  ❌ {result['source']}: {result['error']}")
            else:
                status = "✅" if result["new_count"] > 0 else "⚪"
                print(
                    f"  {status} {result['source']}: +{result['new_count']} 則 "
                    f"(重複 {result['duplicate_count']} / 過舊 {result['old_count']})"
                )

    summary = crawl_all(on_event=print_event)

    print(f"\n📊 統計")
    print(f"   本次新增: {summary['total_new']} 則")
    print(f"   資料庫總數: {summary['total']} 則")
    print(f"   待 LLM 處理: {summary['unprocessed']} 則")


def get_unprocessed_news(limit: int = 100) -> list[dict]:
    """提供給 LLM agent 用的介面 - 只回傳還沒處理過的新聞"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT id, source, lang, title, summary, url, published
        FROM news
        WHERE processed = 0
        ORDER BY published DESC
        LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_processed(article_ids: list[str], scores: dict = None):
    """LLM 處理完之後標記,下次就不會重複處理"""
    conn = sqlite3.connect(DB_PATH)
    for aid in article_ids:
        score = scores.get(aid) if scores else None
        conn.execute(
            "UPDATE news SET processed = 1, score = ? WHERE id = ?",
            (score, aid)
        )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
