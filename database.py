"""SQLite-хранилище новостей и статусов обработки."""

import hashlib
import re
import sqlite3
from datetime import datetime
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS news (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source        TEXT,
    title         TEXT NOT NULL,
    title_hash    TEXT,
    url           TEXT,
    description   TEXT,
    published_at  TEXT,
    collected_at  TEXT,
    status        TEXT DEFAULT 'new',
    score         INTEGER,
    category      TEXT,
    reason        TEXT,
    script        TEXT,
    headline      TEXT,
    audio_path    TEXT,
    subtitle_path TEXT,
    video_path    TEXT,
    created_at    TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_news_status ON news(status);
CREATE INDEX IF NOT EXISTS idx_news_url ON news(url);
CREATE INDEX IF NOT EXISTS idx_news_title_hash ON news(title_hash);
"""


def _title_hash(title: str) -> str:
    norm = re.sub(r"[^a-zа-я0-9]+", "", title.lower())
    return hashlib.md5(norm.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def news_exists(self, url: str, title: str) -> bool:
        """Проверяет, есть ли уже новость по URL или нормализованному заголовку."""
        h = _title_hash(title)
        row = self.conn.execute(
            "SELECT 1 FROM news WHERE url = ? OR title_hash = ? LIMIT 1",
            (url, h),
        ).fetchone()
        return row is not None

    def add_news(self, source: str, title: str, url: str,
                 description: str, published_at: str) -> bool:
        """Добавляет новость. Возвращает True, если новость новая."""
        if self.news_exists(url or "", title):
            return False
        self.conn.execute(
            """INSERT INTO news
               (source, title, title_hash, url, description, published_at, collected_at, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'new')""",
            (source, title, _title_hash(title), url, description, published_at, _now()),
        )
        self.conn.commit()
        return True

    def count_new(self) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) FROM news WHERE status = 'new'"
        ).fetchone()
        return row[0]

    def count_ready_today(self) -> int:
        """Сколько видео создано сегодня (статус ready с video_path).
        Тестовые видео (output/test/) не учитываются."""
        today = datetime.utcnow().strftime("%Y-%m-%d")
        row = self.conn.execute(
            """SELECT COUNT(*) FROM news
               WHERE status = 'ready' AND video_path IS NOT NULL
                 AND video_path NOT LIKE '%/test/%'
                 AND substr(created_at, 1, 10) = ?""",
            (today,),
        ).fetchone()
        return row[0]

    def get_new_news(self, limit: int = 50):
        """Новые, ещё не обработанные новости, самые свежие первыми."""
        return self.conn.execute(
            """SELECT * FROM news WHERE status = 'new'
               ORDER BY COALESCE(published_at, collected_at) DESC LIMIT ?""",
            (limit,),
        ).fetchall()

    def get_news(self, news_id: int):
        return self.conn.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()

    def get_failed_news(self, limit: int = 10):
        return self.conn.execute(
            """SELECT * FROM news WHERE status = 'error' ORDER BY id LIMIT ?""",
            (limit,),
        ).fetchall()

    def update_status(self, news_id: int, status: str) -> None:
        self.conn.execute(
            "UPDATE news SET status = ? WHERE id = ?", (status, news_id)
        )
        self.conn.commit()

    def update_filters(self, news_id: int, score: int, category: str,
                       reason: str, status: str) -> None:
        self.conn.execute(
            """UPDATE news SET score = ?, category = ?, reason = ?, status = ?
               WHERE id = ?""",
            (score, category, reason, status, news_id),
        )
        self.conn.commit()

    def update_script(self, news_id: int, script: str, headline: str) -> None:
        self.conn.execute(
            "UPDATE news SET script = ?, headline = ? WHERE id = ?",
            (script, headline, news_id),
        )
        self.conn.commit()

    def update_artifacts(self, news_id: int, audio_path: str,
                         subtitle_path: str, video_path: str) -> None:
        self.conn.execute(
            """UPDATE news SET audio_path = ?, subtitle_path = ?, video_path = ?
               WHERE id = ?""",
            (audio_path, subtitle_path, video_path, news_id),
        )
        self.conn.commit()

    def mark_error(self, news_id: int, reason: str) -> None:
        self.conn.execute(
            "UPDATE news SET status = 'error', reason = ? WHERE id = ?",
            (f"error: {reason}"[:500], news_id),
        )
        self.conn.commit()

    def ready(self, news_id: int) -> None:
        self.conn.execute(
            "UPDATE news SET status = 'ready' WHERE id = ?", (news_id,)
        )
        self.conn.commit()