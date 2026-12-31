"""Short transition over one flat surface, never the entire widget tree."""
import ctypes
import os
from PySide6.QtCore import QEasingCurve, QEvent, QTimer, QVariantAnimation, Qt
from PySide6.QtWidgets import QLabel, QGraphicsOpacityEffect


def motion_enabled():
    if os.name == "nt":
        try:
            enabled = ctypes.c_int()
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
                return bool(enabled.value)
        except (OSError, AttributeError):
            pass
    return True


class PageTransition(QLabel):
    """Cover incomplete page content until its first data batch is ready."""
    def __init__(self, stack):
        super().__init__(stack)
        self.stack = stack
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setOpacity(1.0)
        self.effect.setEnabled(False)
        self.setGraphicsEffect(self.effect)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(150)
        self.animation.setStartValue(1.0)
        self.animation.setEndValue(0.0)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.effect.setOpacity)
        self.animation.finished.connect(self.finish)
        self.hint = QTimer(self)
        self.hint.setSingleShot(True)
        self.hint.setInterval(180)
        self.hint.timeout.connect(lambda: self.setText("Загружаю страницу…"))
        stack.installEventFilter(self)
        self.hide()

    def set_theme(self, theme):
        self.setStyleSheet("background: #ececec; color: #585858;" if theme == "light"
                           else "background: #141414; color: #bababa;")

    def begin(self, theme):
        self.finish()
        self.set_theme(theme)
        self.setGeometry(self.stack.rect())
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.show()
        self.raise_()
        self.hint.start()

    def reveal(self):
        self.hint.stop()
        self.setText("")
        # Do not animate an invisible or minimized window, and cap the
        # temporary compositor surface on high-DPI/4K displays.
        window = self.window()
        pixels = self.width()*self.height()*self.devicePixelRatioF()**2
        if not self.isVisible() or window.isMinimized() or pixels > 2_500_000 or not motion_enabled():
            self.finish()
            return
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.raise_()
        self.effect.setOpacity(1.0)
        self.effect.setEnabled(True)
        self.animation.start()

    def finish(self):
        self.hint.stop()
        self.animation.stop()
        self.hide()
        self.setText("")
        self.effect.setEnabled(False)
        self.effect.setOpacity(1.0)

    def eventFilter(self, watched, event):
        if watched is self.stack and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.stack.rect())
        return super().eventFilter(watched, event)
