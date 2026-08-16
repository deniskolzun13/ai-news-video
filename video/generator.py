"""Генерация готового MP4 через FFmpeg.

Фоновое видео + озвучка + ASS-субтитры (заголовок и фразы) → H.264/AAC MP4.
"""

import logging
import random
import subprocess
from pathlib import Path

from config import Config
from video.templates import build_background_input, build_video_filter

logger = logging.getLogger("ai_news")

# Приоритет автовыбора кодировщика H.264
_ENCODER_PRIORITY = ["libx264", "libopenh264",
                     "h264_nvenc", "h264_vaapi", "h264_qsv"]

_cache: dict = {}


def detect_encoder(force: str = "") -> tuple[str, list[str]]:
    """Возвращает (имя кодировщика, дополнительные аргументы)."""
    if force and force != "auto":
        return force, []
    if "encoders" in _cache:
        available = _cache["encoders"]
    else:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
        )
        available = proc.stdout.decode("utf-8", errors="replace")
        _cache["encoders"] = available
    for name in _ENCODER_PRIORITY:
        if name in available:
            return name, []
    raise RuntimeError(
        "Не найден кодировщик H.264 в FFmpeg (нужен libx264, libopenh264 "
        "или аппаратный h264_nvenc/vaapi/qsv). Установите их или укажите "
        "VIDEO_ENCODER в .env."
    )


class VideoGenerator:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg

    def _pick_background(self) -> Path:
        backgrounds = sorted(self.cfg.backgrounds_dir.glob("*.mp4"))
        return random.choice(backgrounds) if backgrounds else None

    def _audio_duration(self, wav: Path) -> float:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(wav)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
        if proc.returncode != 0:
            raise RuntimeError("ffprobe не смог прочитать WAV")
        return float(proc.stdout.decode().strip())

    def _encoder_args(self) -> list[str]:
        name, _ = detect_encoder(self.cfg.video_encoder)
        if name == "libx264":
            return ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]
        if name in ("libopenh264", "h264_nvenc", "h264_vaapi", "h264_qsv"):
            return ["-c:v", name, "-b:v", "4000k"]
        return ["-c:v", name, "-b:v", "4000k"]

    def generate(self, audio_wav: Path, subtitle_ass: Path,
                 out_mp4: Path) -> Path:
        out_mp4 = Path(out_mp4)
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        duration = self._audio_duration(audio_wav)

        background = self._pick_background()
        bg_input, _ = build_background_input(self.cfg)
        if background:
            logger.info("Фон: %s", background.name)

        filter_complex = build_video_filter(self.cfg, str(subtitle_ass))

        command = ["ffmpeg", "-y"]
        command += bg_input
        command += ["-i", str(audio_wav)]
        command += [
            "-filter_complex", filter_complex,
            "-map", "[v]", "-map", "1:a",
            "-t", f"{duration:.2f}",
        ]
        command += self._encoder_args()
        command += [
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-movflags", "+faststart",
            str(out_mp4),
        ]

        proc = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=900,
        )
        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", errors="replace")[-3000:]
            raise RuntimeError(f"FFmpeg завершился с ошибкой:\n{stderr}")

        if not out_mp4.exists() or out_mp4.stat().st_size == 0:
            raise RuntimeError("FFmpeg не создал MP4-файл")
        logger.info("FFmpeg: OK (%.1f с)", duration)
        return out_mp4