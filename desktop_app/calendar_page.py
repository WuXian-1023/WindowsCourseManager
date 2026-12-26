"""桌面日历的月格、周时间轴与共用的日期详情。"""
import sqlite3
from datetime import date, datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QDate
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMenu, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from .core.calendar_layout import lanes, load_items, month_grid, shift_month, week_grid
from .event_dialog import EventDialog
from .icons import render_icon

WEEKDAYS = tuple("一二三四五六日")
GUTTER = 58
HOUR = 56


def caption(text):
    label = QLabel(text)
    label.setObjectName("subtitle")
    label.setTextFormat(Qt.PlainText)
    return label


class MonthCell(QPushButton):
    def __init__(self, page, day, entries):
        super().__init__()
        self.page, self.day, self.entries = page, day, entries
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{day.isoformat()}，{len(entries)} 项安排")
        self.clicked.connect(lambda: page.select(day))
        self.setMinimumHeight(45)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setMouseTracking(True)

    def paintEvent(self, event):
        p = self.page.tokens
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            background = p["accent_soft"] if self.day == self.page.day else p["hover"] if self.underMouse() else p["surface"]
            painter.setBrush(QColor(background))
            painter.setPen(QPen(QColor(p["accent"] if self.hasFocus() else p["line"])))
            painter.drawRoundedRect(rect, 8, 8)
            today = self.day == date.today()
            number = QRectF(8, 5, 25, 25)
            if today:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(p["accent"]))
                painter.drawEllipse(number)
            painter.setPen(QColor(("#0F172A" if p["name"] == "dark" else "#FFFFFF") if today else
                                  p["text"] if self.day.month == self.page.day.month else p["muted"]))
            painter.drawText(number, Qt.AlignCenter, str(self.day.day))
            if self.day in self.page.holidays:
                painter.setPen(QColor(p["danger"]))
                painter.drawText(QRectF(self.width() - 25, 7, 18, 20), Qt.AlignCenter, "休")
            if self.entries and self.height() >= 63:
                entry = self.entries[0]
                painter.setPen(QColor(p["muted"]))
                width = max(0, self.width()-16)
                painter.drawText(QRectF(8, 30, width, 16), Qt.AlignVCenter,
                                 painter.fontMetrics().elidedText(entry.title, Qt.ElideRight, width))
            for i, entry in enumerate(self.entries[:3]):
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(entry.color))
                painter.drawEllipse(QPointF(13 + i * 11, self.height() - 10), 3, 3)
            if len(self.entries) > 3:
                painter.setPen(QColor(p["muted"]))
                painter.drawText(QRectF(43, self.height()-19, self.width()-46, 17),
                                 Qt.AlignVCenter, f"+{len(self.entries)-3}")


