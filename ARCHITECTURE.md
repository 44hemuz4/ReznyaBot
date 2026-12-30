# ARCHITECTURE.md — РезняБот

> Актуализация v0.4.3: превьюмейкер удалён. Описания его компонентов ниже относятся к прежним версиям; текущий порядок публикации — в PUBLISHING_SETUP.md.

## Уведомления v0.3.3

`ui/notifications.py` использует QSystemTrayIcon в GUI-потоке. MainWindow передаёт итоговые сигналы completed/failed; cancelled не уведомляет. Доставка зависит от настроек Windows, отключения режима «Не беспокоить» и наличия системного трея.

## Интеграция Windows v0.3.2

`windows_shell.py` задаёт AppUserModelID до QApplication и запускает создание ярлыка в фоне. Ярлык вызывает `scripts/launch.vbs`, который скрыто запускает существующий PowerShell-лаунчер с обновлениями; `START.bat` остаётся диагностическим входом. `ui/log_dock.py` читает последние 128 КиБ выбранного журнала раз в секунду только при открытой панели. Файлы логов сохраняются независимо от панели.

## Историческая схема v0.2.4

```text
PySide6 Desktop UI
  |-- Dashboard / New Task / Queue
  |-- Immersive Clips Feed (portrait 9:16 QVideoWidget + vertical feedback rail)
  |-- Learning / Streamers / Settings / Diagnostics
  |
v
Application Services
  |-- JobService / ClipService / LibraryService
  |-- ConfigStore / SQLite
  |
v
ClipProcessingWorker (QThread)
  |-- yt-dlp: completed YouTube/Twitch VOD
  |-- FFmpeg: source -> mono 16 kHz WAV
  |-- Faster-Whisper: CPU int8 transcription
  |-- CandidateFinder: transcript + RMS baseline scoring
  |-- FFmpeg: render MP4 clips
  |-- SQLite: clip metadata + feature snapshots
  |
v
Vertical Clips Feed -> Like / Dislike / Download -> SQLite feedback + feature snapshot
```

## Слои

### UI (`clipbot/ui`)

Визуализирует задания, прогресс и клипы; тяжёлая обработка не выполняется в GUI thread. `ClipProcessingWorker` передаёт прогресс через Qt signals. Clips Feed использует QMediaPlayer и портретный QVideoWidget, вертикальную action rail и навигацию колесом/перетаскиванием/клавишами. При открытии вкладки текущий клип запускается автоматически, при уходе с вкладки воспроизведение ставится на паузу.

### Services (`clipbot/services`)

`JobService` отвечает за очередь, статусы, повтор и удаление завершённых с ошибкой/отменённых заданий. `ClipService` сохраняет клипы, оценки и признаки. `LibraryService` обслуживает файловую библиотеку.

### Processing (`clipbot/processing`)

`clip_worker.py` — единый orchestration worker первой версии. `candidate_finder.py` — детерминированная базовая оценка. AI-движки будущих этапов не загружаются вместе с приложением.

### Persistence (`clipbot/database.py`)

SQLite WAL, foreign keys, busy timeout. Миграции добавляют поля в jobs/feedback и таблицу clips, не удаляя старые данные. `feedback.features_json` хранит признаки клипа в момент оценки. Повторный запуск задания использует стабильный ID `job_id + порядковый номер`, чтобы повторная генерация обновляла записи, а не дублировала их.

## Конвейер обработки

