"""Android CourseTemplate.json with optional desktop metadata."""
import json
import re
from uuid import uuid4
from PySide6.QtCore import QSaveFile, QIODevice
from .core.calculations import LESSON_PRICE

HOURS = ("正常课时", "三倍课时", "总课时")


def names(text):
    return [s for s in re.split(r"[、，,;；\s]+", text) if s]


def template_row(item):
    teachers = item.get("teachers", [])
    count = item.get("student_count") or len(names(item["student"])) or 1
    meta = item.get("desktop_course", {})
    return dict(学生姓名=item["student"], 学生人数=count, 学科=item["subject"],
                地点=item.get("location", ""), 年级=item["grade"],
                任课老师="、".join(teachers) if isinstance(teachers, list) else teachers,
                开始时间=item["start"], 结束时间=item["end"],
                课程类型=meta.get("kind", "班课" if int(count) > 1 else "一对一"),
                **{key: meta.get(key) for key in HOURS})


def to_template(row, title, weekday, old=None):
    old = old or {}
    meta = {**old.get("desktop_course", {}), "title": title, "kind": row["课程类型"],
            "grade_rate": LESSON_PRICE[row["年级"]], "extra_per_student": 10,
            **{k: row[k] for k in HOURS}}
    return dict(old, id=old.get("id") or str(uuid4()), weekday=weekday,
                student=row["学生姓名"], student_count=row["学生人数"],
                grade=row["年级"], location=row["地点"], start=row["开始时间"],
                end=row["结束时间"], subject=row["学科"], desktop_course=meta,
                teachers=[s.strip() for s in re.split("[、，,;；]", row["任课老师"]) if s.strip()])


def save_templates(window, items):
    path = window._config_paths / "CourseTemplate.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != window.templates:
        raise ValueError("模板文件已发生变化，请重新打开应用后再编辑。")
    data = {"teachers": {}, **window.templates, "weekly_templates": items}
    raw = json.dumps(data, ensure_ascii=False, indent=2).encode()
    out = QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
        raise OSError(out.errorString())
    window.templates = data
