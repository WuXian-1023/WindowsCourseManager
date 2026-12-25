from datetime import date, datetime, timedelta
import json

from desktop_app.core.database import Database
from desktop_app.core.reminders import due_reminders
from desktop_app.event_dialog import EventDialog
from test_ui import make_window


def event_values(title, start, reminder=15, recurrence=None):
    return dict(title=title, description="", start_at=start,
                end_at=(datetime.fromisoformat(start) + timedelta(hours=1)).isoformat(timespec="minutes"),
                all_day=0, category="personal", color=None, reminder_minutes=reminder,
                recurrence_rule=recurrence, recurrence_until=None)


def test_due_reminders_include_recurring_occurrences(tmp_path):
    db = Database(tmp_path / "reminders.sqlite3")
    db.save_event(event_values("每周计划", "2026-12-22T10:00", 15,
                               json.dumps({"freq": "weekly", "interval": 1})))
    due = due_reminders(db, datetime(2026, 12, 29, 9, 44), datetime(2026, 12, 29, 9, 46))
    assert len(due) == 1
    assert due[0][1]["title"] == "每周计划"
    assert due[0][2] == datetime(2026, 12, 29, 9, 45)


def test_event_dialog_roundtrips_reminder_choice(tmp_path, qapp):
    window = make_window(tmp_path, qapp)
    dialog = EventDialog(window, date(2026, 12, 22))
    dialog.title.setText("提醒测试")
    dialog.reminder.setCurrentIndex(dialog.reminder.findData(30))
    assert dialog.values()["reminder_minutes"] == 30
    window.close()


def test_window_delivers_each_due_reminder_once(tmp_path, qapp, monkeypatch):
    window = make_window(tmp_path, qapp)
    now = datetime.now()
    start = (now + timedelta(minutes=3)).replace(second=0, microsecond=0)
    window.db.save_event(event_values("即将开始", start.isoformat(timespec="minutes"), 5))
    window._last_reminder_check = now - timedelta(minutes=10)
    delivered = []
    monkeypatch.setattr(window, "show_system_reminder", lambda title, message: delivered.append((title, message)))
    window.check_reminders()
    window.check_reminders()
    assert [title for title, _ in delivered] == ["即将开始"]
    assert "日程提醒" in delivered[0][1]
    window.close()
