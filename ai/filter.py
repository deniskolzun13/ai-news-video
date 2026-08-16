"""Отбор интересных новостей через локальную LLM."""

import logging

from ai.ollama import OllamaClient, OllamaError, parse_json_response

logger = logging.getLogger("ai_news")

_SYSTEM = """Ты — редактор новостного канала о технологиях и искусственном интеллекте.
Твоя задача — решить, достойна ли новость короткого видео для TikTok.
Выбирай только важные, свежие и интересные для широкой аудитории события.
Игнорируй мелкие обновления, явный маркетинг без фактов и нерелевантные темы.

Всегда отвечай ТОЛЬКО JSON без пояснений в формате:
{"interesting": true|false, "score": 1-10, "category": "...", "reason": "..."}
score — оценка важности от 1 до 10."""

_PROMPT = """Оцени следующую новость.

Заголовок: {title}
Описание: {description}
Источник: {source}
Дата: {date}
Ссылка: {url}

Категории интереса: искусственный интеллект, ChatGPT, Claude, Gemini, OpenAI,
Anthropic, Google, Microsoft, Apple, Meta, NVIDIA, AI-инструменты, новые модели,
технологии, крупные обновления сервисов, интересные стартапы.

Верни JSON со значениями: interesting (bool), score (1-10), category (коротко),
reason (1-2 предложения, почему новость интересна)."""


class NewsFilter:
    def __init__(self, client: OllamaClient, min_score: int) -> None:
        self.client = client
        self.min_score = min_score

    def evaluate(self, news) -> dict:
        """Возвращает {'interesting': bool, 'score': int, 'category': str,
        'reason': str} для новости."""
        prompt = _PROMPT.format(
            title=news["title"] or "",
            description=(news["description"] or "")[:1200],
            source=news["source"] or "",
            date=news["published_at"] or "",
            url=news["url"] or "",
        )
        try:
            data = self.client.generate_json(prompt, _SYSTEM, temperature=0.2)
        except OllamaError as exc:
            logger.error("Ошибка фильтрации: %s", exc)
            return {
                "interesting": False,
                "score": 0,
                "category": "",
                "reason": "Ошибка LLM",
            }
        return self._normalize(data)

    def _normalize(self, data: dict) -> dict:
        interesting = bool(data.get("interesting", False))
        try:
            score = int(data.get("score", 0))
        except (TypeError, ValueError):
            score = 0
        return {
            "interesting": interesting and score >= self.min_score,
            "score": max(1, min(10, score)),
            "category": str(data.get("category", "") or "")[:50],
            "reason": str(data.get("reason", "") or "")[:300],
        }