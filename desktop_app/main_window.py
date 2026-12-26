"""Windows-first PySide6 desktop工作台。"""
from __future__ import annotations
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, QDate, QSettings, QTimer, Signal, QSignalBlocker, QAbstractTableModel
from PySide6.QtGui import QAction, QColor, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QStackedWidget, QSystemTrayIcon, QTableWidget, QTableWidgetItem, QTableView,
    QVBoxLayout, QWidget, QProgressBar,
)

from PySide6.QtCore import QSize
from .core.calculations import LESSON_PRICE, calculate_one_record, number_or_none
from .core.restore_validation import restore_preview, restore_backup
from .core.database import COLUMNS, Database
from .core.calculations import salary_for_month, load_holidays, set_holidays
from .core.exporter import export_records, export_salary, excel_filename
from .core.paths import app_data_dir, database_path, templates_path, holidays_path
from .core.backup import export_bytes, import_file
from .icons import IconButton, render_icon
from .calendar_page import CalendarPage
from .core.reminders import due_reminders
from .ai_page import AIPage
from .tasks import Task
from .course_dialog import CourseDialog
from .companions import Companions
from .week_copy import CopyWeek
from .analysis_page import AnalysisPage
from .cloud_dialog import CloudDialog
from .theme import LIGHT, DARK, stylesheet, card_shadow


def money(value):
    return f"¥{float(value or 0):,.2f}"


def date_from_qdate(value):
    return date(value.year(), value.month(), value.day())


def card(parent=None, shadow=False):
    frame = QFrame(parent)
    frame.setObjectName("card")
    frame.setProperty("class", "card")
    if shadow:
        card_shadow(frame)
    return frame


class MetricCard(QFrame):
    def paintEvent(self, event):
        super().paintEvent(event)
        from PySide6.QtGui import QPainter, QPen
        with QPainter(self) as painter:
            painter.setPen(QPen(QColor(38,148,191,31)))
            for offset in range(10,66,9):
                painter.drawLine(self.width()-offset,10,self.width()-offset,55)
                painter.drawLine(self.width()-64,offset,self.width()-10,offset)

    def __init__(self,title,value,caption="",parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setProperty("class","card")
        card_shadow(self)
        layout=QVBoxLayout(self); layout.setContentsMargins(18,16,18,15); layout.setSpacing(6)
        self.title=QLabel(title); self.title.setObjectName("subtitle")
        self.value=QLabel(value); self.value.setObjectName("measure"); self.value.setStyleSheet("font-size:25px;font-weight:700")
        self.caption=QLabel(caption);self.caption.setVisible(bool(caption)); self.caption.setObjectName("subtitle")
        layout.addWidget(self.title);layout.addWidget(self.value);layout.addWidget(self.caption)


class Toast(QFrame):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowFlags(Qt.Widget)
        self.setStyleSheet("QFrame{background:#1E293B;border:1px solid #334155;border-radius:10px} QLabel{color:#FFFFFF;border:0;padding:9px 14px;font-weight:600}")
        self.label=QLabel(self);self.label.setWordWrap(True)
        lay=QHBoxLayout(self);lay.setContentsMargins(4,2,4,2);lay.addWidget(self.label)
        self.open_button=QPushButton("打开目录")
        self.open_button.clicked.connect(lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder)))
        lay.addWidget(self.open_button)
        self.timer=QTimer(self,singleShot=True)
        self.timer.timeout.connect(self.hide)
        self.hide()
    def show_message(self,text,kind="info"):
        self.folder=kind
        self.open_button.setVisible(kind!="info")
        self.label.setText(text);self.adjustSize()
        self.setFixedWidth(min(max(self.sizeHint().width(),260),440))
        self.move(max(8,self.parentWidget().width()-self.width()-26),18)
        self.show();self.raise_()
        self.timer.start(5500 if kind!="info" else 2600)


