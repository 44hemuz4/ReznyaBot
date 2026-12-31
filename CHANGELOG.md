# CHANGELOG.md

Краткие патчноуты на русском. Для каждого нового номера версии добавляется раздел `## [X.Y.Z] — Название`: что добавлено, изменено и исправлено (только применимые пункты). Его содержимое автоматически публикуется в GitHub Releases.

## [0.6.3] — Performance и память

- Отложенная загрузка данных открытой вкладки; фоновые изменения объединяются, скрытые вкладки не обновляются.
- В ленте чтение SQLite, поиск, сортировка и проверка файлов перенесены в фон; устаревшие результаты отбрасываются. Список библиотеки сканируется в фоне.
- Видеоплеер создаётся только для выбранного клипа, декодер и список освобождаются при уходе из ленты. Компактные SQL-выборки не держат транскрипты и черновики без необходимости.
- Обновление очереди меняет существующие ячейки вместо пересоздания; освобождаются завершённые задачи публикации и ресурсы Whisper после распознавания.
- Статическое Mono Glass сохранено; модели и качество обработки не изменены.


## [0.6.2] — Mono Glass и исправление зависаний

- Тёмная и светлая чёрно-белые темы, округлённые стеклянные поверхности со статическими бликами. Цвет — только у ключевых действий.
- Убран тяжёлый композитор размытия и отрисовка фона в Python; нет живого размытия или непрерывной анимации.
- Нативные панели Qt; диагностика и проверка железа в фоновых одиночных задачах, чтение только хвоста журнала. Отмена проверок при закрытии.
- Видео, очередь, модели и данные не изменены.


## [0.6.1] — Читаемые переключатели

- Чекбоксы и радиокнопки имеют явные контуры и видимые выбранные состояния в обеих темах. Нативное взаимодействие сохранено.

## [0.6.0] — Midnight Glass

- Единая с ЧатЛовцом и StreamVAR тёмная и светлая палитра, стеклянные поверхности с настоящим размытием внутреннего фона и верхняя текстовая навигация.
- Обновлены все десять разделов, поля, кнопки, списки, диалоги и состояния фокуса; основной функционал, видеоплеер, профили и базы сохранены.
- Кэш фона и размытия создаётся при смене темы, без непрерывного рендеринга и захвата экрана.
- Сохранён режим чистого закрытия с остановкой обработки и принадлежащих приложению процессов. Добавлены проверки смены темы и доступности вкладок.

## [0.5.0] — Midnight Ember и чистое завершение

- Обновлены все разделы, тёмная и светлая темы: графит, коралл, мята, скруглённые панели и компактная навигация.
- Крестик вместо сворачивания в трей завершает работу. Активная задача ставится на паузу, черновик сохраняется, AI и обновления отменяются.
- Контролируются собственные дочерние FFmpeg/Ollama/другие медиа-процессы; при зависании предусмотрен аварийный выход с восстановлением очереди при запуске.
- Заблокирован повторный запуск из одной папки; уменьшены повторные перерисовки очереди и опрос оборудования.

## [0.4.5] — Качественные AI-описания
- Исправлено попадание инструкции генерации в описание. Ответ с инструкцией, длинной дословной цитатой речи, слишком коротким текстом или некорректными полями отклоняется. Одна автоматическая повторная попытка; при повторном сбое черновик остаётся прежним.
- Описание — авторский мини-анонс в 2–4 фразах, со стилем «Мемный», «Лаконичный» или «Цепляющий», вместо сухого пересказа.
- Во все предложенные названия добавляются 1–3 коротких релевантных хештега, включая известную игру при наличии явного игрового профиля. Дубликаты и длинные теги фильтруются, заголовок вместе с тегами не превышает 100 символов.
- Увеличено поле описания; для сохранённых описаний с признаками старой инструкции показана подсказка о перегенерации. Старые черновики не удаляются.
- Добавлены регрессионные тесты на ошибку из пользовательского скриншота, повторную генерацию, стиль и хештеги. Реальное качество Qwen требует проверки.

## [0.4.4] — AI-заполнение публикации
- «Публикация → AI-заполнение»: до трёх вариантов русского названия, короткое описание и релевантные хештеги по речи, игровому профилю и выборочным кадрам готового клипа.
- Три тона: цепляющий, мемный, лаконичный. Выбор варианта названия, повторная генерация и отдельное копирование хештегов. Результат редактируется вручную.
- Используется имеющаяся локальная Qwen через Ollama без платного API; при первом использовании может понадобиться загрузка модели. Нет статистики поисковых запросов, оценки популярности тегов или гарантий просмотров.
- Генерация в фоне с отменой, без параллельной нарезки. При ошибке черновик не перезаписывается. Название, описание и варианты сохраняются в SQLite отдельно от исходного названия клипа.
- Обновлены инструкции и тесты. Реальное качество модели и Windows требуют проверки.

