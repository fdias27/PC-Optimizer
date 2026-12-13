from collections import deque
from time import monotonic

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class PerformanceGraph(QWidget):

    def __init__(self):
        super().__init__()

        self.setMinimumHeight(180)

        self.current_metric = "CPU"

        self.history = {
            "CPU": deque(maxlen=120),
            "RAM": deque(maxlen=120),
            "GPU": deque(maxlen=120)
        }

        self.colors = {
            "CPU": "#A78BFA",
            "RAM": "#60A5FA",
            "GPU": "#C084FC"
        }

    def update_data(self, cpu, ram, gpu):
        now = monotonic()

        self.history["CPU"].append((now, cpu))
        self.history["RAM"].append((now, ram))
        self.history["GPU"].append((now, gpu))

        self.update()

    def set_metric(self, metric):
        self.current_metric = metric
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        left = 45
        right = self.width() - 15
        top = 15
        bottom = self.height() - 30

        width = right - left
        height = bottom - top

        painter.setFont(QFont("Segoe UI", 9))

        # Draw horizontal grid
        for percentage in [0, 25, 50, 75, 100]:
            y = bottom - (percentage / 100) * height

            painter.setPen(QPen(QColor("#303044"), 1))

            painter.drawLine(
                QPointF(left, y),
                QPointF(right, y)
            )

            painter.setPen(QColor("#9090A5"))
            painter.drawText(2, int(y) + 4, f"{percentage}%")

        # Draw time labels
        painter.setPen(QColor("#9090A5"))
        painter.drawText(left, bottom + 22, "60s ago")
        painter.drawText(right - 25, bottom + 22, "Now")

        # Get selected metric
        data = self.history[self.current_metric]
        color = QColor(self.colors[self.current_metric])

        now = monotonic()
        segments = []
        points = []

        for timestamp, value in data:

            age = now - timestamp

            if age > 60:
                continue

            if value is None:
                if points:
                    segments.append(points)
                    points = []

                continue

            x = right - (age / 60) * width
            y = bottom - (value / 100) * height

            points.append(QPointF(x, y))

        if points:
            segments.append(points)

        # Create gradient
        gradient = QLinearGradient(0, top, 0, bottom)

        top_color = QColor(color)
        top_color.setAlpha(160)

        middle_color = QColor(color)
        middle_color.setAlpha(90)

        bottom_color = QColor(color)
        bottom_color.setAlpha(15)

        gradient.setColorAt(0, top_color)
        gradient.setColorAt(0.85, middle_color)
        gradient.setColorAt(1, bottom_color)

        # Draw graph
        for points in segments:
            path = QPainterPath()
            path.moveTo(points[0])

            for point in points[1:]:
                path.lineTo(point)

            fill_path = QPainterPath(path)
            fill_path.lineTo(points[-1].x(), bottom)
            fill_path.lineTo(points[0].x(), bottom)
            fill_path.closeSubpath()

            painter.fillPath(fill_path, gradient)
            painter.setPen(QPen(color, 2.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

            painter.setBrush(color)
            painter.drawEllipse(points[-1], 3, 3)

        painter.end()
