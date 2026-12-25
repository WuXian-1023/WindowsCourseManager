import json
from pathlib import Path
from datetime import date
import pytest
from desktop_app.core.database import Database,DB_VERSION
from desktop_app.core.calculations import salary_for_month
from desktop_app.core.backup import export_bytes,import_file
from desktop_app.core.ai_core import DEFAULT_URL,DEFAULT_MODEL,MODELS

def course(day="2026-12-22",student="测试学生",**extra):
    row={"日期":day,"开始时间":"16:00","结束时间":"17:20","正常课时":2,"三倍课时":0,"总课时":2,"地点":"测试校区","学生人数":1,"课程类型":"一对一","学生姓名":student,"学科":"数学","年级":"8年级","任课老师":"测试教师"}
    row.update(extra);return row

def test_schema_v3_and_round_trip(tmp_path):
    db=Database(tmp_path/"test.db");assert DB_VERSION==3;db.add_record(course())
    event=db.save_event(dict(title="个人计划",start_at="2026-12-22T18:00",end_at="2026-12-22T19:00",category="personal"))
    data=json.loads(export_bytes(db,{"weekly_templates":[]},set()))
    assert data["backup_version"]==3 and len(data["records"])==1 and data["calendar_events"][0]["id"]==event
    db.add_record(course("2026-12-23"));file=tmp_path/"课程日历备份_2026-12-24_120000.json"
    file.write_bytes(export_bytes(db,{},set()))
    import_file(db,file,tmp_path/"CourseTemplate.json",tmp_path/"holidays.json")
    assert len(db.get_records())==2
    assert db.events_between(date(2026,12,22),date(2026,12,22))[0]["title"]=="个人计划"

def test_old_v2_preserves_events(tmp_path):
    db=Database(tmp_path/"test.db");db.save_event(dict(title="已有计划",start_at="2026-12-22T18:00",end_at="2026-12-22T19:00",category="personal"))
    data={"backup_version":2,"records":[course()],"templates":{},"holidays":[]}
    file=tmp_path/"course_backup_20261222_120000.json";file.write_text(json.dumps(data),encoding="utf-8")
    import_file(db,file,tmp_path/"CourseTemplate.json",tmp_path/"holidays.json")
    assert len(db.get_records())==1
    assert db.events_between(date(2026,12,22),date(2026,12,22))[0]["title"]=="已有计划"

def test_salary_matches_android_core(tmp_path):
    db=Database(tmp_path/"test.db");db.add_record(course(student="甲、乙"))
    result=salary_for_month(db.get_records(),2026,12)
    assert result["summary"]["课时费"]==pytest.approx(46.67)
    assert result["summary"]["学生信息费"]==20 and result["total_salary"]==pytest.approx(3566.67)

def test_calendar_not_counted_as_salary(tmp_path):
    db=Database(tmp_path/"test.db");db.add_record(course());before=salary_for_month(db.get_records(),2026,12)
    db.save_event(dict(title="课程分类日程",start_at="2026-12-22T18:00",end_at="2026-12-22T19:00",category="course"))
    assert before==salary_for_month(db.get_records(),2026,12)

def test_ai_presets():
    assert DEFAULT_URL=="https://gpt-api.cc/v1" and DEFAULT_MODEL=="claude-opus-4-5"
    assert len(MODELS)==len(set(MODELS))==13

def test_migrate_android_v1_schema_to_v3(tmp_path):
    import sqlite3
    path=tmp_path/"old.db"
    fields=[]
    for name in __import__("desktop_app.core.database",fromlist=["COLUMNS"]).COLUMNS:
        kind="REAL" if name in ("正常课时","三倍课时","总课时") else "INTEGER" if name=="学生人数" else "TEXT"
        fields.append(f'"{name}" {kind}')
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE records (id INTEGER PRIMARY KEY AUTOINCREMENT,"+",".join(fields)+")")
        row=course()
        columns=__import__("desktop_app.core.database",fromlist=["COLUMNS"]).COLUMNS
        conn.execute("INSERT INTO records ("+",".join(f'"{c}"' for c in columns)+") VALUES ("+",".join("?" for _ in columns)+")",[row[c] for c in columns])
        conn.execute("PRAGMA user_version=1")
    db=Database(path)
    assert db.get_records()[0]["学生姓名"]=="测试学生"
    with db.connect() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0]==3
        names={row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"records","calendar_events","calendar_event_exceptions"}<=names
    assert list((tmp_path/"backups/migrations").glob("course_manager_pre_v3_*.db"))

