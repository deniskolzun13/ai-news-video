"""Парсер RSS-лент."""

import logging
from datetime import datetime, timezone

import feedparser

logger = logging.getLogger("ai_news")

_USER_AGENT = "AI-News-Video-Generator/1.0 (local pipeline, RSS reader)"

_STRUCTURED_KEYS = ("published_parsed", "updated_parsed", "created_parsed")


def _to_iso(struct_time) -> str:
    if not struct_time:
        return ""
    try:
        dt = datetime.fromtimestamp(
            int(__import__("calendar").timegm(struct_time)),
            tz=timezone.utc,
        )
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OverflowError):
        return ""


def _clean_text(text: str) -> str:
    if not text:
        return ""
    import re

    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&amp;", "&").replace("&nbsp;", " ")
    return " ".join(text.split())


def fetch_rss(url: str, limit: int = 20):
    """Возвращает список dict: title, link, description, published_at."""
    parsed = feedparser.parse(url, agent=_USER_AGENT)
    if parsed.get("bozo") and not parsed.entries:
        logger.warning("Ошибка парсинга RSS %s: %s", url, parsed.get("bozo_exception"))
        return []
    items = []
    for entry in parsed.entries[:limit]:
        published_at = ""
        for key in _STRUCTURED_KEYS:
            value = entry.get(key)
            if value:
                published_at = _to_iso(value)
                break
        if not published_at and entry.get("published"):
            published_at = entry.get("published")
        items.append(
            {
                "title": _clean_text(entry.get("title") or "").strip(),
                "link": (entry.get("link") or "").strip(),
                "description": _clean_text(
                    entry.get("summary") or entry.get("description") or ""
                ).strip(),
                "published_at": published_at,
            }
        )
    return [item for item in items if item["title"] or item["link"]]