1. `yt-dlp` проверяет и скачивает доступный VOD. Для YouTube полный extractor support требует `yt-dlp-ejs` и поддерживаемый JavaScript runtime. В requirements используется `yt-dlp[default]`; launcher ищет Deno, FFmpeg и FFprobe в PATH, WinGet Links и каталогах portable-пакетов WinGet; при отсутствии пары FFmpeg/FFprobe пытается установить статическую сборку Gyan.FFmpeg, затем Gyan.FFmpeg.Shared. Пути передаются процессу ClipBot без изменения постоянного PATH Windows; imageio-ffmpeg остаётся резервом для локальной обработки.
2. Путь конечного контейнера берётся из результата yt-dlp; если он отсутствует, используется резервный поиск файла. Это уменьшает риск выбрать раздельный video-only/audio-only компонент вместо склеенного VOD.
3. FFmpeg извлекает моно WAV 16 кГц PCM 16-bit.
4. Faster-Whisper `base` либо `small` выполняется на CPU int8, распознаёт сегменты и таймкоды.
5. RMS читается из WAV небольшими односекундными порциями. CandidateFinder оценивает речевую плотность, маркеры реакции, пунктуацию, среднюю энергию и аудиопики.
6. Выбранные диапазоны рендерятся в MP4 H.264/AAC до выбранного размера/формата. Несовпадающий формат вписывает кадр с полями, сохраняя HUD/всю сцену.
7. SQLite сохраняет путь, таймкоды, оценку, текст транскрипта и feature snapshot.

## Обучение

Сейчас лайк/дизлайк создаёт метку и сохраняет JSON-признаки. Это не обучение LLM и не переобучение модели после каждого клика. CatBoost будет добавлен отдельно после сбора репрезентативной выборки, с разбиением на train/validation и сравнением с baseline.

## Данные

- `data/clipbot.sqlite3` — очередь, клипы, обратная связь, профили.
- `data/output/` — готовые клипы.
- `data/temp/jobs/<id>/` — исходник и временный WAV во время обработки; при успехе папка удаляется. После ошибки/отмены файлы сохраняются для диагностики/возможного ручного восстановления.
- `data/sources/<id>/` — исходный VOD, если включён `keep_source`.
- `models/whisper/` — локальные веса Whisper.
- `logs/` — журналы.
- `config.json` — локальные настройки.

Все перечисленные runtime-данные исключены из Git.

## Ресурсы и ограничения

- Один тяжёлый job за раз.
- По умолчанию резерв свободного места — 60 ГБ; лимит временных данных — 40 ГБ.
- Whisper работает на CPU int8 в v0.2.0; CUDA ускорение не включено.
- Активные трансляции не поддерживаются — только завершённые VOD/клипы.
- Некоторые YouTube/Twitch VOD требуют авторизации; cookies-файл хранится локально и не загружается на сторонние серверы ClipBot.
- В v0.2.0 нет анализа чата, YAMNet/Silero, Qwen, Qwen-VL, face tracking, динамических субтитров и CatBoost.

## Runtime discovery (v0.2.4)

`runtime_tools.py` ищет FFmpeg/FFprobe/Deno по переменным окружения, PATH, WinGet Links и WinGet Packages. Для yt-dlp передаётся `ffmpeg_location`, если найдена системная пара. Страница Diagnostics показывает статус и версию компонентов, полный путь доступен в tooltip. Launcher поддерживает существующие 64-битные CPython 3.12–3.14 и переиспользует совместимую `.venv`; пользовательский PATH Windows не изменяется.

## UI styling

Clips Feed uses a portrait player stage (9:16), clip metadata to its left and vertical Like/Dislike/Download controls to its right. Navigation uses mouse wheel, vertical drag, Up/Down and PageUp/PageDown. The feed is paused while another page is active.


Не назначать background всем `QWidget`: это рисует прямоугольный фон под каждым `QLabel`. Корневой фон задаётся `QMainWindow`/`CentralRoot`; текстовые виджеты прозрачны.


## UI theming (v0.2.5)

`clipbot/ui/styles.py` exposes `stylesheet_for_theme("dark" | "light")`. The selected theme is persisted in `config.json`, applied immediately from Settings, and can be toggled from the main header. Theme colors derive from Color Hunt palette #08D9D6, #252A34, #FF2E63, #EAEAEA.

## Вход аудио Whisper (v0.2.6)
FFmpeg → WAV mono PCM16 16 kHz → processing/whisper_audio.py (блочное чтение и нормализация в непрерывный float32 ndarray) → Faster-Whisper. PyAV остаётся транзитивной зависимостью, но декодер не вызывается на этом пути. Массив требует около 220 MiB RAM на час записи, отдельно от памяти модели и VAD.

