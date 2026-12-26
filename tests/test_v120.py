import json
import pytest
from PySide6.QtCore import Qt, QDate, QPoint, QThreadPool
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox, QMessageBox, QInputDialog
from desktop_app.core.backup import export_bytes, import_file
from desktop_app.core.calculations import calculate_one_record
from desktop_app.core.database import Database
from desktop_app.time_picker import Wheel
from desktop_app.templates import save_templates
from test_ui import make_window, CourseDialog
from test_core import course


@pytest.fixture
def window(tmp_path, qapp):
    w = make_window(tmp_path, qapp)
    yield w
    QThreadPool.globalInstance().waitForDone(5000)
    qapp.processEvents()
    w.close()


def automatic(window):
    return CourseDialog(window, course(正常课时=None, 三倍课时=None, 总课时=None))


def test_delete_real_sql_and_clean_tombstones(tmp_path):
    db = Database(tmp_path/"isolated.db")
    db.add_records_bulk([course(student=str(i)) for i in range(4)])
    rows = db.get_records()
    db.soft_delete_record(rows[0]["id"])
    assert db.hard_delete_courses(rows[1:3]) == 2
    with db.connect() as c:
        assert c.execute("SELECT count(*) FROM records").fetchone()[0] == 2
    assert db.hard_delete_courses(db.deleted_courses()) == 1
    assert db.get_records(include_deleted=True) == rows[3:]
    assert len(json.loads(export_bytes(db, {}, set()))["records"]) == 1


def test_stale_delete_rolls_back_all(window):
    window.db.add_records_bulk([course(), course(student="乙")])
    snapshot = window.db.get_records()
    window.db.update_record(snapshot[1]["id"], course(student="丙"))
    with pytest.raises(ValueError):
        window.db.hard_delete_courses(snapshot)
    assert len(window.db.get_records()) == 2


def test_batch_confirmation_and_refresh(window, qapp, monkeypatch):
    window.db.add_records_bulk([course(), course(student="乙")])
    window.navigate(2)
    page = window.pages[2]
    assert QThreadPool.globalInstance().waitForDone(4000)
    qapp.processEvents()
    page.table.selectAll()
    assert page.hard.isEnabled()
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.No)
    page.hard.click()
    assert len(window.db.get_records()) == 2
    window.pages[6].dirty = False
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.Yes)
    page.hard.click()
    assert QThreadPool.globalInstance().waitForDone(4000)
    qapp.processEvents()
    assert not window.db.get_records(include_deleted=True)
    assert not page.rows and window.pages[6].dirty


def test_auto_and_manual_override(window):
    d = automatic(window)
    f = d.inputs
    assert f["正常课时"].text() == "2" and d.values()["总课时"] is None
    f["开始时间"].setText("18:00")
    assert f["结束时间"].text() == "18:40" and "40 分钟" in d.duration.text()
    f["正常课时"].setText("1.5")
    f["三倍课时"].setText("2")
    assert f["总课时"].text() == "3.5"
    assert calculate_one_record(d.values())["总课时"] == 7.5
    f["总课时"].setText("8")
    f["结束时间"].setText("19:20")
    assert [d.values()[k] for k in ("正常课时", "三倍课时", "总课时")] == [1.5, 2, 8]
    d.reset_hours()
    assert f["正常课时"].text() == "2" and d.values()["总课时"] is None


def test_weekend_weight_and_midnight(window):
    d = automatic(window)
    f = d.inputs
    f["日期"].setDate(QDate(2026, 12, 26))
    assert [f[k].text() for k in ("正常课时", "三倍课时", "总课时")] == ["1.5", "0.5", "2"]
    assert calculate_one_record(d.values())["总课时"] == 3
    f["开始时间"].setText("23:57")
    assert f["结束时间"].text() == "23:59"


def test_wheel_click_drag_and_fine_minutes(window, qapp):
    d = automatic(window)
    d.show()
    qapp.processEvents()
    t = d.inputs["开始时间"]
    wheel = next(w for w in d.findChildren(Wheel) if w.editor is t and not w.hours)
    t.setText("16:12")
    QTest.mouseClick(wheel, Qt.LeftButton, pos=QPoint(20, 65))
    assert t.text() == "16:15"
    QTest.mousePress(wheel, Qt.LeftButton, pos=QPoint(20, 60))
    QTest.mouseMove(wheel, QPoint(20, 8))
    QTest.mouseRelease(wheel, Qt.LeftButton, pos=QPoint(20, 8))
    assert t.text() == "16:25"
    from PySide6.QtGui import QWheelEvent
    ev = QWheelEvent(QPoint(20, 30), QPoint(20, 30), QPoint(), QPoint(0, -120),
                     Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False)
    qapp.sendEvent(wheel, ev)
    assert t.text() == "16:30"
    d.reject()


