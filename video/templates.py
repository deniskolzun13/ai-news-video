"""Шаблоны визуального оформления вертикального видео.

Простой минималистичный шаблон:
    ┌────────────────────────┐
    │       ФОНОВОЕ ВИДЕО    │
    │   ЗАГОЛОВОК НОВОСТИ    │
    │                        │
    │       СУБТИТРЫ         │
    └────────────────────────┘

Заголовок и субтитры рисует FFmpeg-фильтр subtitles из ASS-файла.
"""

from config import Config


def build_video_filter(cfg: Config, subtitle_path: str) -> str:
    """Собирает filter_complex для вертикального видео 1080x1920."""
    w = cfg.video_width
    h = cfg.video_height
    escaped_subs = subtitle_path.replace("\\", "\\\\").replace(":", "\\:")
    return (
        f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},setsar=1,"
        f"subtitles='{escaped_subs}'[v]"
    )


def build_background_input(cfg: Config) -> tuple[list[str], bool]:
    """Возвращает аргументы входного потока фона.

    Первый элемент — список аргументов ffmpeg,
    второй — True, если фон берётся из файла (а не генерируется).
    """
    backgrounds = sorted(cfg.backgrounds_dir.glob("*.mp4"))
    if backgrounds:
        return (["-stream_loop", "-1", "-i", str(backgrounds[0])], True)
    # Синтетический тёмный фон, если файлов нет
    return (
        [
            "-f", "lavfi",
            "-i", f"color=c=0x101322:s={cfg.video_width}x{cfg.video_height}:r=30",
        ],
        False,
    )