## [0.4.3] — Публикация без превьюмейкера
- Полностью убран генератор обложек, его настройки, журнал, переводчик промптов и подсказки для генерации из анализа клипов.
- Переработана публикация: фильтр канала и статуса, выбор клипа, проверка наличия файла, название/описание, необязательная готовая обложка, кнопки YouTube/TikTok, ручная отметка публикации. API оставлен в дополнительной секции.
- Автоматическая очистка встроенных кешей удалённого генератора и его старых модулей после обновления. Объём освобождённого места — в журнале. Пользовательские файлы, внешние установки, остальные модели и база не удаляются; занятые/защищённые пути пропускаются.
- Обновлены инструкции и тесты. Реальную работу на Windows необходимо проверить.

## [0.4.2] — Автоматический поиск стримера
- Три пресета каналов: VTuber, Стример (веб-камера, включая Just Chatting), Кастомный. Нет жёсткой привязки к углу. Дополнительные настройки свёрнуты.
- Автоматический поиск локальной Qwen на трёх разнесённых кадрах VOD, проверка согласованности минимум двух рамок; одна область применяется ко всем вертикальным клипам задачи. Основное видео сверху, модель или камера снизу.
- VTuber: локальный компактный образец внешности сохраняется для следующих записей; кнопка сброса образца. Веб-камера определяется по виду отдельной области, без идентификации человека.
- При отсутствии подтверждённой области или ошибке AI — монтаж по центру с сообщением в очереди. Поиск экспериментальный, возможны ошибки на сложных сценах и смене компоновки внутри записи.
- Кастомный: две независимые зоны на кадре, инструкция, цветные рамки и предпросмотр. Старые профили остаются кастомными, настройки и оценки сохраняются.
- 150 автоматических тестов, включая реальные FFmpeg-кадры, Qt и имитацию ответов AI. Качество реального Qwen и Windows необходимо проверить на записях пользователя.

## [0.4.1] — Профили каналов
- Новый раздел «Профили каналов» вместо профилей стримеров: создание, редактирование, удаление и быстрое переключение между каналами.
- Шаблоны «Игровой» (аватар слева снизу) и «IRL» (камера справа сверху), индивидуальная визуальная настройка области исходного кадра, вертикальной композиции, субтитров и AI-контекста.
- Независимые настройки числа, длительности, формата, качества, распознавания речи, игрового профиля, приоритета моментов и сокращения пауз.
- Выбранный профиль запоминается; настройки сохраняются в каждой новой задаче. Изменения профиля не влияют на уже поставленные задания. Старые задания без снимка настроек продолжают использовать общие параметры.
- Очередь, лента и публикация показывают канал; фильтрация клипов и экспорт лайкнутых по профилю. Антидубликаты разделены по каналам. Общая история оценок и пути хранения остаются общими.
- Миграция SQLite сохраняет старые профили, задания и оценки; 143 автоматических теста, включая Qt и реальную проверку обрезки FFmpeg. Проверка на Windows остаётся необходимой.

