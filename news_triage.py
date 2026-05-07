"""Fast local triage for daily game-news topics.

This module is intentionally API-free. It gives every topic a rough editorial
priority so only the strongest candidates need deeper Codex review.
"""
import json
import re
from difflib import SequenceMatcher
from pathlib import Path


TRIAGE_COLUMNS = [
    "快篩分數",
    "快篩級別",
    "快篩原因",
    "快篩標籤",
    "降權原因",
    "建議精修",
]

REFINEMENT_LIMIT = 30
RULES_PATH = Path(__file__).with_name("triage_rules.json")

BIG_IP_PATTERNS = [
    ("GTA", r"\bgta\b|grand theft auto"),
    ("Nintendo", r"nintendo|switch|mario|zelda|pokemon|pokémon|任天堂|瑪利歐|薩爾達|寶可夢|ポケモン"),
    ("Xbox", r"\bxbox\b|game pass|halo|forza|microsoft|極限競速"),
    ("PlayStation", r"playstation|\bps5\b|\bps4\b|sony|saros|marathon"),
    ("Steam", r"\bsteam\b|valve|steam controller"),
    ("Capcom", r"capcom|resident evil|monster hunter|street fighter|惡靈古堡|魔物獵人|快打旋風"),
    ("Bandai Namco", r"bandai namco|tekken|elden ring|鐵拳"),
    ("Square Enix", r"square enix|final fantasy|dragon quest|ff14|ffxiv"),
    ("Sega/Atlus", r"\bsega\b|atlus|persona|sonic|女神異聞錄"),
    ("Ubisoft", r"ubisoft|assassin'?s creed|刺客教條"),
    ("EA", r"\bea\b|battlefield|戰地風雲"),
    ("Epic", r"epic games|fortnite"),
    ("Remedy", r"remedy|control|alan wake|fbc"),
    ("Bungie", r"bungie|destiny|marathon"),
    ("Gearbox", r"gearbox|borderlands"),
    ("Tomb Raider", r"tomb raider|lara croft"),
    ("Warhammer", r"warhammer|space marine"),
    ("Hololive", r"hololive|holo indie|cover"),
]

MAJOR_ISSUE_PATTERNS = [
    ("AI", r"\bai\b|artificial intelligence|generated|copilot|dlss|no-ai|人工智慧|生成式|假消息"),
    ("裁員", r"layoff|laid off|job cuts|裁員|解雇"),
    ("價格", r"price|pricing|\$80|expensive|cost|budget|漲價|價格|成本|預算"),
    ("延期", r"delay|delayed|延期|跳票"),
    ("平台政策", r"copyright|infringement|blocked|policy|lawsuit|union|strike|審核|版權|侵權|工會|訴訟"),
    ("傳聞/爆料", r"rumou?r|leak|leaker|datamine|report says|據傳|爆料|傳聞|資料挖掘"),
    ("爭議", r"controversy|backlash|misinformation|culture war|反彈|爭議|炎上"),
]

OFFICIAL_INFO_RE = re.compile(
    r"announc|reveals?|release date|launch|trailer|showcase|goes gold|"
    r"season|dlc|patch|update|roadmap|players?|sales?|sold|"
    r"發表|公開|上市|發售|預告|賽季|更新|銷量|玩家數|母片|預載",
    re.I,
)

GUIDE_RE = re.compile(
    r"\b(how to|guide|walkthrough|where to find|all .* locations|all .* codes|"
    r"codes for|achievements?|tier list|builds?|locations?)\b|攻略|兌換碼|序號|成就|位置|全收集",
    re.I,
)

DEAL_RE = re.compile(
    r"\b(deal|discount|sale|bundle|pre-?order|available for purchase|buy now|merch|perfume|goods?)\b|"
    r"商品|周邊|販售|購買|代購|折扣|優惠|同捆|香水|限定商品|開放海外購買",
    re.I,
)

HARDWARE_RE = re.compile(
    r"headset|keyboard|mouse|monitor|earbuds|inzone|耳機|鍵盤|滑鼠|螢幕|電競周邊|電競耳機",
    re.I,
)

LOW_VALUE_EVENT_RE = re.compile(
    r"exhibition|offline event|collab cafe|pop-up|中華街|實體解謎|展覽|展場|期間限定|線下活動",
    re.I,
)

TAIWAN_RE = re.compile(r"台灣|臺灣|taiwan|高椰菜|巴哈姆特|4gamers", re.I)