class DashboardPage(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window
        root=QVBoxLayout(self);root.setContentsMargins(6,4,6,6);root.setSpacing(18)
        self.greeting=QLabel();self.greeting.setObjectName("pageTitle");root.addWidget(self.greeting)
        self.subtitle=QLabel();self.subtitle.setObjectName("subtitle");root.addWidget(self.subtitle)
        self.metrics=[]
        grid=QGridLayout();grid.setHorizontalSpacing(14);grid.setVerticalSpacing(14)
        for i,title in enumerate(("本月总课时","本月预估薪资","今日待办","累计课程类别")):
            item=MetricCard(title,"—");self.metrics.append(item);grid.addWidget(item,i//4,i%4)
        root.addLayout(grid)
        head=QHBoxLayout();label=QLabel("今日安排");label.setStyleSheet("font-size:17px;font-weight:700");head.addWidget(label);head.addStretch()
        head.addWidget(QLabel("按开始时间排列"))
        root.addLayout(head)
        self.timeline=QTableWidget(0,3);self.timeline.setHorizontalHeaderLabels(["时间","类型","安排"])
        style_table(self.timeline);self.timeline.setColumnWidth(0,170);self.timeline.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        middle = QHBoxLayout()
        middle.addWidget(self.timeline, 3)
        self.summary = card()
        layout = QVBoxLayout(self.summary)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.addWidget(QLabel("本月收入构成"))
        self.amounts = []
        for title in ("固定工资", "课时费", "学生信息费"):
            layout.addStretch()
            layout.addWidget(QLabel(title))
            amount = QLabel()
            amount.setObjectName("measure")
            layout.addWidget(amount)
            self.amounts.append(amount)
        layout.addStretch()
        more = QPushButton("查看数据分析  →")
        more.clicked.connect(lambda: window.navigate(6))
        layout.addWidget(more)
        middle.addWidget(self.summary, 1)
        root.addLayout(middle, 1)
        actions=QHBoxLayout()
        for text,callback in (("快速记课",window.new_course),("导入手机备份",window.import_backup),("导出本月工资表",window.export_salary_file)):
            b=QPushButton(text)
            icon={"快速记课":"add","导入手机备份":"backup","导出本月工资表":"export"}[text]
            b.setIcon(render_icon(icon,"#518BF5"))
            b.clicked.connect(callback)
            actions.addWidget(b)
        root.addLayout(actions)
    def refresh(self):
        today=date.today();data=self.window.service.dashboard(today)
        self.greeting.setText("早上好，祝今天工作顺利" if datetime.now().hour<12 else ("下午好，今天课程安排一目了然" if datetime.now().hour<18 else "晚上好，辛苦了"))
        self.subtitle.setText(today.strftime("%Y年%m月%d日") + "    星期"+"一二三四五六日"[today.weekday()])
        vals=(f"{data['hours']:g} 课时",money(data["salary"]),f"{data['today_count']} 项",f"{data['category_count']} 类")
        for c,v,caption in zip(self.metrics,vals,("含三倍折算课时","含固定工资与信息费","课程与个人日程","按课程类型统计")):
            c.value.setText(v)
            c.caption.setText(caption)
            c.caption.show()
        for amount, value in zip(self.amounts, data["breakdown"]):
            amount.setText(money(value))
        self.timeline.setRowCount(len(data["timeline"]))
        for i,row in enumerate(data["timeline"]):
            for col,key in enumerate(("time","kind","title")):self.timeline.setItem(i,col,QTableWidgetItem(str(row[key])))
        empty_state(self.timeline,"今天暂无安排，可以记一节课或导入手机备份")


class RecordsModel(QAbstractTableModel):
    fields=("日期","时间","学生姓名","学科","年级","总课时","任课老师")
    def __init__(self,parent=None):super().__init__(parent);self.rows=[];self.hours={}
    def rowCount(self,parent=None):return 0 if parent and parent.isValid() else len(self.rows)
    def columnCount(self,parent=None):return 0 if parent and parent.isValid() else len(self.fields)
    def data(self,index,role=Qt.DisplayRole):
        if index.isValid() and role==Qt.TextAlignmentRole and index.column()==5:
            return Qt.AlignRight | Qt.AlignVCenter
        if not index.isValid() or role not in (Qt.DisplayRole,Qt.ToolTipRole):return None
        row=self.rows[index.row()];key=self.fields[index.column()]
        if key=="时间":return f"{row['开始时间']} – {row['结束时间']}"
        if key=="总课时":
            i=index.row()
            if i not in self.hours:
                self.hours[i]=str(calculate_one_record(row)["总课时"])
            return self.hours[i]
        return str(row[key]) if row.get(key) is not None else ""
    def headerData(self,section,orientation,role=Qt.DisplayRole):
        if role==Qt.DisplayRole and orientation==Qt.Horizontal:return self.fields[section]
        return None
    def replace(self,rows):self.beginResetModel();self.hours.clear();self.rows=rows;self.endResetModel()


class RecordsPage(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window
        root=QVBoxLayout(self);root.setContentsMargins(6,4,6,6);root.setSpacing(14)
        title=QLabel("课程与记录");title.setObjectName("pageTitle");root.addWidget(title)
        bar=QHBoxLayout()
        self.search=QLineEdit();self.search.setPlaceholderText("搜索学生、学科、地点、年级或教师…")
        self.search_timer=QTimer(self);self.search_timer.setSingleShot(True);self.search_timer.setInterval(250)
        self.search_timer.timeout.connect(self._filter)
        self.search.textChanged.connect(lambda *_:self.search_timer.start())
        bar.addWidget(self.search,1)
        self.month=QComboBox();self.month.addItem("全部月份",None);bar.addWidget(self.month)
        self.month.currentIndexChanged.connect(self._filter)
        copy=QPushButton("复制上周记录")
        copy.setIcon(render_icon("copy",window.palette_tokens()["accent"]))
        copy.clicked.connect(lambda: CopyWeek(window).exec())
        bar.addWidget(copy)
        add=QPushButton("＋ 新建课程");add.setObjectName("primary");add.clicked.connect(window.new_course);bar.addWidget(add)
        root.addLayout(bar)
        actions = QHBoxLayout()
        self.count = QLabel()
        self.count.setObjectName("subtitle")
        actions.addWidget(self.count, 1)
        self.hard = QPushButton("彻底删除选中项")
        self.hard.setObjectName("danger")
        self.hard.setEnabled(False)
        self.hard.clicked.connect(lambda: self.purge(False))
        actions.addWidget(self.hard)
        clear = QPushButton("彻底清理已删除记录")
        clear.clicked.connect(lambda: self.purge(True))
        actions.addWidget(clear)
        root.addLayout(actions)
        self.subject=QComboBox()
        bar.insertWidget(2,self.subject)
        self.subject.currentIndexChanged.connect(self._filter)
        self.model=RecordsModel(self);self.table=QTableView();self.table.setModel(self.model)
        style_table(self.table);self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.selectionModel().selectionChanged.connect(self.selection_changed)
        self.table.customContextMenuRequested.connect(self.menu);self.table.doubleClicked.connect(lambda index:self.edit(index.row()))
        header=self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        for index,width in enumerate((112,132,120,100,86,82,120)):
            self.table.setColumnWidth(index,width)
        self.loading_label=QLabel("课程记录将在切页后加载…")
        self.loading_label.setObjectName("subtitle")
        root.addWidget(self.loading_label)
        root.addWidget(self.table,1)
        self.detail=QLabel()
        self.detail.setWordWrap(True)
        self.detail.setObjectName("subtitle")
        root.addWidget(self.detail)
        self.table.selectionModel().currentRowChanged.connect(self.show_details)
        self.rows=[]
        self.load_task=Task(self)
        self.all_rows=[]
        self.data_dirty=True

    def show_details(self):
        i=self.table.currentIndex().row()
        if 0<=i<len(self.rows):
            row=self.rows[i]
            self.detail.setText("    ·    ".join(f"{key}   {row.get(key) or '未填写'}" for key in ("地点","课程类型","学生人数","任课老师")))

    def refresh(self):
        if not self.data_dirty or self.load_task.busy:
            return
        self.data_dirty=False
        self.count.setText("正在加载课程记录…")
        self.loading_label.setText("正在读取课程记录…")
        self.loading_label.show()
        self.hard.setEnabled(False)
        self.table.setEnabled(False)
        if hasattr(self.table,"empty"):
            self.table.empty.hide()
        self.load_task.start(self._query_records,self._records_loaded)

    def _query_records(self):
        rows=self.window.db.get_records()
        months=sorted({str(row["日期"])[:7] for row in rows if row.get("日期")},reverse=True)
        subjects=sorted({row["学科"] for row in rows if row.get("学科")})
        return rows,months,subjects

    def _records_loaded(self,result,error):
        # 写入或恢复发生在查询期间时，丢弃旧快照。
        if self.data_dirty:
            if self.window.stack.currentWidget() is self:
                self.refresh()
            return
        if error:
            self.data_dirty=True
            self.loading_label.setText(f"读取失败，重新进入页面可重试：{error}")
            return
        self.loading_label.hide()
        self.all_rows,months,subjects=result
        for box,values,label in ((self.month,months,"全部月份"),(self.subject,subjects,"全部学科")):
            with QSignalBlocker(box):
                selected=box.currentData()
                box.clear()
                box.addItem(label,None)
                for value in values:
                    box.addItem(value,value)
                box.setCurrentIndex(max(0,box.findData(selected)))
        self.table.setEnabled(True)
        self._filter()

    def _filter(self):
        self.search_timer.stop()
        if self.data_dirty or self.load_task.busy:
            return
        query=self.search.text().strip().casefold()
        month=self.month.currentData() or ""
        subject=self.subject.currentData()
        self.rows=[row for row in self.all_rows if (not month or row["日期"].startswith(month))
                   and (not subject or row["学科"]==subject)
                   and (not query or any(query in str(row.get(key) or "").casefold()
                                         for key in ("学生姓名","学科","地点","年级","任课老师")))
                   ]
        self.table.clearSelection()
        self.detail.clear()
        self.model.replace(self.rows)
        empty_state(self.table,"暂无匹配课程，可以调整筛选或新建课程")
        self.selection_changed()

    def selection_changed(self, *_):
        n = len(self.table.selectionModel().selectedRows())
        self.hard.setEnabled(n > 0 and self.table.isEnabled())
        self.hard.setText(f"彻底删除选中项 ({n})")
        self.count.setText(f"共 {len(self.rows)} 条   ·   Ctrl / Shift 多选，双击编辑")

    def purge(self, deleted):
        try:
            if deleted:
                rows = self.window.db.deleted_courses()
            elif self.table.isEnabled():
                rows = [self.rows[i.row()] for i in self.table.selectionModel().selectedRows()]
            else:
                return
            self.window.confirm_purge(rows, deleted)
        except Exception as error:
            self.window.notify(str(error))

    def edit(self,row,*_):
        if row<len(self.rows):self.window.edit_course(self.rows[row])
    def menu(self,pos):
        idx=self.table.indexAt(pos)
        if not idx.isValid():return
        record=self.rows[idx.row()];menu=QMenu(self)
        edit=menu.addAction("编辑课程");delete=menu.addAction("软删除课程")
        hard=menu.addAction("彻底删除选中项")
        chosen=menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen==edit:self.window.edit_course(record)
        elif chosen==delete:self.window.delete_course(record)
        elif chosen==hard:self.purge(False)


class SalaryPage(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window
        root=QVBoxLayout(self);root.setContentsMargins(6,4,6,6);root.setSpacing(14)
        top=QHBoxLayout();title=QLabel("薪资与导出");title.setObjectName("pageTitle");top.addWidget(title);top.addStretch()
        self.month=QDateEdit();self.month.setCalendarPopup(True);self.month.setDisplayFormat("yyyy年 MM月");self.month.setDate(QDate.currentDate());self.month.dateChanged.connect(self.refresh);top.addWidget(self.month)
        allbtn=QPushButton("导出全部课程 Excel");allbtn.clicked.connect(window.export_all_file);top.addWidget(allbtn)
        export=QPushButton("导出本月工资表");export.setObjectName("primary");export.clicked.connect(window.export_salary_file);top.addWidget(export)
        root.addLayout(top)
        self.metrics=[];grid=QGridLayout();grid.setHorizontalSpacing(12)
        for name in ("本月工资合计","课时费","学生信息费","加班增额"):
            m=MetricCard(name,"—");self.metrics.append(m);grid.addWidget(m,0,len(self.metrics)-1)
        root.addLayout(grid)
        self.progress=QProgressBar();self.progress.setTextVisible(False);self.progress.setFixedHeight(8);root.addWidget(self.progress)
        self.caption=QLabel();self.caption.setObjectName("subtitle");root.addWidget(self.caption)
        self.table=QTableWidget(0,8);self.table.setHorizontalHeaderLabels(["日期","时间","学生","学科","年级","课时","课时工资","加班"])
        style_table(self.table);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);balance_columns(self.table);root.addWidget(self.table,1)
        self.location=QLabel();self.location.setObjectName("subtitle");self.location.setWordWrap(True);root.addWidget(self.location)
    def refresh(self):
        q=self.month.date();result=self.window.service.month_salary(q.year(),q.month())
        summary=result["summary"]
        for m,k in zip(self.metrics,("本月工资合计","课时费","学生信息费","加班增加工资（已包含在课时费中）")):m.value.setText(money(summary[k]))
        rows=result["rows"];self.table.setRowCount(len(rows))
        empty_state(self.table,"所选月份暂无课程记录")
        total=max(1,result["total_salary"])
        self.progress.setValue(min(100,int(result["lesson_salary"]/total*100)) if rows else 0)
        self.progress.setFormat(f"课时费占总薪资 {self.progress.value()}%")
        self.caption.setText(f"课时费占比 {self.progress.value()}%    ·    {q.year()}年{q.month():02d}月 · {len(rows)} 节 · {sum(float(r.get('总课时') or 0) for r in rows):g} 课时。加班增加工资已包含于课时费，不重复累计。")
        for i,r in enumerate(rows):
            vals=[r.get("日期",""),f"{r.get('开始时间','')}–{r.get('结束时间','')}",r.get("学生姓名",""),r.get("学科",""),r.get("年级",""),str(r.get("总课时",0)),money(r.get("课时工资",0)),("周末/节假日" if float(r.get("三倍课时") or 0)>0 else "")]
            for j,val in enumerate(vals):
                cell=QTableWidgetItem(str(val))
                if j in (5,6):cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i,j,cell)
        self.location.setText("校区汇总  ·  "+"   |   ".join(f"{k}：{money(v['校区合计'])}" for k,v in result["location_totals"].items()) if rows else "")


def balance_columns(table):
    header=table.horizontalHeader()
    for col in (2,3,4,6):
        header.setSectionResizeMode(col,QHeaderView.Stretch)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)


def empty_state(table, message):
    if not hasattr(table,"empty"):
        table.empty=QWidget(table.viewport())
        table.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        box=QVBoxLayout(table.empty)
        box.setAlignment(Qt.AlignCenter)
        icon=QLabel()
        icon.setPixmap(render_icon("calendar","#779DE8",48).pixmap(48,48))
        box.addWidget(icon,0,Qt.AlignCenter)
        label=QLabel(message)
        label.setObjectName("subtitle")
        box.addWidget(label,0,Qt.AlignCenter)
        layout=QVBoxLayout(table.viewport())
        layout.addWidget(table.empty)
    table.empty.setVisible(table.model().rowCount()==0)


def style_table(table):
    table.setShowGrid(False);table.setAlternatingRowColors(True);table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection);table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.verticalHeader().setVisible(False);table.verticalHeader().setDefaultSectionSize(42)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    table.horizontalHeader().setHighlightSections(False);table.setWordWrap(False)


