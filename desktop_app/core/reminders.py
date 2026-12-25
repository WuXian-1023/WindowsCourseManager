"""计算桌面个人日程的系统提醒。"""
from datetime import datetime, timedelta

from .calendar_events import occurrences


def due_reminders(db, since, until):
    """返回 (key, occurrence, due_at) 列表，边界为 since < due_at <= until。"""
    if until <= since:
        return []
    first = since.date()
    last = (until + timedelta(days=366)).date()
    result = []
    for event, exceptions in db.calendar_sources(first, last, reminders=True):
        for occurrence in occurrences(event, exceptions, first, last):
            minutes = occurrence.get("reminder_minutes")
            if minutes is None:
                continue
            due_at = datetime.fromisoformat(occurrence["start_at"]) - timedelta(minutes=minutes)
            if since < due_at <= until:
                original = occurrence.get("_original", occurrence["start_at"])
                key = f"{event['id']}|{original}|{minutes}"
                result.append((key, occurrence, due_at))
    return sorted(result, key=lambda item: item[2])
