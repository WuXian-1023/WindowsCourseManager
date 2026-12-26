"""桌面端不绑定 UI 的用例服务。"""
from datetime import date
from .database import Database
from .calculations import salary_for_month


class CourseService:
    def __init__(self, database):
        self.db = database

    def list_courses(self, query="", year=None, month=None):
        rows = self.db.get_records(query)
        if year and month:
            prefix = f"{year:04d}-{month:02d}-"
            rows = [row for row in rows if str(row.get("日期", "")).startswith(prefix)]
        return rows

    def month_salary(self, year, month):
        return salary_for_month(self.db.get_records(), year, month)

    def add_course(self, values):
        self.db.add_record(values)

    def update_course(self, record_id, values):
        return self.db.update_record(record_id, values)

    def delete_course(self, record_id):
        return self.db.soft_delete_record(record_id)

    def dashboard(self, today=None, now=None):
        from datetime import datetime
        from .calendar_events import segments
        from .calculations import parse_time
        now = now or datetime.now()
        today = today or now.date()
        rows = self.db.get_records()
        salary = salary_for_month(rows, today.year, today.month)
        timeline = []
        for item in self.db.get_records_by_date(today.isoformat()):
            start, end = [parse_time(item[key]).strftime("%H:%M") for key in ("开始时间","结束时间")]
            timeline.append(dict(time=f"{start} – {end}", end=end, kind="课程",
                                 title=f"{item['学科']}   ·   {item['学生姓名']}"))
        for event in self.db.events_between(today,today):
            for part in segments(event,today,today):
                start,end=part["开始时间"],part["结束时间"]
                timeline.append(dict(time="全天" if event["all_day"] else f"{start} – {end}",
                                     end=end, kind="日程", title=event["title"]))
        cutoff = now.strftime("%H:%M") if today == now.date() else ("24:00" if today<now.date() else "")
        return {"breakdown": (salary["fixed_salary"], salary["lesson_salary"], salary["info_fee"]),
                "hours":round(sum(r["总课时"] for r in salary["rows"]),2),
                "salary":salary["total_salary"],"today_count":sum(t["end"]>cutoff for t in timeline),
                "category_count":len({r["课程类型"] for r in rows if r["课程类型"]}),
                "course_count":len(rows),"timeline":sorted(timeline,key=lambda t:(t["time"]!="全天",t["time"]))}