SCORE_WEIGHTS = {
    "big_ip": 18,
    "major_issue": 18,
    "official_info": 10,
    "taiwan_relevance": 12,
    "taiwan_single_source_exception": 8,
    "numeric_topic": 8,
    "single_source_penalty": -8,
    "foreign_important_single_source_penalty": -4,
    "foreign_multi_source_bonus": 6,
    "foreign_plus_zh_bonus": 8,
    "guide_penalty": -35,
    "deal_penalty": -32,
    "hardware_penalty": -22,
    "low_value_event_penalty": -22,
}

LANGUAGE_WEIGHTS = {
    "en": 8,
    "ja": 8,
    "ko": 5,
    "zh-tw": 4,
    "zh": 3,
    "zh-cn": 2,
}
FOREIGN_LANGUAGES = {"en", "ja", "ko"}


def _compile_pattern(value):
    return re.compile(str(value or r"$^"), re.I)


def _load_rule_config():
    if not RULES_PATH.exists():
        return
    try:
        config = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return

    global BIG_IP_PATTERNS, MAJOR_ISSUE_PATTERNS
    global OFFICIAL_INFO_RE, GUIDE_RE, DEAL_RE, HARDWARE_RE, LOW_VALUE_EVENT_RE, TAIWAN_RE
    global SCORE_WEIGHTS, LANGUAGE_WEIGHTS, FOREIGN_LANGUAGES

    if config.get("big_ip_patterns"):
        BIG_IP_PATTERNS = [
            (item["label"], item["pattern"])
            for item in config["big_ip_patterns"]
            if item.get("label") and item.get("pattern")
        ]
    if config.get("major_issue_patterns"):
        MAJOR_ISSUE_PATTERNS = [
            (item["label"], item["pattern"])
            for item in config["major_issue_patterns"]
            if item.get("label") and item.get("pattern")
        ]

    if config.get("official_info_pattern"):
        OFFICIAL_INFO_RE = _compile_pattern(config["official_info_pattern"])
    if config.get("guide_pattern"):
        GUIDE_RE = _compile_pattern(config["guide_pattern"])
    if config.get("deal_pattern"):
        DEAL_RE = _compile_pattern(config["deal_pattern"])
    if config.get("hardware_pattern"):
        HARDWARE_RE = _compile_pattern(config["hardware_pattern"])
    if config.get("low_value_event_pattern"):
        LOW_VALUE_EVENT_RE = _compile_pattern(config["low_value_event_pattern"])
    if config.get("taiwan_pattern"):
        TAIWAN_RE = _compile_pattern(config["taiwan_pattern"])

    SCORE_WEIGHTS.update(config.get("score_weights") or {})
    LANGUAGE_WEIGHTS.update(config.get("language_weights") or {})
    if config.get("foreign_languages"):
        FOREIGN_LANGUAGES = set(config["foreign_languages"])


_load_rule_config()

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-']{2,}|[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]{2,}", re.I)
STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "into", "your", "game",
    "games", "gaming", "new", "news", "video", "trailer", "update", "updates",
    "announced", "release", "launch", "available", "official", "review", "guide",
}


def _get(record, *names, default=""):
    for name in names:
        value = record.get(name) if isinstance(record, dict) else None
        if value not in (None, ""):
            return value
    return default


def _as_int(value, default=0):
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def _normalize_lang(value):
    text = str(value or "").strip().lower()
    aliases = {
        "jp": "ja",
        "kr": "ko",
        "cn": "zh-cn",
        "tw": "zh-tw",
        "zh_hant": "zh-tw",
        "zh-hant": "zh-tw",
        "zh_hans": "zh-cn",
        "zh-hans": "zh-cn",
    }
    return aliases.get(text, text)


def _languages(record):
    raw = str(_get(record, "語言", "languages", "lang"))
    parts = re.split(r"[,、/\s]+", raw.lower())
    langs = {_normalize_lang(part) for part in parts if part}
    return {lang for lang in langs if lang}


def _text(record):
    parts = [
        _get(record, "主題標題_繁中", "topic_title_zh"),
        _get(record, "代表標題_原文", "representative_title", "title"),
        _get(record, "摘要_繁中", "summary_zh"),
        _get(record, "代表摘要_原文", "representative_summary", "summary"),
        _get(record, "全部原始摘要", "original_summaries"),
        _get(record, "來源", "sources", "source"),
        _get(record, "語言", "languages", "lang"),
    ]
    return " ".join(str(part or "") for part in parts)


def _title(record):
    return str(_get(record, "主題標題_繁中", "topic_title_zh", "代表標題_原文", "representative_title", "title"))


