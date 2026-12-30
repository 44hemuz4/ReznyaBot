# Handoff — 0.3.3

> Актуализация v0.4.3: превьюмейкер удалён. Описания его компонентов ниже относятся к прежним версиям; текущий порядок публикации — в PUBLISHING_SETUP.md.
Windows 11; RTX 5060 8GB + i7-14700KF + RAM 32GB. PySide6 desktop, START.bat, GitHub 44hemuz4/ReznyaBot. No chat analysis or paid APIs; no video editor.
VOD/local file → Whisper word timings → audio/visual proposals → local Ollama Qwen2.5-VL 3B (7B for high VRAM), JSON rating/bounds/title/cover → personal logistic model trained from ratings, group holdout by VOD → ASS & FFmpeg NVENC/CPU → rated feed → ComfyUI SDXL/Juggernaut, smart frame/refined prompt → browser export.
New modules: processing/{visual,smart_candidates,local_ai,subtitles}.py; services/learning.py. DB schema 4; migrations additive, ratings/source_group retained. Config: analysis_mode, vision_model, subtitles, personal_ranking, encoding_backend. Caches per job; no cloud inference. Manual timecodes/profile notes supported. First use may install Ollama and download models. On errors see logs/ollama.log and clipbot.log.
114 tests green locally on Linux incl. real FFmpeg ASS and frame analysis. Qwen/ComfyUI/Windows GUI/NVENC real execution unverified; prioritize user test on short VOD, then calibration with feedback. No claim of perfect gameplay recognition or true fine-tuning. Long compilation/automatic VOD monitor remain future work.

0.3.1: русские кнопки диалога обновления. 0.3.2: Windows ICO, AppUserModelID ReznyaBot.Desktop, scripts/create_shortcut.ps1 + launch.vbs (ярлык автоматически создаётся при запуске), встроенная панель журналов; START.bat сохранён как аварийный запуск. Проверить на Windows и сообщить об ошибках из журнала.

0.3.3: QSystemTrayIcon notifications (job completed/failed; click opens clips/queue), enabled by default via desktop_notifications; test button in Settings. Windows delivery depends on OS notifications and needs user verification.

Правило релизов: перед изменением VERSION добавлять краткий патчноут на русском в CHANGELOG.md (добавлено/изменено/исправлено). GitHub Actions публикует раздел соответствующей версии как описание релиза. README актуализируется вместе с функционалом.
