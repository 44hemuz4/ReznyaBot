"""Deterministic title and optional logo composition using Qt's font renderer."""
from pathlib import Path
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QImage, QPainter, QPainterPath, QFont, QFontMetrics, QPen, QColor


def compose_cover(source, output, caption="", position="top", logos=()):
    image = QImage(str(source))
    if image.isNull():
        raise ValueError("Не удалось прочитать изображение для обложки.")
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    width, height = image.width(), image.height()
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    try:
        # Transparent files supplied by the user preserve the actual logos.
        for index, logo_path in enumerate(logos[:2]):
            if not logo_path:
                continue
            logo = QImage(str(logo_path))
            if logo.isNull():
                raise ValueError("Не удалось прочитать логотип.")
            logo = logo.scaled(int(width*.23), int(height*.19), Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
            margin = int(min(width, height)*.035)
            x = margin if index==0 else width-logo.width()-margin
            painter.drawImage(x, margin if caption.strip() and position=="bottom" else height-logo.height()-margin, logo)
        if caption.strip():
            words=caption.strip().split()
            max_width=width*.88
            font=QFont("Segoe UI")
            font.setWeight(QFont.Weight.Black)
            size=max(16,int(min(width,height)*.15))
            while size>=10:
                font.setPixelSize(size)
                metrics=QFontMetrics(font)
                lines=[]; line=""
                for word in words:
                    trial=(line+" "+word).strip()
                    if line and metrics.horizontalAdvance(trial)>max_width:
                        lines.append(line); line=word
                    else: line=trial
                if line: lines.append(line)
                if (all(metrics.horizontalAdvance(v)<=max_width for v in lines)
                        and len(lines)*metrics.height()<=height*.30):
                    break
                size-=2
            else:
                raise ValueError("Надпись слишком длинная для обложки. Сократи текст.")
            margin=int(height*.045)
            y=margin+metrics.ascent() if position=="top" else height-margin-(len(lines)-1)*metrics.height()-metrics.descent()
            for line in lines:
                path=QPainterPath()
                path.addText(QPointF(0,0),font,line)
                bounds=path.boundingRect()
                path.translate((width-bounds.width())/2-bounds.left(),y)
                pen=QPen(QColor("#15151A")); pen.setWidthF(max(2,size*.09)); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.setBrush(QColor("#FFED48"))
                painter.drawPath(path)
                y+=metrics.height()
    finally:
        painter.end()
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    temporary=output.with_name(output.name+".tmp")
    if not image.save(str(temporary),"PNG"):
        raise OSError("Не удалось сохранить обложку.")
    temporary.replace(output)
    return str(output)
