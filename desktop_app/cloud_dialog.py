"""百度网盘授权、备份列表与恢复入口。"""
import json
import secrets
from datetime import datetime

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .ai_page import subtitle
from .core.backup import export_bytes
from .core.cloud_backup import CloudBackupClient, CloudBackupError, backup_filename, callback_parameters
from .tasks import Task


def config_error():
    return "网盘配置无效或无法保存，请检查 AppKey、应用目录和本机存储权限。"


class CloudSettings(QDialog):
    def __init__(self, parent, path):
        super().__init__(parent)
        self.path = path
        self.setWindowTitle("网盘设置")
        self.setMinimumWidth(490)
        self.config = CloudBackupClient.load_config(path)
        form = QFormLayout(self)
        self.key = QLineEdit(str(self.config["client_id"]))
        self.folder = QLineEdit(self.config["app_folder"])
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setPlaceholderText("已配置，留空保留" if self.config.get("client_secret") else "授权或刷新凭证时需要")
        form.addRow("AppKey", self.key)
        form.addRow("应用目录", self.folder)
        form.addRow("SecretKey", self.secret)
        self.note = subtitle("恢复默认配置会保留已有授权文件。更换 AppKey 或目录后可能需要重新授权。")
        form.addRow(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("保存")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        defaults = buttons.addButton("恢复默认配置", QDialogButtonBox.ResetRole)
        defaults.clicked.connect(self.restore_defaults)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def restore_defaults(self):
        try:
            self.config = CloudBackupClient.reset_config(self.path)
        except (CloudBackupError, OSError, TypeError, ValueError):
            self.note.setText(config_error())
            return
        super().accept()

    def accept(self):
        try:
            CloudBackupClient.save_config(self.path, self.key.text(), self.secret.text(), self.folder.text())
        except (CloudBackupError, OSError, TypeError, ValueError):
            self.note.setText(config_error())
            return
        super().accept()


class AuthorizationDialog(QDialog):
    def __init__(self, parent, client, url):
        super().__init__(parent)
        self.redirect_uri = client.config["redirect_uri"]
        self.setWindowTitle("完成百度网盘授权")
        self.setMinimumWidth(525)
        form = QFormLayout(self)
        form.addRow(subtitle("请在浏览器选择课程管家应用目录并授权，然后把成功页面的完整地址粘贴到这里。也可分别填写同一页面的 code 和 state。"))
        browser = QPushButton("打开授权网页")
        browser.clicked.connect(lambda: self.open_browser(url))
        form.addRow(browser)
        self.callback = QLineEdit()
        self.code = QLineEdit()
        self.state = QLineEdit()
        for name, widget in (("回调地址", self.callback), ("code", self.code), ("state", self.state)):
            widget.setEchoMode(QLineEdit.Password)
            widget.setMaxLength(8192)
            form.addRow(name, widget)
        self.note = subtitle("")
        form.addRow(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("验证授权")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def open_browser(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            self.note.setText("未能打开默认浏览器。可在系统设置中检查浏览器后重试。")

    def accept(self):
        try:
            self.values = callback_parameters(self.callback.text(), self.redirect_uri,
                                              self.code.text(), self.state.text())
        except CloudBackupError as error:
            self.note.setText(str(error))
            return
        super().accept()


class CloudDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.directory = window._config_paths / "cloud"
        self.config_path = self.directory / "config.json"
        self.token_path = self.directory / "token.json"
        self.setWindowTitle("百度网盘备份")
        self.resize(760, 490)
        self.setMinimumSize(640, 410)
        self.task = Task(self)
        self.task.busy_changed.connect(self.refresh_controls)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        title = QLabel("百度网盘备份")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.status = subtitle("")
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.configure = QPushButton("网盘设置")
        self.authorize = QPushButton("连接或重新授权")
        self.refresh_list = QPushButton("刷新列表")
        self.upload = QPushButton("上传当前备份")
        self.upload.setObjectName("primary")
        for widget in (self.configure, self.authorize, self.refresh_list, self.upload):
            actions.addWidget(widget)
        actions.addStretch()
        layout.addLayout(actions)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["备份文件", "修改时间", "大小"])
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.refresh_controls)
        layout.addWidget(self.table, 1)
        self.note = subtitle("连接后可刷新列表。支持手机端生成的新旧命名格式。")
        layout.addWidget(self.note)
        bottom = QHBoxLayout()
        bottom.addStretch()
        self.restore = QPushButton("恢复选中备份")
        self.close_button = QPushButton("关闭")
        bottom.addWidget(self.restore)
        bottom.addWidget(self.close_button)
        layout.addLayout(bottom)
        self.configure.clicked.connect(self.settings)
        self.authorize.clicked.connect(self.start_authorization)
        self.refresh_list.clicked.connect(self.list)
        self.upload.clicked.connect(self.confirm_upload)
        self.restore.clicked.connect(self.preview)
        self.close_button.clicked.connect(self.reject)
        self.refresh_controls()

    def client(self):
        return CloudBackupClient(self.config_path, self.token_path, timeout=25)

    def refresh_controls(self, *_):
        connected = self.token_path.is_file()
        try:
            client = self.client()
            if connected:
                try:
                    client._read_token()
                except CloudBackupError:
                    connected = False
            status = client.folder + ("  ·  本机有授权凭证" if connected else "  ·  尚未连接或需重新授权")
            valid = True
        except (CloudBackupError, OSError, TypeError, ValueError):
            status = "网盘配置读取失败"
            valid = False
        self.status.setText(status)
        idle = not self.task.busy
        for widget in (self.configure, self.close_button):
            widget.setEnabled(idle)
        self.authorize.setEnabled(idle and valid)
        self.upload.setEnabled(idle and connected)
        self.refresh_list.setEnabled(idle and connected)
        self.table.setEnabled(idle)
        self.restore.setEnabled(idle and connected and len(self.table.selectionModel().selectedRows()) == 1)

    def done(self, status):
        if not self.task.busy:
            super().done(status)

    def settings(self):
        try:
            dialog = CloudSettings(self, self.config_path)
            result = dialog.exec()
            dialog.secret.clear()
            dialog.deleteLater()
            if result == QDialog.Accepted:
                self.table.setRowCount(0)
                self.note.setText("配置已保存，请刷新当前目录的备份列表。")
                self.refresh_controls()
        except (CloudBackupError, OSError, TypeError, ValueError):
            self.note.setText(config_error())

    def start_authorization(self):
        try:
            client = self.client()
            if not client.config.get("client_secret"):
                self.note.setText("请先在网盘设置中填写对应的 SecretKey。")
                self.settings()
                client = self.client()
                if not client.config.get("client_secret"):
                    return
            state_path = self.directory / ("state-" + secrets.token_hex(8) + ".json")
            url = client.build_authorize_url(state_path)
            dialog = AuthorizationDialog(self, client, url)
            result = dialog.exec()
            values = dialog.values if result == QDialog.Accepted else None
            for widget in (dialog.callback, dialog.code, dialog.state):
                widget.clear()
            dialog.deleteLater()
            if values is None:
                state_path.unlink(missing_ok=True)
                return
        except (CloudBackupError, OSError, TypeError, ValueError):
            self.note.setText("无法发起授权，请检查本机网盘设置。")
            return

        def authorize():
            try:
                return client.exchange_code(*values, state_path)
            finally:
                state_path.unlink(missing_ok=True)

        def completed(_, error):
            if error:
                self.note.setText("授权失败。请重新发起授权，核对回调参数、SecretKey 和应用目录。")
                return
            self.note.setText("授权成功。可刷新列表或上传备份。")
        self.note.setText("正在验证网盘授权…")
        self.task.start(authorize, completed)

    def list(self):
        self.note.setText("正在读取备份列表…")
        self.task.start(lambda: self.client().list_backups(), self.show_list)

    def show_list(self, entries, error):
        if error:
            self.note.setText("读取失败。请检查网络、授权和目录设置。")
            return
        self.table.clearSelection()
        self.table.setRowCount(len(entries))
        for i, data in enumerate(entries):
            name = QTableWidgetItem(data["name"])
            name.setToolTip(data["name"])
            name.setData(Qt.UserRole, data["fs_id"])
            try:
                timestamp = datetime.fromtimestamp(float(data["mtime"])).strftime("%Y-%m-%d %H:%M:%S") if data.get("mtime") else "时间未知"
                size = f"{int(data['size']) / 1024:,.1f} KiB"
            except (KeyError, ValueError, TypeError, OverflowError, OSError):
                timestamp = size = "—"
            for col, cell in enumerate((name, QTableWidgetItem(timestamp), QTableWidgetItem(size))):
                cell.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.table.setItem(i, col, cell)

        self.note.setText(f"找到 {len(entries)} 份备份。请点选要恢复的文件。" if entries else "当前目录没有课程管家备份。")
        self.refresh_controls()

    def confirm_upload(self):
        box = QDialog(self)
        box.setWindowTitle("确认上传备份")
        layout = QVBoxLayout(box)
        layout.addWidget(subtitle("将把课程记录、个人日程、课表模板与节假日上传到当前百度网盘应用目录。备份不含 AI Key 或网盘凭证。"))
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.addButton("确认上传", QDialogButtonBox.AcceptRole)
        buttons.accepted.connect(box.accept)
        buttons.rejected.connect(box.reject)
        layout.addWidget(buttons)
        if box.exec() != QDialog.Accepted:
            return
        templates, holidays = self.window.templates, self.window._holidays()
        self.note.setText("正在上传备份…")

        def completed(_, error):
            if error:
                self.note.setText("上传失败。请检查网络、网盘配额和授权。")
                return
            self.window.notify("网盘备份已上传")
            self.list()
        self.task.start(lambda: self.client().upload_bytes(
            export_bytes(self.window.db, templates, holidays), backup_filename()), completed)

    def preview(self):
        rows = self.table.selectionModel().selectedRows()
        if len(rows) != 1 or self.task.busy:
            return
        index = rows[0].row()
        current = self.table.item(index, 0)
        source = f"所选备份：{current.text()}\n修改时间：{self.table.item(index, 1).text()}\n\n"
        fs_id = current.data(Qt.UserRole)
        self.note.setText("正在下载备份…")

        def completed(data, error):
            if error:
                self.note.setText("下载失败或备份格式无效。请刷新列表后重试。")
                return
            changed = self.window.confirm_restore(data, parent=self, source=source)
            self.note.setText("云端备份恢复完成。" if changed else "本机未应用所选备份。")

        self.task.start(lambda: json.loads(self.client().download_bytes(fs_id).decode("utf-8-sig")), completed)
