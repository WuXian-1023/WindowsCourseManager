"""按自然周复制，仅写入业务字段，重新生成同步标识。"""
from datetime import timedelta

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QDateEdit, QTableWidget, QTableWidgetItem, QAbstractItemView)

from .core.database import COLUMNS
from .core.calculations import parse_date, parse_time, calculate_one_record


def identity(row):
    return (row["日期"], parse_time(row["开始时间"]), parse_time(row["结束时间"]),
            *(str(row.get(k) or "").strip().casefold()
              for k in ("学生姓名", "学科", "年级", "任课老师", "课程类型")))


def preview(db, target):
    monday = target - timedelta(days=target.weekday())
    with db.connect() as conn:
        rows = conn.execute("""SELECT * FROM records WHERE deleted_at IS NULL
            AND 日期 >= ? AND 日期 < ? ORDER BY 日期, 开始时间, id""",
            ((monday-timedelta(days=7)).isoformat(), (monday+timedelta(days=7)).isoformat()))
        rows = [dict(row) for row in rows]
    seen = {identity(r) for r in rows if r["日期"] >= monday.isoformat()}
    result = []
    for row in rows:
        day = parse_date(row["日期"])
        if day >= monday:
            continue
        copy = {k: row[k] for k in COLUMNS}
        copy["日期"] = (day + timedelta(days=7)).isoformat()
        key = identity(copy)
        result.append((copy, key in seen))
        seen.add(key)
    return result


class CopyWeek(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle("复制上周记录")
        self.resize(890, 490)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        layout.addLayout(top)
        top.addWidget(QLabel("目标周内任意一天"))
        self.day = QDateEdit(QDate.currentDate())
        self.day.setDisplayFormat("yyyy-MM-dd")
        self.day.setCalendarPopup(True)
        top.addWidget(self.day)
        self.period = QLabel()
        top.addWidget(self.period, 1)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["复制", "目标日期", "授课时间", "学生", "学科 · 年级", "教师 · 地点", "状态"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().hide()
        for i, width in enumerate([64, 116, 138, 124, 132, 150, 105]):
            self.table.setColumnWidth(i, width)
        layout.addWidget(self.table)
        self.note = QLabel()
        layout.addWidget(self.note)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for title, slot in (("全选", lambda: self.select(True)), ("清空", lambda: self.select(False)),
                            ("取消", self.reject), ("确认复制", self.save)):
            button = QPushButton(title)
            button.clicked.connect(slot)
            actions.addWidget(button)
            if title == "清空":
                actions.addStretch()
        self.confirm = button
        button.setObjectName("primary")
        self.day.dateChanged.connect(self.reload)
        self.table.itemChanged.connect(self.count)
        self.reload()

    def reload(self):
        day = self.day.date().toPython()
        start = day - timedelta(days=day.weekday())
        self.period.setText(f"来源周 {start-timedelta(days=7)} 起   →   {start} 至 {start+timedelta(days=6)}")
        self.rows = []
        self.table.setRowCount(0)
        self.confirm.setEnabled(False)
        try:
            self.rows = preview(self.window.db, day)
        except Exception as error:
            self.note.setText(str(error))
            return
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        for i, (row, skip) in enumerate(self.rows):
            for j, text in enumerate(("", row["日期"], f"{row['开始时间']}–{row['结束时间']}",
                                      row["学生姓名"], f"{row['学科']} · {row['年级']}",
                                      f"{row['任课老师']} · {row['地点']}", "重复跳过" if skip else "可复制")):
                item = QTableWidgetItem(str(text))
                item.setToolTip(str(text))
                if j == 0:
                    item.setCheckState(Qt.Unchecked if skip else Qt.Checked)
                    item.setFlags(Qt.NoItemFlags if skip else Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                self.table.setItem(i, j, item)
        self.table.blockSignals(False)
        self.count()

    def select(self, checked):
        self.table.blockSignals(True)
        for i, (_, skip) in enumerate(self.rows):
            if not skip:
                self.table.item(i, 0).setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.table.blockSignals(False)
        self.count()

    def selected(self):
        return [r for i, (r, skip) in enumerate(self.rows)
                if not skip and self.table.item(i, 0).checkState() == Qt.Checked]

    def count(self):
        n = len(self.selected())
        self.note.setText(f"已选 {n} 条   ·   重复跳过 {sum(skip for _, skip in self.rows)} 条"
                          if self.rows else "上一周没有课程记录")
        self.confirm.setEnabled(bool(n))

    def save(self):
        selected = self.selected()
        try:
            for row in selected:
                calculate_one_record(row)
            added, skipped = self.window.db.add_records_bulk(selected, identity=identity)
        except Exception as error:
            self.note.setText(str(error))
            return
        self.accept()
        self.window.refresh_all()
        self.window.notify(f"已复制 {added} 条，写入时跳过重复 {skipped} 条")
