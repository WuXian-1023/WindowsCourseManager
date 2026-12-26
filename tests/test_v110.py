from datetime import date
from PySide6.QtCore import Qt, QDate
from PySide6.QtTest import QTest
from desktop_app.analysis_page import aggregate, limits
from desktop_app.core.calculations import salary_for_month
from desktop_app.cloud_dialog import CloudDialog
from desktop_app.core import cloud_backup as cloud
from desktop_app.week_copy import CopyWeek, preview, identity
from test_connected_features import wait_for
from test_core import course
from test_ui import make_window


def test_week_selection_and_cache(tmp_path, qapp):
    w = make_window(tmp_path, qapp)
    w.db.add_records_bulk([course("2026-12-28", "A"), course("2027-01-03", "B")])
    w.navigate(2)
    wait_for(qapp, lambda: not w.pages[2].load_task.busy)
    w.pages[6].dirty = False
    box = CopyWeek(w)
    box.day.setDate(QDate(2027, 1, 6))
    assert [r["日期"] for r in box.selected()] == ["2027-01-04", "2027-01-10"]
    box.table.item(1, 0).setCheckState(Qt.Unchecked)
    box.confirm.click()
    wait_for(qapp, lambda: not w.pages[2].load_task.busy)
    assert len(w.pages[2].rows) == 3 and w.pages[6].dirty
    box.reload()
    assert not box.table.item(0,0).flags() & Qt.ItemIsEnabled
    assert [r["学生姓名"] for r in box.selected()] == ["B"]
    w.close()


def test_week_duplicate_race_and_soft_delete(tmp_path, qapp):
    w = make_window(tmp_path, qapp)
    w.db.add_record(course("2026-12-21"))
    target = date(2026,12,28)
    batch = [r for r,skip in preview(w.db,target) if not skip]
    w.db.add_record(course(str(target), 总课时=3))
    assert w.db.add_records_bulk(batch, identity=identity) == (0,1)
    w.db.soft_delete_record(w.db.get_records()[0]["id"])
    assert w.db.add_records_bulk(batch*2, identity=identity) == (1,1)
    assert len({r["cloud_id"] for r in w.db.get_records()}) == 2
    w.close()


def test_cloud_click_second_column_second_file(tmp_path,qapp,monkeypatch):
    w = make_window(tmp_path,qapp)
    dialog = CloudDialog(w)
    cloud.CloudBackupClient._save_secure_json(dialog.token_path, dict(access_token="fake",
        authorized_paths=[cloud.CloudBackupClient.defaults()["app_folder"]]))
    downloads, previews = [], []
    monkeypatch.setattr(cloud.CloudBackupClient,"download_bytes",
                        lambda self, file_id: downloads.append(file_id) or b'{"id":2}')
    monkeypatch.setattr(w,"confirm_restore",lambda data,parent,source: previews.append((data,source)))
    dialog.show()
    dialog.show_list([dict(name=f"{i}.json",fs_id=str(i),mtime=1700000000+i,size=1024) for i in (1,2)],None)
    qapp.processEvents()
    table = dialog.table
    assert not dialog.restore.isEnabled()
    for col in range(3):
        QTest.mouseClick(table.viewport(),Qt.LeftButton,Qt.NoModifier,table.visualItemRect(table.item(1,col)).center())
        assert len(table.selectedItems()) == 3 and dialog.restore.isEnabled()
    dialog.restore.click()
    wait_for(qapp,lambda: bool(previews))
    assert downloads == ["2"] and previews[0][0] == {"id":2}
    assert "2.json" in previews[0][1] and table.item(1,1).text() in previews[0][1]
    table.clearSelection()
    assert not dialog.restore.isEnabled()
    dialog.close()
    w.close()


def test_aggregate_month_and_cross_month_fees():
    rows = [course("2026-11-30"),course("2026-12-01"),course("2026-12-02", "B", 学科="物理")]
    d = aggregate(rows,date(2026,12,1),date(2026,12,31))
    assert d["salary"] == salary_for_month(rows,2026,12)["total_salary"]
    assert d["hours"] == 4 and d["delta"] == 100 and d["mean"] == 28/31
    assert len(d["subjects"]) == 2 and d["weekdays"][1][1] == 2
    assert sum(x[1] for x in d["trend"]) == 4
    part = aggregate(rows,date(2026,12,1),date(2026,12,1))
    assert part["salary"] == salary_for_month(rows[:2],2026,12)["lesson_salary"]
    assert len(aggregate(rows,None,None,True)["trend"]) == 2


def test_analysis_filters_and_render(tmp_path,qapp):
    w = make_window(tmp_path,qapp)
    w.db.add_record(course())
    w.navigate(6)
    page = w.pages[6]
    page.mode.setCurrentText("全部")
    page.unit.setCurrentIndex(1)
    wait_for(qapp,lambda: not page.task.busy)
    assert page.values[0].text()=="2"
    assert page.trend.points[0][0]=="2026-12"
    w.toggle_theme()
    assert not page.grab().isNull()
    assert limits("本学期",date(2027,1,3),None)==(date(2026,8,1),date(2027,1,31))
    w.close()


def test_copy_cancel_and_empty_week(tmp_path,qapp):
    w = make_window(tmp_path,qapp)
    box = CopyWeek(w)
    assert not box.confirm.isEnabled()
    w.db.add_record(course("2026-12-21", 总课时=None, 正常课时=None, 三倍课时=None))
    box.day.setDate(QDate(2026,12,30))
    box.select(False)
    assert not box.confirm.isEnabled()
    box.select(True)
    assert box.selected()[0]["总课时"] is None
    box.reject()
    assert len(w.db.get_records()) == 1
    w.close()


def test_analysis_empty_and_custom_period():
    import pytest
    start, end = limits("近 8 周",date(2026,12,25),None)
    assert (end-start).days == 55 and start.weekday()==0 and end.weekday()==6
    data = aggregate([],start,end)
    assert len(data["trend"]) == 8
    assert data["delta"] is None and data["peak"] == "—" and data["mean"] == 0
    with pytest.raises(ValueError,match="起始日期"):
        aggregate([],end,start)
    days = [course("2026-12-30"),course("2027-01-03"),course("2027-01-04")]
    data = aggregate(days,date(2026,12,30),date(2027,1,3))
    assert data["hours"] == 4
    assert data["salary"] == sum(salary_for_month(days[:2],y,m)["lesson_salary"]
                                  for y,m in [(2026,12),(2027,1)]) + 10


def test_analysis_consistent_with_full_month_payroll():
    rows = [course("2026-12-30"),course("2027-01-01"),course("2027-01-03", "B")]
    data = aggregate(rows,None,None)
    assert data["salary"] == round(sum(salary_for_month(rows,y,m)["total_salary"]
                                       for y,m in [(2026,12),(2027,1)]),2)
    assert data["trend"][4][1] == 6
