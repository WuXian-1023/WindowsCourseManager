# 课程管家 · Windows 现代化桌面版

项目目录：/home/gx/WindowsCourseManager。PySide6 桌面 UI，纯 Python 业务核心。Android 项目仅作为只读移植来源。

## 开发运行

    cd /home/gx/WindowsCourseManager
    bash run_linux.sh

Linux 离屏验收：

    QT_QPA_PLATFORM=offscreen bash run_linux.sh -m pytest
    QT_QPA_PLATFORM=offscreen bash run_linux.sh -m tools.render_check

Windows 数据默认保存在 %APPDATA%/CourseManager，Linux 使用 $XDG_DATA_HOME/CourseManager 或 ~/.local/share/CourseManager。测试使用临时数据库。

## 兼容边界

数据库结构、backup_version=3 JSON、旧 JSON 文件名、工资计算及 Excel 导出函数源自 Android v2.1.0。Android 实际课程表为 records，并包含 calendar_events 和 calendar_event_exceptions。桌面保留实际结构保证互通。Stage 1 不将个人日程纳入工资。

WSLg 下启动脚本优先使用 XCB。当前 Ubuntu 20.04 的项目运行库位于 .venv/lib/wslg。
如重建环境，需提供 libegl1、libxcb-cursor0、libxcb-icccm4、libxcb-image0、libxcb-keysyms1、
libxcb-render-util0、libxcb-util1、libxcb-xkb1 和 libxkbcommon-x11-0。系统已安装这些库时可显式指定 QT_QPA_PLATFORM=xcb。

## 桌面日历

进入「日历日程」即可体验月视图、周时间轴与个人日程编辑。详见 [第二阶段说明](docs/STAGE2.md)。

## AI、网盘与 Windows 打包

「AI 助手」支持本机查询、模型设置与在线对话。「备份与设置」可连接百度网盘，管理手机端和桌面端的备份。运行方法、数据说明和原生 EXE 打包步骤见 [第三阶段说明](docs/STAGE3.md)。

## 桌面日程提醒

个人日程可设置开始时或提前提醒。Windows 系统托盘可显示到期通知。启用「关闭窗口时最小化到系统托盘」后，窗口关闭会继续在后台运行提醒。退出程序后不会触发提醒。详见 [第四阶段说明](docs/STAGE4.md)。
