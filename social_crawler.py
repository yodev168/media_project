"""
Reddit 社群題材 RSS 爬蟲

不使用 Reddit API credentials。透過公開 subreddit RSS 抓貼文 metadata,
適合作為選題來源第一版。
"""
import hashlib
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import feedparser

import crawler


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data/news.db"
DB_PATH.parent.mkdir(exist_ok=True)

REDDIT_SUBREDDITS = [
    "Games",
    "gaming",
    "GamingLeaksAndRumours",
    "JRPG",
    "NintendoSwitch",
    "PS5",
    "XboxSeriesX",
    "pcgaming",
    "Steam",
    "IndieGaming",
]

REDDIT_LISTINGS = [
    ("hot", "hot/.rss?limit=25"),
    ("new", "new/.rss?limit=25"),
    ("top_day", "top/.rss?t=day&limit=25"),
]

POST_WINDOW_HOURS = 72


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS social_posts (
            id TEXT PRIMARY KEY,
            platform TEXT NOT NULL,
            subreddit TEXT NOT NULL,
            title TEXT NOT NULL,
            selftext TEXT,
            url TEXT,
            permalink TEXT NOT NULL,
            author TEXT,
            score INTEGER DEFAULT 0,
            num_comments INTEGER DEFAULT 0,
            social_score INTEGER DEFAULT 0,
            created_utc TIMESTAMP,
            crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            topic_key TEXT,
            source_listing TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_social_subreddit ON social_posts(subreddit)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_social_created ON social_posts(created_utc)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_social_score ON social_posts(social_score)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_social_topic ON social_posts(topic_key)")
    conn.commit()
    return conn


def emit(on_event, event_type: str, **payload):
    if on_event:
        on_event({"type": event_type, **payload})


def reddit_rss_url(subreddit: str, listing_path: str) -> str:
    return f"https://www.reddit.com/r/{subreddit}/{listing_path}"


def parse_entry_date(entry):
    for field in ["published_parsed", "updated_parsed"]:
        value = getattr(entry, field, None)
        if value:
            try:
                return datetime(*value[:6])
            except (TypeError, ValueError):
                continue
    return None


def clean_html(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", value).strip()


def normalize_permalink(link: str) -> str:
    if not link:
        return ""
    parsed = urlparse(link)
    if parsed.netloc.endswith("reddit.com") and parsed.path:
        return f"https://www.reddit.com{parsed.path}"
    return link


def reddit_post_id(entry) -> str:
    link = normalize_permalink(entry.get("link", ""))
    match = re.search(r"/comments/([^/]+)/", link)
    if match:
        return f"reddit_{match.group(1)}"
    raw = entry.get("id") or entry.get("guid") or link or entry.get("title", "")
    return "reddit_" + hashlib.md5(raw.encode("utf-8")).hexdigest()


def external_url_from_entry(entry, permalink: str) -> str:
    links = entry.get("links", []) or []
    for link_info in links:
        href = link_info.get("href")
        if href and "reddit.com" not in urlparse(href).netloc:
            return href

    summary = entry.get("summary", "") or ""
    match = re.search(r'href="([^"]+)"', summary)
    if match:
        href = match.group(1)
        if "reddit.com" not in urlparse(href).netloc:
            return href
    return permalink


def author_from_entry(entry) -> str:
    author = entry.get("author", "") or ""
    author = re.sub(r"^/u/", "", author)
    author = re.sub(r"^u/", "", author)
    return author


def entry_to_record(entry, subreddit: str, listing: str) -> dict:
    title = clean_html(entry.get("title", ""))
    permalink = normalize_permalink(entry.get("link", ""))
    created = parse_entry_date(entry) or datetime.now()
    summary = clean_html(entry.get("summary", ""))[:1200]

    return {
        "id": reddit_post_id(entry),
        "platform": "reddit_rss",
        "subreddit": subreddit,
        "title": title,
        "selftext": summary,
        "url": external_url_from_entry(entry, permalink),
        "permalink": permalink,
        "author": author_from_entry(entry),
        "score": 0,
        "num_comments": 0,
        "social_score": 0,
        "created_utc": created,
        "topic_key": crawler.topic_key_for(title),
        "source_listing": listing,
    }


def upsert_social_post(conn, record: dict) -> bool:
    existing = conn.execute(
        "SELECT source_listing FROM social_posts WHERE id = ?",
        (record["id"],),
    ).fetchone()
    if existing:
        listings = set((existing["source_listing"] or "").split(","))
        listings.add(record["source_listing"])
        conn.execute("""
            UPDATE social_posts
            SET source_listing = ?, crawled_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (",".join(sorted(listings)), record["id"]))
        return False

    conn.execute("""
        INSERT INTO social_posts (
            id, platform, subreddit, title, selftext, url, permalink, author,
            score, num_comments, social_score, created_utc, topic_key, source_listing
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        record["id"],
        record["platform"],
        record["subreddit"],
        record["title"],
        record["selftext"],
        record["url"],
        record["permalink"],
        record["author"],
        record["score"],
        record["num_comments"],
        record["social_score"],
        record["created_utc"],
        record["topic_key"],
        record["source_listing"],
    ))
    return True


def crawl_listing(conn, subreddit: str, listing: str, listing_path: str, cutoff: datetime) -> dict:
    result = {
        "subreddit": subreddit,
        "listing": listing,
        "fetched_count": 0,
        "new_count": 0,
        "duplicate_count": 0,
        "skipped_count": 0,
        "error": None,
    }

    try:
        feed = feedparser.parse(reddit_rss_url(subreddit, listing_path))
    except Exception as exc:
        result["error"] = str(exc)
        return result

    if getattr(feed, "bozo", False) and getattr(feed, "bozo_exception", None) and not feed.entries:
        result["error"] = str(feed.bozo_exception)
        return result

    for entry in feed.entries:
        result["fetched_count"] += 1
        created = parse_entry_date(entry)
        if created and created < cutoff:
            result["skipped_count"] += 1
            continue

        title = clean_html(entry.get("title", ""))
        if not title or title.lower() in {"[deleted]", "[removed]"}:
            result["skipped_count"] += 1
            continue

        record = entry_to_record(entry, subreddit, listing)
        if upsert_social_post(conn, record):
            result["new_count"] += 1
        else:
            result["duplicate_count"] += 1

    conn.commit()
    return result


def crawl_reddit(on_event=None) -> dict:
    started_at = datetime.now()
    cutoff = started_at - timedelta(hours=POST_WINDOW_HOURS)
    conn = init_db()
    results = []
    new_total = 0
    duplicate_total = 0
    skipped_total = 0

    emit(on_event, "start", started_at=started_at, total_subreddits=len(REDDIT_SUBREDDITS))

    for index, subreddit in enumerate(REDDIT_SUBREDDITS, start=1):
        emit(
            on_event,
            "subreddit_start",
            subreddit=subreddit,
            current=index,
            total=len(REDDIT_SUBREDDITS),
        )

        for listing, listing_path in REDDIT_LISTINGS:
            result = crawl_listing(conn, subreddit, listing, listing_path, cutoff)
            results.append(result)
            new_total += result["new_count"]
            duplicate_total += result["duplicate_count"]
            skipped_total += result["skipped_count"]
            emit(
                on_event,
                "listing_done",
                current=index,
                total=len(REDDIT_SUBREDDITS),
                result=result,
            )

    total_posts = conn.execute("SELECT COUNT(*) FROM social_posts").fetchone()[0]
    conn.close()

    summary = {
        "started_at": started_at,
        "finished_at": datetime.now(),
        "total_new": new_total,
        "total_duplicate": duplicate_total,
        "total_skipped": skipped_total,
        "total_posts": total_posts,
        "results": results,
        "error": None,
    }
    emit(on_event, "done", summary=summary)
    return summary


if __name__ == "__main__":
    def print_event(event):
        if event["type"] == "listing_done":
            result = event["result"]
            print(
                f"r/{result['subreddit']} {result['listing']}: "
                f"+{result['new_count']} / duplicate {result['duplicate_count']} / "
                f"skipped {result['skipped_count']}"
            )

    crawl_reddit(on_event=print_event)