class MainWindow(QMainWindow):
    themeChanged=Signal(str)
    PAGES=("今日概览","日历日程","课程与记录","薪资与导出","AI 助手","备份与设置","数据分析")
    ICONS=("overview","calendar","courses","salary","ai","backup","chart")
    def __init__(self,db_path=None,settings=None):
        super().__init__()
        from PySide6.QtGui import QFontDatabase
        font=Path("/mnt/c/Windows/Fonts/msyh.ttc")
        if font.exists() and "Microsoft YaHei UI" not in QFontDatabase.families():
            QFontDatabase.addApplicationFont(str(font))
        self.setWindowTitle("课程管家 Desktop")
        self.resize(1280,820);self.setMinimumSize(1024,680)
        self.settings=settings or QSettings("WindowsCourseManager","Desktop")
        self.db=Database(db_path or database_path())
        self.service=self._make_service(self.db)
        self._config_paths=(Path(db_path).parent if db_path else app_data_dir())
        self.templates=self._read_json(self._config_paths/"CourseTemplate.json",{})
        try:set_holidays(load_holidays(self._config_paths/"holidays.json"))
        except ValueError:set_holidays([])
        self.setStyleSheet(stylesheet(self.palette_tokens()))
        self._quitting=False
        self._last_reminder_check=datetime.now()-timedelta(minutes=1)
        self._delivered_reminder_order=self._read_delivered_reminders()
        self._delivered_reminders=set(self._delivered_reminder_order)
        self._build()
        self.refresh_all()
        self.clock=QTimer(self)
        self.clock.timeout.connect(lambda:self.pages[0].refresh() if self.stack.currentIndex()==0 else None)
        self.clock.start(60000)
        self.reminder_clock=QTimer(self)
        self.reminder_clock.setInterval(30000)
        self.reminder_clock.timeout.connect(self.check_reminders)
        self.reminder_clock.start()
        QTimer.singleShot(0,self.check_reminders)
    @staticmethod
    def _read_json(path,default):
        try:
            value=json.loads(Path(path).read_text(encoding="utf-8"))
            return value if isinstance(value,type(default)) else default
        except (OSError,ValueError):return default
    @staticmethod
    def _make_service(db):
        from .core.services import CourseService
        return CourseService(db)
    def palette_tokens(self):
        return DARK if self.settings.value("theme","light")=="dark" else LIGHT
    def _build(self):
        root=QWidget();root.setObjectName("root");outer=QHBoxLayout(root);outer.setContentsMargins(18,16,18,16);outer.setSpacing(18)
        self.sidebar=QFrame();self.sidebar.setObjectName("sidebar");self.sidebar.setFixedWidth(238)
        navbox=QVBoxLayout(self.sidebar);navbox.setContentsMargins(13,17,13,14);navbox.setSpacing(7)
        brand=QHBoxLayout();logo=IconButton("calendar",self.palette_tokens()["accent"],25);logo.setFixedSize(42,42);logo.setStyleSheet(f"QToolButton{{background:{self.palette_tokens()['accent_soft']};border-radius:13px}}")
        brand.addWidget(logo);brandtxt=QVBoxLayout();name=QLabel("课程管家");name.setObjectName("brand");brandtxt.addWidget(name);sub=QLabel("Desktop");sub.setObjectName("subtitle");sub.setStyleSheet("font-size:9px;letter-spacing:1px");brandtxt.addWidget(sub);brand.addLayout(brandtxt,1);navbox.addLayout(brand);navbox.addSpacing(16)
        self.brand_name,self.brand_sub=name,sub
        self.collapsed=False
        self.sidebar_toggle=logo
        logo.setToolTip("展开或收起侧栏")
        logo.clicked.connect(self.toggle_sidebar)
        self.nav=[]
        for i,(name,icon) in enumerate(zip(self.PAGES,self.ICONS)):
            button=QPushButton(name);button.setObjectName("nav");button.setProperty("active",i==0);button.setToolTip(name)
            button.clicked.connect(lambda checked=False,index=i:self.navigate(index));self.nav.append(button);navbox.addWidget(button)
        navbox.addStretch(1)
        self.pet = Companions(self)
        navbox.addWidget(self.pet)
        self.pet.hide()
        self.theme_button=theme=QPushButton("切换深浅主题");theme.setObjectName("quiet");theme.clicked.connect(self.toggle_theme);navbox.addWidget(theme)
        self.version=version=QLabel("v1.2.0-desktop\n兼容 Android v2.1.0");version.setObjectName("subtitle");version.setAlignment(Qt.AlignCenter);navbox.addWidget(version)
        outer.addWidget(self.sidebar)
        self.stack=QStackedWidget();self.pages=[DashboardPage(self),CalendarPage(self),RecordsPage(self),SalaryPage(self),AIPage(self),BackupPage(self),AnalysisPage(self)]
        for page in self.pages:self.stack.addWidget(page)
        outer.addWidget(self.stack,1);self.setCentralWidget(root)
        self.toast=Toast(self.centralWidget())
        self.tray=QSystemTrayIcon(render_icon("calendar",self.palette_tokens()["accent"]),self)
        self.tray.setToolTip("课程管家 Desktop")
        tray_menu=QMenu(self)
        open_action=QAction("打开课程管家",self)
        open_action.triggered.connect(self.open_from_tray)
        quit_action=QAction("退出",self)
        quit_action.triggered.connect(self.quit_from_tray)
        tray_menu.addAction(open_action);tray_menu.addSeparator();tray_menu.addAction(quit_action)
        self.tray.setContextMenu(tray_menu)
        self.tray.activated.connect(lambda reason:self.open_from_tray()
                                    if reason==QSystemTrayIcon.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():self.tray.show()
        self.update_icons()

    def _read_delivered_reminders(self):
        try:
            value=json.loads(self.settings.value("reminders/delivered","[]"))
            return [item for item in value if isinstance(item,str)][-500:] if isinstance(value,list) else []
        except (TypeError,ValueError):
            return []

    def check_reminders(self):
        now=datetime.now()
        since=max(self._last_reminder_check,now-timedelta(hours=1))
        try:
            for key,row,due_at in due_reminders(self.db,since,now):
                if key in self._delivered_reminders:continue
                self._delivered_reminders.add(key)
                self._delivered_reminder_order.append(key)
                start=datetime.fromisoformat(row["start_at"])
                when=f"{start:%Y-%m-%d} 全天" if row.get("all_day") else start.strftime("%Y-%m-%d %H:%M")
                self.show_system_reminder(row["title"],f"{when} · 日程提醒")
            self._delivered_reminder_order=self._delivered_reminder_order[-500:]
            self._delivered_reminders=set(self._delivered_reminder_order)
            self._last_reminder_check=now
            self.settings.setValue("reminders/delivered",json.dumps(self._delivered_reminder_order))
        except Exception as error:
            self.notify(f"日程提醒检查失败：{error}")

    def show_system_reminder(self,title,message):
        if self.tray.isSystemTrayAvailable():
            self.tray.showMessage(title,message,QSystemTrayIcon.Information,10000)
        elif self.isVisible():
            self.notify(f"{title} · {message}")

    def open_from_tray(self):
        self.showNormal();self.raise_();self.activateWindow()

    def quit_from_tray(self):
        self._quitting=True
        self.close()

    def update_icons(self):
        colors=self.palette_tokens()
        self.sidebar_toggle.setIcon(render_icon("panel" if self.collapsed else "calendar",colors["accent"]))
        self.sidebar_toggle.setStyleSheet(f"background:{colors['accent_soft']};border-radius:12px")
        self.theme_button.setIcon(render_icon("theme",colors["muted"]))
        for i,button in enumerate(self.nav):
            button.setIconSize(QSize(22,22))
            button.setIcon(render_icon(self.ICONS[i],colors["accent" if self.stack.currentIndex()==i else "muted"]))

    def arrange(self):
        if not hasattr(self, "pages"):
            return
        wide = self.width() >= 1360
        self.pages[0].summary.setVisible(wide)
        self.pet.setFixedHeight(max(78, min(154, self.height()-630)))
        self.pet.setVisible(not self.collapsed and self.settings.value("pets", True, type=bool))
        if not self.collapsed:
            self.sidebar.setFixedWidth(258 if wide else 210 if self.width()<1150 else 238)
        header = self.pages[2].table.horizontalHeader()
        if getattr(self, "_wide_records", None) != wide:
            self._wide_records = wide
            for col in (2, 3, 6):
                header.setSectionResizeMode(col, QHeaderView.Stretch if wide else QHeaderView.Interactive)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def toggle_sidebar(self):
        self.collapsed=not self.collapsed;self.sidebar.setFixedWidth(78 if self.collapsed else 238)
        self.brand_name.setVisible(not self.collapsed);self.brand_sub.setVisible(not self.collapsed)
        self.version.setVisible(not self.collapsed)
        self.arrange()
        self.theme_button.setText("" if self.collapsed else "切换深浅主题")
        self.update_icons()
        for button,name in zip(self.nav,self.PAGES):
            button.setText("" if self.collapsed else name);button.setToolTip(name)
            button.setStyleSheet("QPushButton#nav{text-align:center}" if self.collapsed else "")
    def navigate(self,index):
        self.stack.setCurrentIndex(index)
        for i,button in enumerate(self.nav):
            active=i==index;button.setProperty("active",active);button.style().unpolish(button);button.style().polish(button)
        self.update_icons()
        if index==0:self.pages[0].refresh()
        if index==1:self.pages[1].refresh()
        if index==2:self.pages[2].refresh()
        if index==3:self.pages[3].refresh()
        if index==6:self.pages[6].refresh()
    def toggle_theme(self):
        value="dark" if self.settings.value("theme","light")!="dark" else "light"
        self.settings.setValue("theme",value);self.setStyleSheet(stylesheet(self.palette_tokens()))
        for button in self.nav:button.style().unpolish(button);button.style().polish(button)
        self.update_icons()
        self.themeChanged.emit(value)
        self.toast.show_message("已切换深色主题" if value=="dark" else "已切换浅色主题")
    def refresh_all(self,records_changed=True):
        if records_changed:
            self.pages[2].data_dirty=True
            self.pages[6].dirty=True
        # 隐藏页在 navigate 时刷新，避免一次写入触发多个全表查询。
        current=self.stack.currentIndex()
        if current in (0,1,2,3,6):
            self.pages[current].refresh()
    def notify(self,text):self.toast.show_message(text)
    def new_course(self):
        self._register_course()

    def new_course_at(self, day, minute):
        def hhmm(value):
            return f"{value//60:02d}:{value%60:02d}"
        self._register_course({"日期":day.isoformat(), "开始时间":hhmm(minute),
                               "结束时间":hhmm(min(1439,minute+40))})

    def _register_course(self, defaults=None):
        dialog=CourseDialog(self,defaults=defaults)
        if dialog.exec()==QDialog.Accepted:
            try:self.service.add_course(dialog.values());self.refresh_all();self.notify("课程已保存")
            except Exception as exc:self.notify(str(exc))
    def edit_course(self,row):
        dialog=CourseDialog(self,row)
        if dialog.exec()==QDialog.Accepted:
            try:
                if self.service.update_course(row["id"],dialog.values()):self.refresh_all();self.notify("课程已更新")
            except Exception as exc:self.notify(str(exc))
    def confirm_purge(self, rows, deleted=False):
        try:
            if not rows:
                self.notify("暂无已删除记录" if deleted else "请先选中课程")
                return
            lines = [f"{r['日期']} {r['开始时间']}  {str(r['学生姓名'] or '')[:32]} · {str(r['学科'] or '')[:16]}" for r in rows[:5]]
            if len(rows) > 5:
                lines.append(f"另有 {len(rows)-5} 条")
            scope = "已软删除" if deleted else "选中"
            prompt = f"永久删除 {len(rows)} 条{scope}课程？\n" + "\n".join(lines)
            prompt += "\n\n将从本机数据库彻底删除，不可撤销。已有备份不受影响。"
            dialog = QMessageBox(QMessageBox.Warning, "确认彻底删除", prompt,
                                 QMessageBox.Yes | QMessageBox.No, self)
            dialog.setTextFormat(Qt.PlainText)
            dialog.button(QMessageBox.Yes).setText("永久删除")
            dialog.button(QMessageBox.No).setText("取消")
            dialog.setDefaultButton(QMessageBox.No)
            if dialog.exec() != QMessageBox.Yes:
                return
            n = self.db.hard_delete_courses(rows)
            self.notify(f"已彻底删除 {n} 条课程")
            self.refresh_all()
        except Exception as error:
            self.notify(str(error))
            self.refresh_all()

    def delete_course(self,row):
        dialog=QDialog(self);dialog.setWindowTitle("确认软删除");layout=QVBoxLayout(dialog)
        label=QLabel(f"将课程“{row.get('学科','课程')} · {row.get('学生姓名','')}”标记为已删除？\n记录仍保留在本地并包含于完整备份。")
        label.setWordWrap(True);layout.addWidget(label)
        buttons=QDialogButtonBox(QDialogButtonBox.Yes|QDialogButtonBox.No);buttons.button(QDialogButtonBox.Yes).setObjectName("danger");buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec()!=QDialog.Accepted:return
        try:
            if self.service.delete_course(row["id"]):self.refresh_all();self.notify("课程已软删除")
        except Exception as exc:self.notify(str(exc))
    def export_salary_file(self):
        q=QDate.currentDate() if self.stack.currentIndex()==0 else self.pages[3].month.date();suggest=excel_filename(date(q.year(),q.month(),1),monthly=True)
        path,_=QFileDialog.getSaveFileName(self,"导出月度工资表",str(Path.home()/suggest),"Excel 工作簿 (*.xlsx)")
        if not path:return
        try:
            result=self.service.month_salary(q.year(),q.month());saved=export_salary(path,result);self.toast.show_message(f"工资表已导出",str(Path(saved).parent))
        except Exception as exc:self.notify(f"导出失败：{exc}")
    def export_all_file(self):
        suggest=excel_filename(date.today())
        path,_=QFileDialog.getSaveFileName(self,"导出全部课程记录",str(Path.home()/suggest),"Excel 工作簿 (*.xlsx)")
        if not path:return
        try:
            saved=export_records(path,self.db.get_records());self.toast.show_message(f"课程表已导出",str(Path(saved).parent))
        except Exception as exc:self.notify(f"导出失败：{exc}")
    def _holidays(self):
        try:return load_holidays(self._config_paths/"holidays.json")
        except ValueError:return set()
    def backup(self):
        default=Path.home()/__import__("desktop_app.core.cloud_backup",fromlist=["backup_filename"]).backup_filename()
        path,_=QFileDialog.getSaveFileName(self,"导出手机兼容 JSON 备份",str(default),"JSON 备份 (*.json)")
        if not path:return
        try:
            raw=export_bytes(self.db,self.templates,self._holidays())
            Path(path).write_bytes(raw);self.notify(f"备份已导出：{Path(path).name}")
        except Exception as exc:self.notify(f"备份失败：{exc}")
    def import_backup(self):
        path,_=QFileDialog.getOpenFileName(self,"导入手机或电脑备份",str(Path.home()),"JSON 备份 (*.json)")
        if not path:return
        try:
            data=json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except Exception as exc:self.notify(f"备份校验失败：{exc}");return
        self.confirm_restore(data)

    def confirm_restore(self, data, parent=None, source=""):
        try:
            preview=restore_preview(self.db,data)
        except Exception as exc:
            self.notify(f"备份校验失败：{exc}")
            return False
        dialog=QDialog(parent or self)
        dialog.setWindowTitle("恢复预览")
        dialog.setMinimumWidth(450)
        lay=QVBoxLayout(dialog)
        label=QLabel(source+preview)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        lay.addWidget(label)
        buttons=QDialogButtonBox(QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.addButton("确认恢复",QDialogButtonBox.AcceptRole).setObjectName("danger")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        lay.addWidget(buttons)
        if dialog.exec()!=QDialog.Accepted:
            return False
        try:
            restore_backup(self.db,data,self._config_paths/"CourseTemplate.json",self._config_paths/"holidays.json")
            self.templates=self._read_json(self._config_paths/"CourseTemplate.json",{});set_holidays(self._holidays())
            self.refresh_all();self.notify("备份恢复完成")
            return True
        except Exception as exc:
            self.notify(f"恢复失败：{exc}")
            return False
    def closeEvent(self,event):
        if self.pages[4].task.busy:
            self._quitting=False
            event.ignore()
            self.notify("AI 正在处理，请等当前请求结束后关闭。")
            return
        if not self._quitting and self.settings.value("close_to_tray",False,type=bool) and self.tray.isSystemTrayAvailable():
            self.hide()
            event.ignore()
            self.tray.showMessage("课程管家仍在运行","日程提醒会继续工作。可从系统托盘打开或退出。",
                                  QSystemTrayIcon.Information,5000)
            return
        self.clock.stop()
        self.reminder_clock.stop()
        self.tray.hide()
        self.db.create_backup()
        super().closeEvent(event)


class BackupPage(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window
        root=QVBoxLayout(self);root.setContentsMargins(6,4,6,6);root.setSpacing(16)
        title=QLabel("备份与设置");title.setObjectName("pageTitle");root.addWidget(title)
        box=card();lay=QVBoxLayout(box);lay.setContentsMargins(22,20,22,20);lay.setSpacing(14)
        heading=QLabel("手机与电脑共用的 JSON 备份");heading.setStyleSheet("font-size:17px;font-weight:700");lay.addWidget(heading)
        note=QLabel("兼容 Android v2.1.0 的 backup_version 1–3。恢复前会显示预览，覆盖前自动生成 SQLite 快照。");note.setWordWrap(True);note.setObjectName("subtitle");lay.addWidget(note)
        btns=QHBoxLayout();out=QPushButton("导出 JSON 备份");out.setObjectName("primary");out.clicked.connect(window.backup);inc=QPushButton("导入并恢复备份");inc.clicked.connect(window.import_backup);btns.addWidget(out);btns.addWidget(inc);lay.addLayout(btns)
        root.addWidget(box)
        cloud=card()
        layout=QVBoxLayout(cloud)
        layout.setContentsMargins(22,18,22,18)
        heading=QLabel("百度网盘")
        heading.setStyleSheet("font-size:17px;font-weight:700")
        layout.addWidget(heading)
        tip=QLabel("使用与手机端相同的应用目录上传备份，或下载后预览恢复。")
        tip.setObjectName("subtitle")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        open_cloud=QPushButton("管理网盘备份")
        open_cloud.clicked.connect(self.open_cloud)
        layout.addWidget(open_cloud)
        root.addWidget(cloud)
        theme=card();tlay=QVBoxLayout(theme);tlay.setContentsMargins(22,18,22,18);tlay.addWidget(QLabel("外观与提醒"))
        switch=QPushButton("切换浅色 / 深色主题");switch.clicked.connect(window.toggle_theme);tlay.addWidget(switch)
        pets = QCheckBox("灵动萌宠陪伴")
        pets.setChecked(window.settings.value("pets", True, type=bool))
        pets.toggled.connect(lambda on: window.settings.setValue("pets", on))
        pets.toggled.connect(window.arrange)
        tlay.addWidget(pets)
        tray_option=QCheckBox("关闭窗口时最小化到系统托盘，保持日程提醒运行")
        tray_option.setChecked(window.settings.value("close_to_tray",False,type=bool))
        tray_option.setEnabled(QSystemTrayIcon.isSystemTrayAvailable())
        tray_option.setToolTip("需要 Windows 系统托盘可用。退出程序后提醒不会继续运行。")
        tray_option.toggled.connect(lambda enabled:window.settings.setValue("close_to_tray",enabled))
        tlay.addWidget(tray_option);root.addWidget(theme)
        paths=card();play=QVBoxLayout(paths);play.setContentsMargins(22,18,22,18);play.addWidget(QLabel("本机数据目录"))
        label=QLabel(str(window._config_paths));label.setTextInteractionFlags(Qt.TextSelectableByMouse);label.setWordWrap(True);label.setObjectName("subtitle");play.addWidget(label);root.addWidget(paths);root.addStretch(1)

    def open_cloud(self):
        dialog = CloudDialog(self.window)
        dialog.exec()
        dialog.deleteLater()