## Вертикальная композиция v0.2.7
processing/vertical_layout.py строит filter_complex для центра кадра и второго участка исходника (split → crop/scale → overlay или vstack). Оригинальный звук маппится один раз. UI vertical_settings.py выполняет геометрический предпросмотр и сохраняет нормализованный прямоугольник; профили пока глобальные.

## v0.2.9 — лента
ui/feed_geometry.py рассчитывает размеры плеера и боковых панелей с учётом доступного окна. Кадр строго 9:16, без верхнего лимита высоты. Стили изменены только для ленты.


## v0.2.11 — экспорт через браузер
clipbot/services/browser_export.py: проверка локальных путей, объединение подписи TikTok, запуск официальных страниц через системный браузер. PublishingPage отвечает за буфер обмена и пользовательские действия. Не читает сессию браузера; OAuth API и ComfyUI остаются отдельными интеграциями.


## v0.2.12 — локальный генератор превью
clipbot/services/preview_runtime.py управляет отдельной portable-сборкой, проверкой SHA-256, докачкой, распаковкой через tar.exe, собственным loopback-процессом и рабочим графом SDXL. PreviewTask в PublishingPage выполняет работу вне GUI, сигналы передают стадии/проценты скачивания, Event обеспечивает отмену. MainWindow не позволяет запускать очередь и превью одновременно; при закрытии активного генератора нужна отмена. После PNG или ошибки собственный процесс останавливается в finally.


## v0.2.13 — очистка хранилища
clipbot/services/cleanup.py формирует CleanupPlan из БД и контролируемых папок, защищает пути лайкнутых файлов, распознаёт имена автоматически созданных роликов и UUID-кэши, избегает symlink/junction. MainWindow проверяет отсутствие активных задач, показывает подтверждение, освобождает медиаплеер и обновляет страницы. Execute повторно сверяет план в транзакции SQLite BEGIN IMMEDIATE, удаляет только обычные файлы и успешные записи, сообщает ошибки. Полная очистка при успехе удаляет задания с сохранением feedback по ON DELETE SET NULL.


## v0.2.14 — улучшенный превьюмейкер
preview_prompt.py выделяет надпись, лениво загружает локальный CTranslate2 OPUS-MT INT8 и применяет стилевые суффиксы. preview_runtime.py выбирает checkpoint/граф txt2img или LoadImage→ImageScale→VAEEncode→KSampler (img2img), при необходимости извлекает реальный кадр FFmpeg во временный input directory. PreviewTask выполняет перевод и GPU-генерацию последовательно. preview_caption.py использует Qt QPainterPath для читаемой кириллицы и композиции пользовательских изображений, не меняя оригинал.


## v0.2.16 — автоподбор
При первом запуске определяется CPU/RAM/NVIDIA VRAM/драйвер/диск. Whisper CPU int8: base/small/medium/large-v3-turbo; SDXL только при рекомендованной конфигурации NVIDIA (от 6 ГиБ, RAM от 16 ГиБ, драйвер от 580 — консервативный порог). Модели скачиваются по запросу, не при установке. Повторный подбор в настройках; после него перезапуск. AMD/Intel GPU и SD 1.5 пока не интегрированы. Проверка реальной производительности Windows не выполнена.


## v0.3.0
v0.3.0: clip_worker → smart_candidates (аудио/речь/визуальные признаки, разнообразный shortlist) → local_ai (изолированный loopback Ollama, JSON, 3 кадра) → learning (CPU NumPy логистическая регрессия, holdout по VOD, DB ranker_state) → subtitles (ASS word timestamps) → FFmpeg (NVENC/CPU). SQLite v4, additive migrations; feedback.source_group переживает очистку. Кеш в temp/jobs/<id>: transcript.json, candidates.json. Модели Ollama в models/ollama. Падение AI ведёт к резервному отбору с записью в clipbot.log.
