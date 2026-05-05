"""
Game review and impressions crawler.

This module keeps v1 intentionally simple: public, no-login sources only,
stored in the same SQLite database as the existing news dashboard.
"""
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus, urlencode, urlparse
from urllib.request import Request, urlopen

import feedparser

import crawler
import social_crawler


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data/news.db"
DB_PATH.parent.mkdir(exist_ok=True)

SOURCE_STEAM = "steam"
SOURCE_REDDIT = "reddit"
SOURCE_MEDIA = "media_rss"
DEFAULT_SOURCES = [SOURCE_STEAM, SOURCE_REDDIT, SOURCE_MEDIA]

REVIEW_KEYWORDS = {
    "review", "reviews", "impression", "impressions", "hands-on", "hands on",
    "worth it", "recommend", "心得", "評測", "評論", "感想", "試玩", "體驗",
    "レビュー", "感想", "評価",
}

QUERY_STOPWORDS = crawler.STOPWORDS | {
    "no", "not", "none", "such", "unknown", "untitled", "test", "review", "reviews",
}

USER_AGENT = "media-auto-review-crawler/1.0 (+https://localhost)"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS game_reviews (
            id TEXT PRIMARY KEY,
            game_query TEXT NOT NULL,
            source TEXT NOT NULL,
            platform TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT,
            url TEXT,
            author TEXT,
            score INTEGER,
            published_at TIMESTAMP,
            crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            lang TEXT,
            review_type TEXT,
            sentiment_hint TEXT,
            duplicate_key TEXT NOT NULL
        )
    """)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_game_reviews_duplicate ON game_reviews(duplicate_key)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_game_reviews_query ON game_reviews(game_query)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_game_reviews_source ON game_reviews(source)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_game_reviews_published ON game_reviews(published_at)")
    conn.commit()
    return conn


def emit(on_event, event_type: str, **payload):
    if on_event:
        on_event({"type": event_type, **payload})


def url_hash(value: str) -> str:
    return hashlib.md5(value.encode("utf-8")).hexdigest()


def normalize_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = value.lower()
    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"[^0-9a-z\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def clean_text(value: str, limit: int = 2400) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]


def duplicate_key_for(platform: str, url: str, title: str, body: str) -> str:
    parsed = urlparse(url or "")
    normalized_url = f"{parsed.netloc}{parsed.path}".strip("/")
    text_part = normalize_text(f"{title} {body}")[:240]
    return url_hash(f"{platform}|{normalized_url}|{text_part}")


def record_id(record: dict) -> str:
    return url_hash(f"{record['platform']}|{record.get('url') or ''}|{record['title']}|{record.get('author') or ''}")


def parse_entry_date(entry):
    for field in ["published_parsed", "updated_parsed"]:
        value = getattr(entry, field, None)
        if value:
            try:
                return datetime(*value[:6])
            except (TypeError, ValueError):
                continue
    return None


def steam_score(value) -> int:
    try:
        return round(float(value or 0) * 100)
    except (TypeError, ValueError):
        return 0


def fetch_json(url: str, timeout: int = 20) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))


def upsert_review(conn, game_query: str, record: dict) -> bool:
    record = dict(record)
    record["id"] = record.get("id") or record_id(record)
    record["duplicate_key"] = record.get("duplicate_key") or duplicate_key_for(
        record["platform"],
        record.get("url") or "",
        record.get("title") or "",
        record.get("body") or "",
    )
    existing = conn.execute(
        "SELECT id FROM game_reviews WHERE id = ? OR duplicate_key = ?",
        (record["id"], record["duplicate_key"]),
    ).fetchone()
    if existing:
        return False

    conn.execute("""
        INSERT INTO game_reviews (
            id, game_query, source, platform, title, body, url, author, score,
            published_at, lang, review_type, sentiment_hint, duplicate_key
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        record["id"],
        game_query,
        record["source"],
        record["platform"],
        record["title"],
        record.get("body"),
        record.get("url"),
        record.get("author"),
        record.get("score"),
        record.get("published_at"),
        record.get("lang"),
        record.get("review_type"),
        record.get("sentiment_hint"),
        record["duplicate_key"],
    ))
    return True


def query_matches(text: str, game_query: str) -> bool:
    normalized_text = normalize_text(text)
    normalized_query = normalize_text(game_query)
    if not normalized_query:
        return False
    if normalized_query in normalized_text:
        return True
    query_tokens = {
        token for token in normalized_query.split()
        if token not in QUERY_STOPWORDS and len(token) >= 2
    }
    text_tokens = set(normalized_text.split())
    return bool(query_tokens) and len(query_tokens & text_tokens) >= min(2, len(query_tokens))


