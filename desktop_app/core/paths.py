"""跨平台应用私有路径。"""
from pathlib import Path
import os
import sys


def app_data_dir():
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
        return root / "CourseManager"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/CourseManager"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "CourseManager"


def database_path():
    return app_data_dir() / "course_manager.db"


def templates_path():
    return app_data_dir() / "CourseTemplate.json"


def holidays_path():
    return app_data_dir() / "holidays.json"


def ai_config_path():
    return app_data_dir() / "ai" / "course_models.json"
