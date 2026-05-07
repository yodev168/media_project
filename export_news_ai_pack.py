"""
Export RSS news into a two-sheet AI analysis workbook.

Sheets:
- 篩選主表: topic-level table for GPT/Claude analysis and editorial decisions.
- 素材明細表: source/article-level table for fact checking and source tracing.
"""
import argparse
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from news_triage import append_triage_columns


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "news.db"
ILLEGAL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def clean(value):
    if value is None:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(value))
    text = re.sub(r"\s+", " ", text).strip()
    return ILLEGAL_CHARS.sub("", text)


def status_label(row):
    if row["picked"]:
        return "已選"
    if row["skipped"]:
        return "已略過"
    return "待審"


def date_part(value):
    match = re.search(r"\d{4}-\d{2}-\d{2}", str(value or ""))
    return match.group(0) if match else ""


def load_topic_rows(conn, days):
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    return conn.execute(
        """
        SELECT *
        FROM news n
        WHERE COALESCE(n.canonical_id, n.id) = n.id
          AND date(COALESCE(n.published, n.crawled_at)) >= ?
        ORDER BY COALESCE(n.hotness_score, 1) DESC,
                 datetime(COALESCE(n.published, n.crawled_at)) DESC
        """,
        (cutoff,),
    ).fetchall()


def load_topic_articles(conn, topic_id):
    return conn.execute(
        """
        SELECT id, source, lang, title, summary, url, published, crawled_at, picked, skipped, note
        FROM news
        WHERE COALESCE(topic_id, id) = ?
        ORDER BY datetime(COALESCE(published, crawled_at)) DESC
        """,
        (topic_id,),
    ).fetchall()


def build_tables(days):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = load_topic_rows(conn, days)

    screening_headers = [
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
        "新聞日期",
        "代表標題_原文",
        "代表摘要_原文",
        "全部原始摘要",
        "來源連結",
        "狀態",
        "人工備註",
        "熱度分數",
    ]
    detail_headers = [
        "topic_id",
        "article_id",
        "來源",
        "語言",
        "發布時間",
        "新聞日期",
        "爬取時間",
        "標題_原文",
        "摘要_原文",
        "連結",
        "主題來源數",
        "主題來源",
        "主題狀態",
        "主題備註",
    ]

    screening_rows = []
    detail_rows = []
    seen_topics = set()

    for row in rows:
        topic_id = row["topic_id"] or row["id"]
        if topic_id in seen_topics:
            continue
        seen_topics.add(topic_id)

        articles = load_topic_articles(conn, topic_id) or [row]
        sources = sorted({clean(article["source"]) for article in articles if clean(article["source"])})
        langs = sorted({clean(article["lang"]) for article in articles if clean(article["lang"])})
        urls = "\n".join(clean(article["url"]) for article in articles if clean(article["url"]))
        all_summaries = "\n\n".join(
            f"[{clean(article['source'])}] {clean(article['summary'])}"
            for article in articles
            if clean(article["summary"])
        )
        topic_status = status_label(row)
        topic_note = clean(row["note"])
        topic_time = clean(row["published"] or row["crawled_at"])

        screening_rows.append(
            [
                topic_id,
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                len(sources),
                ", ".join(sources),
                ", ".join(langs),
                topic_time,
                date_part(topic_time),
                clean(row["title"]),
                clean(row["summary"]),
                all_summaries,
                urls,
                topic_status,
                topic_note,
                row["hotness_score"] or 1,
            ]
        )

        for article in articles:
            detail_rows.append(
                [
                    topic_id,
                    clean(article["id"]),
                    clean(article["source"]),
                    clean(article["lang"]),
                    clean(article["published"]),
                    date_part(article["published"] or article["crawled_at"]),
                    clean(article["crawled_at"]),
                    clean(article["title"]),
                    clean(article["summary"]),
                    clean(article["url"]),
                    len(sources),
                    ", ".join(sources),
                    topic_status,
                    topic_note,
                ]
            )

    conn.close()
    screening_headers, screening_rows = append_triage_columns(screening_headers, screening_rows)
    return screening_headers, screening_rows, detail_headers, detail_rows


def style_sheet(ws, headers):
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    for col_idx, header in enumerate(headers, start=1):
        letter = get_column_letter(col_idx)
        if header in {"全部原始摘要", "來源連結", "摘要_原文", "代表摘要_原文"}:
            ws.column_dimensions[letter].width = 48
        elif header in {"代表標題_原文", "標題_原文", "主題標題_繁中"}:
            ws.column_dimensions[letter].width = 36
        else:
            ws.column_dimensions[letter].width = min(max(len(str(header)) + 4, 12), 24)

    for row_cells in ws.iter_rows(min_row=2):
        for cell in row_cells:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def export_workbook(days, output_path=None):
    screening_headers, screening_rows, detail_headers, detail_rows = build_tables(days)
    output_path = Path(output_path or BASE_DIR / f"news_ai_pack_google_{datetime.now():%Y-%m-%d}.xlsx")

    wb = Workbook()
    ws_screening = wb.active
    ws_screening.title = "篩選主表"
    ws_detail = wb.create_sheet("素材明細表")

    for ws, headers, rows in (
        (ws_screening, screening_headers, screening_rows),
        (ws_detail, detail_headers, detail_rows),
    ):
        ws.append(headers)
        for row in rows:
            ws.append(row)
        style_sheet(ws, headers)

    wb.save(output_path)
    return output_path, len(screening_rows), len(detail_rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    output_path, topic_count, detail_count = export_workbook(args.days, args.output or None)
    print(output_path)
    print(f"topics={topic_count} details={detail_count}")


if __name__ == "__main__":
    main()
