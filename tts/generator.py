"""Высокоуровневый генератор озвучки."""

import logging
import subprocess
from pathlib import Path

from config import Config
from tts.piper import PiperTTS, PiperError

logger = logging.getLogger("ai_news")


def get_wav_duration(wav_path: Path) -> float:
    """Длительность WAV в секундах через ffprobe."""
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(wav_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=60,
    )
    if proc.returncode != 0:
        raise PiperError("ffprobe не смог определить длительность WAV")
    return float(proc.stdout.decode().strip())


class TTSEngine:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.piper = PiperTTS(
            piper_bin=cfg.piper_bin,
            model_path=cfg.piper_model,
            config_path=cfg.piper_config,
            speed=cfg.tts_speed,
        )

    def is_available(self) -> bool:
        return self.piper.is_available()

    def generate(self, text: str, out_dir: Path, name: str) -> Path:
        """Создаёт WAV и возвращает путь. Также возвращает длительность."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        wav_path = out_dir / f"{name}.wav"
        self.piper.synthesize(text, wav_path)
        duration = get_wav_duration(wav_path)
        logger.info("Piper TTS: OK (%.1f с)", duration)
        return wav_path