from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from desktop_app.core.calendar_layout import Item, lanes, load_items, month_grid, shift_month, week_grid
from desktop_app.event_dialog import EventDialog
from test_core import course
from test_ui import make_window


def test_grid_navigation_and_overlap():
    leap = date(2028, 2, 29)
    assert shift_month(date(2028, 1, 31), 1) == leap
    assert shift_month(date(2027, 12, 31), 1) == date(2028, 1, 31)
    cells = month_grid(leap)
    assert len(cells) == 42 and cells[0] == date(2028, 1, 31) and cells[-1] == date(2028, 3, 12)
    assert week_grid(date(2028, 1, 1))[0] == date(2027, 12, 27)
    items = [Item(name, start, end, "", "event", {}) for name, start, end in
             [("a", 60, 100), ("b", 70, 80), ("c", 80, 110), ("d", 110, 120)]]
    result = list(lanes(items))
    assert [(i.title, lane, total) for i, lane, total in result] == [
        ("a", 0, 2), ("b", 1, 2), ("c", 1, 2), ("d", 0, 1)]


def test_repeat_single_edit_and_all_day_roundtrip(tmp_path, qapp):
    window = make_window(tmp_path, qapp)
    day = date(2026, 12, 22)
    dialog = EventDialog(window, day)
    dialog.title.setText("全天周例会")
    dialog.all_day.setChecked(True)
    dialog.freq.setCurrentIndex(dialog.freq.findData("weekly"))
    event_id = window.db.save_event(dialog.values())
    next_week = day + timedelta(days=7)
    source = window.db.series(event_id)
    assert source["start_at"] == "2026-12-22T00:00"
    assert source["end_at"] == "2026-12-23T00:00"
    instance = window.db.events_between(next_week, next_week)[0]
    editor = EventDialog(window, next_week, row=instance, single=True)
    editor.title.setText("单次改名")
    data = editor.values()
    assert data["end_at"] == "2026-12-30T00:00"
    window.db.change_occurrence(event_id, instance["_original"], "one", data)
    assert window.db.events_between(next_week, next_week)[0]["title"] == "单次改名"
    assert window.db.events_between(day, day)[0]["title"] == "全天周例会"
    window.db.change_occurrence(event_id, instance["_original"], "one")
    assert not window.db.events_between(next_week, next_week)
    window.close()


def test_calendar_page_month_week_filter_and_clock(tmp_path, qapp):
    window = make_window(tmp_path, qapp)
    day = date(2026, 12, 22)
    window.db.add_record(course())
    window.db.save_event(dict(title="夜间日程", start_at="2026-12-21T23:30", end_at="2026-12-22T16:30"))
    window.navigate(1)
    page = window.pages[1]
    page.select(day)
    qapp.processEvents()
    assert page.agenda.count() == 2 and page.clock.isActive()
    assert len(page.month_cells) == 42
    QTest.mouseClick(page.month_cells[page.days.index(day-timedelta(days=1))], Qt.LeftButton)
    assert page.day == day-timedelta(days=1)
    page.mode.setCurrentIndex(1)
    qapp.processEvents()
    assert page.days == week_grid(day) and page.timeline.slots
    assert any(total == 2 for _, _, _, total in page.timeline.slots)
    page.filter.setCurrentIndex(page.filter.findData("course"))
    assert all(item.kind == "course" for group in page.items.values() for item in group)
    window.navigate(0)
    assert not page.clock.isActive()
    assert [item.time_label for item in load_items(window.db, week_grid(day))[day]] == [
        "00:00–16:30", "16:00–17:20"]
    window.close()


def test_week_pointer_creates_aligned_slot(tmp_path, qapp, monkeypatch):
    from PySide6.QtCore import QPoint
    from desktop_app.calendar_page import GUTTER, HOUR

    window = make_window(tmp_path, qapp)
    window.navigate(1)
    page = window.pages[1]
    page.mode.setCurrentIndex(1)
    qapp.processEvents()
    requests = []
    monkeypatch.setattr(page, "create", lambda day, minute, *_: requests.append((day,minute)))
    x = GUTTER + (page.timeline.width()-GUTTER)//14
    point = QPoint(x, 10*HOUR+3*HOUR//4)
    page.scroll.ensureVisible(x, point.y())
    QTest.mouseClick(page.timeline, Qt.LeftButton, pos=point)
    assert requests == [(page.days[0], 630)]
    window.close()
