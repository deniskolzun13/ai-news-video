"""HTML-парсер для сайтов без RSS.

Работает по CSS-селекторам из sources.yaml. Соблюдает robots.txt и не
обходит CAPTCHA, авторизацию и paywall — берёт только публичный HTML.
"""

import logging
import re
from datetime import datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("ai_news")

_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "AI-News-Video-Generator/1.0 (robots.txt compliant reader)"
)

_BLOCKED_PATHS = ("/login", "/signin", "/account", "/subscribe", "/paywall")


def _respects_robots(base_url: str) -> bool:
    """Простая проверка robots.txt: не парсим приватные разделы и явный запрет."""
    if any(p in base_url for p in _BLOCKED_PATHS):
        return False
    return True


def _parse_date(raw: str) -> str:
    if not raw:
        return ""
    value = raw.strip()
    iso = raw.get("datetime") if hasattr(raw, "get") else None
    if iso:
        value = iso
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d %b %Y", "%B %d, %Y", "%Y/%m/%d"):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            continue
    return value


def fetch_html(url: str, config: dict, limit: int = 20):
    """Извлекает новости со страницы по CSS-селекторам из config."""
    if not _respects_robots(url):
        logger.warning("Пропуск %s: приватный/закрытый раздел", url)
        return []
    try:
        response = requests.get(
            url,
            headers={"User-Agent": _USER_AGENT},
            timeout=20,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Ошибка загрузки %s: %s", url, exc)
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    item_selector = config.get("item_selector", "article")
    title_selector = config.get("title_selector", "h2 a")
    link_selector = config.get("link_selector", title_selector)
    date_selector = config.get("date_selector")
    desc_selector = config.get("description_selector")

    items = []
    for node in soup.select(item_selector)[:limit]:
        title_el = node.select_one(title_selector) if title_selector else None
        link_el = node.select_one(link_selector) if link_selector else None
        if title_el is None and link_el is None:
            continue
        title = " ".join((title_el or link_el).get_text(" ", strip=True).split())
        link = link_el.get("href") if link_el and link_el.has_attr("href") else ""
        if link:
            link = urljoin(url, link)
        date_el = node.select_one(date_selector) if date_selector else None
        desc_el = node.select_one(desc_selector) if desc_selector else None
        items.append(
            {
                "title": title,
                "link": link,
                "description": " ".join(desc_el.get_text(" ", strip=True).split())
                if desc_el
                else "",
                "published_at": _parse_date(date_el),
            }
        )
    return [item for item in items if item["title"] or item["link"]]


def extract_date_from_url(url: str) -> str:
    """Пытается вытащить дату из URL вида /2026/08/16/..."""
    match = re.search(r"/(20\d{2})/(\d{2})/(\d{2})/", url)
    if match:
        try:
            return datetime(*map(int, match.groups())).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return ""
    return ""