def test_excel_exports(tmp_path):
    from desktop_app.core.exporter import export_records,export_salary
    db=Database(tmp_path/"test.db");db.add_record(course())
    all_file=Path(export_records(tmp_path/"课程课时统计_2026-12-24.xlsx",db.get_records()))
    result=salary_for_month(db.get_records(),2026,12)
    salary_file=Path(export_salary(tmp_path/"课程课时统计_2026年12月.xlsx",result))
    assert all_file.exists() and salary_file.exists()
    from openpyxl import load_workbook
    assert load_workbook(salary_file,read_only=True).sheetnames[0]=="课时工资明细"

def test_settings(tmp_path):
    from desktop_app.core.ai_core import ModelSettings,completion_url
    path=tmp_path/"ai/settings.json"
    ModelSettings(path).save(DEFAULT_URL+"/v1/chat/completions","demo","")
    assert ModelSettings(path).config==(DEFAULT_URL,"demo","")
    assert completion_url(DEFAULT_URL+"/")==DEFAULT_URL+"/chat/completions"

def test_restore_invalid(tmp_path):
    db=Database(tmp_path/"test.db")
    db.add_record(course())
    before=db.backup_tables()
    data=json.loads(export_bytes(db,{},set()))
    data["records"][0]["结束时间"]="10:00"
    file=tmp_path/"bad.json"
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        import_file(db,file,tmp_path/"templates.json",tmp_path/"holidays.json")
    assert db.backup_tables()==before

def test_android_exchange(tmp_path):
    import subprocess,sys
    android=Path(__file__).resolve().parents[2]/"AndroidCourseManager"
    if not (android/"database.py").exists():
        pytest.skip("需要只读手机端源码")
    def mobile(code):
        subprocess.run([sys.executable,"-B","-c",f"import sys;sys.path.insert(0,{str(android)!r})\n"+code],
                       cwd=tmp_path,check=True)
    mobile(f"""
from database import Database
import json
from cloud_backup import serialize_backup_data
from pathlib import Path
db=Database(Path('mobile.db'))
db.add_record({course()!r})
db.add_record({course(student="已删除")!r})
db.soft_delete_record(2)
eid=db.save_event(dict(title="周计划",recurrence_rule=json.dumps(dict(freq="weekly")),start_at="2026-12-22T18:00",end_at="2026-12-22T19:00",category="personal"))
db.change_occurrence(eid,'2026-12-29T18:00','one')
Path('phone.json').write_bytes(serialize_backup_data(**db.backup_tables(),templates={{'teachers':{{'demo':[]}}}},holidays=['2026-12-22'],created_at='2026-12-22T10:00'))
""")
    db=Database(tmp_path/"pc.db")
    t,h=tmp_path/"t.json",tmp_path/"h.json"
    import_file(db,tmp_path/"phone.json",t,h)
    assert len(db.get_records())==1
    (tmp_path/"desktop.json").write_bytes(export_bytes(db,json.loads(t.read_text()),json.loads(h.read_text())["holidays"]))
    mobile("""
from database import Database
from restore_validation import restore_backup
from pathlib import Path
import json
db=Database(Path("second.db"))
restore_backup(db,json.loads(Path("desktop.json").read_text()),Path("t2.json"),Path("h2.json"))
assert db.backup_tables()==Database(Path("mobile.db")).backup_tables()
for key in ("t","h"):
    assert json.loads(Path(key+"2.json").read_text())==json.loads(Path(key+".json").read_text())
""")

def test_v2_migration_and_weekly_fee(tmp_path):
    from desktop_app.core.services import CourseService
    path=tmp_path/"old.db"
    db=Database(path)
    for day in ("2026-11-30","2026-12-01"):
        db.add_record(course(day))
    before=db.get_records()
    with db.connect() as conn:
        conn.execute("DROP TABLE calendar_event_exceptions")
        conn.execute("DROP TABLE calendar_events")
        conn.execute("PRAGMA user_version=2")
    upgraded=Database(path)
    assert upgraded.get_records()==before
    assert CourseService(upgraded).month_salary(2026,12)["info_fee"]==0
    assert upgraded.backup_tables()["calendar_events"]==[]

def test_overnight_dashboard(tmp_path):
    from desktop_app.core.services import CourseService
    from datetime import datetime
    db=Database(tmp_path/"test.db")
    db.save_event(dict(title="跨日",start_at="2026-12-21T23:00",end_at="2026-12-22T03:00",category="personal"))
    data=CourseService(db).dashboard(now=datetime(2026,12,22,2))
    assert data["today_count"]==1 and data["timeline"][0]["time"]=="00:00 – 03:00"
    assert CourseService(db).dashboard(now=datetime(2026,12,22,4))["today_count"]==0
