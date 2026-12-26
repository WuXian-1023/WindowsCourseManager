"""课程统计与原生矢量图表。"""
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

from PySide6.QtCore import Qt, QPointF, QRectF, QDate
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import (QWidget, QComboBox, QLabel, QHBoxLayout, QVBoxLayout,
                               QDateEdit, QFrame, QToolTip, QScrollArea, QPushButton)

from .core.calculations import salary_for_month, parse_date, calculate_one_record
from .tasks import Task

DAY = timedelta(days=1)
WEEK = DAY * 7
DAYS = "一二三四五六日"


def limits(mode, today, custom):
    if mode == "本月":
        return today.replace(day=1), today.replace(day=monthrange(today.year, today.month)[1])
    if mode == "近 8 周":
        start = today - today.weekday()*DAY - 7*WEEK
        return start, start + 8*WEEK - DAY
    if mode == "本学期":
        year = today.year - int(today.month < 2)
        if 2 <= today.month <= 7:
            return date(year, 2, 1), date(year, 7, 31)
        return date(year, 8, 1), date(year+1, 1, 31)
    return custom if mode == "自定义" else (None, None)


def aggregate(rows, start, end, monthly=False):
    dated = [(parse_date(r["日期"]), r) for r in rows]
    whole = start is None
    if whole:
        dates = [d for d, _ in dated] or [date.today()]
        start = min(dates).replace(day=1)
        last = max(dates)
        end = last.replace(day=monthrange(last.year, last.month)[1])
    if start > end:
        raise ValueError("起始日期不能晚于结束日期")
    span = (end-start).days + 1
    previous = 0
    months = defaultdict(list)
    for d, row in dated:
        if not whole and 0 < (start-d).days <= span:
            previous += calculate_one_record(row)["总课时"]
        # 同周跨月时，保留前一个月末的首课用于信息费归属。
        months[d.year, d.month].append(row)
        if d.day + 6 > monthrange(d.year, d.month)[1]:
            following = d + 6*DAY
            months[following.year, following.month].append(row)

    def period(d):
        return d.replace(day=1) if monthly else d - d.weekday()*DAY

    trend = {}
    cursor = period(start)
    while cursor <= end:
        trend[cursor] = [0, 0]
        if (end-cursor).days < (monthrange(cursor.year, cursor.month)[1] if monthly else 7):
            break
        cursor = (cursor + 31*DAY).replace(day=1) if monthly else cursor + WEEK
    subjects = defaultdict(lambda: [0, 0])
    weekdays = [[0, 0] for _ in DAYS]
    hours = salary = 0
    cursor = start.replace(day=1)
    while cursor <= end:
        year, month = cursor.year, cursor.month
        last = cursor.replace(day=monthrange(year, month)[1])
        data = months[year, month]
        result = salary_for_month([r for r in data if parse_date(r["日期"]) <= end], year, month)
        if start <= cursor and last <= end:
            salary += result["total_salary"]
        else:
            # 用月内累计差值取得区间内首次上课信息费，不按天拆分固定工资。
            before = salary_for_month([r for r in data if parse_date(r["日期"]) < start], year, month)
            salary += result["lesson_salary"] + result["info_fee"] - before["lesson_salary"] - before["info_fee"]
        for row in result["rows"]:
            d = parse_date(row["日期"])
            if d < start:
                continue
            hours += row["总课时"]
            for pair in (trend[period(d)], subjects[row["学科"] or "未填写"], weekdays[d.weekday()]):
                pair[0] += row["总课时"]
                pair[1] += row["课时工资"]
        if last >= end:
            break
        cursor = last + DAY
    peak = max(range(7), key=lambda i: weekdays[i][0])
    return dict(hours=round(hours, 2), salary=round(salary, 2), mean=hours*7/span,
                delta=(hours/previous-1)*100 if previous else None,
                peak="周"+DAYS[peak] if hours else "—", start=start, end=end,
                trend=[(d.isoformat()[:7 if monthly else 10], *v) for d, v in trend.items()],
                subjects=[(k, *v) for k, v in sorted(subjects.items(), key=lambda x:-x[1][0])],
                weekdays=[("周"+k, *v) for k, v in zip(DAYS, weekdays)])


