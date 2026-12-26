from copy import deepcopy
import io
import json
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox

from desktop_app.ai_page import ModelDialog
from desktop_app.cloud_dialog import CloudDialog
from desktop_app.core import cloud_backup as cloud
from desktop_app.core.ai_core import DEFAULT_URL, ModelSettings
from desktop_app.core.backup import export_bytes
from desktop_app.core.course_ai import core as ai
from test_core import course
from test_ui import make_window


def wait_for(qapp, condition):
    end = time.monotonic() + 4
    while not condition():
        qapp.processEvents()
        assert time.monotonic() < end
        time.sleep(0.005)


@pytest.mark.parametrize("code,message", [(401,"invalid key"),(403,"Invalid token"),(500,"busy")])
def test_request_model_auth_headers_error_detail_and_token_limit(monkeypatch,code,message):
    calls = []

    class Response:
        status = code

        def read(self, _limit=-1):
            return json.dumps({"error": {"message": message + " dummy-secret-key"}}).encode()

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, method, path, **kwargs):
            calls.append((method, path, kwargs))

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(ai.http.client, "HTTPSConnection", Connection)
    with pytest.raises(ai.AssistantError) as caught:
        ai.request_model((DEFAULT_URL + "/", "model-test", "  dummy-secret-key\n"),
                         [{"role": "user", "content": "ping"}], max_tokens=2)
    assert message + " [已隐藏]" in str(caught.value)
    hint="服务端拒绝了该 API Key（Invalid token），请确认您的 API Key 与当前填写的【接口地址】属于同一服务商平台，且令牌未过期或欠费。"
    assert (hint in str(caught.value)) == (code != 500)
    assert "dummy-secret-key" not in str(caught.value)
    method, path, request = calls[0]
    assert method == "POST" and path.endswith("/chat/completions")
    assert request["headers"]["Authorization"] == "Bearer dummy-secret-key"
    assert request["headers"]["User-Agent"].startswith("WindowsCourseManager/")
    assert json.loads(request["body"])["max_tokens"] == 2


def test_records_refresh_reads_once_and_search_is_debounced(tmp_path, qapp, monkeypatch):
    window = make_window(tmp_path, qapp)
    page = window.pages[2]
    calls = []
    original = window.db.get_records

    def get_records_once():
        calls.append(1)
        return original()

    monkeypatch.setattr(window.db, "get_records", get_records_once)
    window.service.add_course(course())
    window.navigate(2)
    wait_for(qapp, lambda: not page.load_task.busy)
    assert len(calls) == len(page.rows) == 1
    refreshed = []
    page.model.modelReset.connect(lambda: refreshed.append(True))
    page.search.setText("stu")
    page.search.setText("student")
    assert refreshed == []
    wait_for(qapp, lambda: len(refreshed) == 1)
    assert not page.rows and len(calls) == 1
    page.search.clear()
    window.service.add_course(course(student="新增"))
    window.refresh_all()
    wait_for(qapp, lambda: not page.load_task.busy)
    assert len(page.rows) == len(calls) == 2
    window.close()


def test_ai_model_and_local_query(tmp_path, qapp, monkeypatch):
    window = make_window(tmp_path, qapp)
    window.navigate(4)
    page = window.pages[4]
    assert page.model.count() == 13
    assert page.model.currentText() == "claude-opus-4-5"
    page.model.setCurrentText("deepseek-v3")
    assert ModelSettings(page.config_path).config[1] == "deepseek-v3"
    dialog = ModelDialog(page, page.settings)
    dialog.url.setText(DEFAULT_URL + "/v1/chat/completions")
    dialog.model.setCurrentText("custom-desktop")
    dialog.key.setText("dummy-test-key")
    dialog.accept()
    assert dialog.result() == QDialog.Accepted
    assert ModelSettings(page.config_path).config == (DEFAULT_URL, "custom-desktop", "dummy-test-key")
    requests = []
    monkeypatch.setattr(ai, "request_model", lambda *args: requests.append(args))
    window.db.add_record(course(student="本地查询示例"))
    page.views.setCurrentText("全部课程")
    page.query()
    wait_for(qapp, lambda: not page.task.busy)
    assert "本地查询示例" in page.messages.itemAt(1).widget().layout().itemAt(1).widget().text()
    assert requests == []
    window.close()


def test_ai_online_tool_sends_only_summary(tmp_path, qapp, monkeypatch):
    window = make_window(tmp_path, qapp)
    window.db.add_record(course(student="测试隐私姓名"))
    page = window.pages[4]
    saved = []

    def reply(config, messages):
        saved.append(deepcopy(messages))
        if len(saved) == 1:
            return {"tool_calls": [{"id":"mock-call", "type":"function",
                                    "function":{"name":"get_all_courses", "arguments":"{}"}}]}
        return {"content": "已有课程记录"}

    monkeypatch.setattr(ai, "request_model", reply)
    page.settings.save(DEFAULT_URL, "deepseek-v3", "dummy-test-key")
    page.refresh_config()
    page.prompt.setText("课程数量")
    page.send()
    wait_for(qapp, lambda: not page.task.busy)
    assert len(saved) == 2
    assert "测试隐私姓名" not in json.dumps(saved, ensure_ascii=False)
    merged = page.messages.itemAt(2).widget().layout().itemAt(1).widget().text()
    assert "测试隐私姓名" in merged and "已有课程记录" in merged
    window.close()