def _tokens(text):
    tokens = {token.lower().strip("-'") for token in TOKEN_RE.findall(str(text or ""))}
    return {token for token in tokens if token and token not in STOPWORDS and len(token) >= 2}


def _similarity(left, right):
    left = str(left or "").lower()
    right = str(right or "").lower()
    if not left or not right:
        return 0.0
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    overlap = len(left_tokens & right_tokens)
    union = len(left_tokens | right_tokens) or 1
    return max(SequenceMatcher(None, left, right).ratio(), overlap / union)


def _matched_patterns(text, patterns):
    matches = []
    for label, pattern in patterns:
        if re.search(pattern, text, re.I):
            matches.append(label)
    return matches


def _score_source_count(source_count):
    if source_count >= 8:
        return 36, "多來源高熱度"
    if source_count >= 5:
        return 28, "多來源"
    if source_count >= 3:
        return 20, "三個以上來源"
    if source_count == 2:
        return 12, "雙來源"
    return 0, ""


def _base_result(record, index):
    text = _text(record)
    text_lower = text.lower()
    source_count = _as_int(_get(record, "來源數", "source_count", "topic_source_count"), 1)
    langs = _languages(record)
    foreign_langs = langs & FOREIGN_LANGUAGES
    zh_langs = {lang for lang in langs if lang.startswith("zh")}

    score = 0
    reasons = []
    tags = []
    downranks = []
    hard_skip = False

    source_score, source_reason = _score_source_count(source_count)
    score += source_score
    if source_reason:
        reasons.append(source_reason)

    big_matches = _matched_patterns(text_lower, BIG_IP_PATTERNS)
    if big_matches:
        score += SCORE_WEIGHTS["big_ip"]
        tags.extend(big_matches[:3])
        reasons.append("大 IP/平台")

    issue_matches = _matched_patterns(text_lower, MAJOR_ISSUE_PATTERNS)
    if issue_matches:
        score += SCORE_WEIGHTS["major_issue"]
        tags.extend(issue_matches[:3])
        reasons.append("具社群爭議/產業議題")

    has_official_info = bool(OFFICIAL_INFO_RE.search(text))
    if has_official_info:
        score += SCORE_WEIGHTS["official_info"]
        tags.append("官方/時程資訊")
        reasons.append("有明確新聞節點")

    language_score = max([LANGUAGE_WEIGHTS.get(lang, 0) for lang in langs] or [0])
    if language_score:
        score += language_score
    if foreign_langs:
        tags.append("外文首發雷達")
        reasons.append("外文來源較早")
        if source_count >= 2:
            score += SCORE_WEIGHTS["foreign_multi_source_bonus"]
            tags.append("外文多來源")
            reasons.append("外文多來源熱度")
        if zh_langs:
            score += SCORE_WEIGHTS["foreign_plus_zh_bonus"]
            tags.append("外文+繁中接力")
            reasons.append("外文先熱且已有繁中接力")

    has_taiwan_relevance = bool(TAIWAN_RE.search(text) or "zh-tw" in text_lower)
    if has_taiwan_relevance:
        score += SCORE_WEIGHTS["taiwan_relevance"]
        tags.append("台灣/繁中高關聯")
        reasons.append("本地受眾關聯高")
        if source_count == 1 and has_official_info:
            score += SCORE_WEIGHTS["taiwan_single_source_exception"]
            reasons.append("台灣題單一來源例外")

    if re.search(r"million|record|players?|sold|budget|營收|銷量|玩家數|突破|紀錄", text_lower, re.I):
        score += SCORE_WEIGHTS["numeric_topic"]
        tags.append("數字話題")

    if source_count == 1:
        is_important_foreign = bool(foreign_langs and (big_matches or issue_matches or has_official_info))
        if is_important_foreign:
            score += SCORE_WEIGHTS["foreign_important_single_source_penalty"]
            downranks.append("單一來源，但外文重要題降權減半")
        else:
            score += SCORE_WEIGHTS["single_source_penalty"]
            downranks.append("單一來源")

    if GUIDE_RE.search(text):
        score += SCORE_WEIGHTS["guide_penalty"]
        downranks.append("攻略/兌換碼/搜尋流量")
        hard_skip = True

    if DEAL_RE.search(text):
        score += SCORE_WEIGHTS["deal_penalty"]
        downranks.append("導購/商品/折扣")
        hard_skip = True

    is_open_hardware = re.search(r"steam controller|valve", text_lower) and re.search(r"\bcad\b|改造|設計配件", text_lower)
    if HARDWARE_RE.search(text) and not is_open_hardware:
        score += SCORE_WEIGHTS["hardware_penalty"]
        downranks.append("硬體商品")
        hard_skip = True

    if LOW_VALUE_EVENT_RE.search(text) and "evo" not in text_lower:
        score += SCORE_WEIGHTS["low_value_event_penalty"]
        downranks.append("低關聯線下活動/展覽")
        hard_skip = True

    title = _title(record)
    return {
        "index": index,
        "record": record,
        "score": score,
        "base_score": score,
        "reasons": reasons,
        "tags": tags,
        "downranks": downranks,
        "hard_skip": hard_skip,
        "duplicate": False,
        "source_count": source_count,
        "title": title,
        "text": text,
        "tokens": _tokens(text),
        "title_tokens": _tokens(title),
    }


