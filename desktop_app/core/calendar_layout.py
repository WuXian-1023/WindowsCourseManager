"""日历可见范围、显示项与重叠排布，无 Qt 依赖。"""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from heapq import heappop, heappush

from .calendar_events import segments
from .calculations import parse_time


COLORS = dict(course="#16835D", work="#3776D4", life="#A76A08", important="#CC4856",
              personal="#8754C0", other="#15818E")


def month_grid(day):
    first = day.replace(day=1)
    start = first - timedelta(days=first.weekday())
    return tuple(start + timedelta(days=i) for i in range(42))


def week_grid(day):
    first = day - timedelta(days=day.weekday())
    return tuple(first + timedelta(days=i) for i in range(7))


def shift_month(day, delta):
    year, index = divmod(day.year * 12 + day.month - 1 + delta, 12)
    return date(year, index + 1, min(day.day, monthrange(year, index + 1)[1]))


def minutes(value):
    if value == "24:00":
        return 1440
    stamp = parse_time(value)
    return stamp.hour * 60 + stamp.minute + stamp.second / 60


@dataclass(frozen=True)
class Item:
    title: str
    start: float
    end: float
    color: str
    kind: str
    row: dict
    all_day: bool = False

    @property
    def time_label(self):
        def format_time(value):
            hour, minute = divmod(int(value), 60)
            return f"{hour:02d}:{minute:02d}"
        return "全天" if self.all_day else f"{format_time(self.start)}–{format_time(self.end)}"


def load_items(db, days, kind=None):
    buckets = {day: [] for day in days}
    first, last = days[0], days[-1]
    if kind != "event":
        with db.connect() as conn:
            rows = conn.execute(
                'SELECT * FROM records WHERE deleted_at IS NULL AND "日期" BETWEEN ? AND ? '
                'ORDER BY "日期", "开始时间", id', (first.isoformat(), last.isoformat())
            ).fetchall()
        for row in map(dict, rows):
            try:
                day = date.fromisoformat(row["日期"])
                start, end = minutes(row["开始时间"]), minutes(row["结束时间"])
            except (ValueError, TypeError):
                continue
            if end > start:
                title = " · ".join(filter(None, (row["学科"], row["学生姓名"]))) or "课程"
                buckets[day].append(Item(title, start, end, COLORS["course"], "course", row))
    if kind != "course":
        for event in db.events_between(first, last):
            for part in segments(event, first, last):
                day = date.fromisoformat(part["日期"])
                buckets[day].append(Item(event["title"], minutes(part["开始时间"]),
                                         minutes(part["结束时间"]), event["color"] or COLORS[event["category"]],
                                         "event", event, bool(event["all_day"])))
    for items in buckets.values():
        items.sort(key=lambda item: (not item.all_day, item.start, item.end, item.title))
    return buckets


def lanes(items):
    """每个重叠组共享列数。结束与开始相接的事件可以复用同一列。"""
    active, reusable, group = [], [], []
    width = 0
    for item in sorted(items, key=lambda i: (i.start, i.end)):
        while active and active[0][0] <= item.start:
            _, lane = heappop(active)
            heappush(reusable, lane)
        if not active and group:
            yield from ((previous, lane, width) for previous, lane in group)
            group, reusable, width = [], [], 0
        if reusable:
            lane = heappop(reusable)
        else:
            lane = width
            width += 1
        heappush(active, (item.end, lane))
        group.append((item, lane))
    yield from ((item, lane, width) for item, lane in group)
