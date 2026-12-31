"""Midnight Glass for Qt. The wallpaper and blurred plate image are cached per theme."""
from __future__ import annotations
import math
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QScrollArea, QWidget

W,H=160,112

def mix(a,b,t):
    return tuple(round(x+(y-x)*t) for x,y in zip(a,b))

def wallpaper(theme):
    """Same field and diffuse diagonal reflection as ChatLovec/StreamVAR."""
    dark=theme=="dark"
    data=bytearray()
    for j in range(H):
        y=j/(H-1)
        for i in range(W):
            x=i/(W-1)
            if dark:
                c=mix((33,61,115),(8,13,28),min(1,y**1.25))
                right=math.exp(-((x-1.10)/.38)**2-((y-.35)/.48)**2)
                left=math.exp(-((x+.10)/.32)**2-((y-.62)/.28)**2)
                high=math.exp(-((x-.59)/.76)**2-((y+.22)/.42)**2)
                c=mix(c,(118,151,204),.80*right)
                c=mix(c,(80,112,164),.66*left)
                c=mix(c,(51,83,140),.38*high)
                arc=math.exp(-((y-(.82-.60*x+.10*x*x))/.12)**2)
                c=mix(c,(91,126,185),.13*arc)
            else:
                c=mix((187,204,226),(220,232,245),y)
                right=math.exp(-((x-1.04)/.44)**2-((y-.26)/.45)**2)
                left=math.exp(-((x-.05)/.40)**2-((y-.48)/.30)**2)
                bottom=math.exp(-((x-.73)/.65)**2-((y-1.08)/.25)**2)
                c=mix(c,(247,250,255),.88*right)
                c=mix(c,(154,181,212),.85*left)
                c=mix(c,(249,252,255),.70*bottom)
                arc=math.exp(-((y-(.80-.58*x+.12*x*x))/.10)**2)
                c=mix(c,(251,254,255),.26*arc)
            data.extend(c)
    return QImage(bytes(data),W,H,3*W,QImage.Format.Format_RGB888).copy()

def blurred_wallpaper(image):
    # Separable Gaussian convolution on the tiny backdrop, once per theme.
    # A radius of ~2 samples corresponds to roughly 12–18 display pixels.
    weights=(1,4,6,4,1)
    w,h=image.width(),image.height()
    src=image.convertToFormat(QImage.Format.Format_RGB888)
    pixels=bytes(src.constBits())
    stride=src.bytesPerLine()
    horizontal=bytearray(w*h*3)
    result=bytearray(w*h*3)
    for y in range(h):
        for x in range(w):
            for c in range(3):
                horizontal[(y*w+x)*3+c]=sum(
                    weight*pixels[y*stride+min(w-1,max(0,x+k-2))*3+c]
                    for k,weight in enumerate(weights))//16
    for y in range(h):
        for x in range(w):
            for c in range(3):
                result[(y*w+x)*3+c]=sum(
                    weight*horizontal[(min(h-1,max(0,y+k-2))*w+x)*3+c]
                    for k,weight in enumerate(weights))//16
    return QImage(bytes(result),w,h,3*w,QImage.Format.Format_RGB888).copy()

class GlassBackdrop(QWidget):
    """Opaque native window background, no desktop capture, timer or GPU effect."""
    def __init__(self,theme="dark",parent=None):
        super().__init__(parent)
        self.setObjectName("CentralRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.theme=""
        self.generation=0
        self.set_theme(theme)
    def set_theme(self,theme):
        theme=theme if theme in ("light","dark") else "dark"
        if theme==self.theme:return
        self.theme=theme
        app=QApplication.instance()
        if app:app.setProperty("glassTheme",theme)
        self.image=wallpaper(theme)
        self.blurred=blurred_wallpaper(self.image)
        self.generation+=1
        self.update()
        for plate in self.findChildren(GlassPanel):plate.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(QRectF(self.rect()),self.image)
        painter.end()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Background location changes only on actual window geometry changes.
        for plate in self.findChildren(GlassPanel):
            if plate.isVisible():plate.update()

class GlassPanel(QFrame):
    """A rounded plate using the actual blurred region beneath this widget."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self._scroll=None
    def _backdrop(self):
        parent=self.parentWidget()
        while parent is not None:
            if isinstance(parent,GlassBackdrop):return parent
            parent=parent.parentWidget()
        return None
    def showEvent(self,event):
        super().showEvent(event)
        if self._scroll is None:
            parent=self.parentWidget()
            while parent is not None:
                if isinstance(parent,QScrollArea):
                    self._scroll=parent
                    parent.verticalScrollBar().valueChanged.connect(self._scroll_changed)
                    parent.horizontalScrollBar().valueChanged.connect(self._scroll_changed)
                    break
                parent=parent.parentWidget()
    def _scroll_changed(self,value):
        self.update()
    def moveEvent(self,event):
        super().moveEvent(event)
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect=QRectF(self.rect()).adjusted(.7,.7,-.7,-.7)
        radius=min(28.,rect.width()/2,rect.height()/2)
        path=QPainterPath();path.addRoundedRect(rect,radius,radius)
        bg=self._backdrop()
        app=QApplication.instance()
        theme=bg.theme if bg else (app.property("glassTheme") if app else "dark")
        dark=theme!="light"
        painter.save();painter.setClipPath(path)
        if bg is not None and bg.width()>0 and bg.height()>0:
            pos=self.mapTo(bg,QPoint(0,0))
            source=QRectF(pos.x()*W/bg.width(),pos.y()*H/bg.height(),
                          self.width()*W/bg.width(),self.height()*H/bg.height())
            painter.drawImage(QRectF(self.rect()),bg.blurred,source)
        else:
            painter.fillRect(rect,QColor("#294779" if dark else "#E8F0FA"))
        tint=QLinearGradient(0,0,0,max(1,self.height()))
        tint.setColorAt(0,QColor(192,216,255,42) if dark else QColor(255,255,255,140))
        tint.setColorAt(1,QColor(11,19,43,33) if dark else QColor(235,244,255,62))
        painter.fillPath(path,QBrush(tint))
        painter.restore()
        rim=QLinearGradient(0,0,0,max(1,self.height()))
        rim.setColorAt(0,QColor(205,225,255,112) if dark else QColor(255,255,255,250))
        rim.setColorAt(1,QColor(205,225,255,56) if dark else QColor(255,255,255,150))
        painter.setPen(QPen(QBrush(rim),1.15))
        painter.drawPath(path)
        painter.end()