def _dedupe_results(results):
    kept = []
    for result in sorted(results, key=lambda item: item["base_score"], reverse=True):
        duplicate_of = None
        result_tokens = result["title_tokens"]
        for candidate in kept:
            overlap = len(result_tokens & candidate["title_tokens"])
            if overlap < 2:
                continue
            same_big_tag = bool(set(result["tags"]) & set(candidate["tags"]) & {label for label, _ in BIG_IP_PATTERNS})
            if overlap >= 4 and _similarity(result["title"], candidate["title"]) >= 0.55:
                duplicate_of = candidate
                break
            if same_big_tag and overlap >= 2 and _similarity(result["title"], candidate["title"]) >= 0.55:
                duplicate_of = candidate
                break
        if duplicate_of:
            result["score"] -= 30
            result["downranks"].append(f"疑似重複，建議合併到「{duplicate_of['title'][:36]}」")
            result["hard_skip"] = True
            result["duplicate"] = True
        else:
            kept.append(result)


def _level_for(result):
    if result.get("duplicate"):
        return "Skip"
    if result["hard_skip"] and result["score"] < 45:
        return "Skip"
    if result["score"] >= 58:
        return "P0 必看"
    if result["score"] >= 36:
        return "P1 候選"
    if result["score"] >= 18:
        return "P2 備用"
    return "Skip"


def _can_refine(result):
    if result["level"] == "Skip":
        return False
    if result["source_count"] > 1:
        return True
    exception_tags = {
        "台灣/繁中高關聯",
        "官方/時程資訊",
        "平台政策",
        "AI",
        "裁員",
        "爭議",
        "外文首發雷達",
        "外文多來源",
        "外文+繁中接力",
    }
    return bool(set(result["tags"]) & exception_tags) and result["score"] >= 30


def triage_records(records, refinement_limit=REFINEMENT_LIMIT):
    """Return triage dicts in the same order as records."""
    _load_rule_config()
    results = [_base_result(record, index) for index, record in enumerate(records)]
    _dedupe_results(results)

    for result in results:
        result["level"] = _level_for(result)

    candidates = [
        result for result in results
        if _can_refine(result)
    ]
    candidates.sort(key=lambda item: (item["score"], item["source_count"]), reverse=True)
    refine_indexes = {result["index"] for result in candidates[:refinement_limit]}

    ordered = sorted(results, key=lambda item: item["index"])
    output = []
    for result in ordered:
        tags = []
        for tag in result["tags"]:
            if tag and tag not in tags:
                tags.append(tag)
        reasons = []
        for reason in result["reasons"]:
            if reason and reason not in reasons:
                reasons.append(reason)
        downranks = []
        for reason in result["downranks"]:
            if reason and reason not in downranks:
                downranks.append(reason)

        output.append({
            "快篩分數": max(0, int(round(result["score"]))),
            "快篩級別": result["level"],
            "快篩原因": "、".join(reasons[:4]),
            "快篩標籤": "、".join(tags[:6]),
            "降權原因": "、".join(downranks[:4]),
            "建議精修": "TRUE" if result["index"] in refine_indexes else "FALSE",
        })
    return output


def append_triage_columns(headers, rows, refinement_limit=REFINEMENT_LIMIT):
    """Append or update triage columns for a table represented by headers/rows."""
    headers = list(headers)
    records = []
    for row in rows:
        records.append({header: row[index] if index < len(row) else "" for index, header in enumerate(headers)})

    triage_rows = triage_records(records, refinement_limit=refinement_limit)
    for column in TRIAGE_COLUMNS:
        if column not in headers:
            headers.append(column)

    new_rows = []
    for row, triage in zip(rows, triage_rows):
        row_values = list(row)
        if len(row_values) < len(headers):
            row_values.extend([""] * (len(headers) - len(row_values)))
        for column, value in triage.items():
            row_values[headers.index(column)] = value
        new_rows.append(row_values)
    return headers, new_rows
