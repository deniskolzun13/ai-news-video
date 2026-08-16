"""Клиент локальной LLM через HTTP API Ollama."""

import json
import logging
import re

import requests

logger = logging.getLogger("ai_news")


class OllamaError(RuntimeError):
    pass


def parse_json_response(text: str) -> dict:
    """Надёжно извлекает JSON из ответа модели."""
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, re.S)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    raise OllamaError(f"Не удалось разобрать JSON от модели: {text[:300]}")


class OllamaClient:
    def __init__(self, host: str, model: str, timeout: int = 300) -> None:
        self.host = host
        self.model = model
        self.timeout = timeout

    def is_available(self) -> bool:
        try:
            response = requests.get(f"{self.host}/api/tags", timeout=5)
            if response.status_code != 200:
                return False
            models = response.json().get("models", [])
            names = [m.get("name") for m in models]
            return any(
                self.model == n or n.startswith(self.model + ":") for n in names
            )
        except requests.RequestException:
            return False

    def generate(self, prompt: str, system: str = "",
                 temperature: float = 0.7, json_mode: bool = False) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if system:
            payload["system"] = system
        if json_mode:
            payload["format"] = "json"
        try:
            response = requests.post(
                f"{self.host}/api/generate",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise OllamaError(
                f"Ошибка обращения к Ollama ({self.host}): {exc}. "
                f"Проверьте, что Ollama запущена и модель {self.model} установлена."
            ) from exc
        data = response.json()
        text = data.get("response", "")
        if not text:
            raise OllamaError("Ollama вернула пустой ответ")
        return text.strip()

    def generate_json(self, prompt: str, system: str = "",
                      temperature: float = 0.7) -> dict:
        raw = self.generate(prompt, system, temperature, json_mode=True)
        return parse_json_response(raw)