class Chart(QWidget):
    def __init__(self, window, title, kind):
        super().__init__()
        self.window, self.title, self.kind = window, title, kind
        self.points = []
        self.setMouseTracking(True)
        self.setMinimumHeight(208)

    def set_points(self, values):
        self.points = values
        if self.kind == "subjects":
            self.setMinimumHeight(max(208, 60 + 34*len(values)))
        self.update()

    def mouseMoveEvent(self, event):
        pt = event.position()
        if self.kind == "subjects":
            i = int((pt.y()-46)//34)
        else:
            i = int((pt.x()-20)*len(self.points)//max(1, self.width()-40))
        if 0 <= i < len(self.points):
            name, h, s = self.points[i]
            QToolTip.showText(event.globalPosition().toPoint(), f"{name}   {h:.2f} 课时   ¥{s:,.2f}", self)
        else:
            QToolTip.hideText()

    def paintEvent(self, event):
        c = self.window.palette_tokens()
        blue = QColor(c["accent"])
        teal = QColor("#17B7AD" if c["name"]=="dark" else "#00897F")
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            font = p.font()
            font.setFamilies(["Cascadia Mono","JetBrains Mono","Consolas","DejaVu Sans Mono","Microsoft YaHei UI"])
            p.setFont(font)
            p.setPen(QColor(c["line"]))
            p.setBrush(QColor(c["surface"]))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1), 10, 10)
            p.setPen(QColor(c["text"]))
            p.drawText(18, 28, self.title)
            if not self.points or not any(h or s for _,h,s in self.points):
                p.setPen(QColor(c["muted"]))
                p.drawText(self.rect(), Qt.AlignCenter, "暂无授课数据")
                return
            w, bottom = self.width()-40, self.height()-32
            if self.kind == "subjects":
                th = sum(h for _,h,_ in self.points) or 1
                ts = sum(s for _,_,s in self.points) or 1
                for i, (name, h, s) in enumerate(self.points):
                    y = 46 + 34*i
                    p.setPen(QColor(c["text"]))
                    p.drawText(16, y+16, p.fontMetrics().elidedText(name, Qt.ElideRight, 74))
                    for j, (value, color) in enumerate(((h/th, blue),(s/ts,teal))):
                        p.fillRect(QRectF(96,y+j*10,(w-135)*value,7),color)
                        p.setPen(color)
                        p.drawText(w-33, y+7+j*14, f"{value:.1%}")
                return
            scale = max(h for _,h,_ in self.points) or 1
            income = max(s for _,_,s in self.points) or 1
            step = w/len(self.points)
            height = bottom-63
            p.setPen(QColor(c["line"]))
            for j in range(5):
                y = int(bottom-height*j/4)
                p.drawLine(20,y,20+w,y)
            prior = None
            for i,(name,h,s) in enumerate(self.points):
                x = 20 + (i+.5)*step
                width = min(step*.54, 42)
                y = bottom-height*h/scale
                p.fillRect(QRectF(x-width/2,y,width,bottom-y),blue)
                p.setPen(QColor(c["muted"]))
                if i % max(1,int(75/step)+1)==0 or self.kind=="weekdays":
                    label = name[5:] if len(name)==10 else name
                    p.drawText(QRectF(x-36,bottom+4,72,22),Qt.AlignCenter,label)
                if step >= 45 or self.kind=="weekdays":
                    p.drawText(QRectF(x-30,y-22,60,20),Qt.AlignCenter,f"{h:g}")
                if self.kind=="trend":
                    point = QPointF(x,bottom-height*s/income)
                    p.setPen(QPen(teal,2))
                    if prior is not None:
                        p.drawLine(prior,point)
                    p.setBrush(teal)
                    p.drawEllipse(point,3,3)
                    prior = point


class AnalysisPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.task = Task(self)
        self.dirty = True
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        title = QLabel("数据分析")
        title.setObjectName("pageTitle")
        top.addWidget(title)
        top.addStretch()
        self.mode = QComboBox()
        self.mode.addItems(["本月","近 8 周","本学期","自定义","全部"])
        self.unit = QComboBox()
        self.unit.addItems(["按周","按月"])
        self.begin = QDateEdit(QDate.currentDate().addDays(-27))
        self.end = QDateEdit(QDate.currentDate())
        for box in (self.begin,self.end):
            box.setCalendarPopup(True)
            box.setDisplayFormat("yyyy-MM-dd")
            box.hide()
            box.dateChanged.connect(self.invalidate)
        for widget in (self.mode,self.begin,self.end,self.unit):
            top.addWidget(widget)
        reload = QPushButton("刷新")
        top.addWidget(reload)
        reload.clicked.connect(self.invalidate)
        self.mode.currentIndexChanged.connect(self.invalidate)
        self.unit.currentIndexChanged.connect(self.invalidate)
        self.status = QLabel()
        self.status.setObjectName("subtitle")
        root.addWidget(self.status)
        cards = QHBoxLayout()
        root.addLayout(cards)
        self.values = []
        for name in ("Σ 总课时","Σ 总薪资","μ 周均课时","Δ 课时环比","高峰授课日"):
            frame = QFrame()
            frame.setProperty("class","card")
            stack = QVBoxLayout(frame)
            stack.addWidget(QLabel(name))
            value = QLabel("—")
            value.setObjectName("measure")
            stack.addWidget(value)
            cards.addWidget(frame,1)
            self.values.append(value)
        self.trend = Chart(window,"授课趋势    蓝柱 · 课时     青线 · 课时费（独立刻度）","trend")
        root.addWidget(self.trend,1)
        charts = QHBoxLayout()
        root.addLayout(charts,1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        self.subjects = Chart(window,"学科占比    蓝 · 课时    青 · 课时费","subjects")
        scroll.setWidget(self.subjects)
        charts.addWidget(scroll,1)
        self.weekdays = Chart(window,"星期分布    累计课时","weekdays")
        charts.addWidget(self.weekdays,1)
        note = QLabel("总薪资含信息费，固定工资仅计完整自然月。环比对照前一等长区间，无基数时显示 —。")
        note.setObjectName("subtitle")
        root.addWidget(note)

    def invalidate(self):
        self.dirty = True
        self.refresh()

    def refresh(self):
        today = date.today()
        custom = self.mode.currentText()=="自定义"
        for box in (self.begin,self.end):
            box.setVisible(custom)
        if self.task.busy or (not self.dirty and self.today == today):
            return
        self.dirty = False
        self.today = today
        period = limits(self.mode.currentText(), today, (self.begin.date().toPython(), self.end.date().toPython()))
        monthly = self.unit.currentIndex()==1
        self.status.setText("正在统计…")
        self.task.start(lambda: aggregate(self.window.db.get_records(), *period, monthly), self.display)

    def display(self, data, error):
        if self.dirty:
            self.refresh()
            return
        if error:
            self.status.setText(str(error))
            self.dirty = True
            for label in self.values:
                label.setText("—")
            for chart in (self.trend,self.subjects,self.weekdays):
                chart.set_points([])
            return
        self.status.setText(f"{data['start']}   —   {data['end']}     ·     悬停图表查看明细")
        change = "—" if data["delta"] is None else f"{data['delta']:+.1f}%"
        for label, text in zip(self.values,(f"{data['hours']:g}",f"¥{data['salary']:,.2f}",
                                            f"{data['mean']:.2f}",change,data["peak"])):
            label.setText(text)
        for chart in (self.trend,self.subjects,self.weekdays):
            chart.set_points(data[chart.kind])