def test_baidu_authorize_validates_state_and_keeps_token_on_reset(tmp_path, monkeypatch):
    cfg, token, state = (tmp_path / n for n in ("config.json", "token.json", "state.json"))
    config = cloud.CloudBackupClient.save_config(cfg, "", "fake-secret")
    assert config["app_folder"] == "/apps/课程管家"
    client = cloud.CloudBackupClient(cfg, token)
    auth = client.build_authorize_url(state)
    issued = parse_qs(urlsplit(auth).query)["state"][0]
    callback = client.config["redirect_uri"] + f"?code=example%252F&state={issued}"
    code, returned = cloud.callback_parameters(callback, client.config["redirect_uri"])
    with pytest.raises(cloud.CloudBackupError):
        client.exchange_code(code, "incorrect", state)
    assert not token.exists() and state.exists()
    with pytest.raises(cloud.CloudBackupError):
        cloud.callback_parameters("https://example.com/unrelated?code=x&state=y", client.config["redirect_uri"])

    def open_url(request, timeout):
        payload = json.loads(request.data)
        assert payload["code"] == "example%2F"
        return io.BytesIO(json.dumps(dict(errno=0, access_token="fake-access", refresh_token="fake-refresh",
                                          expires_in=3600, authorized_paths=[client.folder])).encode())
    monkeypatch.setattr(cloud, "_open_url", open_url)
    client.exchange_code(code, returned, state)
    before = token.read_bytes()
    cloud.CloudBackupClient.reset_config(cfg)
    assert token.read_bytes() == before
    assert not state.exists()
    with pytest.raises(cloud.CloudBackupError):
        cloud._validate_download_url("https://baidupcs.com.example.org/download")


def test_cloud_list_and_confirmed_restore(tmp_path, qapp, monkeypatch):
    window = make_window(tmp_path, qapp)
    window.db.add_record(course(student="备份内课程"))
    contents = export_bytes(window.db, {}, set())
    window.db.add_record(course(student="本地新增"))
    dialog = CloudDialog(window)
    settings = cloud.CloudBackupClient.defaults()
    cloud.CloudBackupClient._save_secure_json(dialog.token_path, dict(access_token="fake",
                                                                      authorized_paths=[settings["app_folder"]]))

    def fake_api(self, build_url, **_):
        return {"list": [
            dict(server_filename="课程日历备份_2026-12-24_120000.json",fs_id=1,size=100),
            dict(server_filename="course_backup_20261223_120000.json",fs_id=2,size=100),
            dict(server_filename="notes.json",fs_id=3,size=100),
        ]}

    monkeypatch.setattr(cloud.CloudBackupClient, "_api_json", fake_api)
    monkeypatch.setattr(cloud.CloudBackupClient, "download_bytes", lambda self, fs_id: contents)
    dialog.show()
    dialog.list()
    wait_for(qapp, lambda: dialog.table.rowCount()==2)
    assert [dialog.table.item(i,0).data(Qt.UserRole) for i in range(2)] == ["1", "2"]
    assert not dialog.restore.isEnabled()
    dialog.table.selectRow(0)
    assert dialog.restore.isEnabled()

    def resolve(accept):
        timer = QTimer()
        timer.setInterval(10)
        def click():
            widget = QApplication.activeModalWidget()
            if isinstance(widget, QDialog) and widget.windowTitle() == "恢复预览":
                timer.stop()
                buttons = widget.findChild(QDialogButtonBox)
                next(button for button in buttons.buttons()
                     if buttons.buttonRole(button) == (QDialogButtonBox.AcceptRole if accept else QDialogButtonBox.RejectRole)).click()
        timer.timeout.connect(click)
        timer.start()
        dialog.preview()
        wait_for(qapp, lambda: not timer.isActive())

    resolve(False)
    assert len(window.db.get_records()) == 2
    resolve(True)
    assert [r["学生姓名"] for r in window.db.get_records()] == ["备份内课程"]
    dialog.close()
    window.close()


def test_cloud_upload_uses_compatible_json(tmp_path, qapp, monkeypatch):
    window = make_window(tmp_path, qapp)
    window.db.add_record(course())
    dialog = CloudDialog(window)
    uploaded = []

    def upload(self, data, filename):
        uploaded.append((json.loads(data), filename))

    monkeypatch.setattr(cloud.CloudBackupClient, "upload_bytes", upload)
    monkeypatch.setattr(cloud.CloudBackupClient, "list_backups", lambda _: [])
    monkeypatch.setattr(QDialog, "exec", lambda _: QDialog.Accepted)
    dialog.confirm_upload()
    wait_for(qapp, lambda: bool(uploaded) and not dialog.task.busy)
    data, name = uploaded[0]
    assert cloud.is_backup_name(name)
    assert data["backup_version"] == 3 and len(data["records"]) == 1
    assert not ({"api_key", "client_secret", "access_token", "refresh_token"} & data.keys())
    dialog.close()
    window.close()


def test_records_discard_snapshot_after_write(tmp_path, qapp, monkeypatch):
    from threading import Event

    window = make_window(tmp_path, qapp)
    page = window.pages[2]
    ready, resume = Event(), Event()
    query = page._query_records
    snapshots = []

    def paused_query():
        result = query()
        snapshots.append(len(result[0]))
        ready.set()
        assert resume.wait(4)
        return result

    monkeypatch.setattr(page, "_query_records", paused_query)
    displayed = []
    page.model.modelReset.connect(lambda: displayed.append(page.model.rowCount()))
    window.navigate(2)
    try:
        wait_for(qapp, ready.is_set)
        window.service.add_course(course())
        window.refresh_all()
    finally:
        resume.set()
    wait_for(qapp, lambda: not page.load_task.busy)
    assert snapshots == [0, 1]
    assert displayed == [1]
    window.close()
