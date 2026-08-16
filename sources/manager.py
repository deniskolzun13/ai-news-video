"""Менеджер источников: загрузка sources.yaml, сбор и сохранение новостей."""

import logging
from pathlib import Path

import yaml

from database import Database
from sources.rss import fetch_rss
from sources.scraper import fetch_html

logger = logging.getLogger("ai_news")


def load_sources(path: Path) -> list[dict]:
    """Читает sources.yaml и возвращает список активных источников."""
    if not Path(path).exists():
        logger.error("Файл источников %s не найден", path)
        return []
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    sources = []
    for item in data.get("sources", []):
        if item.get("enabled", True) is False:
            continue
        if not item.get("name") or not item.get("url"):
            logger.warning("Пропуск источника без name/url: %s", item)
            continue
        sources.append(item)
    return sources


def _description_for(item: dict) -> str:
    description = item.get("description", "") or ""
    if len(description) > 1200:
        description = description[:1200] + "..."
    return description or item.get("title", "")


def collect_sources(sources: list[dict], db: Database) -> int:
    """Собирает новости из всех источников и сохраняет новые в БД.

    Возвращает число новых (ранее не встречавшихся) новостей.
    """
    total_found = 0
    new_count = 0
    for source in sources:
        name = source["name"]
        url = source["url"]
        try:
            if source.get("type", "rss") == "rss":
                items = fetch_rss(url)
            else:
                items = fetch_html(url, source)
        except Exception as exc:  # сбой одного источника не останавливает остальные
            logger.error("Сбой источника %s: %s", name, exc)
            continue

        total_found += len(items)
        for item in items:
            published_at = item.get("published_at", "") or ""
            if not published_at:
                published_at = item.get("published_at") or ""
            added = db.add_news(
                source=name,
                title=item["title"],
                url=item.get("link", ""),
                description=_description_for(item),
                published_at=published_at,
            )
            if added:
                new_count += 1
                logger.debug("Новая новость: %s", item["title"][:80])
    logger.info("Найдено новостей: %d", total_found)
    logger.info("Новых новостей: %d", new_count)
    return new_count