"""24×24 QPainter 纤细线性图标。"""
from PySide6.QtCore import Qt, QSize, QPointF
from PySide6.QtGui import QPainter, QPen, QColor, QPainterPath, QPixmap, QIcon
from PySide6.QtWidgets import QToolButton

PATHS = {
 "copy":[("rect",(8,8,12,13,2)),("line",[(5,16),(4,16),(4,4),(15,4),(15,5)])],
 "chart":[("line",[(3,3),(3,20),(21,20)]),("line",[(6,15),(11,10),(15,13),(21,5)])],
 "overview":[("line",[(4,11),(12,4),(20,11)]),("line",[(6,10),(6,20),(10,20),(10,14),(14,14),(14,20),(18,20),(18,10)])],
 "calendar":[("rect",(4,6,16,15,3)),("line",[(4,10),(20,10)]),("line",[(8,3),(8,8)]),("line",[(16,3),(16,8)]),("circle",(8,13,1,1)),("circle",(12,13,1,1)),("circle",(16,13,1,1))],
 "courses":[("line",[(5,5),(19,5)]),("line",[(5,10),(19,10)]),("line",[(5,15),(15,15)]),("circle",(4,5,1,1)),("circle",(4,10,1,1)),("circle",(4,15,1,1))],
 "salary":[("circle",(3,3,18,18)),("line",[(12,7),(12,17)]),("line",[(8,9),(12,7),(16,9)]),("line",[(8,14),(12,17),(16,14)])],
 "ai":[("line",[(12,2),(14,9),(21,12),(14,14),(12,22),(10,14),(3,12),(10,9),(12,2)]),("line",[(19,3),(19,7)]),("line",[(17,5),(21,5)])],
 "backup":[("line",[(12,16),(12,4)]),("line",[(8,8),(12,4),(16,8)]),("line",[(5,14),(5,19),(19,19),(19,14)])],
 "settings":[("circle",(3,3,18,18)),("circle",(9,9,6,6)),("line",[(12,2),(12,5)]),("line",[(12,19),(12,22)]),("line",[(2,12),(5,12)]),("line",[(19,12),(22,12)])],
 "add":[("line",[(12,5),(12,19)]),("line",[(5,12),(19,12)])],
 "search":[("circle",(3,3,13,13)),("line",[(15,15),(21,21)])],
 "export":[("line",[(12,3),(12,15)]),("line",[(7,10),(12,15),(17,10)]),("line",[(4,15),(4,20),(20,20),(20,15)])],
 "edit":[("line",[(4,17),(4,20),(7,20),(19,8),(16,5),(4,17)]),("line",[(14,7),(17,10)])],
 "delete":[("line",[(4,7),(20,7)]),("line",[(8,7),(8,4),(16,4),(16,7)]),("line",[(6,7),(7,20),(17,20),(18,7)])],
 "theme":[("circle",(4,4,16,16)),("circle",(8,8,8,8))],
 "open":[("line",[(14,4),(20,4),(20,10)]),("line",[(20,4),(10,14)]),("line",[(18,13),(18,19),(5,19),(5,6),(11,6)])],
}

from PySide6.QtCore import QRectF

PATHS["previous"] = [("line",[(15,5),(8,12),(15,19)])]
PATHS["next"] = [("line",[(9,5),(16,12),(9,19)])]
PATHS["panel"] = [("rect",(3,4,18,16,3)), ("line",[(9,4),(9,20)])]

def render_icon(name, color="#2563EB", size=24):
    pixmap = QPixmap(size*3, size*3)
    pixmap.setDevicePixelRatio(3)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(size/24, size/24)
        painter.setPen(QPen(QColor(color), 1.75, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for kind, data in PATHS[name]:
            if kind == "line":
                path = QPainterPath(QPointF(*data[0]))
                for point in data[1:]:
                    path.lineTo(QPointF(*point))
                painter.drawPath(path)
            elif kind == "circle":
                painter.drawEllipse(QRectF(*data))
            elif kind == "rect":
                painter.drawRoundedRect(QRectF(*data[:4]), data[4], data[4])
    return QIcon(pixmap)

class IconButton(QToolButton):
    def __init__(self,name,color="#2563EB",size=22,parent=None):
        super().__init__(parent)
        self.setIcon(render_icon(name,color,size))
        self.setIconSize(QSize(size,size))
        self.setFixedSize(size+14,size+14)
