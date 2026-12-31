"""One-time visual calibration of a streamer's portrait crop."""
from __future__ import annotations

import subprocess

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ..config import ConfigStore
from ..processing.vertical_layout import DEFAULT_RECT, validated_rect
from ..runtime_tools import find_ffmpeg_pair


def _fit(image: QImage, bounds: QRectF) -> QRectF:
    scale = min(bounds.width() / image.width(), bounds.height() / image.height())
    w, h = image.width() * scale, image.height() * scale
    return QRectF(bounds.center().x() - w / 2, bounds.center().y() - h / 2, w, h)


def _cover(source: QRectF, target: QRectF) -> QRectF:
    ratio = target.width() / target.height()
    w = min(source.width(), source.height() * ratio)
    h = min(source.height(), source.width() / ratio)
    return QRectF(source.center().x() - w / 2, source.center().y() - h / 2, w, h)


class FramePreview(QWidget):
    rect_selected = Signal(list)

    def __init__(self, portrait=False):
        super().__init__()
        self.portrait = portrait
        self.image = QImage()
        self.region = DEFAULT_RECT.copy()
        self.content_region = [0,0,100,100]
        self.selection = "avatar"
        self.mode = "center"
        self.percentage = 30
        self._start = None
        self._display = QRectF()
        self.setMinimumSize(140 if portrait else 280, 270)
        self.setMaximumHeight(330)

    def set_image(self, image):
        self.image = image
        self.update()

    def set_layout(self, mode, rect, percentage, content_rect=None):
        self.mode, self.region, self.percentage = mode, list(rect), percentage
        self.content_region = list(content_rect or [0,0,100,100])
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        bounds = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        painter.fillRect(bounds, QColor("#252525"))
        if self.image.isNull():
            painter.setPen(QColor("#EAEAEA"))
            painter.drawText(bounds, int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
                             "Загрузи кадр стрима" if not self.portrait else "Предпросмотр 9:16")
            return
        src = QRectF(self.image.rect())
        x, y, w, h = self.region
        region = QRectF(src.width()*x/100, src.height()*y/100, src.width()*w/100, src.height()*h/100)
        cx,cy,cw,ch=self.content_region
        content=QRectF(src.width()*cx/100,src.height()*cy/100,src.width()*cw/100,src.height()*ch/100)
        if not self.portrait:
            self._display = _fit(self.image, bounds)
            painter.drawImage(self._display, self.image, src)
            d = self._display
            if self.content_region!=[0,0,100,100] or self.selection=="content":
                painter.setPen(QPen(QColor("#EEEEEE"),3,Qt.PenStyle.DashLine))
                painter.drawRect(QRectF(d.x()+d.width()*cx/100,d.y()+d.height()*cy/100,d.width()*cw/100,d.height()*ch/100))
            if self.mode != "center":
                area = QRectF(d.x()+d.width()*x/100, d.y()+d.height()*y/100, d.width()*w/100, d.height()*h/100)
                painter.setPen(QPen(QColor("#A5A5A5"), 3))
                painter.drawRect(area)
            return
        height = min(bounds.height(), bounds.width()*16/9)
        width = height*9/16
        target = QRectF(bounds.center().x()-width/2, bounds.center().y()-height/2, width, height)
        bottom = height*self.percentage/100
        if self.mode == "panel":
            top_area = QRectF(target.x(), target.y(), width, height-bottom)
            avatar_area = QRectF(target.x(), top_area.bottom(), width, bottom)
            painter.drawImage(top_area, self.image, _cover(content, top_area))
            painter.drawImage(avatar_area, self.image, _cover(region, avatar_area))
        else:
            painter.drawImage(target, self.image, _cover(content, target))
            if self.mode == "overlay" and region.width() > 0 and region.height() > 0:
                scale = min(width/region.width(), bottom/region.height())
                aw, ah = region.width()*scale, region.height()*scale
                avatar_area = QRectF(target.center().x()-aw/2, target.bottom()-ah, aw, ah)
                painter.drawImage(avatar_area, self.image, region)

    def _point(self, event):
        d = self._display
        p = event.position()
        return (max(0, min(100, round((p.x()-d.x())/d.width()*100))),
                max(0, min(100, round((p.y()-d.y())/d.height()*100))))

    def mousePressEvent(self, event):
        if not self.portrait and not self.image.isNull() and self._display.contains(event.position()) and event.button() == Qt.MouseButton.LeftButton:
            self._start = self._point(event)

    def mouseMoveEvent(self, event):
        if self._start is not None:
            self._select(self._point(event))

    def mouseReleaseEvent(self, event):
        if self._start is not None:
            self._select(self._point(event))
            self._start = None

    def _select(self, end):
        a, b = self._start, end
        x, y = min(a[0], b[0]), min(a[1], b[1])
        w, h = abs(a[0]-b[0]), abs(a[1]-b[1])
        if w >= 2 and h >= 2:
            self.rect_selected.emit([x, y, w, h])


