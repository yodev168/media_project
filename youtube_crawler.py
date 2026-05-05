"""
YouTube channel RSS crawler for game review tracking.

v1 focuses on the collection slot: import channel lists, resolve channel IDs,
fetch public YouTube RSS, and store videos for later transcript/AI analysis.
"""
import csv
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import feedparser


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data/news.db"
DB_PATH.parent.mkdir(exist_ok=True)
TRANSCRIPT_DIR = BASE_DIR / "data/transcripts"
TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = "media-auto-youtube-crawler/1.0 (+https://localhost)"
DEFAULT_RECENT_DAYS = 7
EXCLUDE_TITLE_KEYWORDS = ["LIVE", "Live", "直播", "#shorts", "Stream", "Shorts"]
DEFAULT_TRANSCRIPT_LANGUAGES = ["zh-TW", "zh-Hant", "zh-CN", "zh-Hans", "en", "ja"]


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS youtube_channels (
            channel_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            url TEXT,
            handle TEXT,
            language TEXT,
            tags TEXT,
            enabled INTEGER DEFAULT 1,
            resolved_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS youtube_videos (
            video_id TEXT PRIMARY KEY,
            channel_id TEXT NOT NULL,
            channel_name TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            published_at TIMESTAMP,
            crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            analysis_status TEXT DEFAULT 'pending',
            transcript_status TEXT DEFAULT 'not_started',
            game_name TEXT,
            verdict TEXT,
            summary_short TEXT,
            summary_long TEXT,
            raw_analysis_json TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS youtube_transcripts (
            video_id TEXT PRIMARY KEY,
            language TEXT NOT NULL,
            source TEXT NOT NULL,
            text TEXT NOT NULL,
            segments_json TEXT,
            char_count INTEGER DEFAULT 0,
            fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            error TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_youtube_videos_channel ON youtube_videos(channel_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_youtube_videos_published ON youtube_videos(published_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_youtube_videos_status ON youtube_videos(analysis_status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_youtube_transcripts_language ON youtube_transcripts(language)")
    conn.commit()
    return conn


def emit(on_event, event_type: str, **payload):
    if on_event:
        on_event({"type": event_type, **payload})


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def request_text(url: str, timeout: int = 20) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def normalize_channel_url(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("@"):
        return f"https://www.youtube.com/{value}"
    if not value.startswith("http"):
        return f"https://www.youtube.com/{value.lstrip('/')}"
    return value


def handle_from_url(url: str) -> str:
    path = urlparse(url or "").path.strip("/")
    for part in path.split("/"):
        if part.startswith("@"):
            return part
    return ""


def fallback_channel_id(name: str, url: str) -> str:
    raw = f"{name}|{url}"
    return "unresolved_" + hashlib.md5(raw.encode("utf-8")).hexdigest()


def resolve_channel_id(url: str) -> str | None:
    url = normalize_channel_url(url)
    if not url:
        return None
    match = re.search(r"/channel/(UC[0-9A-Za-z_-]+)", url)
    if match:
        return match.group(1)

    html = request_text(url)
    patterns = [
        r'"channelId":"(UC[0-9A-Za-z_-]+)"',
        r'"externalId":"(UC[0-9A-Za-z_-]+)"',
        r'<meta itemprop="channelId" content="(UC[0-9A-Za-z_-]+)"',
        r'https://www\.youtube\.com/channel/(UC[0-9A-Za-z_-]+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, html)
        if match:
            return match.group(1)
    return None


def upsert_channel(conn, channel: dict) -> bool:
    existing = conn.execute(
        "SELECT channel_id FROM youtube_channels WHERE channel_id = ?",
        (channel["channel_id"],),
    ).fetchone()
    if existing:
        conn.execute("""
            UPDATE youtube_channels
            SET name = ?, url = ?, handle = ?, language = COALESCE(?, language),
                tags = COALESCE(?, tags), enabled = ?, resolved_at = CURRENT_TIMESTAMP
            WHERE channel_id = ?
        """, (
            channel["name"],
            channel.get("url"),
            channel.get("handle"),
            channel.get("language"),
            channel.get("tags"),
            1 if channel.get("enabled", True) else 0,
            channel["channel_id"],
        ))
        return False

    conn.execute("""
        INSERT INTO youtube_channels (
            channel_id, name, url, handle, language, tags, enabled, resolved_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    """, (
        channel["channel_id"],
        channel["name"],
        channel.get("url"),
        channel.get("handle"),
        channel.get("language"),
        channel.get("tags"),
        1 if channel.get("enabled", True) else 0,
    ))
    return True


def import_channels_from_csv(csv_path: str, on_event=None) -> dict:
    conn = init_db()
    imported = updated = failed = 0
    failures = []

    with open(csv_path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        for row in reader:
            name = clean_text(row.get("頻道名稱") or row.get("name") or row.get("channel") or "")
            url = normalize_channel_url(row.get("連結") or row.get("url") or row.get("link") or "")
            if not name or not url:
                failed += 1
                failures.append(f"缺少頻道名稱或連結: {row}")
                continue

            emit(on_event, "resolve_start", name=name, url=url)
            try:
                channel_id = resolve_channel_id(url)
            except Exception as exc:
                channel_id = None
                failures.append(f"{name}: 無法解析 channel_id ({exc})")

            if not channel_id:
                channel_id = fallback_channel_id(name, url)
                failed += 1

            channel = {
                "channel_id": channel_id,
                "name": name,
                "url": url,
                "handle": handle_from_url(url),
                "language": row.get("language") or row.get("語言") or "",
                "tags": row.get("tags") or row.get("標籤") or "",
                "enabled": True,
            }
            if upsert_channel(conn, channel):
                imported += 1
            else:
                updated += 1

    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM youtube_channels").fetchone()[0]
    conn.close()
    return {
        "imported": imported,
        "updated": updated,
        "failed": failed,
        "failures": failures,
        "total_channels": total,
    }


def youtube_feed_url(channel_id: str) -> str:
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"


def parse_entry_date(entry):
    for field in ["published_parsed", "updated_parsed"]:
        value = getattr(entry, field, None)
        if value:
            try:
                return datetime(*value[:6])
            except (TypeError, ValueError):
                continue
    return None


def video_id_from_entry(entry) -> str:
    raw = entry.get("yt_videoid") or entry.get("id") or entry.get("link") or entry.get("title", "")
    match = re.search(r"video:([0-9A-Za-z_-]+)$", raw)
    if match:
        return match.group(1)
    match = re.search(r"[?&]v=([0-9A-Za-z_-]+)", entry.get("link", ""))
    if match:
        return match.group(1)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def should_skip_title(title: str, exclude_keywords=None) -> bool:
    keywords = exclude_keywords or EXCLUDE_TITLE_KEYWORDS
    return any(keyword in title for keyword in keywords)


def upsert_video(conn, channel, entry) -> bool:
    video_id = video_id_from_entry(entry)
    existing = conn.execute(
        "SELECT video_id FROM youtube_videos WHERE video_id = ?",
        (video_id,),
    ).fetchone()
    if existing:
        return False

    conn.execute("""
        INSERT INTO youtube_videos (
            video_id, channel_id, channel_name, title, url, published_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        video_id,
        channel["channel_id"],
        channel["name"],
        clean_text(entry.get("title", "")),
        entry.get("link", f"https://www.youtube.com/watch?v={video_id}"),
        parse_entry_date(entry),
    ))
    return True


def load_transcript_api():
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        return YouTubeTranscriptApi
    except ImportError as exc:
        raise RuntimeError(
            "youtube-transcript-api is not installed. Run: pip install -r requirements.txt"
        ) from exc


def list_transcripts(video_id: str):
    api_cls = load_transcript_api()
    try:
        api = api_cls()
        return api.list(video_id)
    except TypeError:
        return api_cls.list_transcripts(video_id)
    except AttributeError:
        return api_cls.list_transcripts(video_id)


def pick_transcript(transcript_list, preferred_languages=None):
    languages = preferred_languages or DEFAULT_TRANSCRIPT_LANGUAGES
    for language in languages:
        try:
            return transcript_list.find_transcript([language])
        except Exception:
            pass
        try:
            return transcript_list.find_generated_transcript([language])
        except Exception:
            pass

    for transcript in transcript_list:
        return transcript
    raise RuntimeError("No transcript is available")


def fetch_segments(transcript):
    fetched = transcript.fetch()
    segments = []
    for item in fetched:
        if isinstance(item, dict):
            text = clean_text(item.get("text", ""))
            start = item.get("start")
            duration = item.get("duration")
        else:
            text = clean_text(getattr(item, "text", ""))
            start = getattr(item, "start", None)
            duration = getattr(item, "duration", None)
        if text:
            segments.append({"start": start, "duration": duration, "text": text})
    return segments


def transcript_text(segments: list[dict]) -> str:
    return "\n".join(segment["text"] for segment in segments if segment.get("text")).strip()


def save_transcript_file(video_id: str, text: str) -> Path:
    path = TRANSCRIPT_DIR / f"{video_id}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def store_transcript(conn, video_id: str, language: str, source: str, text: str, segments: list[dict]):
    conn.execute("""
        INSERT INTO youtube_transcripts (
            video_id, language, source, text, segments_json, char_count, fetched_at, error
        )
        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, NULL)
        ON CONFLICT(video_id) DO UPDATE SET
            language = excluded.language,
            source = excluded.source,
            text = excluded.text,
            segments_json = excluded.segments_json,
            char_count = excluded.char_count,
            fetched_at = CURRENT_TIMESTAMP,
            error = NULL
    """, (
        video_id,
        language,
        source,
        text,
        json.dumps(segments, ensure_ascii=False),
        len(text),
    ))
    conn.execute(
        "UPDATE youtube_videos SET transcript_status = ? WHERE video_id = ?",
        ("ready", video_id),
    )
    save_transcript_file(video_id, text)


def mark_transcript_failed(conn, video_id: str, error: str):
    conn.execute("""
        INSERT INTO youtube_transcripts (
            video_id, language, source, text, segments_json, char_count, fetched_at, error
        )
        VALUES (?, '', 'none', '', '[]', 0, CURRENT_TIMESTAMP, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            fetched_at = CURRENT_TIMESTAMP,
            error = excluded.error
    """, (video_id, error[:1000]))
    conn.execute(
        "UPDATE youtube_videos SET transcript_status = ? WHERE video_id = ?",
        ("failed", video_id),
    )


def fetch_transcript_for_video(conn, video, preferred_languages=None) -> dict:
    result = {
        "video_id": video["video_id"],
        "title": video["title"],
        "channel": video["channel_name"],
        "language": None,
        "char_count": 0,
        "status": "failed",
        "error": None,
    }
    try:
        transcript = pick_transcript(list_transcripts(video["video_id"]), preferred_languages)
        segments = fetch_segments(transcript)
        text = transcript_text(segments)
        if not text:
            raise RuntimeError("Transcript is empty")
        language = getattr(transcript, "language_code", "") or ""
        source = "youtube_caption_generated" if getattr(transcript, "is_generated", False) else "youtube_caption"
        store_transcript(conn, video["video_id"], language, source, text, segments)
        result.update({
            "language": language,
            "char_count": len(text),
            "status": "ready",
            "error": None,
        })
    except Exception as exc:
        error = str(exc) or exc.__class__.__name__
        mark_transcript_failed(conn, video["video_id"], error)
        result["error"] = error
    conn.commit()
    return result


def fetch_missing_transcripts(
    days: int = DEFAULT_RECENT_DAYS,
    limit: int = 10,
    preferred_languages=None,
    retry_failed: bool = False,
    on_event=None,
) -> dict:
    conn = init_db()
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    statuses = ["not_started"]
    if retry_failed:
        statuses.append("failed")

    query = f"""
        SELECT *
        FROM youtube_videos
        WHERE transcript_status IN ({','.join('?' * len(statuses))})
          AND date(COALESCE(published_at, crawled_at)) >= ?
        ORDER BY datetime(COALESCE(published_at, crawled_at)) DESC
        LIMIT ?
    """
    videos = conn.execute(query, [*statuses, cutoff, limit]).fetchall()
    results = []
    emit(on_event, "transcript_start", total_videos=len(videos), days=days, limit=limit)

    for index, video in enumerate(videos, start=1):
        emit(
            on_event,
            "transcript_video_start",
            current=index,
            total=len(videos),
            video_id=video["video_id"],
            title=video["title"],
        )
        result = fetch_transcript_for_video(conn, video, preferred_languages)
        results.append(result)
        emit(
            on_event,
            "transcript_video_done",
            current=index,
            total=len(videos),
            result=result,
        )

    conn.close()
    summary = {
        "total": len(videos),
        "ready": sum(1 for item in results if item["status"] == "ready"),
        "failed": sum(1 for item in results if item["status"] == "failed"),
        "results": results,
    }
    emit(on_event, "transcript_done", summary=summary)
    return summary


def crawl_youtube_channels(days: int = DEFAULT_RECENT_DAYS, on_event=None) -> dict:
    conn = init_db()
    channels = conn.execute("""
        SELECT *
        FROM youtube_channels
        WHERE enabled = 1
          AND channel_id NOT LIKE 'unresolved_%'
        ORDER BY name
    """).fetchall()
    cutoff = datetime.now() - timedelta(days=days)
    results = []
    total_new = total_duplicate = total_skipped = 0

    emit(on_event, "start", total_channels=len(channels), days=days)
    for index, channel in enumerate(channels, start=1):
        result = {
            "channel": channel["name"],
            "new_count": 0,
            "duplicate_count": 0,
            "skipped_count": 0,
            "fetched_count": 0,
            "error": None,
        }
        emit(on_event, "channel_start", current=index, total=len(channels), channel=channel["name"])
        try:
            feed = feedparser.parse(youtube_feed_url(channel["channel_id"]))
        except Exception as exc:
            result["error"] = str(exc)
            results.append(result)
            continue

        if getattr(feed, "bozo", False) and getattr(feed, "bozo_exception", None) and not feed.entries:
            result["error"] = str(feed.bozo_exception)
            results.append(result)
            continue

        for entry in feed.entries:
            result["fetched_count"] += 1
            published = parse_entry_date(entry) or datetime.now()
            title = clean_text(entry.get("title", ""))
            if published < cutoff or should_skip_title(title):
                result["skipped_count"] += 1
                continue
            if upsert_video(conn, channel, entry):
                result["new_count"] += 1
            else:
                result["duplicate_count"] += 1

        conn.commit()
        total_new += result["new_count"]
        total_duplicate += result["duplicate_count"]
        total_skipped += result["skipped_count"]
        results.append(result)
        emit(on_event, "channel_done", current=index, total=len(channels), result=result)

    total_videos = conn.execute("SELECT COUNT(*) FROM youtube_videos").fetchone()[0]
    conn.close()
    summary = {
        "total_new": total_new,
        "total_duplicate": total_duplicate,
        "total_skipped": total_skipped,
        "total_videos": total_videos,
        "results": results,
    }
    emit(on_event, "done", summary=summary)
    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Import YouTube channels and crawl RSS videos.")
    parser.add_argument("--import-csv", dest="csv_path")
    parser.add_argument("--crawl", action="store_true")
    parser.add_argument("--fetch-transcripts", action="store_true")
    parser.add_argument("--days", type=int, default=DEFAULT_RECENT_DAYS)
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()

    if args.csv_path:
        print(json.dumps(import_channels_from_csv(args.csv_path), ensure_ascii=True, indent=2))
    if args.crawl:
        print(json.dumps(crawl_youtube_channels(days=args.days), ensure_ascii=True, indent=2))
    if args.fetch_transcripts:
        print(json.dumps(
            fetch_missing_transcripts(days=args.days, limit=args.limit),
            ensure_ascii=True,
            indent=2,
        ))
