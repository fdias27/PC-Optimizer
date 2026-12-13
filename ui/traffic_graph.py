import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class TrafficGraph(QWidget):
    def __init__(self):
        super().__init__()
        self.points = []
        self.now = 0

        self.setMinimumHeight(175)

    def set_data(self, points, now, interval_ms=1000):
        self.points = list(points)
        self.now = now

        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        left, right, top, bottom = 64, self.width() - 15, 10, self.height() - 28
        if right <= left or bottom <= top:
            p.end()
            return
        peak = max([v for _, a, b in self.points for v in (a, b) if v is not None] + [0.1])
        power = 10 ** math.floor(math.log10(peak))
        scale = next(power * n for n in (1, 2, 5, 10) if power * n >= peak)
        for i in range(5):
            y = bottom - (bottom - top) * i / 4
            p.setPen(QPen(QColor("#343044"), 1))
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(QColor("#A1A1B5"))
            p.drawText(QRectF(0, y - 9, left - 7, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{scale*i/4:.3g}")
        p.drawText(QRectF(left, bottom + 5, 100, 20), Qt.AlignmentFlag.AlignLeft, "60s ago")
        p.drawText(QRectF(right - 80, bottom + 5, 80, 20), Qt.AlignmentFlag.AlignRight, "Now")
        for index, color in ((1, "#A78BFA"), (2, "#60A5FA")):
            path = QPainterPath()
            previous = None
            dots = []
            for row in self.points:
                stamp, value = row[0], row[index]
                if value is None or self.now - stamp > 60:
                    previous = None
                    continue
                point = QPointF(right - (self.now - stamp) / 60 * (right - left), bottom - value / scale * (bottom - top))
                if previous is None:
                    path.moveTo(point)
                    dots.append(point)
                else:
                    path.lineTo(point)
                previous = stamp
            p.setPen(QPen(QColor(color), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.setBrush(QColor(color))
            for point in dots:
                p.drawEllipse(point, 2, 2)
        p.end()
