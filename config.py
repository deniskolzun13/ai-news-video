"""Конфигурация проекта. Загружает .env и предоставляет настройки."""

import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _get(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _get_int(name: str, default: int) -> int:
    try:
        return int(_get(name, str(default)))
    except (TypeError, ValueError):
        return default


def _get_float(name: str, default: float) -> float:
    try:
        return float(_get(name, str(default)))
    except (TypeError, ValueError):
        return default


def find_font() -> str:
    """Возвращает путь к шрифту с кириллицей для заголовка."""
    custom = _get("FONT_PATH")
    if custom and Path(custom).exists():
        return str(Path(custom))
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    found = shutil.which("DejaVuSans-Bold.ttf") or shutil.which("DejaVuSans.ttf")
    return found or ""


class Config:
    """Настройки, прочитанные из .env (с безопасными значениями по умолчанию)."""

    def __init__(self) -> None:
        self.base_dir = BASE_DIR

        # Ollama
        self.ollama_host = _get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        self.ollama_model = _get("OLLAMA_MODEL", "qwen3:8b")
        self.ollama_timeout = 300

        # Отбор
        self.min_news_score = _get_int("MIN_NEWS_SCORE", 7)
        self.max_videos_per_day = _get_int("MAX_VIDEOS_PER_DAY", 10)

        # TTS
        self.tts_voice = _get("TTS_VOICE", "ru_RU-irina-medium")
        self.tts_speed = _get_float("TTS_SPEED", 1.0)
        self.piper_bin = _get("PIPER_BIN", "piper")
        self.piper_dir = BASE_DIR / "assets" / "piper"

        # Whisper
        self.whisper_model = _get("WHISPER_MODEL", "small")
        self.whisper_device = _get("WHISPER_DEVICE", "auto")

        # Видео
        self.video_width = _get_int("VIDEO_WIDTH", 1080)
        self.video_height = _get_int("VIDEO_HEIGHT", 1920)
        self.min_video_duration = _get_int("MIN_VIDEO_DURATION", 20)
        self.max_video_duration = _get_int("MAX_VIDEO_DURATION", 45)
        # auto | libx264 | libopenh264 | h264_nvenc | h264_vaapi | h264_qsv
        self.video_encoder = _get("VIDEO_ENCODER", "auto")
        self.font_path = find_font()

        # Режим
        self.check_interval_minutes = _get_int("CHECK_INTERVAL_MINUTES", 0)

        # Google Drive
        self.drive_folder_id = _get("GOOGLE_DRIVE_FOLDER_ID")
        self.upload_to_drive = _get("UPLOAD_TO_DRIVE", "false").lower() in (
            "1", "true", "yes", "on"
        )
        self.drive_credentials = BASE_DIR / _get("GOOGLE_CREDENTIALS_FILE", "credentials.json")
        self.drive_token = BASE_DIR / _get("GOOGLE_TOKEN_FILE", "token.json")

        # Пути
        self.db_path = BASE_DIR / _get("DB_PATH", "data/news.db")
        self.output_dir = BASE_DIR / "output"
        self.logs_dir = BASE_DIR / "logs"
        self.backgrounds_dir = BASE_DIR / "assets" / "backgrounds"

    @property
    def piper_model(self) -> str:
        return str(self.piper_dir / f"{self.tts_voice}.onnx")

    @property
    def piper_config(self) -> str:
        return str(self.piper_dir / f"{self.tts_voice}.onnx.json")

    def ensure_dirs(self) -> None:
        for path in (
            self.piper_dir,
            self.output_dir,
            self.logs_dir,
            self.backgrounds_dir,
            self.base_dir / "data",
            self.base_dir / "assets",
        ):
            path.mkdir(parents=True, exist_ok=True)