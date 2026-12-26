"""桌面 AI 对话、模型切换和本机课程查询。"""
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                               QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from .core.ai_core import AssistantError, CourseManagerAgent, DEFAULT_URL, ModelSettings
from .core.course_ai.core import VIEWS
from .tasks import Task


def subtitle(text):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setObjectName("subtitle")
    label.setWordWrap(True)
    return label


class ModelDialog(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("AI 服务设置")
        self.setMinimumWidth(490)
        self.settings = settings
        url, model, key = settings.config
        form = QFormLayout(self)
        form.setContentsMargins(18, 16, 18, 16)
        heading = QLabel(self.windowTitle())
        heading.setObjectName("pageTitle")
        form.addRow(heading)
        self.url = QLineEdit(url)
        reset = QPushButton("恢复默认地址")
        reset.clicked.connect(lambda: self.url.setText(DEFAULT_URL))
        endpoint = QHBoxLayout()
        endpoint.addWidget(self.url, 1)
        endpoint.addWidget(reset)
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems(settings.models)
        self.model.setCurrentText(model)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("已配置，留空保留" if key else "请填写 API Key")
        self.clear_key = QCheckBox("清除已保存的 API Key")
        self.clear_key.setEnabled(bool(key))
        self.clear_key.toggled.connect(self.key.setDisabled)
        form.addRow("服务地址", endpoint)
        form.addRow("模型", self.model)
        form.addRow("API Key", self.key)
        form.addRow("", self.clear_key)
        self.test_connection = QPushButton("测试连接")
        self.test_connection.clicked.connect(self.run_connection_test)
        form.addRow("", self.test_connection)
        self.note = subtitle("API Key 仅保存到本机，用于向所选 HTTPS 服务认证。")
        form.addRow(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("保存")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        for button in buttons.buttons():
            button.setIcon(QIcon())
        buttons.button(QDialogButtonBox.Save).setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def run_connection_test(self):
        from .core.ai_core import request_model
        key = "" if self.clear_key.isChecked() else self.key.text().strip() or self.settings.config[2]
        config = (self.url.text(), self.model.currentText().strip(), key)
        self.test_connection.setEnabled(False)
        self.note.setText("正在测试接口…")
        from .tasks import Task
        self.connection_task = Task(self)
        def complete(value, error):
            self.test_connection.setEnabled(True)
            self.note.setText("连接成功，模型已返回响应。" if error is None else str(error))
        self.connection_task.start(lambda: request_model(
            config, [{"role": "user", "content": "请仅回复：连接成功"}], max_tokens=2
        ), complete)

    def accept(self):
        old_url, _, old_key = self.settings.config
        from .core.ai_core import normalize_base
        try:
            url = normalize_base(self.url.text())
            if url != old_url and old_key and not (self.key.text().strip() or self.clear_key.isChecked()):
                self.note.setText("地址已变更。请填写新地址对应的 Key，或勾选清除已有 Key。")
                return
            key = "" if self.clear_key.isChecked() else self.key.text().strip() or old_key
            self.settings.save(url, self.model.currentText(), key)
        except (ValueError, OSError):
            self.note.setText("无法保存。请检查 HTTPS 地址、模型名称和本机配置目录。")
            return
        super().accept()


class AIPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.config_path = window._config_paths / "ai" / "course_models.json"
        self.settings = self.load_settings()
        self.agent = CourseManagerAgent(window.db.path)
        self.task = Task(self)
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 6)
        root.setSpacing(12)
        heading = QHBoxLayout()
        title = QLabel("AI 助手")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        heading.addStretch()
        self.model = QComboBox()
        self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model.setMinimumContentsLength(20)
        self.configure = QPushButton("服务设置")
        self.clear = QPushButton("清空对话")
        self.clear.setObjectName("danger")
        for item in (self.model, self.configure, self.clear):
            heading.addWidget(item)
        root.addLayout(heading)
        self.status = subtitle("")
        root.addWidget(self.status)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("chatScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        board = QWidget()
        board.setObjectName("chatBoard")
        self.messages = QVBoxLayout(board)
        self.messages.setContentsMargins(1, 5, 8, 5)
        self.messages.setSpacing(8)
        self.messages.addStretch(1)
        self.scroll.setWidget(board)
        root.addWidget(self.scroll, 1)
        query = QHBoxLayout()
        query.addWidget(QLabel("本机查询"))
        self.views = QComboBox()
        self.views.addItems(VIEWS)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setDisplayFormat("yyyy-MM-dd")
        self.date.setCalendarPopup(True)
        self.student = QLineEdit()
        self.student.setPlaceholderText("学生姓名")
        self.query_button = QPushButton("查询")
        self.query_button.clicked.connect(self.query)
        self.views.currentTextChanged.connect(lambda label: self.student.setVisible(label == "学生详情"))
        self.student.hide()
        for item in (self.views, self.date, self.student, self.query_button):
            query.addWidget(item)
        query.addStretch()
        root.addLayout(query)
        compose = QHBoxLayout()
        self.prompt = QLineEdit()
        self.prompt.setPlaceholderText("例如：帮我分析这个月的课时与工资")
        self.prompt.setMaxLength(12000)
        self.send_button = QPushButton("发送")
        self.send_button.setObjectName("primary")
        compose.addWidget(self.prompt, 1)
        compose.addWidget(self.send_button)
        root.addLayout(compose)
        root.addWidget(subtitle("在线发送时，输入内容和课程统计摘要会交给所选服务。本机查询可离线使用。"))
        self.prompt.returnPressed.connect(self.send)
        self.send_button.clicked.connect(self.send)
        self.configure.clicked.connect(self.edit_settings)
        self.clear.clicked.connect(self.reset)
        self.model.currentTextChanged.connect(self.change_model)
        self.task.busy_changed.connect(self.refresh_controls)
        self.window.themeChanged.connect(self.apply_theme)
        self.apply_theme()
        self.refresh_config()
        self.reset()

    def apply_theme(self, *_):
        palette = self.window.palette_tokens()
        self.setStyleSheet(f"""
            QScrollArea#chatScroll, QWidget#chatBoard {{background:{palette['window']};border:0}}
            QFrame[chatUser=true] {{background:{palette['accent_soft']};border:1px solid {palette['line']}}}
        """)

    def load_settings(self):
        try:
            return ModelSettings(self.config_path)
        except (OSError, ValueError, TypeError, AttributeError):
            return None

    def refresh_controls(self, *_):
        busy = self.task.busy
        for control in (self.configure, self.clear, self.query_button, self.send_button):
            control.setEnabled(not busy)
        self.model.setEnabled(not busy and self.settings is not None)
        if busy:
            self.status.setText("正在处理，请稍候…")
        elif not self.settings:
            self.status.setText("本机 AI 配置读取失败。仍可使用本机查询。")
        elif self.settings.config[2]:
            self.status.setText("API Key 已配置。发送时连接所选模型。")
        else:
            self.status.setText("请先配置 API Key。也可以直接使用本机查询。")

    def refresh_config(self):
        self.model.blockSignals(True)
        self.model.clear()
        if self.settings:
            self.model.addItems(self.settings.models)
            self.model.setCurrentText(self.settings.config[1])
            self.agent.configure(*self.settings.config)
        self.model.blockSignals(False)
        self.refresh_controls()

    def edit_settings(self):
        if not self.settings:
            self.window.notify("请先检查应用数据目录中的 AI 配置文件。")
            return
        dialog = ModelDialog(self, self.settings)
        result = dialog.exec()
        dialog.key.clear()
        dialog.deleteLater()
        if result == QDialog.Accepted:
            self.refresh_config()
            self.reset()
            self.window.notify("AI 设置已保存")

    def change_model(self, name):
        if not name or not self.settings or name == self.settings.config[1]:
            return
        url, _, key = self.settings.config
        try:
            self.settings.save(url, name, key)
        except (ValueError, OSError):
            self.refresh_config()
            self.window.notify("模型切换失败，原配置已保留。")
            return
        self.refresh_config()
        self.reset()

    def reset(self):
        self.agent.reset()
        while self.messages.count() > 1:
            self.messages.takeAt(0).widget().deleteLater()
        self.append("课程管家", "可查询课程、月度工资和加班统计。试试下方的本机查询，或配置模型后开始对话。")

    def append(self, role, body):
        box = QFrame()
        box.setProperty("class", "card")
        box.setProperty("chatUser", role == "你")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 10)
        title = subtitle(role)
        title.setStyleSheet("font-weight:700")
        text = QLabel(str(body))
        text.setTextFormat(Qt.PlainText)
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text.setMinimumWidth(0)
        text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(title)
        layout.addWidget(text)
        self.messages.insertWidget(self.messages.count()-1, box)
        bar = self.scroll.verticalScrollBar()
        self.scroll.widget().layout().activate()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self, lambda: bar.setValue(bar.maximum()))

    def send(self):
        prompt = self.prompt.text().strip()
        if not prompt or self.task.busy:
            return
        if not self.settings or not self.settings.config[2]:
            self.window.notify("请先在服务设置中填写 API Key。")
            return
        self.prompt.clear()
        self.append("你", prompt)
        self.task.start(lambda: self.agent.chat(prompt), lambda value, error: self.complete("AI 助手", value, error))

    def query(self):
        label, day, student = self.views.currentText(), self.date.date().toString("yyyy-MM-dd"), self.student.text()
        self.task.start(lambda: self.agent.local_query(label, day, student),
                        lambda value, error: self.complete("本机查询 · " + label, value, error))

    def complete(self, role, value, error):
        if error:
            if isinstance(error, AssistantError):
                message = str(error)
            else:
                message = "处理失败。请检查网络、模型配置或查询条件后重试。" if role == "AI 助手" else "查询失败，请检查日期和课程记录。"
            self.append("未完成", message)
        else:
            self.append(role, value)