class VerticalSettings(QWidget):
    saved = Signal()

    def __init__(self, config: ConfigStore, standalone=True):
        super().__init__()
        self.config = config
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        self.mode = QComboBox()
        for title, value in (
            ("Основное видео · на весь экран", "center"),
            ("Основное видео + камера поверх снизу", "overlay"),
            ("Основное видео сверху + камера снизу", "panel"),
        ):
            self.mode.addItem(title, value)
        idx = self.mode.findData(config.get("vertical_layout_mode", "center"))
        self.mode.setCurrentIndex(max(0, idx))
        form.addRow("Композиция", self.mode)
        self.height = QSpinBox()
        self.height.setRange(15, 45)
        self.height.setSuffix(" %")
        self.height.setValue(int(config.get("avatar_height", 30)))
        form.addRow("Высота зоны аватара", self.height)
        row = QHBoxLayout()
        try:
            rect = validated_rect(config.get("avatar_rect", DEFAULT_RECT))
        except (ValueError, TypeError):
            rect = DEFAULT_RECT
        self.spins = []
        for label, value, minimum, maximum in zip(("X", "Y", "Ширина", "Высота"), rect, (0,0,2,2), (98,98,100,100)):
            row.addWidget(QLabel(label))
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setSuffix("%")
            spin.setValue(value)
            self.spins.append(spin)
            row.addWidget(spin)
        form.addRow("Область в исходнике", row)
        self.content_rect=list(config.get("content_rect",[0,0,100,100]))
        self.selection=QComboBox()
        self.selection.addItem("Камера / аватар (бирюзовая рамка)","avatar")
        self.selection.addItem("Основное видео (розовая рамка)","content")
        form.addRow("Какую область выделить",self.selection)
        reset=QPushButton("Основное видео: весь исходный кадр")
        reset.clicked.connect(self._reset_content)
        form.addRow("",reset)
        root.addLayout(form)

        tip = QLabel("1. Открой скриншот или видео. 2. Выбери область камеры и выдели её мышью. 3. Переключись на основное видео и выдели нужную область. 4. Проверь предпросмотр справа и сохрани.")
        tip.setWordWrap(True)
        tip.setObjectName("Subtitle")
        root.addWidget(tip)
        choose = QPushButton("Открыть кадр или видео для настройки")
        choose.clicked.connect(self._choose_image)
        root.addWidget(choose)
        preview = QHBoxLayout()
        self.source = FramePreview()
        self.composition = FramePreview(portrait=True)
        preview.addWidget(self.source, 3)
        preview.addWidget(self.composition, 2)
        root.addLayout(preview)
        if standalone:
            save = QPushButton("Сохранить вертикальный монтаж")
            save.setObjectName("PrimaryButton")
            save.clicked.connect(self._save)
            root.addWidget(save)
        self.source.rect_selected.connect(self._selection_rect)
        self.selection.currentIndexChanged.connect(self._refresh)
        self.mode.currentIndexChanged.connect(self._refresh)
        self.height.valueChanged.connect(self._refresh)
        for spin in self.spins:
            spin.valueChanged.connect(self._refresh)
        self._refresh()

    def _rect(self):
        return [spin.value() for spin in self.spins]

    def _reset_content(self):
        self.content_rect=[0,0,100,100]
        self._refresh()

    def _selection_rect(self,rect):
        if self.selection.currentData()=="content":
            self.content_rect=list(validated_rect(rect))
            self._refresh()
        else: self._set_rect(rect)

    def _set_rect(self, rect):
        if self.mode.currentData() == "center":
            self.mode.setCurrentIndex(self.mode.findData("overlay"))
        for spin, value in zip(self.spins, rect):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self._refresh()

    def _refresh(self):
        mode = self.mode.currentData()
        self.height.setEnabled(mode != "center")
        for spin in self.spins:
            spin.setEnabled(mode != "center")
        try:
            rect = validated_rect(self._rect())
        except (ValueError, TypeError):
            return
        self.source.selection=self.selection.currentData()
        self.source.set_layout(mode, rect, self.height.value(),self.content_rect)
        self.composition.set_layout(mode, rect, self.height.value(),self.content_rect)

    def _choose_image(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Выбрать кадр или запись", str(self.config.path_value("temp_dir")),
            "Кадры и видео (*.png *.jpg *.jpeg *.webp *.bmp *.mp4 *.mkv *.webm *.mov *.ts);;Все файлы (*.*)",
        )
        if not filename:
            return
        image = QImage(filename)
        if image.isNull():
            try:
                ffmpeg, _ = find_ffmpeg_pair()
                if not ffmpeg:
                    import imageio_ffmpeg
                    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                completed = subprocess.run(
                    [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", filename, "-frames:v", "1",
                     "-vf", "scale=1280:-2", "-f", "image2pipe", "-vcodec", "png", "pipe:1"],
                    capture_output=True, timeout=30, check=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                image = QImage.fromData(completed.stdout, b"PNG")
            except Exception as exc:
                QMessageBox.warning(self, "Не удалось открыть кадр", str(exc))
                return
        if image.isNull():
            QMessageBox.warning(self, "Не удалось открыть кадр", "Файл не содержит доступного изображения.")
            return
        self.source.set_image(image)
        self.composition.set_image(image)

    def values(self):
        return dict(vertical_layout_mode=self.mode.currentData(),
                    avatar_rect=list(validated_rect(self._rect())),
                    avatar_height=self.height.value(),content_rect=list(validated_rect(self.content_rect)))

    def load_values(self, values, clear_preview=False):
        self.content_rect=list(validated_rect(values.get("content_rect",[0,0,100,100])))
        self.selection.setCurrentIndex(0)
        self.mode.setCurrentIndex(max(0,self.mode.findData(values.get("vertical_layout_mode","center"))))
        self.height.setValue(int(values.get("avatar_height",30)))
        for spin,value in zip(self.spins,validated_rect(values.get("avatar_rect",DEFAULT_RECT))):
            spin.setValue(value)
        if clear_preview:
            self.source.set_image(QImage())
            self.composition.set_image(QImage())
        self._refresh()

    def _save(self):
        try:
            rect = validated_rect(self._rect())
        except (ValueError, TypeError) as exc:
            QMessageBox.warning(self, "Проверь область", str(exc))
            return
        self.config.data.update(self.values())
        self.config.save()
        self.saved.emit()
        QMessageBox.information(self, "Сохранено", "Новые вертикальные клипы будут монтироваться по этой настройке.")