def test_student_alignment_and_kind(window):
    d = automatic(window)
    f = d.inputs
    f["学生姓名"].setText("甲 乙、丙，丁,戊")
    assert d.values()["学生人数"] == 5 and d.values()["课程类型"] == "班课"
    assert d.values()["学生姓名"] == "甲、乙、丙、丁、戊"
    d.group.button(0).click()
    assert f["学生人数"].value() == 1
    with pytest.raises(ValueError, match="按姓名对齐"):
        d.values()
    d.align_names()
    assert d.values()["学生人数"] == 5
    f["学生姓名"].setText("甲")
    assert d.values()["课程类型"] == "一对一"


def test_locations_and_repeated_chip(window):
    window.db.add_record(course(地点="新校区"))
    d = automatic(window)
    assert d.inputs["地点"].findText("新校区") == 2
    for chip in d.chips:
        chip.click()
        chip.click()
        assert chip.isChecked() and d.values()["地点"] == chip.text()
    d.inputs["地点"].setCurrentText("其他")
    assert not any(b.isChecked() for b in d.chips)


def test_template_crud_and_json(window, tmp_path, monkeypatch):
    d = automatic(window)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("周二数学", True))
    d.inputs["正常课时"].setText("3")
    d.create()
    t = window.templates["weekly_templates"][0]
    assert t["weekday"] == "周二" and t["desktop_course"]["grade_rate"] == 35
    d.chips[1].click()
    d.overwrite()
    assert window.templates["weekly_templates"][0]["id"] == t["id"]
    path = tmp_path/"export.json"
    path.write_bytes(export_bytes(window.db, window.templates, set()))
    target = tmp_path/"copy.json"
    import_file(window.db, path, target, tmp_path/"test-holidays.json")
    assert json.loads(target.read_text()) == window.templates
    new = CourseDialog(window)
    dt = new.inputs["日期"].date()
    new.presets.setCurrentIndex(1)
    new.apply(1)
    assert new.values()["正常课时"] == 3 and new.values()["地点"] == "二中"
    assert new.inputs["日期"].date() == dt
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: QMessageBox.Yes)
    new.remove()
    assert not json.loads((tmp_path/"CourseTemplate.json").read_text())["weekly_templates"]


def test_android_template_preserves_unknown_fields(window, monkeypatch):
    phone = dict(id="old", weekday="周一", student="甲、乙", start="10:00", end="11:20",
                 subject="物理", teachers=["张", "李"], grade="9年级", other=12)
    save_templates(window, [phone])
    d = CourseDialog(window)
    d.presets.setCurrentIndex(1)
    d.apply(1)
    assert d.values()["任课老师"] == "张、李" and d.values()["学生人数"] == 2
    assert d.values()["总课时"] is None
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("班课", True))
    d.overwrite()
    assert window.templates["weekly_templates"][0]["other"] == 12


def test_pet_visibility_and_wide_layout(window, qapp):
    window.resize(1600, 920)
    qapp.processEvents()
    assert window.pages[0].summary.isVisible() and window.pet.clock.isActive()
    window.pet.cheer()
    assert window.pet.message
    switch = next(b for b in window.pages[5].findChildren(QCheckBox) if "萌宠" in b.text())
    switch.click()
    assert not window.pet.clock.isActive() and not window.settings.value("pets", type=bool)
    window.resize(1024, 680)
    qapp.processEvents()
    assert not window.pages[0].summary.isVisible()


def test_single_confirmation_defaults_to_cancel(window, qapp):
    from PySide6.QtCore import QTimer
    window.db.add_record(course())
    row = window.db.get_records()[0]
    seen = []

    def confirm():
        box = qapp.activeModalWidget()
        seen.append((box.text(), box.defaultButton().text()))
        box.button(QMessageBox.Yes).click()

    QTimer.singleShot(0, confirm)
    window.confirm_purge([row])
    assert "测试学生" in seen[0][0] and seen[0][1] == "取消"
    assert not window.db.get_records(include_deleted=True)
