from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, Signal, QRect
from PySide6.QtGui import QPainter, QColor, QBrush, QPen

class HeatmapTimeline(QWidget):
    time_clicked = Signal(float)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(60)
        self.duration = 1.0
        self.current_time = 0.0
        self.segments = [] # List of segments with timestamps and scores
        self.setMouseTracking(True)

    def set_duration(self, duration):
        if duration > 0:
            self.duration = duration
            self.update()

    def set_current_time(self, current_time):
        self.current_time = current_time
        self.update()

    def set_segments(self, segments):
        self.segments = segments
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        w = self.width()
        h = self.height()
        
        # Background
        painter.setBrush(QColor(30, 30, 30))
        painter.drawRect(0, 0, w, h)
        
        # Draw Heatmap
        if self.segments:
            for seg in self.segments:
                # Assuming seg = {"start": float, "end": float, "score": float, "color": str}
                start_x = (seg['start'] / self.duration) * w
                end_x = (seg['end'] / self.duration) * w
                rect_w = max(2, end_x - start_x)
                
                # Color based on score (heat) and provided hex
                alpha = int(seg.get('score', 0.5) * 255)
                color_hex = seg.get('color', '#007bff')
                qcolor = QColor(color_hex)
                qcolor.setAlpha(alpha)
                
                painter.setBrush(qcolor)
                painter.setPen(Qt.NoPen)
                painter.drawRect(start_x, 5, rect_w, h - 10)
        
        # Current Time Indicator (Playhead)
        if self.duration > 0:
            playhead_x = (self.current_time / self.duration) * w
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawLine(playhead_x, 0, playhead_x, h)
            
            # playhead top triangle
            painter.setBrush(QColor(255, 255, 255))
            from PySide6.QtCore import QPointF
            painter.drawPolygon([
                QPointF(playhead_x - 5, 0),
                QPointF(playhead_x + 5, 0),
                QPointF(playhead_x, 8)
            ])
            
        painter.end()

    def mousePressEvent(self, event):
        if self.duration > 0:
            x = event.position().x()
            timestamp = (x / self.width()) * self.duration
            self.time_clicked.emit(timestamp)
