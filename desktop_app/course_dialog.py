"""Course editor shared by the calendar, records and weekly templates."""
from PySide6.QtCore import Qt, QDate, QTime
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDateEdit, QDialog, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QSpinBox, QVBoxLayout, QWidget, QSizePolicy,
)
from .core.calculations import calculate_one_record, number_or_none, LESSON_PRICE
from .templates import HOURS, names, save_templates, template_row, to_template
from .time_picker import TimeEdit, Wheel


def button(text, slot, style=""):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.setObjectName(style)
    b.clicked.connect(slot)
    return b


def line(*widgets):
    box = QHBoxLayout()
    box.setSpacing(6)
    for w in widgets:
        box.addWidget(w)
    return box


class CourseDialog(QDialog):
    def __init__(self, parent, record=None, defaults=None):
        super().__init__(parent)
        self.owner = parent
        self.setWindowTitle("编辑课程" if record else "登记课程")
        self.resize(760, min(740, self.screen().availableGeometry().height()-60))
        self.setMinimumWidth(690)
        self.busy = True
        self.original = record or {}
        self.inputs = f = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        self.presets = QComboBox()
        self.presets.setMinimumWidth(210)
        self.presets.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.presets.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.update_btn = button("更新模板", self.overwrite)
        self.delete_btn = button("删除模板", self.remove, "danger")
        self.presets.activated.connect(self.apply)
        self.presets.currentIndexChanged.connect(self.selection)
        root.addLayout(line(QLabel("一键套用"), self.presets, self.update_btn, self.delete_btn))
        self.reload()
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("root")
        scroll.setWidget(body)
        root.addWidget(scroll, 1)
        grid = QGridLayout(body)
        grid.setContentsMargins(2, 6, 12, 6)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(5)
        for col in range(2):
            grid.setColumnStretch(col, 1)

        def field(row, col, title, *widgets):
            lab = QLabel(title)
            lab.setObjectName("subtitle")
            grid.addWidget(lab, row*2, col)
            grid.addLayout(line(*widgets), row*2+1, col)

        day = f["日期"] = QDateEdit(QDate.currentDate())
        day.setDisplayFormat("yyyy-MM-dd")
        day.setCalendarPopup(True)
        day.dateChanged.connect(self.compute)
        field(0, 0, "上课日期", day)
        place = f["地点"] = QComboBox()
        place.setEditable(True)
        place.setInsertPolicy(QComboBox.NoInsert)
        place.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        place.setMinimumWidth(110)
        self.chips = []
        for text in ("市一中", "二中"):
            b = button(text, lambda _, s=text: self.choose_place(s))
            b.setCheckable(True)
            b.setStyleSheet("border-radius:17px")
            self.chips.append(b)
        place.addItems(list(dict.fromkeys(["市一中", "二中", *parent.db.locations()])))
        place.currentTextChanged.connect(self.highlight)
        field(0, 1, "地点  ·  可输入新地点", place, *self.chips)

        for col, key in enumerate(("开始时间", "结束时间")):
            t = f[key] = TimeEdit()
            if not col:
                t.setMaximumTime(QTime(23, 58))
            field(1, col, key+"  ·  时 / 分", t, Wheel(t, True), QLabel(":"), Wheel(t, False))
            t.timeChanged.connect(self.start_changed if not col else self.compute)
        student = f["学生姓名"] = QLineEdit()
        student.setPlaceholderText("张三、李四  ·  逗号或空格分隔")
        student.textChanged.connect(self.align_names)
        student.returnPressed.connect(lambda: student.insert("、"))
        field(2, 0, "学生姓名", student)
        count = f["学生人数"] = QSpinBox()
        count.setRange(1, 999)
        count.setAlignment(Qt.AlignCenter)
        count.setButtonSymbols(QSpinBox.NoButtons)
        count.valueChanged.connect(self.count_changed)
        minus, plus = button("−", count.stepDown), button("＋", count.stepUp)
        for b in (minus, plus):
            b.setAutoRepeat(True)
            b.setStyleSheet("border-radius:18px;font-size:17px")
        field(2, 1, "学生人数", minus, count, plus, button("按姓名对齐", self.align_names))
        self.group = QButtonGroup(self)
        for i, name in enumerate(("一对一", "班课")):
            b = button(name, lambda _, n=i: count.setValue(max(2, count.value()) if n else 1))
            b.setCheckable(True)
            self.group.addButton(b, i)
        self.group.buttonClicked.connect(self.choose_kind)
        f["课程类型"] = self.group
        field(3, 0, "课程类型", *self.group.buttons())
        for key in ("学科", "年级", "任课老师", *HOURS):
            f[key] = QLineEdit()
        f["年级"].setPlaceholderText("例如 8年级")
        f["年级"].textChanged.connect(self.compute)
        field(3, 1, "学科 / 年级", f["学科"], f["年级"])
        field(4, 0, "任课老师", f["任课老师"])
        field(4, 1, "正常课时 / 三倍课时 / 总课时", *(f[k] for k in HOURS))
        for k in HOURS:
            f[k].textChanged.connect(lambda _, key=k: self.manual_edit(key))
            f[k].editingFinished.connect(self.compute)
            f[k].setAccessibleName(k)
            f[k].setAlignment(Qt.AlignCenter)
        self.duration = QLabel()
        self.duration.setObjectName("subtitle")
        grid.addWidget(self.duration, 10, 0)
        grid.addWidget(button("↻ 按时间重算", self.reset_hours), 10, 1)
        self.wage = QLabel()
        self.wage.setWordWrap(True)
        grid.addWidget(self.wage, 11, 0, 1, 2)
        self.note = QLabel()
        self.note.setTextFormat(Qt.PlainText)
        self.note.setStyleSheet("color:"+parent.palette_tokens()["danger"])
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        self.weekday = QComboBox()
        self.weekday.addItems(["周"+d for d in "一二三四五六日"])
        self.weekday.setToolTip("模板每周上课日，不改变本次上课日期")
        root.addLayout(line(QLabel("模板星期"), self.weekday, button("存为模板", self.create),
                            button("取消", self.reject), button("保存课程", self.accept, "primary")))
        day.dateChanged.connect(lambda d: self.weekday.setCurrentIndex(d.dayOfWeek()-1))
        self.populate(record or defaults or {}, True)

    def choose_place(self, text):
        self.inputs["地点"].setCurrentText(text)
        self.highlight(text)

    def highlight(self, text):
        for b in self.chips:
            b.setChecked(text == b.text())

    def populate(self, row, initial=False):
        f = self.inputs
        self.busy = True
        try:
            if initial and row.get("日期"):
                f["日期"].setDate(QDate.fromString(row["日期"][:10], "yyyy-MM-dd"))
            for k in ("学生姓名", "任课老师", "学科", "年级"):
                f[k].setText(str(row.get(k) or ""))
            place = str(row.get("地点") or "")
            f["地点"].setCurrentText(place)
            self.highlight(place)
            f["开始时间"].setText(row.get("开始时间") or "09:00")
            f["结束时间"].setText(row.get("结束时间") or "09:40")
            f["学生人数"].setValue(int(float(row.get("学生人数") or 1)))
            self.group.button(int(f["学生人数"].value() > 1)).setChecked(True)
            self.manual = {k for k in HOURS if row.get(k) is not None and str(row[k]).strip()}
            for k in HOURS:
                f[k].setText(str(row[k]) if k in self.manual else "")
            self.weekday.setCurrentIndex(f["日期"].date().dayOfWeek()-1)
        finally:
            self.busy = False
        self.compute()

    def align_names(self, *_):
        if not self.busy:
            self.inputs["学生人数"].setValue(max(1, len(names(self.inputs["学生姓名"].text()))))
            self.compute()

    def choose_kind(self, _):
        self.original = {}
        self.compute()

    def count_changed(self, n):
        self.group.button(int(n > 1)).setChecked(True)
        self.compute()

    def start_changed(self, t):
        if self.busy:
            return
        end = self.inputs["结束时间"]
        if t >= end.time():
            minutes = min(1439, t.hour()*60 + t.minute() + 40)
            end.setTime(QTime(minutes//60, minutes%60))
        self.compute()

    def manual_edit(self, k):
        if self.busy:
            return
        if self.inputs[k].text().strip():
            self.manual.add(k)
        else:
            self.manual.discard(k)
        self.compute(skip=k)

    def reset_hours(self):
        self.manual.clear()
        self.compute()

    def base(self):
        f = self.inputs
        row = {k: f[k].text().strip() for k in ("日期", "开始时间", "结束时间",
                                                 "学科", "年级", "任课老师")}
        row.update(地点=f["地点"].currentText().strip(), 学生人数=f["学生人数"].value(),
                   学生姓名="、".join(names(f["学生姓名"].text())), 课程类型=self.group.checkedButton().text())
        if (self.original.get("课程类型") and
                self.original.get("课程类型") not in ("班课", "一对一") and
                str(self.original.get("学生人数")) == str(row["学生人数"])):
            row["课程类型"] = self.original["课程类型"]
        for key in HOURS:
            row[key] = number_or_none(f[key].text()) if key in self.manual else None
            if (row[key] or 0) < 0:
                raise ValueError("课时不能为负数")
        return row

    def compute(self, *_, skip=None):
        if self.busy:
            return
        self.busy = True
        try:
            row = self.base()
            calc = calculate_one_record(row)
            mins = int(calc["上课分钟"])
            self.duration.setText(f"{mins} 分钟  ·  {mins/60:.2f} 小时  ·  "+("手动" if self.manual else "自动"))
            # Keep automatic DB fields NULL. The editor shows unweighted attendance
            # alongside the original payroll total, including legacy overrides.
            for key in HOURS:
                if key not in self.manual and key != skip:
                    val = calc[key] if key != "总课时" else calc["正常课时"] + calc["三倍课时"]
                    self.inputs[key].setText(f"{val:.2f}".rstrip("0").rstrip("."))
            price = LESSON_PRICE.get(row["年级"])
            rate = f"年级单价 ¥{price}  ·  人数附加 ¥{(row['学生人数']-1)*10}" if price else "填写年级查看单价"
            desc = "手填总课时直接用于计薪" if "总课时" in self.manual else "总课时按两项相加，计薪按三倍折算"
            self.wage.setText(f"{rate}    |    {desc}    ·    计薪 {calc['总课时']:g} 课时")
            self.note.setText(self.mismatch(row))
        except ValueError as e:
            self.duration.clear()
            self.wage.clear()
            self.note.setText(str(e))
        finally:
            self.busy = False

    @staticmethod
    def mismatch(row):
        n = len(names(row["学生姓名"]))
        if n != row["学生人数"]:
            return f"已填 {n} 个姓名，人数为 {row['学生人数']}。请补齐姓名或点击「按姓名对齐」。"
        return ""

    def values(self):
        r = self.base()
        if self.mismatch(r):
            raise ValueError(self.mismatch(r))
        if not r["学科"]:
            raise ValueError("请填写学科。")
        if r["年级"] not in LESSON_PRICE:
            raise ValueError("请输入 1年级 至 12年级，例如 8年级。")
        calculate_one_record(r)
        return r

    def accept(self):
        try:
            self.values()
        except ValueError as e:
            self.note.setText(str(e))
            return
        super().accept()

    def selection(self, index):
        self.update_btn.setEnabled(index > 0)
        self.delete_btn.setEnabled(index > 0)

    def reload(self, index=0):
        self.items = list(self.owner.templates.get("weekly_templates", []))
        self.presets.clear()
        self.presets.addItem("选择课程模板（保留日期）")
        for t in self.items:
            title = t.get("desktop_course", {}).get("title") or t.get("student")
            self.presets.addItem(f"{title} · {t.get('subject')} · {t.get('weekday')} {t.get('start')}")
        self.presets.setCurrentIndex(index)
        self.selection(index)

    def apply(self, index):
        if index:
            item = self.items[index-1]
            try:
                self.original = {}
                self.populate(template_row(item))
                self.weekday.setCurrentText(item["weekday"])
            except (KeyError, ValueError, TypeError):
                self.note.setText("模板内容无效，请检查学生人数、时间和课时。")

    def create(self):
        self.store(False)

    def overwrite(self):
        self.store(True)

    def store(self, editing):
        i = self.presets.currentIndex()-1
        old = self.items[i] if editing else {}
        try:
            row = self.values()
            default = old.get("desktop_course", {}).get("title") or row["学生姓名"]+" · "+row["学科"]
            title, ok = QInputDialog.getText(self, "更新选中模板" if editing else "存为模板",
                                             "模板名称", text=default)
            if not ok:
                return
            if not title.strip():
                raise ValueError("模板名称不能为空")
            t = to_template(row, title.strip(), self.weekday.currentText(), old)
            items = self.items.copy()
            if editing:
                items[i] = t
            else:
                items.append(t)
            save_templates(self.owner, items)
            self.reload(i+1 if editing else len(items))
            self.setWindowTitle("模板已保存  ·  "+self.windowTitle().split("  ·  ")[-1])
        except (ValueError, OSError) as e:
            self.note.setText(str(e))

    def remove(self):
        i = self.presets.currentIndex()-1
        if i < 0 or QMessageBox.warning(self, "永久删除模板",
                f"彻底删除 1 个模板？\n{self.presets.currentText()}\n不可撤销。已登记的课程不受影响。",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            save_templates(self.owner, self.items[:i]+self.items[i+1:])
            self.reload()
        except (ValueError, OSError) as e:
            self.note.setText(str(e))