## [0.4.0] — Комфорт и умная резня
- Очередь: подробный этап, скорость скачивания, примерное оставшееся время, CPU/RAM/NVIDIA, пауза и продолжение. Whisper сохраняет завершённые блоки; скачанный исходник и завершённые этапы переиспользуются. Незавершённый блок/этап может выполняться заново.
- Закрытие окна в трей, меню «Открыть / Пауза / Продолжить / Выйти», прогресс при наведении. Опциональный игровой режим по именам процессов: приостановка нарезки на безопасной точке и продолжение после выхода из игры.
- Менеджер локальных кешей моделей с размером, обновлением списка и удалением выбранной группы при простое. YAMNet включается/отключается в настройках.
- Лента: фильтры, поиск по речи и названию, сортировка, повтор, запоминание клипа, отмена оценки, массовый экспорт лайкнутых и отметка публикации (ручная для браузера, автоматическая после успешной загрузки через YouTube API).
- «Новая задача»: необязательный русский AI-промпт («сделай 1 клип, где я рейджу на тиммейтов»), явное число клипов в запросе учитывается. При наличии запроса нужен локальный Qwen; отбор лишь подтверждённых моделью кандидатов, возможен нулевой результат. Ручные таймкоды остаются явным исключением.
- Игровые профили Dota 2, Minecraft, шутеры, хорроры и другие игры; дополнительные признаки смеха и криков через локальный YAMNet ONNX (~15 МБ, проверка SHA-256, резервный акустический анализ).
- Улучшенные границы фраз, подавление дублей по таймкодам/тексту, включая предыдущую обработку того же VOD в том же формате; оценка потенциала 0–100 (редакторская эвристика, не прогноз просмотров).
- Опционально сокращаются длинные тихие участки без речи и движения; звук и уже вшитые субтитры синхронно сокращаются, исходник не меняется.
- Миграция SQLite без удаления старых оценок; ключи кеша учитывают анализ/промпт/настройки монтажа.
- Анализ чата и отдельный видеоредактор не добавлены. Windows/GPU, реальное качество AI и загрузка YAMNet требуют проверки на ПК пользователя.

## [0.3.3] — Уведомления Windows
- Системное уведомление о готовой нарезке с количеством роликов или об ошибке задания. Клик по уведомлению открывает ленту клипов или очередь.
- Переключатель и тест уведомлений в настройках. Включено по умолчанию. Отмена вручную не вызывает уведомления об ошибке.

## [0.3.2] — Windows и журнал
- Фирменная многоразмерная ICO-иконка для окна, панели задач и ярлыка; единый AppUserModelID.
- Автоматический ярлык «РезняБот» на рабочем столе, скрытый запуск с сохранением автообновления. START.bat остаётся для установки и диагностики.
- Встроенный сворачиваемый журнал приложения, запуска, Ollama и генератора превью: просмотр, автопрокрутка, копирование и открытие папки.

## [0.3.1] — Русификация
- Окно обновления: «Да», «Нет», «Показать подробности» и «Скрыть подробности» независимо от языка Windows.
- Русская локализация стандартных диалогов Qt при наличии встроенного языкового пакета.

## [0.3.0] — Умный отбор
- Каскад RMS/плотность речи → дешёвый анализ экрана → Qwen2.5-VL на выборочных кадрах и диалоге (Ollama локально, автоматическая попытка установки через WinGet).
- Оценка юмора, игрового события и контекста; корректировка границ, фильтр скучных кандидатов, AI-названия и подсказки для обложек. Возможен результат меньше запрошенного количества.
- Локальная логистическая регрессия NumPy по оценкам, групповая проверка по VOD; только при улучшении AUC включается персональный отбор. Это не LoRA и не обучение Qwen.
- Динамические ASS-субтитры по таймкодам слов; цветовые пресеты; NVENC с резервным libx264.
- Кеш транскрипции и плана для повтора задания; атомарные MP4; сохранение оценок при смене границ.
- Локальные видео без перемещения, ручные таймкоды, профиль/заметки стримера, приоритет типа моментов и резервная копия SQLite.
- Умный кадр и подготовка промпта превью с контекстом клипа, очистка резервных клипов.
- Чат стрима не анализируется. 114 тестов пройдено в Linux, включая реальные FFmpeg-кадры и ASS; Windows GPU, установка Ollama и качество на живых VOD требуют проверки.


## [0.2.14]
- Локальный перевод русского промпта OPUS-MT INT8.
- Референс-картинка или кадр клипа, реальный граф img2img, настройка силы.
- Игровой, мемный и эпичный пресеты, улучшенный sampler, два качества.
- Опциональная модель Juggernaut XL v9 с SHA-256.
- Автоматическое выделение надписей и наложение читаемой кириллицы, два пользовательских логотипа.
- 91 автоматический тест; GPU, перевод и GUI на Windows требуют проверки.

## [0.2.13]
- Усилен белый контур смайлика-логотипа.
- В библиотеку добавлены «Очистить · оставить лайкнутые» и «Очистить всё».
- План удаления, оценка размера, подтверждение, проверка активных задач и безопасное обновление БД.
- Сохранение обучающей истории, моделей, обложек и настроек; защищены чужие файлы и ссылки.
- 81 тест; проверка Windows предстоит.

## [0.2.12]
- Исправление WinError 10061: встроенная установка и запуск выделенного ComfyUI Portable для NVIDIA, SDXL.
- Проверка SHA-256, докачка, распаковка, статусы и отмена.
- Форматы 16:9 и 9:16, без ручного поля checkpoint.
- Завершение собственного процесса после прогона, запрет параллельной нарезки.
- 71 тест; реальная GPU-проверка Windows предстоит.

