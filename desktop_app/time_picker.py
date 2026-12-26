"""Two independent wheels and an exact keyboard time editor."""
from PySide6.QtCore import Qt, QTime, QRectF, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QWidget, QTimeEdit
from .core.calculations import parse_time


class TimeEdit(QTimeEdit):
    def __init__(self):
        super().__init__()
        self.setButtonSymbols(QTimeEdit.NoButtons)
        self.setAlignment(Qt.AlignCenter)
        self.setDisplayFormat("HH:mm")
        self.setKeyboardTracking(False)
        self.setMinimumWidth(100)

    def setText(self, value):
        t = parse_time(value)
        self.setTime(QTime(t.hour, t.minute))


class Wheel(QWidget):
    def __init__(self, editor, hours):
        super().__init__()
        self.editor = editor
        self.hours = hours
        self.setFixedSize(54, 78)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("上下拖动或滚轮选择，点击上下数字微调。左侧可直接输入分钟。")
        self.anchor = None
        self.dragged = False
        self.pending = self.offset = 0
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(110)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self.shift)
        editor.timeChanged.connect(lambda _: self.update())

    def shift(self, offset):
        self.offset = offset
        self.update()

    def value(self, steps):
        t = self.editor.time()
        if self.hours:
            return (t.hour() + steps) % 24
        m = t.minute()
        if not steps:
            return m
        return ((m + (4 if steps < 0 else 0)) // 5 + steps) * 5 % 60

    def step(self, steps):
        t = self.editor.time()
        v = self.value(steps)
        self.editor.setTime(QTime(v, t.minute()) if self.hours else QTime(t.hour(), v))

    def settle(self, offset):
        self.slide.stop()
        self.slide.setStartValue(float(offset))
        self.slide.setEndValue(0.0)
        self.slide.start()

    def wheelEvent(self, event):
        self.pending += event.angleDelta().y()
        n = int(self.pending / 120)
        self.pending -= n * 120
        if n:
            self.step(-n)
            self.settle(-16 if n > 0 else 16)
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.slide.stop()
            self.anchor = event.position().y()
            self.dragged = False
            self.shift(0)

    def mouseMoveEvent(self, event):
        if self.anchor is None:
            return
        delta = event.position().y() - self.anchor
        if abs(delta) > 4:
            self.dragged = True
        n = round(delta / 26)
        if n:
            self.step(-n)
            self.anchor += n * 26
        self.shift(delta - n * 26)

    def mouseReleaseEvent(self, event):
        if self.anchor is None:
            return
        self.anchor = None
        n = int(event.position().y() // 26) - 1
        if not self.dragged and n:
            self.step(n)
            self.settle(n * 20)
        else:
            self.settle(self.offset)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(29, 158, 191, 40))
            p.drawRoundedRect(0, 26, 54, 26, 8, 8)
            for i in range(-2, 3):
                y = 26 * i + self.offset
                p.setOpacity(max(.2, 1 - abs(y) / 54))
                p.setPen(self.palette().windowText().color())
                font = p.font()
                font.setPixelSize(16)
                font.setBold(abs(y) < 13)
                p.setFont(font)
                p.drawText(QRectF(0, 26 + y, 54, 26), Qt.AlignCenter, f"{self.value(i):02d}")
