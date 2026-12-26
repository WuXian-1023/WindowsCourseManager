"""Original vector companions, painted in logical coordinates."""
import math
import random
from time import monotonic
from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class Companions(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点一下，为今天加油")
        self.setAccessibleName("星角龙和桃桃")
        self.setFocusPolicy(Qt.StrongFocus)
        self.message = ""
        self.since = 0
        self.clock = QTimer(self)
        self.clock.setInterval(80)
        self.clock.timeout.connect(self.update)

    def showEvent(self, e):
        self.clock.start()

    def hideEvent(self, e):
        self.clock.stop()

    def enterEvent(self, e):
        self.cheer()

    def mousePressEvent(self, e):
        self.cheer()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return):
            self.cheer()
        else:
            super().keyPressEvent(e)

    def cheer(self):
        self.since = monotonic()
        choices = ["市一中、二中，加油！", "喝口水，休息一下吧", "今天也闪闪发光！", "数理老师，元气满满！"]
        if hasattr(self.owner, "pages"):
            page = self.owner.pages[2]
            if not page.data_dirty and not page.load_task.busy:
                choices.append(f"已记录 {len(page.all_rows)} 节课啦")
            if self.owner.stack.currentIndex() == 0:
                choices.append("本月 "+self.owner.pages[0].metrics[0].value.text())
        self.message = random.choice([x for x in choices if x != self.message])
        self.update()

    def paintEvent(self, event):
        if self.owner.isMinimized():
            return
        now = monotonic()
        elapsed = now - self.since
        scale = min(self.width()/208, self.height()/154)
        colors = self.owner.palette_tokens()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.translate((self.width()-208*scale)/2, (self.height()-154*scale)/2)
            p.scale(scale, scale)

            def oval(x, y, w, h, color):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(color))
                p.drawEllipse(QRectF(x, y, w, h))

            def curve(color, width, *pts):
                path = QPainterPath(QPointF(*pts[:2]))
                path.cubicTo(*pts[2:])
                p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)

            def face(x, y, blink):
                for dx in (-13, 13):
                    oval(x+dx*1.55-6, y+5, 12, 6, "#fa9980")
                    if blink:
                        curve("#462f31", 2, x+dx-3,y, x+dx-1,y-3, x+dx+1,y-3, x+dx+3,y)
                    else:
                        oval(x+dx-3.5,y-5,7,10,"#462f31")
                        oval(x+dx-2,y-4,2.7,3,"white")
                curve("#763f35",1.8,x-4,y+6,x-2,y+11,x+2,y+11,x+4,y+6)

            if elapsed < 3:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(colors["accent_soft"]))
                p.drawRoundedRect(8, 0, 192, 29, 14, 14)
                p.setPen(QColor(colors["accent"]))
                font = p.font()
                font.setPixelSize(13)
                p.setFont(font)
                p.drawText(QRectF(8,0,192,29),Qt.AlignCenter,self.message)
            for i, x in enumerate((59, 151)):
                oval(x-38,137,76,10,"#29288ca8")
                p.save()
                jump = max(0, math.sin(elapsed*7)) * 9 if elapsed < .45 else 0
                p.translate(x, math.sin(now*2+i)*2.5-jump)
                blink = elapsed < .2 or (now+i)%5 < .14
                if not i:
                    # Little amber triceratops with a sea-green frill and scarf.
                    curve("#ed9933",14,-22,119,-40,132,-46,115,-49,108)
                    for a in range(-3,4):
                        oval(32*math.sin(a*.55)-12,72-28*math.cos(a*.55)-9,25,27,"#43b8ac")
                    oval(-32,81,65,58,"#f5ab31")
                    oval(-22,94,46,43,"#fff2bb")
                    for s in (-1,1):
                        oval(s*20-12,127,24,14,"#ffc748")
                        oval(s*27-9,98,18,21,"#ffce56")
                    curve("#147c87",8,-23,97,-7,104,11,104,24,96)
                    oval(-37,49,74,51,"#ffcf4f")
                    for s in (-1,1):
                        oval(s*20-5,44,11,18,"#fff4cf")
                    oval(-22,80,44,19,"#ffe995")
                    face(0,75,blink)
                else:
                    oval(-29,88,58,50,"#ee8491")
                    oval(-19,95,38,33,"#fff4ea")
                    for s in (-1,1):
                        oval(s*16-11,127,22,14,"#ffd5af")
                        oval(s*28-9,91,18,18,"#ffe0bf")
                    oval(-39,43,78,59,"#faadb1")
                    oval(-33,54,66,48,"#ffe1bf")
                    curve("#77452e",3,-6,57,-15,47,12,47,1,59)
                    oval(-7,33,15,15,"#ffbd5b")
                    face(0,78,blink)
                p.restore()
