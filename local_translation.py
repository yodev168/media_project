"""Local-only translation helpers for quick news triage.

The translator is optional and API-free. When Argos Translate or a language
model is not installed, callers still receive stable columns and status text.
"""
import hashlib
import importlib.util
import re
import sqlite3
from datetime import datetime

import pandas as pd


LOCAL_TRANSLATION_COLUMNS = [
    "本機翻譯標題",
    "本機翻譯摘要",
    "原文語言",
    "翻譯狀態",
    "翻譯模型",
    "翻譯時間",
]

TARGET_LANG = "zh"
TARGET_LABEL = "zh-Hant"
MODEL_NAME = "argos-local"
RETRY_STATUSES = {"未安裝 Argos Translate", "缺翻譯模型", "翻譯失敗"}

LANG_ALIASES = {
    "en": "en",
    "en-us": "en",
    "en-gb": "en",
    "ja": "ja",
    "jp": "ja",
    "ko": "ko",
    "kr": "ko",
    "zh": "zh",
    "zh-tw": "zh",
    "zh-hant": "zh",
    "zh-cn": "zh",
    "zh-hans": "zh",
    "cn": "zh",
}


def ensure_translation_cache(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS local_translation_cache (
            cache_key TEXT PRIMARY KEY,
            source_lang TEXT DEFAULT '',
            target_lang TEXT DEFAULT '',
            text_kind TEXT DEFAULT '',
            source_text TEXT DEFAULT '',
            translated_text TEXT DEFAULT '',
            status TEXT DEFAULT '',
            model TEXT DEFAULT '',
            updated_at TEXT DEFAULT '',
            error TEXT DEFAULT ''
        )
        """
    )
    conn.commit()
    conn.close()


def normalize_lang(value):
    text = str(value or "").strip().lower()
    return LANG_ALIASES.get(text, text[:2] if text else "")


def is_chinese_lang(lang):
    return normalize_lang(lang) == "zh"


def clean_text(value):
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()


def cache_key(kind, source_lang, text):
    raw = f"{MODEL_NAME}|{kind}|{normalize_lang(source_lang)}|{TARGET_LABEL}|{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def to_traditional_chinese(text):
    if not text:
        return text
    importlib.invalidate_caches()
    if importlib.util.find_spec("opencc") is None:
        return text
    try:
        from opencc import OpenCC

        return OpenCC("s2t").convert(text)
    except Exception:
        return text


def argos_available():
    importlib.invalidate_caches()
    return importlib.util.find_spec("argostranslate") is not None


def translate_with_argos(text, source_lang):
    if not argos_available():
        return "", "未安裝 Argos Translate", "argostranslate package not installed"

    source_lang = normalize_lang(source_lang)
    if not source_lang:
        source_lang = "en"
    if source_lang == TARGET_LANG:
        return to_traditional_chinese(text), "原文已是中文", ""

    try:
        from argostranslate import package, translate

        installed = package.get_installed_packages()
        direct_pair = [
            pkg for pkg in installed if pkg.from_code == source_lang and pkg.to_code == TARGET_LANG
        ]
        if direct_pair:
            return to_traditional_chinese(translate.translate(text, source_lang, TARGET_LANG)), "已翻譯", ""

        via_en = (
            source_lang != "en"
            and any(pkg.from_code == source_lang and pkg.to_code == "en" for pkg in installed)
            and any(pkg.from_code == "en" and pkg.to_code == TARGET_LANG for pkg in installed)
        )
        if via_en:
            english = translate.translate(text, source_lang, "en")
            return to_traditional_chinese(translate.translate(english, "en", TARGET_LANG)), "已翻譯", ""

        return "", "缺翻譯模型", f"missing {source_lang}->{TARGET_LANG} Argos model"
    except Exception as exc:
        return "", "翻譯失敗", str(exc)


def cached_translate(conn, kind, text, source_lang):
    text = clean_text(text)
    source_lang = normalize_lang(source_lang)
    if not text:
        return "", "空白", MODEL_NAME, "", ""
    if is_chinese_lang(source_lang):
        now = datetime.now().isoformat(timespec="seconds")
        return to_traditional_chinese(text), "原文已是中文", MODEL_NAME, now, ""

    key = cache_key(kind, source_lang, text)
    cached = conn.execute(
        """
        SELECT translated_text, status, model, updated_at, error
        FROM local_translation_cache
        WHERE cache_key = ?
        """,
        (key,),
    ).fetchone()
    if cached:
        translated_text, status, model, updated_at, error = cached
        if status not in RETRY_STATUSES:
            return translated_text, status, model, updated_at, error

    translated, status, error = translate_with_argos(text, source_lang)
    if not translated and status != "空白":
        translated = text
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT OR REPLACE INTO local_translation_cache
        (cache_key, source_lang, target_lang, text_kind, source_text, translated_text, status, model, updated_at, error)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (key, source_lang, TARGET_LABEL, kind, text, translated, status, MODEL_NAME, now, error),
    )
    return translated, status, MODEL_NAME, now, error


def apply_quick_triage_translations(screening_df, db_path):
    screening_df = screening_df.copy()
    for column in LOCAL_TRANSLATION_COLUMNS:
        if column not in screening_df.columns:
            screening_df[column] = ""

    if screening_df.empty:
        return screening_df, {"translated": 0, "cached_or_original": 0, "errors": 0, "backend": "empty"}

    ensure_translation_cache(db_path)
    conn = sqlite3.connect(db_path)
    stats = {"translated": 0, "cached_or_original": 0, "errors": 0, "backend": MODEL_NAME}
    summary_mask = (
        screening_df.get("建議精修", pd.Series("", index=screening_df.index)).astype(str).str.upper().eq("TRUE")
        | screening_df.get("快篩級別", pd.Series("", index=screening_df.index)).isin(["P0 必看", "P1 候選"])
    )

    for index, row in screening_df.iterrows():
        lang = row.get("語言") or row.get("languages") or ""
        if "," in str(lang):
            lang = str(lang).split(",", 1)[0]
        lang = normalize_lang(lang)
        title = row.get("代表標題_原文") or row.get("主題標題_繁中") or ""
        summary = row.get("代表摘要_原文") or row.get("摘要_繁中") or ""

        translated_title, title_status, model, translated_at, _error = cached_translate(conn, "title", title, lang)
        screening_df.at[index, "本機翻譯標題"] = translated_title
        screening_df.at[index, "原文語言"] = lang
        screening_df.at[index, "翻譯模型"] = model
        screening_df.at[index, "翻譯時間"] = translated_at
        screening_df.at[index, "翻譯狀態"] = title_status
        if title_status == "已翻譯":
            stats["translated"] += 1
        elif title_status in {"翻譯失敗", "缺翻譯模型", "未安裝 Argos Translate"}:
            stats["errors"] += 1
        else:
            stats["cached_or_original"] += 1

        if bool(summary_mask.loc[index]):
            translated_summary, summary_status, _model, summary_at, _error = cached_translate(
                conn, "summary", summary, lang
            )
            screening_df.at[index, "本機翻譯摘要"] = translated_summary
            screening_df.at[index, "翻譯時間"] = summary_at or translated_at
            if summary_status not in {"已翻譯", "原文已是中文"} and title_status in {"已翻譯", "原文已是中文"}:
                screening_df.at[index, "翻譯狀態"] = summary_status

    conn.commit()
    conn.close()
    return screening_df, stats
