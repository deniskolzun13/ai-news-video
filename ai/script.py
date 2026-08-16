"""Генерация сценария и заголовка через локальную LLM."""

import logging

from ai.ollama import OllamaClient, OllamaError, parse_json_response

logger = logging.getLogger("ai_news")

_SYSTEM = """Ты — сценарист коротких новостных видео для TikTok (вертикальный формат).
Пишешь на русском языке. Стиль: энергичный, понятный, без воды.

Правила:
- Начинай сразу с новости, без приветствий («Всем привет...» запрещено).
- Только факты из новости, ничего не выдумывай.
- Без чрезмерного кликбейта.
- Длина текста: 55–90 слов (примерно 20–45 секунд озвучки).
- Структура: крючок (hook) → что произошло → главная информация →
  почему это важно → короткое завершение.
- Предложения короткие, для устного произношения.

Всегда отвечай ТОЛЬКО JSON без пояснений в формате:
{"headline": "КОРОТКИЙ ЗАГОЛОВОК ДО 8 СЛОВ", "script": "Полный текст сценария"}"""

_PROMPT = """Напиши короткий сценарий видео по новости.

Заголовок: {title}
Описание: {description}
Источник: {source}
Категория: {category}

Верни JSON: headline — короткий броский заголовок для экрана (до 8 слов,
без точки), script — полный текст сценария на русском для озвучки."""


class ScriptGenerator:
    def __init__(self, client: OllamaClient) -> None:
        self.client = client

    def generate(self, news) -> dict:
        """Возвращает {'headline': str, 'script': str}."""
        prompt = _PROMPT.format(
            title=news["title"] or "",
            description=(news["description"] or "")[:1200],
            source=news["source"] or "",
            category=news["category"] or "",
        )
        try:
            data = self.client.generate_json(prompt, _SYSTEM, temperature=0.7)
        except OllamaError as exc:
            raise OllamaError(f"Ошибка генерации сценария: {exc}") from exc

        headline = str(data.get("headline") or "").strip().strip('"')
        script = str(data.get("script") or "").strip().strip('"')
        if not script:
            raise OllamaError("Модель не вернула текст сценария")

        if not headline:
            headline = (news["title"] or script)[:60]
        return {"headline": headline[:80], "script": script}