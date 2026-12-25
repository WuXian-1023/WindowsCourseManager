"""用虚构内容预览 AI 和百度网盘页面，不执行在线请求。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from desktop_app.ai_page import ModelDialog
from desktop_app.cloud_dialog import CloudDialog, CloudSettings
from desktop_app.core.cloud_backup import CloudBackupClient
from desktop_app.main_window import MainWindow


def main():
    app = QApplication([])
    dest = Path("docs/screens/connections")
    dest.mkdir(parents=True, exist_ok=True)

    def render(widget, name):
        widget.show()
        stop = monotonic() + 2
        while not widget.windowHandle().isExposed() and monotonic() < stop:
            app.processEvents()
            sleep(.01)
        assert widget.windowHandle().isExposed()
        app.processEvents()
        assert widget.grab().save(str(dest / (name + ".png")))

    with TemporaryDirectory(prefix="wcm-connections-") as work:
        root = Path(work)
        window = MainWindow(root/"render.db", QSettings(str(root/"settings.ini"), QSettings.IniFormat))
        for theme in ("light","dark"):
            if window.palette_tokens()["name"] != theme:
                window.toggle_theme()
                window.toast.hide()
            for width,height in ((1024,680),(1440,900)):
                window.resize(width,height)
                window.navigate(4)
                page = window.pages[4]
                page.reset()
                page.append("你", "这个月的课程安排有什么特点？")
                page.append("AI 助手", "本月课时主要集中在周三和周六。可以打开本机课程查询，按学科或教师查看明细。")
                label = f"{width}-{theme}"
                render(window, label+"-ai")
                assert (window.width(),window.height()) == (width,height)
                window.navigate(5)
                render(window, label+"-backup")
                if width == 1024:
                    model = ModelDialog(page,page.settings)
                    render(model,label+"-model")
                    model.close()
                    dialog = CloudDialog(window)
                    CloudBackupClient._save_secure_json(dialog.token_path, dict(
                        access_token="fake-test-value", authorized_paths=["/apps/课程管家"]))
                    dialog.show_list([
                        dict(name="课程日历备份_2026-12-24_103000.json", fs_id="1", size=26624, mtime=1798127400),
                        dict(name="course_backup_20261220_101000.json", fs_id="2", size=13600, mtime=1797781800),
                    ],None)
                    render(dialog,label+"-cloud")
                    config = CloudSettings(dialog,dialog.config_path)
                    render(config,label+"-settings")
                    config.close()
                    dialog.close()
        window.close()
    print(f"{app.platformName()}：保存 14 张截图至 {dest}")


if __name__ == "__main__":
    main()
