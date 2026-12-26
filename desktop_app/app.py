"""课程管家桌面应用入口。"""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def smoke_test(app):
    """使用临时数据验证打包后的窗口和所有导航页。"""
    from .cloud_dialog import CloudDialog
    with TemporaryDirectory(prefix="course-manager-smoke-") as temp:
        work = Path(temp)
        settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
        window = MainWindow(work / "smoke.sqlite3", settings)
        window.show()

        def check():
            if not window.windowHandle().isExposed() or window.grab().isNull():
                app.exit(2)
                return
            try:
                for index in range(len(window.pages)):
                    window.navigate(index)
                from .course_dialog import CourseDialog
                editor = CourseDialog(window)
                editor.show()
                app.processEvents()
                assert not editor.grab().isNull()
                editor.reject()
                dialog = CloudDialog(window)
                assert window.stack.currentIndex() == 6
                assert not app.windowIcon().isNull()
                from PySide6.QtCore import QThreadPool
                assert QThreadPool.globalInstance().waitForDone(10000)
                app.processEvents()
                assert not window.pages[6].dirty and not window.pages[2].data_dirty
                assert not window.grab().isNull()
                assert dialog.status.text()
            except Exception:
                app.exit(3)
                return
            window.close()
            app.exit(0)

        QTimer.singleShot(700, check)
        return app.exec()


def main():
    app = QApplication(sys.argv)
    app.setOrganizationName("WindowsCourseManager")
    app.setApplicationName("CourseManager Desktop")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app_icon = QIcon(str(Path(__file__).resolve().parent / "assets" / "app_icon.png"))
    app.setWindowIcon(app_icon)
    if "--smoke-test" in sys.argv:
        return smoke_test(app)
    window = MainWindow()
    window.setWindowIcon(app_icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