def looks_like_review(text: str) -> bool:
    normalized = normalize_text(text)
    return any(keyword in normalized for keyword in REVIEW_KEYWORDS)


def steam_search(game_query: str, limit: int = 3) -> list[dict]:
    url = "https://store.steampowered.com/api/storesearch/?" + urlencode({
        "term": game_query,
        "cc": "us",
        "l": "english",
    })
    data = fetch_json(url)
    items = data.get("items", [])[:limit]
    return [
        {
            "appid": item.get("id"),
            "name": item.get("name") or game_query,
            "url": f"https://store.steampowered.com/app/{item.get('id')}/",
        }
        for item in items
        if item.get("id")
    ]


def crawl_steam_reviews(conn, game_query: str, days: int, on_event=None) -> dict:
    result = {"source": SOURCE_STEAM, "new_count": 0, "duplicate_count": 0, "fetched_count": 0, "error": None}
    emit(on_event, "source_start", source=SOURCE_STEAM)

    try:
        apps = steam_search(game_query)
    except Exception as exc:
        result["error"] = f"Steam search failed: {exc}"
        return result

    cutoff = datetime.now() - timedelta(days=days)
    for app in apps:
        url = f"https://store.steampowered.com/appreviews/{app['appid']}?" + urlencode({
            "json": 1,
            "language": "all",
            "filter": "recent",
            "review_type": "all",
            "purchase_type": "all",
            "num_per_page": 40,
        })
        try:
            data = fetch_json(url)
        except Exception as exc:
            result["error"] = f"Steam reviews failed for {app['name']}: {exc}"
            continue

        for item in data.get("reviews", []):
            result["fetched_count"] += 1
            created = datetime.fromtimestamp(item.get("timestamp_created") or 0)
            if created < cutoff:
                continue
            body = clean_text(item.get("review") or "")
            if not body:
                continue
            recommended = bool(item.get("voted_up"))
            record = {
                "source": "Steam",
                "platform": SOURCE_STEAM,
                "title": f"{app['name']} - {'Recommended' if recommended else 'Not Recommended'}",
                "body": body,
                "url": app["url"],
                "author": str((item.get("author") or {}).get("steamid") or ""),
                "score": steam_score(item.get("weighted_vote_score")),
                "published_at": created,
                "lang": "multi",
                "review_type": "player_review",
                "sentiment_hint": "recommended" if recommended else "not_recommended",
                "duplicate_key": duplicate_key_for(SOURCE_STEAM, app["url"], app["name"], body),
            }
            if upsert_review(conn, game_query, record):
                result["new_count"] += 1
            else:
                result["duplicate_count"] += 1

    conn.commit()
    return result


def reddit_search_url(subreddit: str, game_query: str) -> str:
    return (
        f"https://www.reddit.com/r/{subreddit}/search.rss"
        f"?q={quote_plus(game_query)}&restrict_sr=1&sort=new&t=month&limit=25"
    )


def crawl_reddit_reviews(conn, game_query: str, days: int, on_event=None) -> dict:
    result = {"source": SOURCE_REDDIT, "new_count": 0, "duplicate_count": 0, "fetched_count": 0, "error": None}
    emit(on_event, "source_start", source=SOURCE_REDDIT)
    cutoff = datetime.now() - timedelta(days=days)

    for subreddit in social_crawler.REDDIT_SUBREDDITS:
        try:
            feed = feedparser.parse(reddit_search_url(subreddit, game_query))
        except Exception as exc:
            result["error"] = f"Reddit search failed for r/{subreddit}: {exc}"
            continue

        if getattr(feed, "bozo", False) and getattr(feed, "bozo_exception", None) and not feed.entries:
            result["error"] = f"Reddit RSS failed for r/{subreddit}: {feed.bozo_exception}"
            continue

        for entry in feed.entries:
            result["fetched_count"] += 1
            published = parse_entry_date(entry) or datetime.now()
            if published < cutoff:
                continue
            title = clean_text(entry.get("title", ""), limit=300)
            body = clean_text(entry.get("summary", ""))
            if not query_matches(f"{title} {body}", game_query):
                continue
            permalink = social_crawler.normalize_permalink(entry.get("link", ""))
            record = {
                "source": f"r/{subreddit}",
                "platform": SOURCE_REDDIT,
                "title": title,
                "body": body,
                "url": permalink,
                "author": social_crawler.author_from_entry(entry),
                "score": None,
                "published_at": published,
                "lang": "en",
                "review_type": "community_post" if not looks_like_review(title) else "community_review",
                "sentiment_hint": None,
            }
            if upsert_review(conn, game_query, record):
                result["new_count"] += 1
            else:
                result["duplicate_count"] += 1

    conn.commit()
    return result


