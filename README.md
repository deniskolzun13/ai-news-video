# AI News Video Generator

Полностью бесплатный локальный автоматический генератор коротких новостных
видео для TikTok. Один скрипт собирает новости о технологиях и ИИ, отбирает
интересные через локальную LLM (Ollama), пишет сценарий, озвучивает его на
русском (Piper TTS), создаёт вертикальное видео 9:16 с субтитрами (FFmpeg +
Whisper) и загружает готовый MP4 в Google Drive.

**Генерация текста, голоса и видео — 100% локальная и бесплатная.**
Платный только Google Drive API (у вас уже есть аккаунт).

```
RSS → SQLite → Ollama → сценарий → Piper → WAV → Whisper → субтитры
→ FFmpeg → MP4 → Google Drive
```

## Содержание

- [Структура проекта](#структура-проекта)
- [Что нужно для работы](#что-нужно-для-работы)
- [Установка с нуля](#установка-с-нуля)
  - [1. Python и зависимости](#1-python-и-зависимости)
  - [2. FFmpeg](#2-ffmpeg)
  - [3. Ollama и локальная LLM](#3-ollama-и-локальная-llm)
  - [4. Piper TTS и русская модель](#4-piper-tts-и-русская-модель)
  - [5. Whisper](#5-whisper)
  - [6. Google Drive](#6-google-drive)
  - [7. Фоновые видео](#7-фоновые-видео)
  - [8. Файл .env](#8-файл-env)
- [Запуск](#запуск)
  - [Тестовый запуск](#тестовый-запуск)
  - [Одна новость](#одна-новость)
  - [Автоматический режим](#автоматический-режим)
  - [cron / systemd](#cron--systemd)
- [Источники новостей](#источники-новостей)
- [Результат](#результат)

## Структура проекта

```
├── main.py                 # точка входа (CLI)
├── config.py               # настройки из .env
├── database.py             # SQLite (таблица news)
├── logger.py               # логи в консоль и logs/
├── sources.yaml            # список источников новостей
├── requirements.txt
├── .env.example            # шаблон конфигурации
│
├── sources/
│   ├── rss.py              # парсер RSS (feedparser)
│   ├── scraper.py          # HTML-парсер (BeautifulSoup)
│   └── manager.py          # сбор новостей и запись в БД
├── ai/
│   ├── ollama.py           # HTTP-клиент локальной LLM
│   ├── filter.py           # отбор интересных новостей
│   └── script.py           # генерация сценария и заголовка
├── tts/
│   ├── piper.py            # Piper TTS
│   └── generator.py        # высокоуровневая озвучка
├── subtitles/
│   └── whisper.py          # Whisper + субтитры (ASS/SRT)
├── video/
│   ├── templates.py        # визуальный шаблон
│   └── generator.py        # FFmpeg → MP4
├── google_drive/
│   └── uploader.py         # загрузка в Google Drive
│
├── assets/piper/           # модели Piper (скачиваются при установке)
├── assets/backgrounds/     # ваши MP4-фоны (положите сами)
├── data/news.db            # база новостей
├── output/                 # готовые видео
└── logs/                   # журналы
```

## Что нужно для работы

| Компонент        | Что делает                  | Стоимость |
|------------------|-----------------------------|-----------|
| Python 3.11+     | основа                      | бесплатно |
| Ollama + LLM     | отбор и сценарий            | бесплатно |
| Piper TTS        | русская озвучка             | бесплатно |
| Whisper          | субтитры по озвучке         | бесплатно |
| FFmpeg           | монтаж видео                | бесплатно |
| SQLite           | хранение новостей           | бесплатно |
| Google Drive API | загрузка готовых MP4        | бесплатно |

## Установка с нуля

### 1. Python и зависимости

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

В requirements входят: feedparser, requests, beautifulsoup4, python-dotenv,
PyYAML, faster-whisper, google-api-python-client, google-auth-oauthlib.

### 2. FFmpeg

```bash
# Debian/Ubuntu
sudo apt install ffmpeg

# Fedora
sudo dnf install ffmpeg

# macOS
brew install ffmpeg

# Windows: скачайте с https://www.gyan.dev/ffmpeg/builds/ и добавьте в PATH
```

Проверка: `ffmpeg -version`. Нужен H.264-кодировщик. Скрипт автоматически
выбирает `libx264`, затем `libopenh264`, затем аппаратные
`h264_nvenc`/`h264_vaapi`/`h264_qsv`. Можно принудительно задать в `.env`:
`VIDEO_ENCODER=libopenh264`.

### 3. Ollama и локальная LLM

Установка:

```bash
# Linux
curl -fsSL https://ollama.com/install.sh | sh

# macOS / Windows — с сайта https://ollama.com/
```

Запуск и установка модели:

```bash
ollama serve &        # или просто ollama (в отдельных терминалах)
ollama pull qwen3:8b  # или llama3.2:3b, gemma2, qwen3:4b — любая совместимая
```

Модель указывается в `.env`:

```env
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
```

Программа не привязана к одной модели — меняете строку в `.env`, код не трогаете.

### 4. Piper TTS и русская модель

Piper (требует `espeak-ng` для фонемизации):

```bash
# Debian/Ubuntu
sudo apt install espeak-ng
pip install piper-tts

# macOS
brew install espeak-ng
pip install piper-tts
```

Русская модель (голос Ирина, ~60 МБ):

```bash
mkdir -p assets/piper
cd assets/piper
curl -L -o ru_RU-irina-medium.onnx \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx
curl -L -o ru_RU-irina-medium.onnx.json \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx.json
cd ../..
```

Доступные русские голоса Piper: `irina`, `dmitri`, `denis`, `ruslan`
(другие доступны на https://huggingface.co/rhasspy/piper-voices).

Голос и скорость задаются в `.env`:

```env
TTS_VOICE=ru_RU-irina-medium
TTS_SPEED=1.0        # 1.2 — чуть быстрее, 0.9 — медленнее
```

### 5. Whisper

Используется `faster-whisper` (локально, бесплатно). Модель скачается
автоматически при первом запуске с Hugging Face (~500 МБ для `small`):

```env
WHISPER_MODEL=small        # tiny, base, small, medium, large-v3
WHISPER_DEVICE=auto        # auto = CPU; укажите cuda, если GPU работает
```

### 6. Google Drive (необязательно)

По умолчанию (`UPLOAD_TO_DRIVE=false`) видео остаются **только локально**
в `output/` — Google Drive можно вообще не подключать. Чтобы включить загрузку:

1. Установите `UPLOAD_TO_DRIVE=true` в `.env`.
2. Откройте https://console.cloud.google.com/ и создайте проект.
3. Включите **Google Drive API** (APIs & Services → Library → Drive API → Enable).
4. **APIs & Services → OAuth consent screen** → External → заполните имя приложения.
   (Добавьте свой аккаунт в Test users.)
5. **APIs & Services → Credentials → Create Credentials → OAuth client ID**.
   Тип приложения: **Desktop app**. Скачайте JSON и сохраните как `credentials.json`
   рядом с `main.py`.
6. Запустите `python main.py --once`. Откроется браузер — подтвердите доступ.
   После этого создаётся `token.json`, и загрузка работает без браузера.

Пароль Google нигде не хранится, сохраняется только refresh-токен в `token.json`.

Указание папки (необязательно). Если оставить пустым, на Drive создастся папка
`AI_NEWS_TIKTOK`, внутри — подпапки по датам:

```env
GOOGLE_DRIVE_FOLDER_ID=
```

Если у вас уже есть папка, скопируйте её ID из URL
(`https://drive.google.com/drive/folders/<ID>`).

### 7. Фоновые видео

Положите 1–3 вертикальных MP4 в `assets/backgrounds/`:

```
assets/backgrounds/background1.mp4
assets/backgrounds/background2.mp4
```

Скрипт выбирает случайный фон. Если фон короче озвучки — зацикливает, если
длиннее — обрезает. Если файлов нет, используется тёмный цветной фон.

### 8. Файл .env

```bash
cp .env.example .env
# отредактируйте под себя
```

## Запуск

```bash
source venv/bin/activate
python main.py
```

При запуске проверяются: Python, Ollama, Piper, FFmpeg, espeak-ng. Если чего-то
нет — выводится понятное сообщение вместо traceback.

### Тестовый запуск

Проверяет весь конвейер на одной новости (если новостей нет — на тестовой):

```bash
python main.py --test
```

Видео появится в `output/test/video_001.mp4`. На Google Drive не загружается.

### Одна новость

Проверить источники, взять одну подходящую новость, создать видео и загрузить:

```bash
python main.py --once
```

### Автоматический режим

Скрипт сам повторяет цикл каждые N минут:

```env
CHECK_INTERVAL_MINUTES=30
```

Цикл: собрать новости → отфильтровать → создать видео → загрузить → подождать
30 минут → повторить. Дневной лимит:

```env
MAX_VIDEOS_PER_DAY=10
```

Запуск:

```bash
python main.py
```

Параметр командной строки переопределяет `.env`:

```bash
python main.py --interval 60
```

### cron / systemd

Пример cron (каждый час в 10 минут):

```cron
10 * * * *  cd /путь/до/ai-news-video && venv/bin/python main.py --once >> logs/cron.log 2>&1
```

Пример systemd-юнита (`~/.config/systemd/user/ai-news.service`):

```ini
[Unit]
Description=AI News Video Generator

[Service]
WorkingDirectory=/путь/до/ai-news-video
ExecStart=/путь/до/ai-news-video/venv/bin/python main.py
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now ai-news
```

## Источники новостей

Настраиваются в `sources.yaml`. Поддерживаются RSS (`type: rss`) и HTML-парсинг
(`type: html`) для сайтов без RSS. Для HTML нужно указать CSS-селекторы:

```yaml
- name: Example Tech Site
  type: html
  url: https://example.com/
  item_selector: "article"
  title_selector: "h2 a"
  link_selector: "h2 a"
  date_selector: "time"
  description_selector: "p"
```

Скрипт не обходит CAPTCHA, авторизацию и paywall, не нарушает robots.txt.
Ошибка одного источника не останавливает сбор с остальных.

## Результат

```
================================
AI NEWS VIDEO GENERATOR
================================

Источников: 10
Новых новостей: 7

Проверка через Ollama...

Подходящих новостей: 2

[1/2]
OpenAI представила новую функцию

Сценарий: OK
Piper TTS: OK
Субтитры: OK
FFmpeg: OK
MP4: OK
Google Drive: OK

================================
Готово.
Создано видео: 2
================================
```

Видео сохраняются локально:

```
output/2026-08-16/video_001.mp4
```

и дублируются в Google Drive:

```
AI_NEWS_TIKTOK/
    2026-08-16/
        video_001.mp4
```

Локальные файлы не удаляются. Вы вручную скачиваете MP4 из Drive и загружаете
в TikTok. Автопостинг в TikTok не реализован намеренно.