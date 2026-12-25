"""Android v1-v3 JSON 备份兼容入口。"""
import json
from datetime import datetime
from pathlib import Path
from .cloud_backup import backup_filename, is_backup_name, serialize_backup_data
from .restore_validation import restore_backup, restore_preview, validate_backup


def export_bytes(db, templates, holidays):
    tables = db.backup_tables()
    return serialize_backup_data(
        **tables, templates=templates, holidays=[str(d) for d in sorted(holidays)],
        created_at=datetime.now().isoformat(timespec="seconds"),
    )


def import_file(db, source, templates_path, holidays_path):
    path = Path(source)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    validate_backup(data)
    preview = restore_preview(db, data)
    restore_backup(db, data, templates_path, holidays_path)
    return preview
