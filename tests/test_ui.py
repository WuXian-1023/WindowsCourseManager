import time

from PySide6.QtCore import QSettings
from desktop_app.main_window import MainWindow,CourseDialog

def make_window(tmp_path,qapp):
    settings=QSettings(str(tmp_path/"settings.ini"),QSettings.IniFormat)
    w=MainWindow(db_path=tmp_path/"ui.db",settings=settings);w.show();qapp.processEvents();return w

def test_main_window_pages_and_navigation(tmp_path,qapp):
    w=make_window(tmp_path,qapp);assert w.size().width()>=1024 and len(w.pages)==7
    for i in range(7):w.navigate(i);qapp.processEvents()
    assert w.stack.currentIndex()==6
    from PySide6.QtCore import QThreadPool
    assert QThreadPool.globalInstance().waitForDone(4000)
    qapp.processEvents()
    assert not w.pages[6].dirty
    w.close()

def test_theme_persists_and_sidebar_collapses(tmp_path,qapp):
    w=make_window(tmp_path,qapp);w.toggle_theme();assert w.palette_tokens()["name"]=="dark"
    w.toggle_sidebar();assert w.collapsed and w.sidebar.width()==78
    w.close();assert QSettings(str(tmp_path/"settings.ini"),QSettings.IniFormat).value("theme")=="dark"

def test_course_dialog_fields(tmp_path,qapp):
    w=make_window(tmp_path,qapp);dialog=CourseDialog(w)
    assert len(dialog.inputs)==13 and dialog.inputs["学生人数"].value()==1
    w.close()

def test_records_create_edit_delete_service(tmp_path,qapp):
    w=make_window(tmp_path,qapp)
    values={"日期":"2026-12-22","开始时间":"16:00","结束时间":"17:00","正常课时":1,"三倍课时":0,"总课时":1,"地点":"测试","学生人数":1,"课程类型":"一对一","学生姓名":"测试","学科":"数学","年级":"8年级","任课老师":"测试"}
    w.service.add_course(values);row=w.service.list_courses()[0]
    w.service.update_course(row["id"],{**values,"学科":"英语"});assert w.service.list_courses()[0]["学科"]=="英语"
    w.service.delete_course(row["id"]);assert not w.service.list_courses();w.close()

def test_register_auto_and_filter(tmp_path,qapp):
    from PySide6.QtCore import QDate
    w=make_window(tmp_path,qapp)
    d=CourseDialog(w)
    assert d.inputs["日期"].date()==QDate.currentDate()
    for key,val in {"学生姓名":"示例","年级":"6年级","学科":"数学","开始时间":"09:00","结束时间":"08:00"}.items():
        d.inputs[key].setText(val)
    d.accept()
    assert not d.result()
    d.inputs["结束时间"].setText("09:40")
    assert d.values()["总课时"] is None
    w.service.add_course(d.values())
    w.service.add_course(dict(d.values(),学科="英语"))
    w.navigate(2)
    page=w.pages[2]
    end=time.monotonic()+4
    while page.load_task.busy:
        qapp.processEvents()
        assert time.monotonic()<end
        time.sleep(.005)
    assert float(page.model.index(0,5).data())==1
    page.subject.setCurrentIndex(page.subject.findData("数学"))
    assert len(page.rows)==1 and page.rows[0]["学科"]=="数学"
    assert w.service.dashboard()["hours"]==2
    page.search.setText("无匹配")
    end=time.monotonic()+1
    while page.search_timer.isActive() and time.monotonic()<end:
        qapp.processEvents()
        time.sleep(.01)
    qapp.processEvents()
    assert not page.rows
    w.close()
