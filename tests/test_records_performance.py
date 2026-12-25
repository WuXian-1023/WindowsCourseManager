"""使用临时数据库测量从导航点击到首屏完成绘制的耗时。"""
from contextlib import contextmanager
from threading import get_ident
from time import perf_counter, sleep

from test_core import course
from desktop_app.core.calculations import calculate_one_record
from test_ui import make_window
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem


def test_records_performance(tmp_path, qapp, monkeypatch):
    window = make_window(tmp_path, qapp)
    page = window.pages[2]
    window.db.add_records_bulk([course(student=f"学生{i}") for i in range(3000)])
    with window.db.connect() as conn:
        print([r[3] for r in conn.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM records WHERE deleted_at IS NULL "
            "ORDER BY 日期 DESC, 开始时间 DESC")])
    reads = []
    times = {}
    legacy_started = perf_counter()
    legacy = QTableWidget(0, 7)
    with window.db.connect() as conn:
        legacy_rows = [dict(row) for row in conn.execute(
            "SELECT * FROM records WHERE deleted_at IS NULL ORDER BY 日期 DESC, 开始时间 DESC")]
    legacy.setUpdatesEnabled(False)
    legacy.setRowCount(len(legacy_rows))
    for row_number, row in enumerate(legacy_rows):
        display = {**row, "时间": f"{row['开始时间']} – {row['结束时间']}",
                   "总课时": calculate_one_record(row)["总课时"]}
        for column, field in enumerate(("日期", "时间", "学生姓名", "学科", "年级", "总课时", "任课老师")):
            legacy.setItem(row_number, column, QTableWidgetItem(str(display.get(field) or "")))
    legacy.setUpdatesEnabled(True)
    legacy.show()
    qapp.processEvents()
    legacy.viewport().repaint()
    times["legacy_table"] = perf_counter() - legacy_started
    legacy.close()
    del legacy_rows, legacy
    original = window.db.get_records
    connect = window.db.connect

    @contextmanager
    def timed_connect():
        start = perf_counter()
        with connect() as connection:
            yield connection
        # get_records 在退出连接上下文后才将 sqlite3.Row 转为字典。
        times["sqlite"] = perf_counter() - start

    monkeypatch.setattr(window.db, "connect", timed_connect)

    def read():
        reads.append(get_ident())
        start = perf_counter()
        rows = original()
        times["db"] = perf_counter() - start
        return rows

    monkeypatch.setattr(window.db, "get_records", read)
    query = page._query_records

    def prepare():
        start = perf_counter()
        result = query()
        times["prepare"] = perf_counter() - start - times["db"]
        return result

    monkeypatch.setattr(page, "_query_records", prepare)
    page.model.modelAboutToBeReset.connect(lambda: times.update(reset=perf_counter()))
    start = perf_counter()
    window.nav[2].click()
    clicked = perf_counter()
    assert window.stack.currentWidget() is page
    qapp.processEvents()
    while page.load_task.busy:
        assert perf_counter() - start < 4
        sleep(.001)
        qapp.processEvents()
    qapp.processEvents()
    page.table.viewport().repaint()
    end = perf_counter()
    assert len(page.rows) == 3000
    assert 0 < len(page.model.hours) < 100
    first = times.copy()
    window.navigate(4)
    qapp.processEvents()
    cached = perf_counter()
    window.nav[2].click()
    qapp.processEvents()
    revisit = perf_counter() - cached
    assert times == first
    print(f"legacy_QTableWidget={times['legacy_table']*1000:.2f} click={(clicked-start)*1000:.2f} db={times['db']*1000:.2f} "
          f"sqlite={times['sqlite']*1000:.2f} prepare={times['prepare']*1000:.2f} table={(end-times['reset'])*1000:.2f} "
          f"total={(end-start)*1000:.2f} revisit={revisit*1000:.2f} ms")
    window.close()
    assert len(reads) == 1 and reads[0] != get_ident()
    assert clicked - start < .1
    assert end - start < .5
    assert revisit < .1