def crawl_media_reviews(conn, game_query: str, days: int, on_event=None) -> dict:
    result = {
        "source": SOURCE_MEDIA,
        "new_count": 0,
        "duplicate_count": 0,
        "fetched_count": 0,
        "warning_count": 0,
        "warnings": [],
        "error": None,
    }
    emit(on_event, "source_start", source=SOURCE_MEDIA)
    cutoff = datetime.now() - timedelta(days=days)
    parsed_feeds = 0

    for lang, feeds in crawler.FEEDS.items():
        for source, feed_url in feeds:
            try:
                feed = feedparser.parse(feed_url)
            except Exception as exc:
                result["warnings"].append(f"{source}: {exc}")
                result["warning_count"] += 1
                continue

            if getattr(feed, "bozo", False) and getattr(feed, "bozo_exception", None) and not feed.entries:
                result["warnings"].append(f"{source}: {feed.bozo_exception}")
                result["warning_count"] += 1
                continue

            parsed_feeds += 1
            for entry in feed.entries:
                result["fetched_count"] += 1
                published = crawler.parse_date(entry) or datetime.now()
                if published < cutoff:
                    continue
                title = clean_text(entry.get("title", ""), limit=300)
                body = clean_text(entry.get("summary", ""))
                text = f"{title} {body}"
                if not query_matches(text, game_query):
                    continue
                if not looks_like_review(text):
                    continue
                record = {
                    "source": source,
                    "platform": SOURCE_MEDIA,
                    "title": title,
                    "body": body,
                    "url": entry.get("link", ""),
                    "author": entry.get("author", ""),
                    "score": None,
                    "published_at": published,
                    "lang": lang,
                    "review_type": "media_review",
                    "sentiment_hint": None,
                }
                if upsert_review(conn, game_query, record):
                    result["new_count"] += 1
                else:
                    result["duplicate_count"] += 1

    conn.commit()
    if parsed_feeds == 0:
        result["error"] = "Media RSS failed: no feed could be parsed"
    return result


def crawl_game_reviews(game_query: str, days: int = 30, sources: list[str] | None = None, on_event=None) -> dict:
    game_query = (game_query or "").strip()
    if not game_query:
        raise ValueError("game_query is required")

    selected_sources = sources or DEFAULT_SOURCES
    started_at = datetime.now()
    conn = init_db()
    results = []
    emit(on_event, "start", game_query=game_query, sources=selected_sources, days=days)

    runners = {
        SOURCE_STEAM: crawl_steam_reviews,
        SOURCE_REDDIT: crawl_reddit_reviews,
        SOURCE_MEDIA: crawl_media_reviews,
    }
    for source in selected_sources:
        runner = runners.get(source)
        if not runner:
            continue
        result = runner(conn, game_query, days, on_event=on_event)
        results.append(result)
        emit(on_event, "source_done", source=source, result=result)

    total_reviews = conn.execute("SELECT COUNT(*) FROM game_reviews").fetchone()[0]
    query_reviews = conn.execute(
        "SELECT COUNT(*) FROM game_reviews WHERE game_query = ?",
        (game_query,),
    ).fetchone()[0]
    conn.close()

    summary = {
        "started_at": started_at,
        "finished_at": datetime.now(),
        "game_query": game_query,
        "days": days,
        "sources": selected_sources,
        "total_new": sum(item["new_count"] for item in results),
        "total_duplicate": sum(item["duplicate_count"] for item in results),
        "total_fetched": sum(item["fetched_count"] for item in results),
        "query_reviews": query_reviews,
        "total_reviews": total_reviews,
        "results": results,
    }
    emit(on_event, "done", summary=summary)
    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Crawl public game reviews and impressions.")
    parser.add_argument("game", help="Game name to search")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--sources", nargs="*", default=DEFAULT_SOURCES)
    args = parser.parse_args()

    def print_event(event):
        if event["type"] == "source_done":
            result = event["result"]
            print(
                f"{event['source']}: +{result['new_count']} / duplicate {result['duplicate_count']} / "
                f"fetched {result['fetched_count']} / error {result['error'] or '-'}"
            )

    crawl_game_reviews(args.game, days=args.days, sources=args.sources, on_event=print_event)
