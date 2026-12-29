from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ...config import ConfigStore
from .common import muted_label, page_heading, panel
from ..vertical_settings import VerticalSettings


class SettingsPage(QWidget):
    settings_saved = Signal()
    theme_changed = Signal(str)
    notifications_changed = Signal()
    notification_test_requested = Signal()

    def __init__(self, config: ConfigStore) -> None:
        super().__init__()
        self.config = config
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(26, 22, 26, 24)
        content_layout.setSpacing(14)
        scroll.setWidget(content)
        root.addWidget(scroll)
        content_layout.addLayout(page_heading("Настройки", "Внешний вид, хранение файлов, доступ к исходникам и защита SSD."))

        appearance, appearance_layout = panel("Внешний вид", self)
        appearance_layout.addWidget(muted_label(
            "Выбери оформление приложения. Изменение применяется сразу и сохраняется для следующего запуска."
        ))
        appearance_form = QFormLayout()
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Тёмная", "dark")
        self.theme_combo.addItem("Светлая", "light")
        current_theme = str(config.get("theme", "dark"))
        theme_index = self.theme_combo.findData(current_theme)
        self.theme_combo.setCurrentIndex(theme_index if theme_index >= 0 else 0)
        appearance_form.addRow("Тема приложения", self.theme_combo)
        appearance_layout.addLayout(appearance_form)
        content_layout.addWidget(appearance)
        self.theme_combo.currentIndexChanged.connect(self._save_theme)

        notifications, notifications_layout = panel("Уведомления Windows", self)
        self.notifications_check = QCheckBox("Уведомлять о готовых нарезках и ошибках")
        self.notifications_check.setChecked(bool(config.get("desktop_notifications", True)))
        notifications_layout.addWidget(self.notifications_check)
        notifications_layout.addWidget(muted_label(
            "Системное уведомление появится даже при свёрнутом РезняБоте. "
            "Проверь, разрешены ли уведомления в Windows и отключён ли режим «Не беспокоить»."
        ))
        self.notification_test = QPushButton("Проверить уведомления")
        self.notification_test.setEnabled(self.notifications_check.isChecked())
        notifications_layout.addWidget(self.notification_test)
        self.notification_test.clicked.connect(lambda _checked=False: self.notification_test_requested.emit())
        self.notifications_check.toggled.connect(self._save_notifications)
        content_layout.addWidget(notifications)

        hardware, hardware_layout = panel("Автоподбор моделей", self)
        self.hardware_label = muted_label(str(config.get("hardware_summary", "Профиль не определён")))
        hardware_layout.addWidget(self.hardware_label)
        hardware_layout.addWidget(muted_label("Подбор учитывает CPU, RAM, NVIDIA, драйвер и диск. Модели скачиваются при первом использовании. После повторного подбора перезапусти приложение."))
        scan = QPushButton("Проверить компьютер заново")
        def rescan():
            from ...hardware_profile import detect_profile, apply_profile
            profile = detect_profile()
            apply_profile(config, profile)
            self.hardware_label.setText(profile["hardware_summary"] + " · Whisper: " + profile["whisper_model_default"])
            QMessageBox.information(self,"Профиль обновлён","Перезапусти приложение для применения новых рекомендаций.")
        scan.clicked.connect(rescan)
        hardware_layout.addWidget(scan)
        speech = QComboBox()
        speech.addItem("Авто · NVIDIA CUDA / CPU", "auto")
        speech.addItem("Только CPU", "cpu")
        speech.setCurrentIndex(max(0, speech.findData(config.get("speech_backend", "auto"))))
        speech.currentIndexChanged.connect(lambda _: config.set("speech_backend", speech.currentData()))
        hardware_layout.addWidget(muted_label("Распознавание речи: CUDA при наличии совместимых библиотек и свободной VRAM, иначе CPU."))
        hardware_layout.addWidget(speech)
        backend = QComboBox()
        for label, value in [("Авто / NVIDIA", "auto"), ("AMD / Intel · DirectML (своя сборка)", "directml"), ("AMD ROCm / Intel XPU · нативный (своя сборка)", "native"), ("CPU · медленно (своя сборка)", "cpu")]:
            backend.addItem(label, value)
        backend.setCurrentIndex(max(0, backend.findData(config.get("preview_backend", "auto"))))
        backend.currentIndexChanged.connect(lambda _: config.set("preview_backend", backend.currentData()))
        hardware_layout.addWidget(muted_label("Движок обложек. Для AMD/Intel требуется заранее установленная совместимая portable-сборка ComfyUI и SDXL."))
        hardware_layout.addWidget(backend)
        custom = QLineEdit(str(config.get("preview_custom_root", "")))
        custom.setPlaceholderText("Путь к своей portable-сборке ComfyUI (необязательно)")
        custom.editingFinished.connect(lambda: config.set("preview_custom_root", custom.text().strip()))
        hardware_layout.addWidget(custom)
        browse = QPushButton("Выбрать папку ComfyUI")
        def pick_runtime():
            folder = QFileDialog.getExistingDirectory(self, "Папка ComfyUI")
            if folder:
                custom.setText(folder)
                config.set("preview_custom_root", folder)
        browse.clicked.connect(pick_runtime)
        hardware_layout.addWidget(browse)
        content_layout.addWidget(hardware)
        intelligence, intel_layout=panel("Умный отбор и субтитры",self)
        mode=QComboBox()
        for title,key in [("Быстрый · речь и звук","fast"),("Умный · кадры + локальная AI","smart"),("Максимум · кадры каждую секунду + AI","deep")]:
            mode.addItem(title,key)
        mode.setCurrentIndex(max(0,mode.findData(config.get("analysis_mode","smart"))))
        mode.currentIndexChanged.connect(lambda _:config.set("analysis_mode",mode.currentData()))
        intel_layout.addWidget(mode)
        intel_layout.addWidget(muted_label("В умном режиме Ollama и Qwen скачиваются один раз при первой обработке. Если AI недоступна, отбор продолжится по локальным признакам и причина будет в журнале."))
        vision=QComboBox()
        vision.addItem("Qwen2.5-VL 3B · от 6 ГБ VRAM (рекомендуется для 5060)","qwen2.5vl:3b")
        vision.addItem("Qwen2.5-VL 7B · от 12 ГБ VRAM","qwen2.5vl:7b")
        vision.setCurrentIndex(max(0,vision.findData(config.get("vision_model","qwen2.5vl:3b"))))
        vision.currentIndexChanged.connect(lambda _:config.set("vision_model",vision.currentData()))
        intel_layout.addWidget(vision)
        subtitle=QComboBox()
        for title,key in [("Акцент · белый/жёлтый, активное слово","pop"),("Бирюзовый · фирменный","turquoise"),("Минимализм · белый","minimal"),("Без субтитров","off")]:
            subtitle.addItem(title,key)
        subtitle.setCurrentIndex(max(0,subtitle.findData(config.get("subtitles","pop"))))
        subtitle.currentIndexChanged.connect(lambda _:config.set("subtitles",subtitle.currentData()))
        intel_layout.addWidget(muted_label("Субтитры вшиваются поверх готовой композиции, активное слово выделяется. При вертикальном монтаже размещаются над аватаром."))
        intel_layout.addWidget(subtitle)
        personalized=QComboBox()
        personalized.addItem("Обучаться на моих оценках",True)
        personalized.addItem("Только универсальный отбор",False)
        personalized.setCurrentIndex(0 if config.get("personal_ranking",True) else 1)
        personalized.currentIndexChanged.connect(lambda _:config.set("personal_ranking",personalized.currentData()))
        intel_layout.addWidget(personalized)
        encoder=QComboBox()
        encoder.addItem("Монтаж: NVIDIA NVENC / CPU автоматически","auto")
        encoder.addItem("Монтаж: CPU (libx264)","cpu")
        encoder.setCurrentIndex(max(0,encoder.findData(config.get("encoding_backend","auto"))))
        encoder.currentIndexChanged.connect(lambda _:config.set("encoding_backend",encoder.currentData()))
        intel_layout.addWidget(encoder)
        content_layout.addWidget(intelligence)
        vertical, vertical_layout = panel("Вертикальный монтаж · 9:16", self)
        self.vertical_settings = VerticalSettings(config)
        self.vertical_settings.saved.connect(self.settings_saved.emit)
        vertical_layout.addWidget(self.vertical_settings)
        content_layout.addWidget(vertical)

        storage, storage_layout = panel("Папки", self)
        self.output_label = QLabel()
        self.output_label.setWordWrap(True)
        choose_button = QPushButton("Выбрать папку экспорта")
        storage_layout.addWidget(QLabel("Готовые ролики сохраняются сюда:"))
        storage_layout.addWidget(self.output_label)
        storage_layout.addWidget(choose_button)
        choose_button.clicked.connect(self._choose_output)
        content_layout.addWidget(storage)

        access, access_layout = panel("Доступ к защищённым записям", self)
        access_layout.addWidget(muted_label(
            "Для некоторых приватных, возрастных или подписных записей может потребоваться файл cookies в формате Netscape. "
            "Он содержит активную сессию аккаунта — храни его только на своём ПК и никогда не отправляй другим людям."
        ))
        cookies_row = QHBoxLayout()
        self.cookies_input = QLineEdit(str(config.get("cookies_file", "") or ""))
        self.cookies_input.setPlaceholderText("Не выбран · необязательно")
        self.cookies_input.setReadOnly(True)
        self.cookies_button = QPushButton("Выбрать cookies.txt")
        self.cookies_clear_button = QPushButton("Очистить")
        cookies_row.addWidget(self.cookies_input, 1)
        cookies_row.addWidget(self.cookies_button)
        cookies_row.addWidget(self.cookies_clear_button)
        access_layout.addLayout(cookies_row)
        self.cookies_button.clicked.connect(self._choose_cookies)
        self.cookies_clear_button.clicked.connect(lambda: self.cookies_input.clear())
        content_layout.addWidget(access)

        limits, limits_layout = panel("Ограничения диска", self)
        form = QFormLayout()
        self.warning_spin = QSpinBox()
        self.warning_spin.setRange(20, 1000)
        self.warning_spin.setSuffix(" ГБ")
        self.warning_spin.setValue(int(config.get("disk_warning_gb", 100)))
        self.reserve_spin = QSpinBox()
        self.reserve_spin.setRange(10, 500)
        self.reserve_spin.setSuffix(" ГБ")
        self.reserve_spin.setValue(int(config.get("disk_reserve_gb", 60)))
        self.temp_spin = QSpinBox()
        self.temp_spin.setRange(5, 500)
        self.temp_spin.setSuffix(" ГБ")
        self.temp_spin.setValue(int(config.get("max_temp_gb", 40)))
        form.addRow("Предупреждать при свободном месте меньше", self.warning_spin)
        form.addRow("Неприкосновенный резерв", self.reserve_spin)
        form.addRow("Лимит временных файлов", self.temp_spin)
        limits_layout.addLayout(form)
        save = QPushButton("Сохранить настройки")
        save.setObjectName("PrimaryButton")
        limits_layout.addWidget(save)
        save.clicked.connect(self._save)
        content_layout.addWidget(limits)

        download, download_layout = panel("Скорость загрузки", self)
        download_layout.addWidget(muted_label(
            "Количество фрагментов HLS/DASH, загружаемых одновременно. "
            "Большее значение может ускорить загрузку Twitch/YouTube, "
            "но фактическая скорость зависит от сервера и интернет-канала. "
            "Изменение применяется к следующим заданиям, текущая загрузка не меняется."
        ))
        download_form = QFormLayout()
        self.concurrent_fragments_combo = QComboBox()
        self.concurrent_fragments_combo.addItem("1 — максимально надёжно", 1)
        self.concurrent_fragments_combo.addItem("4 — сбалансировано (рекомендуется)", 4)
        self.concurrent_fragments_combo.addItem("6 — быстрее", 6)
        self.concurrent_fragments_combo.addItem("8 — интенсивно", 8)
        current_fragments = max(1, min(8, int(config.get("download_concurrent_fragments", 4))))
        index = self.concurrent_fragments_combo.findData(current_fragments)
        self.concurrent_fragments_combo.setCurrentIndex(index if index >= 0 else 1)
        download_form.addRow("Параллельных фрагментов", self.concurrent_fragments_combo)
        download_layout.addLayout(download_form)
        download_save = QPushButton("Сохранить скорость загрузки")
        download_save.setObjectName("PrimaryButton")
        download_layout.addWidget(download_save)
        download_save.clicked.connect(self._save_download_settings)
        content_layout.addWidget(download)

        content_layout.addStretch(1)
        self._refresh_output_label()

    def _save_notifications(self, enabled: bool) -> None:
        self.config.set("desktop_notifications", enabled)
        self.notification_test.setEnabled(enabled)
        self.notifications_changed.emit()

    def _save_theme(self) -> None:
        theme = str(self.theme_combo.currentData() or "dark")
        self.config.set("theme", theme)
        self.theme_changed.emit(theme)

    def _save_download_settings(self) -> None:
        value = int(self.concurrent_fragments_combo.currentData())
        self.config.set("download_concurrent_fragments", value)
        QMessageBox.information(
            self,
            "Сохранено",
            f"Параллельная загрузка: {value}. Настройка применится к следующим заданиям.",
        )
        self.settings_saved.emit()

    def _refresh_output_label(self) -> None:
        self.output_label.setText(str(self.config.path_value("output_dir")))

    def _choose_output(self) -> None:
        current = str(self.config.path_value("output_dir"))
        folder = QFileDialog.getExistingDirectory(self, "Папка экспорта", current)
        if folder:
            self.config.set("output_dir", folder)
            self._refresh_output_label()
            self.settings_saved.emit()

    def _choose_cookies(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Выбрать файл cookies в формате Netscape", "", "Cookies (*.txt);;Все файлы (*.*)"
        )
        if path:
            self.cookies_input.setText(path)

    def _save(self) -> None:
        if self.reserve_spin.value() >= self.warning_spin.value():
            QMessageBox.warning(self, "Проверь лимиты", "Неприкосновенный резерв должен быть меньше порога предупреждения.")
            return
        self.config.set("disk_warning_gb", self.warning_spin.value())
        self.config.set("disk_reserve_gb", self.reserve_spin.value())
        self.config.set("max_temp_gb", self.temp_spin.value())
        self.config.set("cookies_file", self.cookies_input.text().strip())
        QMessageBox.information(self, "Сохранено", "Настройки сохранены локально.")
        self.settings_saved.emit()
