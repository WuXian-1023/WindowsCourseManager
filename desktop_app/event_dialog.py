"""个人日程编辑器，写入 Android 兼容字段。"""
import json
import re
from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QDate, QDateTime
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDateTimeEdit, QDialog,
                               QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QSpinBox,
                               QTextEdit, QVBoxLayout)

from .core.calendar_events import CATEGORIES, FREQUENCIES, parse_rule


class EventDialog(QDialog):
    def __init__(self, parent, day, minute=540, row=None, single=False):
        super().__init__(parent)
        self.row, self.single = row or {}, single
        self.setWindowTitle("编辑个人日程" if row else "新建个人日程")
        self.setMinimumWidth(490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        heading = QLabel(self.windowTitle())
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        form = QFormLayout()
        layout.addLayout(form)
        start = datetime.combine(day, time.min) + timedelta(minutes=minute)
        end = start + timedelta(hours=1)
        self.title = QLineEdit(self.row.get("title", ""))
        self.description = QTextEdit(self.row.get("description", ""))
        self.description.setAcceptRichText(False)
        self.description.setFixedHeight(72)
        self.start, self.end = QDateTimeEdit(), QDateTimeEdit()
        for widget, key, default in ((self.start, "start_at", start), (self.end, "end_at", end)):
            widget.setCalendarPopup(True)
            widget.setDateTime(QDateTime(datetime.fromisoformat(self.row.get(key, default.isoformat()))))
        self.all_day = QCheckBox("全天")
        self.all_day.setChecked(bool(self.row.get("all_day")))
        if self.all_day.isChecked():
            self.end.setDate(self.end.date().addDays(-1))
        self.all_day.toggled.connect(self.update_date_format)
        self.update_date_format(self.all_day.isChecked())
        self.category = QComboBox()
        for key, label in CATEGORIES.items():
            self.category.addItem(label, key)
        self.category.setCurrentIndex(self.category.findData(self.row.get("category", "personal")))
        self.color = QLineEdit(self.row.get("color") or "")
        self.color.setPlaceholderText("留空使用分类颜色，或填写 #RRGGBB")
        self.reminder = QComboBox()
        self.reminder.addItem("不提醒", None)
        for minutes, label in ((0, "开始时"), (5, "提前 5 分钟"), (10, "提前 10 分钟"),
                               (15, "提前 15 分钟"), (30, "提前 30 分钟"),
                               (60, "提前 1 小时"), (1440, "提前 1 天")):
            self.reminder.addItem(label, minutes)
        saved_reminder = self.row.get("reminder_minutes")
        if saved_reminder is not None and self.reminder.findData(saved_reminder) < 0:
            self.reminder.addItem(f"提前 {saved_reminder} 分钟", saved_reminder)
        self.reminder.setCurrentIndex(self.reminder.findData(saved_reminder))
        for label, widget in (("标题", self.title), ("备注", self.description), ("开始", self.start),
                              ("结束", self.end), ("", self.all_day), ("分类", self.category),
                              ("颜色", self.color), ("提醒", self.reminder)):
            form.addRow(label, widget)
        self.freq = QComboBox()
        self.freq.addItem("不重复", None)
        for key, label in FREQUENCIES.items():
            self.freq.addItem(label, key)
        self.original_rule = parse_rule(self.row.get("recurrence_rule"))
        self.freq.setCurrentIndex(self.freq.findData(self.original_rule.get("freq")))
        self.interval = QSpinBox()
        self.interval.setRange(1, 999)
        self.interval.setValue(self.original_rule.get("interval", 1))
        self.limited = QCheckBox("设定重复截止日")
        self.limited.setChecked(bool(self.row.get("recurrence_until")))
        self.until = QDateEdit()
        self.until.setCalendarPopup(True)
        self.until.setDisplayFormat("yyyy-MM-dd")
        self.until.setDate(QDate.fromString(self.row.get("recurrence_until") or day.isoformat(), "yyyy-MM-dd"))
        if not single:
            for label, widget in (("重复", self.freq), ("间隔", self.interval), ("", self.limited), ("截止日", self.until)):
                form.addRow(label, widget)
            self.freq.currentIndexChanged.connect(self.update_repeat_fields)
            self.limited.toggled.connect(self.update_repeat_fields)
            self.update_repeat_fields()
        if self.original_rule and not single:
            note = QLabel("更改系列开始时间或重复规则会清除之前的单次改期与跳过记录。")
            note.setWordWrap(True)
            layout.addWidget(note)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        self.error.hide()
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("保存")
        buttons.button(QDialogButtonBox.Save).setObjectName("primary")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def update_repeat_fields(self, *_):
        active = self.freq.currentData() is not None
        self.interval.setEnabled(active)
        self.limited.setEnabled(active)
        self.until.setEnabled(active and self.limited.isChecked())

    def update_date_format(self, all_day):
        for editor in (self.start, self.end):
            editor.setDisplayFormat("yyyy-MM-dd" if all_day else "yyyy-MM-dd HH:mm")
        self.end.setToolTip("全天日程包含所选结束日" if all_day else "")

    def values(self):
        start, end = (editor.dateTime().toPython().replace(second=0, microsecond=0)
                      for editor in (self.start, self.end))
        all_day = self.all_day.isChecked()
        if all_day:
            start = datetime.combine(start.date(), time.min)
            end = datetime.combine(end.date() + timedelta(days=1), time.min)
        title = self.title.text().strip()
        color = self.color.text().strip() or None
        if not title:
            raise ValueError("请填写日程标题。")
        if end <= start:
            raise ValueError("结束时间须晚于开始时间。")
        if color and not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
            raise ValueError("自定义颜色须使用 #RRGGBB 格式。")
        data = dict(title=title, description=self.description.toPlainText(), all_day=int(all_day),
                    start_at=start.isoformat(timespec="minutes"), end_at=end.isoformat(timespec="minutes"),
                    category=self.category.currentData(), color=color,
                    reminder_minutes=self.reminder.currentData())
        if not self.single:
            freq = self.freq.currentData()
            until = self.until.date().toPython() if freq and self.limited.isChecked() else None
            if until and until < start.date():
                raise ValueError("重复截止日不能早于开始日。")
            raw = self.row.get("recurrence_rule")
            if freq and (freq != self.original_rule.get("freq") or self.interval.value() != self.original_rule.get("interval")):
                rule = dict(freq=freq, interval=self.interval.value())
                if freq == self.original_rule.get("freq") and self.original_rule.get("days"):
                    rule["days"] = self.original_rule["days"]
                raw = json.dumps(rule)
            data.update(recurrence_rule=raw if freq else None,
                        recurrence_until=until.isoformat() if until else None)
        return data

    def accept(self):
        try:
            self.values()
        except (ValueError, OverflowError) as error:
            self.error.setText(str(error))
            self.error.show()
        else:
            super().accept()
