#!/usr/bin/env python3
"""AI News Video Generator.

Локальный автоматический генератор коротких новостных видео для TikTok.

Режимы:
    python main.py            — полный цикл (с периодическим запуском)
    python main.py --once     — одна новость → одно видео → загрузка → выход
    python main.py --test     — тестовая проверка всего конвейера

Конвейер: RSS → SQLite → Ollama → сценарий → Piper → WAV → Whisper →
субтитры → FFmpeg → MP4 → Google Drive.
"""

import argparse
import logging
import random
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone

from config import BASE_DIR, Config
from database import Database
from logger import setup_logging

from sources.manager import collect_sources, load_sources

from ai.ollama import OllamaClient
from ai.filter import NewsFilter
from ai.script import ScriptGenerator
from tts.generator import TTSEngine, get_wav_duration
from subtitles.whisper import WhisperTranscriber
from video.generator import VideoGenerator
from video.generator import detect_encoder
from google_drive.uploader import DriveUploader

BANNER = """================================
AI NEWS VIDEO GENERATOR
================================"""


# ---------------------------------------------------------------------------
# Проверка зависимостей
# ---------------------------------------------------------------------------
def check_dependencies(cfg: Config, logger: logging.Logger) -> bool:
    ok = True

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("FFmpeg не найден.\n\nУстановите FFmpeg и повторите запуск.")
        ok = False
    else:
        try:
            encoder, _ = detect_encoder(cfg.video_encoder)
            logger.info("Видео-кодек: %s", encoder)
        except RuntimeError as exc:
            print(f"FFmpeg не имеет H.264-кодировщика.\n\n{exc}")
            ok = False

    client = OllamaClient(cfg.ollama_host, cfg.ollama_model)
    if not client.is_available():
        print(
            f"Ollama не доступен по адресу {cfg.ollama_host}\n"
            f"или модель {cfg.ollama_model} не установлена.\n\n"
            "1. Запустите Ollama:  ollama serve\n"
            "2. Установите модель: ollama pull <имя модели>\n"
            "3. Укажите модель в .env (OLLAMA_MODEL)"
        )
        ok = False

    tts = TTSEngine(cfg)
    if not tts.is_available():
        print(
            "Piper TTS не найден.\n\n"
            "Установите Piper (pip install piper-tts) или бинарник "
            "из https://github.com/rhasspy/piper и повторите запуск."
        )
        ok = False
    elif not tts.piper.check_model():
        print(
            f"Русская модель Piper не найдена: {cfg.piper_model}\n\n"
            "Скачайте модель ru_RU-hsgt-medium в папку assets/piper/ "
            "(см. README, раздел «Установка Piper»)."
        )
        ok = False

    if not shutil.which("espeak-ng") and not shutil.which("espeak"):
        logger.warning(
            "espeak-ng не найден. Piper может не работать — установите espeak-ng."
        )

    return ok


# ---------------------------------------------------------------------------
# Обработка одной новости
# ---------------------------------------------------------------------------
def process_news(cfg: Config, db: Database, logger: logging.Logger, news,
                 n_filter: NewsFilter, script_gen: ScriptGenerator,
                 tts: TTSEngine, whisper: WhisperTranscriber,
                 video_gen: VideoGenerator, uploader: DriveUploader,
                 work_dir, date_str: str, index: int,
                 drive_enabled: bool) -> dict:
    news_id = news["id"]
    title = news["title"] or "Без названия"
    result = {"title": title, "steps": {}, "ready": False, "error": None}
    db.update_status(news_id, "processing")

    try:
        # 1. Отбор
        evaluation = n_filter.evaluate(news)
        if not evaluation["interesting"]:
            db.update_filters(
                news_id, evaluation["score"], evaluation["category"],
                evaluation["reason"], "rejected",
            )
            logger.info("[%d] Отклонено (score=%d): %s",
                        news_id, evaluation["score"], title[:70])
            return result

        db.update_filters(
            news_id, evaluation["score"], evaluation["category"],
            evaluation["reason"], "new",
        )
        result["steps"]["Оценка LLM"] = f"OK ({evaluation['score']}/10)"
        logger.info("Подходящая новость (score=%d): %s",
                    evaluation["score"], title[:70])

        # 2. Сценарий
        generated = script_gen.generate(news)
        db.update_script(news_id, generated["script"], generated["headline"])
        result["steps"]["Сценарий"] = "OK"
        result["headline"] = generated["headline"]
        logger.info("Генерация сценария: OK")

        # 3. Озвучка
        name = f"video_{index:03d}"
        work_dir.mkdir(parents=True, exist_ok=True)
        wav_path = tts.generate(generated["script"], work_dir, name)
        result["steps"]["Piper TTS"] = "OK"
        duration = get_wav_duration(wav_path)

        # 4. Субтитры
        ass_path = whisper.make_subtitles(
            wav_path, generated["headline"], duration, work_dir, name
        )
        result["steps"]["Субтитры"] = "OK"

        # 5. Видео
        mp4_path = work_dir / f"{name}.mp4"
        video_gen.generate(wav_path, ass_path, mp4_path)
        result["steps"]["FFmpeg"] = "OK"
        result["steps"]["MP4"] = "OK"
        db.update_artifacts(
            news_id, str(wav_path), str(ass_path), str(mp4_path)
        )

        # 6. Google Drive
        if drive_enabled and uploader is not None:
            try:
                uploader.upload_auto(mp4_path, date_str)
                result["steps"]["Google Drive"] = "OK"
            except Exception as exc:
                logger.error("Ошибка загрузки на Drive: %s", exc)
                result["steps"]["Google Drive"] = "ОШИБКА"
        else:
            result["steps"]["Google Drive"] = "ПРОПУЩЕН"

        db.ready(news_id)
        result["ready"] = True
        result["mp4"] = str(mp4_path)
    except Exception as exc:
        db.mark_error(news_id, str(exc))
        result["error"] = str(exc)
        logger.error("Ошибка обработки новости #%s «%s»: %s",
                     news_id, title[:60], exc)
    return result


