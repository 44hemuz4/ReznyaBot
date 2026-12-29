# Current handoff — 0.2.15
Windows 11 desktop PySide6 app, local processing. START.bat. RTX 5060 8 GB, 32 GB RAM. Keep existing data/config/models when updating. No paid APIs or video editor. Twitch/YouTube VOD → Whisper/heuristics → FFmpeg 9:16 split 63/37 (avatar lower left) → rated feed → browser export. Preview: portable ComfyUI, SDXL/Juggernaut, local RU→EN, image reference, text/logo overlays. Current changes: ordered publishing steps, semantic button colors, random frame by default (manual/text-only alternatives). Smart frame ranking and permanent avatar profile not implemented. Windows GUI and real GPU generation require user testing. See PROJECT.md, ARCHITECTURE.md, CONFIG.md, CHANGELOG.md for details. Keep future responses concise and release full ZIPs.


## v0.2.16 — автоподбор
При первом запуске определяется CPU/RAM/NVIDIA VRAM/драйвер/диск. Whisper CPU int8: base/small/medium/large-v3-turbo; SDXL только при рекомендованной конфигурации NVIDIA (от 6 ГиБ, RAM от 16 ГиБ, драйвер от 580 — консервативный порог). Модели скачиваются по запросу, не при установке. Повторный подбор в настройках; после него перезапуск. AMD/Intel GPU и SD 1.5 пока не интегрированы. Проверка реальной производительности Windows не выполнена.

## v0.2.17
Whisper probes free NVIDIA VRAM and CTranslate2 CUDA support; retries on CPU on runtime failure, including lazy transcription. Existing queue/preview mutual exclusion retained. Settings offer CPU override and custom portable ComfyUI for DirectML, native ROCm/XPU, or CPU. Custom runtime and checkpoint must be installed separately; no automatic AMD/Intel installation or preview CPU retry yet. Windows GPU execution untested. Next: GitHub release/update mechanism, signed or hashed assets, preserve data and settings.
