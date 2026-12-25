"""用临时数据库渲染桌面日历与编辑窗口。"""
import os
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from desktop_app.event_dialog import EventDialog
from desktop_app.main_window import MainWindow
from desktop_app.core.calculations import save_holidays


def main():
    app = QApplication([])
    out = Path("docs/screens/calendar")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="desktop-calendar-") as temporary:
        root = Path(temporary)
        settings = QSettings(str(root/"settings.ini"), QSettings.IniFormat)
        window = MainWindow(root/"demo.db", settings)
        day = date.today()
        save_holidays([day + timedelta(days=1)], root/"holidays.json")
        for offset, subject in [(0,"数学"),(0,"物理"),(1,"英语"),(2,"语文"),(-2,"科学")]:
            stamp = day + timedelta(days=offset)
            window.db.add_record({"日期":stamp.isoformat(),"开始时间":"09:00" if subject=="数学" else "09:30",
                                  "结束时间":"10:30","学生姓名":"测试学生","学科":subject,"年级":"8年级",
                                  "课程类型":"一对一","地点":"示例校区","学生人数":1})
        window.db.save_event(dict(title="跨天备课", category="work",
                                  start_at=f"{day-timedelta(days=1)}T22:30", end_at=f"{day}T08:30"))
        window.db.save_event(dict(title="个人阅读", category="personal",
                                  start_at=f"{day}T10:00", end_at=f"{day}T11:00"))
        window.db.save_event(dict(title="教研活动", category="important", all_day=1,
                                  start_at=f"{day}T00:00", end_at=f"{day+timedelta(days=1)}T00:00"))
        window.show()
        window.navigate(1)
        page = window.pages[1]
        for theme in ("light", "dark"):
            if window.palette_tokens()["name"] != theme:
                window.toggle_theme()
                window.toast.hide()
            for width, height in ((1024,680),(1280,820),(1440,900)):
                window.resize(width,height)
                app.processEvents()
                assert (window.width(),window.height())==(width,height)
                if app.platformName() != "offscreen":
                    for _ in range(10):
                        app.processEvents()
                        if window.windowHandle().isExposed():
                            break
                    assert window.windowHandle().isExposed()
                for index,name in ((0,"month"),(1,"week")):
                    page.mode.setCurrentIndex(index)
                    app.processEvents()
                    assert window.grab().save(str(out/f"{width}-{theme}-{name}.png"))
                if width == 1280:
                    dialog = EventDialog(page,day)
                    dialog.show()
                    app.processEvents()
                    assert dialog.grab().save(str(out/f"{width}-{theme}-editor.png"))
                    dialog.close()
        window.close()
    print(f"{app.platformName()} · {out}: 14 张截图")


if __name__ == "__main__":
    main()
