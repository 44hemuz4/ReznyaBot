"""Lightweight Mono Glass: native Qt styles only.

The names are kept for existing page layouts. No Python painting, backdrop
sampling, clipping paths, blur, resize hooks, or scrollbar connections.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QWidget

class GlassBackdrop(QWidget):
    def __init__(self,theme="dark",parent=None):
        super().__init__(parent)
        self.setObjectName("CentralRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.theme=""
        self.generation=0
        self.set_theme(theme)

    def set_theme(self,theme):
        theme=theme if theme in ("light","dark") else "dark"
        if theme==self.theme:return
        self.theme=theme
        self.generation+=1

class GlassPanel(QFrame):
    """Native QFrame using shared QSS rather than a Python paintEvent."""
    pass