## [0.2.11]
- Основной экспорт в YouTube и TikTok через браузер без OAuth JSON.
- Копирование абсолютного пути к видео и обложке, метаданных и подписи TikTok; открытие папки.
- Автозаполнение метаданных при выборе клипа; обновление списка завершённых работ.
- API YouTube доступен в дополнительной секции. Финальная публикация вручную.
- 59 тестов, реальный Windows-интерфейс и сайт не проверены.

## [0.2.10]
- Логотип заменён на предоставленный стикер с прозрачным фоном и тонким белым контуром.
- Остальная логика v0.2.9 не менялась.


## [0.2.9] — адаптивная лента клипов
- Убрано ограничение плеера 700 px, видео использует свободную высоту и ширину окна, сохраняется 9:16.
- Боковая информация 218–420 px, кнопки 76×76 вместо 54×54; шрифты 14–29 px и увеличенный ползунок.
- Проверены 52 автоматических теста. Проверка реального интерфейса Windows предстоит.


## [0.2.7] — 2026-12-29
- Исходный пользовательский логотип (без изменения изображения, конвертация WebP → PNG).
- Вертикальные клипы без полей; три режима компоновки.
- Выбор области аватара мышью и координатами, предпросмотр, настройка высоты.
- 49 автоматических тестов, включая реальные FFmpeg-фильтры на синтетическом видео.


## [0.2.6] — 2026-12-29
- Исправлен путь загрузки аудио в Whisper: PCM16 → float32 NumPy, вместо PyAV decode_audio с несовместимым аргументом metadata_errors.
- Чтение PCM блоками с проверкой формата и отмены. NumPy указан в зависимостях.
- Новый логотип приложения и подпись «на тиктоки».
- Добавлены девять тестов (45 всего); фактический VOD-прогон на Windows ещё не выполнен.


## Full distribution (v0.2.5)
- Complete standalone source distribution with START.bat, dependencies, tests and all previous updates; no separate patches needed.
- Batch files use ASCII/CRLF and PowerShell startup uses UTF-8 BOM/CRLF for Windows PowerShell 5.1.
- The original failure at 47% remains undiagnosed because its log is unavailable.

## [0.2.5] — 2026-12-29 — Ребрендинг, темы и читаемость

### Added
- Application name changed to «РезняБот» in the window title, navigation brand, and user-facing UI labels.
- Added persistent dark/light theme selector in Settings and one-click theme toggle in the header.
- Applied the requested Color Hunt palette throughout the application: `#08D9D6`, `#252A34`, `#FF2E63`, `#EAEAEA`.
- Added the sidebar credit line: «навайбкодил 4hemuz4».
- Increased base typography, navigation labels, form controls, feed metadata, and secondary captions for readability.
- Replaced page-specific hardcoded colors with theme-aware style selectors.

### Preserved
- Existing SQLite database, download settings, FFmpeg/FFprobe discovery, queue, processing pipeline, and clips feed behavior.
- Current Python environment is not downgraded or recreated by this patch.


## [0.2.4] — 2026-12-29 — Consolidated feed, download speed and runtime tools

### Added
- Consolidated the TikTok-inspired short-video feed from v0.2.3 and parallel HLS/DASH fragment controls from v0.2.2.
- Added FFmpeg/FFprobe discovery in PATH, WinGet Links and WinGet portable package directories.
- Added static Gyan.FFmpeg WinGet installation with Gyan.FFmpeg.Shared fallback.
- Added runtime executable/version validation and explicit FFmpeg paths for yt-dlp and local rendering.
- Added FFmpeg, FFprobe and Deno status to the Diagnostics page; hover over status values to inspect their paths.
- Added Deno lookup in WinGet package directories.
- Launcher supports existing 64-bit CPython 3.12–3.14 environments and reuses a compatible `.venv`.
- Does not modify the persistent Windows PATH.

## [0.2.3] — 2026-12-29 — Immersive short-video feed