class Timeline(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setFixedHeight(24 * HOUR + 1)
        self.setMouseTracking(True)
        self.hit = []
        self.slots = []

    def paintEvent(self, event):
        colors = self.page.tokens
        unit = (self.width() - GUTTER) / 7
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), QColor(colors["surface"]))
            self.hit = []
            for col, day in enumerate(self.page.days):
                x = GUTTER + col * unit
                if day == self.page.day:
                    p.fillRect(QRectF(x, 0, unit, self.height()), QColor(colors["accent_soft"]))
                p.setPen(QColor(colors["line"]))
                p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
            for hour in range(24):
                y = hour * HOUR
                p.setPen(QColor(colors["line"]))
                p.drawLine(QPointF(GUTTER, y), QPointF(self.width(), y))
                p.setPen(QColor(colors["muted"]))
                p.drawText(QRectF(0, y+2, GUTTER-8, 18), Qt.AlignRight | Qt.AlignVCenter, f"{hour:02d}:00")
            for col, item, lane, total in self.slots:
                width = (unit - 4) / total
                x = GUTTER + col * unit + 2 + width * lane
                rect = QRectF(x, item.start * HOUR / 60, max(0.5, width-1.5),
                              max(1.0, (item.end-item.start)*HOUR/60))
                self.hit.append((rect, item))
                if not rect.intersects(QRectF(event.rect())):
                    continue
                accent = QColor(item.color)
                shade = QColor(accent)
                shade.setAlpha(44 if colors["name"] == "dark" else 32)
                p.setPen(Qt.NoPen)
                p.setBrush(shade)
                p.drawRoundedRect(rect, 5, 5)
                p.fillRect(QRectF(rect.x(), rect.y(), min(3, rect.width()), rect.height()), accent)
                if rect.width() >= 18 and rect.height() >= 14:
                    available = int(rect.width()) - 11
                    p.setPen(QColor(colors["text"]))
                    p.save()
                    p.setClipRect(rect)
                    text = (item.title[:1] if available < 32 else
                            p.fontMetrics().elidedText(item.title, Qt.ElideRight, available))
                    p.drawText(QRectF(rect.x()+7, rect.y()+1, available, 16), Qt.AlignVCenter, text)
                    if rect.height() >= 34 and available >= 36:
                        p.setPen(QColor(colors["muted"]))
                        p.drawText(QRectF(rect.x()+7, rect.y()+17, available, 16), Qt.AlignVCenter,
                                   p.fontMetrics().elidedText(item.time_label, Qt.ElideRight, available))
                    p.restore()
            now = datetime.now()
            if now.date() in self.page.days:
                x = GUTTER + self.page.days.index(now.date()) * unit
                y = (now.hour * 60 + now.minute) * HOUR / 60
                red = QColor(colors["danger"])
                p.setPen(QPen(red, 1.4))
                p.drawLine(QPointF(x, y), QPointF(x + unit, y))
                p.setBrush(red)
                p.drawEllipse(QPointF(x + 2, y), 3, 3)

    def item_at(self, pos):
        return next((item for rect, item in self.hit if rect.contains(pos)), None)

    def mouseMoveEvent(self, event):
        item = self.item_at(event.position())
        self.setToolTip(f"{item.time_label}  {item.title}" if item else "")
        self.setCursor(Qt.PointingHandCursor if item else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        day_index = int((pos.x() - GUTTER) * 7 / (self.width() - GUTTER))
        if pos.x() < GUTTER or not 0 <= day_index < 7:
            return
        day = self.page.days[day_index]
        item = self.item_at(pos)
        if item:
            self.page.select(day)
            self.page.details(item)
        else:
            self.page.select(day)
            self.page.create(day, min(1410, max(0, int(pos.y() / (HOUR / 2)) * 30)),
                             event.globalPosition().toPoint())


class CalendarPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.day = date.today()
        self.days = ()
        self.holidays = set()
        self.items = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 6)
        root.setSpacing(12)
        heading = QHBoxLayout()
        title = QLabel("日历日程")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        heading.addStretch()
        self.create_button = QPushButton("新建")
        self.create_button.setObjectName("primary")
        self.create_button.clicked.connect(lambda: self.create(self.day))
        heading.addWidget(self.create_button)
        root.addLayout(heading)

        toolbar = QHBoxLayout()
        self.previous = QPushButton()
        self.previous.setAccessibleName("上一页")
        self.previous.clicked.connect(lambda: self.move(-1))
        self.next = QPushButton()
        self.next.setAccessibleName("下一页")
        self.next.clicked.connect(lambda: self.move(1))
        today = QPushButton("今天")
        today.clicked.connect(lambda: self.select(date.today(), scroll=True))
        self.range = QPushButton()
        self.range.clicked.connect(self.jump)
        for widget in (self.previous, self.next, today, self.range):
            toolbar.addWidget(widget)
        toolbar.addStretch()
        self.mode = QComboBox()
        self.mode.addItems(["月视图", "周视图"])
        self.mode.currentIndexChanged.connect(lambda: self.refresh(reset=True))
        self.filter = QComboBox()
        for label, kind in (("全部安排", None), ("正式课程", "course"), ("个人日程", "event")):
            self.filter.addItem(label, kind)
        self.filter.currentIndexChanged.connect(lambda: self.refresh())
        toolbar.addWidget(self.filter)
        toolbar.addWidget(self.mode)
        root.addLayout(toolbar)

        columns = QHBoxLayout()
        columns.setSpacing(12)
        root.addLayout(columns, 1)
        self.views = QStackedWidget()
        columns.addWidget(self.views, 1)
        month = QWidget()
        self.month_layout = QGridLayout(month)
        self.month_layout.setContentsMargins(0, 0, 0, 0)
        self.month_layout.setSpacing(3)
        for i, weekday in enumerate(WEEKDAYS):
            label = caption("周" + weekday)
            label.setAlignment(Qt.AlignCenter)
            label.setFixedHeight(29)
            self.month_layout.addWidget(label, 0, i)
            self.month_layout.setColumnStretch(i, 1)
        for i in range(1, 7):
            self.month_layout.setRowStretch(i, 1)
        self.month_cells = []
        self.views.addWidget(month)

        week = QWidget()
        layout = QVBoxLayout(week)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.week_header = QGridLayout()
        self.week_header.setContentsMargins(0, 0, 0, 0)
        self.week_header.setSpacing(0)
        self.week_header.setColumnMinimumWidth(0, GUTTER)
        self.week_header.addWidget(caption("全天"), 1, 0)
        self.week_days, self.all_day = [], []
        for i in range(7):
            self.week_header.setColumnStretch(i+1, 1)
            button, all_day = QPushButton(), QPushButton()
            for row, item in enumerate((button, all_day)):
                item.setMinimumWidth(0)
                item.setSizePolicy(QSizePolicy.Ignored, item.sizePolicy().verticalPolicy())
                self.week_header.addWidget(item, row, i+1)
            button.clicked.connect(lambda _, col=i: self.select(self.days[col]))
            all_day.clicked.connect(lambda _, col=i: self.show_all_day(col))
            self.week_days.append(button)
            self.all_day.append(all_day)
        layout.addLayout(self.week_header)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.timeline = Timeline(self)
        self.scroll.setWidget(self.timeline)
        layout.addWidget(self.scroll, 1)
        self.views.addWidget(week)

        detail = QFrame()
        detail.setProperty("class", "card")
        detail.setFixedWidth(204)
        side = QVBoxLayout(detail)
        side.setContentsMargins(10, 12, 10, 10)
        self.selected = QLabel()
        self.selected.setStyleSheet("font-weight:700;font-size:16px")
        self.summary = caption("")
        side.addWidget(self.selected)
        side.addWidget(self.summary)
        self.agenda = QListWidget()
        self.agenda.setWordWrap(False)
        self.agenda.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.agenda.setTextElideMode(Qt.ElideRight)
        self.agenda.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.agenda.itemActivated.connect(self.open_agenda)
        side.addWidget(self.agenda, 1)
        open_item = QPushButton("查看选中安排")
        open_item.clicked.connect(lambda: self.open_agenda(self.agenda.currentItem()))
        side.addWidget(open_item)
        columns.addWidget(detail)

        self.clock = QTimer(self, interval=60000)
        self.clock.timeout.connect(self.tick)
        self.window.themeChanged.connect(lambda _: self.apply_colors())
        self.apply_colors()

    @property
    def tokens(self):
        return self.window.palette_tokens()

    def tick(self):
        if getattr(self, "_today", None) != date.today():
            self.refresh()
        else:
            self.timeline.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.clock.start()

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def apply_colors(self):
        p = self.tokens
        self.setStyleSheet(f"""
            QListWidget {{background:{p['surface']};border:1px solid {p['line']};border-radius:10px;outline:0}}
            QListWidget::item {{padding:8px 4px;border-bottom:1px solid {p['line']}}}
            QListWidget::item:hover, QListWidget::item:selected {{background:{p['accent_soft']};color:{p['text']}}}
            QPushButton[calendarSelected=true] {{background:{p['accent_soft']};color:{p['accent']};font-weight:700}}
            QPushButton#weekHeader {{padding:2px;border-radius:4px}}
            QDateTimeEdit, QTextEdit {{background:{p['surface']};border:1px solid {p['line']};border-radius:6px;padding:4px}}
        """)
        for button in self.week_days + self.all_day:
            button.setObjectName("weekHeader")
        self.previous.setIcon(render_icon("previous", p["muted"], 20))
        self.next.setIcon(render_icon("next", p["muted"], 20))
        if self.days:
            self.refresh()

    def select(self, day, scroll=False):
        changed_week = bool(self.days and day not in self.days)
        previous = self.day
        self.day = day
        week = self.mode.currentIndex() == 1
        if not scroll and self.days and not changed_week and (week or previous.month == day.month):
            if week:
                self.refresh_week()
            else:
                for cell in self.month_cells:
                    cell.update()
            self.refresh_agenda()
        else:
            self.refresh(reset=True)

    def move(self, direction):
        day = self.day + timedelta(days=7*direction) if self.mode.currentIndex() else shift_month(self.day, direction)
        if 1900 <= day.year <= 9998:
            self.select(day, scroll=True)

    def jump(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("跳到日期")
        form = QFormLayout(dialog)
        field = QDateEdit(QDate(self.day.year, self.day.month, self.day.day))
        field.setDateRange(QDate(1900, 1, 1), QDate(9998, 12, 31))
        field.setCalendarPopup(True)
        field.setDisplayFormat("yyyy-MM-dd")
        form.addRow("日期", field)
        button = QPushButton("跳转")
        button.clicked.connect(dialog.accept)
        form.addRow(button)
        if dialog.exec() == QDialog.Accepted:
            self.select(field.date().toPython(), scroll=True)

    def refresh(self, reset=False):
        self._today = date.today()
        week = self.mode.currentIndex() == 1
        old_days = self.days
        self.days = week_grid(self.day) if week else month_grid(self.day)
        self.items = load_items(self.window.db, self.days, self.filter.currentData())
        self.holidays = self.window._holidays()
        self.views.setCurrentIndex(int(week))
        if week:
            self.range.setText(f"{self.days[0]:%Y.%m.%d}  至  {self.days[-1]:%m.%d}")
            self.refresh_week()
            if reset or old_days != self.days:
                target = next((it.start for it in self.items[self.day]
                               if not it.all_day and (it.kind == "course" or
                                   it.row["start_at"][:10] == self.day.isoformat())), 450)
                QTimer.singleShot(0, self, lambda: self.scroll.verticalScrollBar().setValue(int(max(0,target-30)*HOUR/60)))
        else:
            self.range.setText(f"{self.day.year}年{self.day.month:02d}月")
            for cell in self.month_cells:
                self.month_layout.removeWidget(cell)
                cell.hide()
                cell.deleteLater()
            self.month_cells = []
            for i, day in enumerate(self.days):
                cell = MonthCell(self, day, self.items[day])
                self.month_layout.addWidget(cell, i//7+1, i%7)
                self.month_cells.append(cell)
        self.refresh_agenda()

    def refresh_week(self):
        width = self.scroll.verticalScrollBar().sizeHint().width()
        self.week_header.setContentsMargins(0, 0, width, 0)
        slots = []
        for i, day in enumerate(self.days):
            button = self.week_days[i]
            button.setText(f"{WEEKDAYS[i]} {day.day:02d}" + (" · 今" if day == date.today() else ""))
            button.setProperty("calendarSelected", day == self.day)
            button.style().unpolish(button)
            button.style().polish(button)
            count = sum(item.all_day for item in self.items[day])
            holiday = day in self.holidays
            self.all_day[i].setText(("休 " if holiday else "") + (str(count) + " 项" if count else "") or "—")
            self.all_day[i].setEnabled(bool(count or holiday))
            slots.extend((i, item, lane, total) for item, lane, total in lanes(
                item for item in self.items[day] if not item.all_day))
        self.timeline.slots = slots
        self.timeline.update()

    def refresh_agenda(self):
        items = self.items[self.day]
        self.agenda.clear()
        self.selected.setText(f"{self.day:%m月%d日}  周{WEEKDAYS[self.day.weekday()]}")
        courses = sum(item.kind == "course" for item in items)
        self.summary.setText(f"{courses} 节课程 · {len(items)-courses} 项日程" + (" · 休" if self.day in self.holidays else ""))
        for item in items:
            label = "课程" if item.kind == "course" else "日程"
            row = QListWidgetItem(f"{item.time_label}  {label}\n{item.title}")
            row.setToolTip(item.title)
            row.setIcon(render_icon("calendar", item.color, 16))
            row.setData(Qt.UserRole, item)
            self.agenda.addItem(row)
        if not items:
            row = QListWidgetItem("这一天暂无安排")
            row.setFlags(Qt.NoItemFlags)
            self.agenda.addItem(row)
        else:
            self.agenda.setCurrentRow(0)

    def open_agenda(self, row):
        if row and (item := row.data(Qt.UserRole)) is not None:
            self.details(item)

    def show_all_day(self, col):
        day = self.days[col]
        self.select(day)
        menu = QMenu(self)
        if day in self.holidays:
            menu.addAction("节假日").setEnabled(False)
        for item in self.items[day]:
            if item.all_day:
                menu.addAction(item.title, lambda entry=item: self.details(entry))
        button = self.all_day[col]
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def create(self, day, minute=540, position=None):
        menu = QMenu(self)
        menu.addAction("正式课程（计入课时与工资）", lambda: self.window.new_course_at(day, minute))
        menu.addAction("个人日程", lambda: self.edit_event(day, minute))
        menu.exec(position or self.create_button.mapToGlobal(self.create_button.rect().bottomLeft()))

    def edit_event(self, day, minute=540, row=None, scope=None):
        db = self.window.db
        try:
            source = db.series(row["id"]) if scope == "all" else row
            dialog = EventDialog(self, day, minute, source, single=scope == "one")
            while dialog.exec() == QDialog.Accepted:
                values = dialog.values()
                try:
                    if scope:
                        db.change_occurrence(row["id"], row["_original"], scope, values)
                    else:
                        db.save_event(values, row["id"] if row else None)
                except (ValueError, OSError, sqlite3.Error) as err:
                    dialog.error.setText(str(err))
                    dialog.error.show()
                    continue
                self.window.refresh_all(records_changed=False)
                self.window.notify("个人日程已保存")
                return
        except (TypeError, ValueError, OSError, sqlite3.Error) as err:
            self.window.notify(str(err))

    def details(self, item):
        dialog = QDialog(self)
        dialog.setWindowTitle("课程详情" if item.kind == "course" else "个人日程详情")
        dialog.setMinimumWidth(365)
        layout = QVBoxLayout(dialog)
        title = QLabel(item.title)
        title.setTextFormat(Qt.PlainText)
        title.setWordWrap(True)
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        row = item.row
        if item.kind == "course":
            layout.addWidget(caption(row["日期"] + "  " + item.time_label))
            layout.addWidget(caption(" · ".join(str(row.get(k) or "未填写") for k in ("任课老师", "地点", "年级"))))
        else:
            end = row["end_at"]
            start = row["start_at"]
            if item.all_day:
                end = str(date.fromisoformat(end[:10]) - timedelta(days=1))
                start = start[:10]
            layout.addWidget(caption(f"{start.replace('T',' ')}  至  {end.replace('T',' ')}" + (" · 全天" if item.all_day else "")))
            if row.get("description"):
                note = QListWidget()
                note.setWordWrap(True)
                note.setSelectionMode(QAbstractItemView.NoSelection)
                note.setFixedHeight(115)
                note.addItem(row["description"])
                layout.addWidget(note)
        actions = QHBoxLayout()
        edit = QPushButton("编辑")
        remove = QPushButton("删除")
        close = QPushButton("关闭")
        actions.addWidget(edit)
        remove.setObjectName("danger")
        actions.addWidget(remove)
        actions.addStretch()
        actions.addWidget(close)
        layout.addLayout(actions)
        close.clicked.connect(dialog.reject)
        repeated = "_original" in row
        if item.kind == "course":
            edit.clicked.connect(lambda: (dialog.accept(), self.window.edit_course(row)))
            remove.setText("软删除")
            remove.setObjectName("")
            remove.clicked.connect(lambda: (dialog.accept(), self.window.delete_course(row)))
            purge = QPushButton("彻底删除")
            purge.setObjectName("danger")
            actions.insertWidget(2, purge)
            purge.clicked.connect(lambda: (dialog.accept(), self.window.confirm_purge([row])))
        else:
            edit.setText("编辑这一次" if repeated else "编辑")
            edit.clicked.connect(lambda: (dialog.accept(), self.edit_event(self.day, row=row, scope="one" if repeated else None)))
            if repeated:
                series = QPushButton("编辑系列")
                actions.insertWidget(1, series)
                series.clicked.connect(lambda: (dialog.accept(), self.edit_event(self.day, row=row, scope="all")))
            remove.clicked.connect(lambda: (dialog.accept(), self.confirm_delete(row)))
        dialog.exec()

    def confirm_delete(self, row):
        dialog = QDialog(self)
        dialog.setWindowTitle("确认删除日程")
        layout = QFormLayout(dialog)
        layout.addRow(caption("所选安排将从日历中移除。"))
        scope = QComboBox()
        if "_original" in row:
            for label, value in (("仅这一次", "one"), ("本次及之后", "future"), ("整个系列", "all")):
                scope.addItem(label, value)
            layout.addRow("删除范围", scope)
        actions = QHBoxLayout()
        delete, cancel = QPushButton("确认删除"), QPushButton("取消")
        delete.setObjectName("danger")
        delete.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        actions.addWidget(cancel)
        actions.addWidget(delete)
        layout.addRow(actions)
        if dialog.exec() == QDialog.Accepted:
            try:
                if scope.count():
                    self.window.db.change_occurrence(row["id"], row["_original"], scope.currentData())
                else:
                    self.window.db.delete_event(row["id"])
            except (ValueError, OSError, sqlite3.Error) as err:
                self.window.notify(str(err))
                return
            self.window.refresh_all(records_changed=False)
            self.window.notify("个人日程已删除")
