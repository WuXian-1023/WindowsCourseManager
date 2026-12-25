# 第四阶段 · 桌面日程提醒

- 个人日程编辑支持不提醒、开始时、提前 5、10、15、30 分钟、1 小时或 1 天。已有 Android 备份中的其他合法提醒分钟数会原样显示并保留。
- 应用运行时每 30 秒检查个人日程提醒，包含重复日程和单次例外。到期通知使用 Qt 系统托盘通知，重复轮询和短时间重启通过本机设置去重。
- 「备份与设置 → 外观与提醒」可启用关闭窗口后缩至系统托盘。选择退出会停止提醒。需要 Windows 系统托盘可用。
- 提醒复用现有 `calendar_events.reminder_minutes` 数据字段。没有修改 SQLite 表结构、工资规则或 Android 兼容 JSON 格式。
- 应用未运行时不触发通知，也没有注册 Windows 开机启动任务。请在 Windows 上验证通知中心策略、系统托盘交互与原生 EXE 打包结果。

## 验证

    QT_QPA_PLATFORM=offscreen bash run_linux.sh -m pytest -o addopts='' -p no:cacheprovider tests

测试使用临时数据库和临时 QSettings 文件。