### Changed
- Replaced the clip dropdown + standard media player layout with a TikTok-inspired vertical feed: centered 9:16 player, creator-style clip details, and a vertical action rail on the right.
- Added mouse-wheel, vertical drag/swipe, and Up/Down/PageUp/PageDown navigation between clips.
- Added click-to-pause/resume and double-click-to-like interactions on the video surface.
- Feed autoplays when opened and pauses when the user leaves the feed page.
- Like/dislike feedback is immediate; dislike no longer interrupts browsing with a mandatory reason dialog. The existing feedback schema and feature snapshots remain unchanged.
- Added a dedicated empty state and active visual states for the Like/Dislike actions.
- Kept the v0.2.2 parallel fragment download setting (1/4/6/8, default 4).

## [0.2.2] — 2026-12-29 — Download acceleration

### Added
- Added configurable yt-dlp HLS/DASH fragment concurrency: 1, 4, 6, or 8 parallel fragments; default is 4.
- Setting is stored in `config.json` and applies to new download jobs only; it does not change an already running download.

## [0.2.1] — 2026-12-29 — Windows runtime compatibility update

### Fixed
- Launcher/runtime checks and clearer logging for Python and external tools. The user's successful install log later confirmed that Python 3.14.7 and the pinned dependency set installed in their environment; no runtime downgrade is required unless a concrete compatibility error appears.

## [0.2.0] — 2026-12-29 — Clip Collector Alpha

### Reliability
- The final yt-dlp output path is resolved from `filepath`/`requested_downloads` before fallback search to avoid selecting a video-only or audio-only component instead of the merged VOD.
- Partial MP4 files are removed on failed/cancelled rendering and are not registered as completed clips.

### Added
- Real pipeline: yt-dlp -> FFmpeg audio -> Faster-Whisper CPU int8 -> baseline candidate ranking -> FFmpeg MP4 rendering.
- Download of accessible completed YouTube/Twitch VODs, disk/temp checks, and optional local Netscape cookies file.
- Deno and Gyan FFmpeg/FFprobe auto-install through WinGet; imageio-ffmpeg fallback for local processing.
- Clips feed with QMediaPlayer/QVideoWidget, automatic next-clip behavior, Like/Dislike/Download.
- Feedback and feature snapshots stored in SQLite for future CatBoost training.
- Faster-Whisper `base`/`small` selection.
- WAV analysis in one-second chunks instead of loading the entire file into RAM.
- Stable clip IDs when rerunning the same job.
- Real queue worker and progress reporting; retry for failed/cancelled jobs.
- Additive migration from older SQLite schema.

### Not included yet
- Qwen/Qwen-VL, YAMNet, Silero VAD, chat analysis, CatBoost training, dynamic subtitles, face tracking/smart crop/zoom, active live stream capture.

## 0.1.3 — stylesheet fix
- Removed the generic QWidget background that painted a separate background behind every text widget.
- Root background is assigned to the app surface; QLabel/checkbox/radio stay transparent.

## 0.1.2 — Python runtime discovery
- Python discovery through the launcher, PATH, standard folders, and Windows registry.
- Optional Python 3.12 x64 installation through WinGet.

## 0.1.1 — Windows launcher fix
- START.bat and DIAGNOSTICS.bat use ASCII and delegate work to PowerShell.
- Added a separate launcher log.

## 0.1.0 — Desktop Foundation
- First PySide6 UI, SQLite, queue, profiles, library, and diagnostics.


## 0.2.8 experimental
- Default split layout 63/37, bottom-left crop.
- Publishing page, optional YouTube OAuth and local ComfyUI integration. See PUBLISHING_SETUP.md.

## 0.2.15
- Publishing workflow ordered by clip, cover, metadata, browser export.
- Semantic action colors in both themes; clearer queue and cleanup actions.
- Random clip frame reference by default; manual and text-only modes retained.


## v0.2.16 — автоподбор
При первом запуске определяется CPU/RAM/NVIDIA VRAM/драйвер/диск. Whisper CPU int8: base/small/medium/large-v3-turbo; SDXL только при рекомендованной конфигурации NVIDIA (от 6 ГиБ, RAM от 16 ГиБ, драйвер от 580 — консервативный порог). Модели скачиваются по запросу, не при установке. Повторный подбор в настройках; после него перезапуск. AMD/Intel GPU и SD 1.5 пока не интегрированы. Проверка реальной производительности Windows не выполнена.

## 0.2.17
- CUDA Whisper with free-VRAM check and CPU retry; CPU override in settings.
- Custom portable ComfyUI backend selection (experimental DirectML/native/CPU).
- Corrected stale release-version test. No automatic GPU driver or CUDA/cuDNN installation.

## v0.2.18

Проверка GitHub Releases, проверка SHA-256, установка при следующем START.bat, документация и workflow релизов.