# ---------------------------------------------------------------------------
# Цикл работы
# ---------------------------------------------------------------------------
def run_cycle(cfg: Config, logger: logging.Logger, db: Database,
              test_mode: bool, drive_enabled: bool, max_videos: int,
              use_dummy_news: bool) -> int:
    date_str = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")

    if test_mode:
        work_dir = cfg.output_dir / "test"
        logger.info("Тестовый режим: вывод в %s", work_dir)
        new_news = db.get_new_news(limit=5)
        if not new_news:
            for row in db.get_failed_news(limit=5):
                db.update_status(row["id"], "new")
            new_news = db.get_new_news(limit=5)
        if not new_news and use_dummy_news:
            db.add_news(
                source="Тест",
                title="Тестовая новость: новый ИИ-инструмент ускорил разработку ПО",
                url="",
                description=(
                    "Компания выпустила обновление нейросети, которое ускоряет "
                    "написание кода на 30 процентов. Модель доступна всем "
                    "пользователям бесплатно."
                ),
                published_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
            new_news = db.get_new_news(limit=5)
        scan_limit = 5
        candidates = list(new_news)[:scan_limit]
    else:
        work_dir = cfg.output_dir / date_str
        sources = load_sources(BASE_DIR / "sources.yaml")
        logger.info("Источников: %d", len(sources))
        collect_sources(sources, db)
        new_news = db.get_new_news(limit=50)
        already_today = db.count_ready_today()
        remaining = max(0, cfg.max_videos_per_day - already_today)
        max_videos = min(max_videos, remaining)
        if max_videos <= 0:
            logger.info("Дневной лимит видео достигнут (%d)",
                        cfg.max_videos_per_day)
            return 0
        scan_limit = 50
        candidates = list(new_news)[:scan_limit]

    logger.info("Новых необработанных новостей: %d", len(candidates))
    if not candidates:
        logger.info("Нет новостей для обработки")
        return 0

    print("\nПроверка через Ollama...\n")
    llm_client = OllamaClient(cfg.ollama_host, cfg.ollama_model)
    n_filter = NewsFilter(llm_client, cfg.min_news_score)
    script_gen = ScriptGenerator(llm_client)
    tts = TTSEngine(cfg)
    whisper = WhisperTranscriber(cfg.whisper_model, cfg.whisper_device)
    video_gen = VideoGenerator(cfg)

    uploader = None
    if drive_enabled:
        uploader = DriveUploader(
            cfg.drive_credentials, cfg.drive_token, cfg.drive_folder_id
        )
        if not uploader.is_configured():
            logger.warning(
                "credentials.json не найден — загрузка на Google Drive пропущена"
            )
            uploader = None

    # Нумерация видео продолжает счётчики дня
    start_index = db.count_ready_today() + 1
    created = 0
    for offset, news in enumerate(candidates):
        if created >= max_videos:
            break
        index = start_index + offset
        print(f"\n[{index}]")
        print(f"{news['title']}\n")
        result = process_news(
            cfg, db, logger, news, n_filter, script_gen, tts, whisper,
            video_gen, uploader, work_dir, date_str, index,
            drive_enabled=(uploader is not None),
        )
        for step, status in result["steps"].items():
            print(f"{step}: {status}")
        if result["ready"]:
            created += 1
        if result["error"]:
            print(f"Ошибка: {result['error']}")
        if test_mode and created >= max_videos:
            break
    return created


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(
        description="Локальный генератор коротких новостных видео для TikTok"
    )
    parser.add_argument("--test", action="store_true",
                        help="тестовый прогон одного видео в output/test/")
    parser.add_argument("--once", action="store_true",
                        help="одна новость → одно видео → загрузка → выход")
    parser.add_argument("--no-drive", action="store_true",
                        help="не загружать на Google Drive")
    parser.add_argument("--interval", type=int, default=None,
                        help="пауза между циклами, минут (переопределяет .env)")
    args = parser.parse_args()

    cfg = Config()
    cfg.ensure_dirs()
    logger = setup_logging(cfg.logs_dir)

    print(BANNER)
    if not check_dependencies(cfg, logger):
        return 1

    test_mode = args.test
    drive_enabled = (
        cfg.upload_to_drive and not args.no_drive and not test_mode
    )
    interval_minutes = (
        args.interval if args.interval is not None
        else cfg.check_interval_minutes
    )
    if args.once:
        interval_minutes = 0

    db = Database(cfg.db_path)
    try:
        while True:
            try:
                print()
                created = run_cycle(
                    cfg, logger, db,
                    test_mode=test_mode,
                    drive_enabled=drive_enabled,
                    max_videos=1 if args.once else cfg.max_videos_per_day,
                    use_dummy_news=test_mode,
                )
                print()
                print("=" * 32)
                if test_mode:
                    print("Тест завершён. Видео сохранено в output/test/")
                else:
                    print("Готово.")
                    print(f"Создано видео: {created}")
                print("=" * 32)
            except KeyboardInterrupt:
                print("\nОстановлено пользователем")
                break
            except Exception as exc:
                logger.exception("Ошибка цикла: %s", exc)

            if interval_minutes <= 0 or args.once or test_mode:
                break
            logger.info("Ожидание %d мин до следующей проверки...",
                        interval_minutes)
            time.sleep(interval_minutes * 60)
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())