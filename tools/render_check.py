"""用临时数据库渲染真实 Qt 窗口。"""
import os
import tempfile
from datetime import date
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QPainter, QImage
from PySide6.QtWidgets import QApplication
from desktop_app.main_window import MainWindow,CourseDialog

app=QApplication([])
out=Path("docs/screens")
out.mkdir(exist_ok=True)
sheet=QImage(1600,1800,QImage.Format_RGB32)
sheet.fill(Qt.gray)
with tempfile.TemporaryDirectory() as folder, QPainter(sheet) as painter:
    temp=Path(folder)
    settings=QSettings(str(temp/"settings.ini"),QSettings.IniFormat)
    settings.setValue("theme","light")
    win=MainWindow(db_path=temp/"demo.db",settings=settings)
    day=date.today().isoformat()
    for i,subject in enumerate(["数学","英语","物理","语文","数学"]):
        hour=9+2*i
        win.db.add_record(dict(日期=day,开始时间=f"{hour:02}:00",结束时间=f"{hour+1:02}:20",
                               学生姓名=["林晨","苏禾","余乐","李明","方圆"][i],学生人数=1,
                               年级="8年级",学科=subject,任课老师="陈老师",地点="中心校区",
                               课程类型=["一对一","小班"][i%2]))
    win.db.save_event(dict(title="教研组备课会议",start_at=day+"T12:30",end_at=day+"T13:00",category="personal"))
    win.show()
    for n,(width,height,theme) in enumerate([(w,h,t) for w,h in ((1280,820),(1440,900),(1024,680)) for t in ("light","dark")]):
        if theme!=win.palette_tokens()["name"]:
            win.toggle_theme()
            win.toast.hide()
        win.resize(width,height)
        app.processEvents()
        assert win.width()==width and win.height()==height
        def capture(obj,name,j):
            app.processEvents()
            pix=obj.grab()
            if width!=1024:
                assert pix.save(str(out/f"{width}-{theme}-{name}.png"))
            if n<4:
                painter.drawPixmap(400*n,300*j,pix.scaled(400,299,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        for j,(idx,name) in enumerate(((0,"overview"),(2,"courses"),(3,"salary"),(5,"backup"))):
            win.navigate(idx)
            capture(win,name,j)
        for j,row in enumerate((None,win.db.get_records()[0])):
            dialog=CourseDialog(win,row)
            dialog.show()
            capture(dialog,("new","edit")[j],j+4)
            print(width,theme,dialog.width(),dialog.height())
            dialog.close()
    win.close()
sheet.save(str(out/"review.jpg"))
