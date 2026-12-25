# Stage 1 验收说明

桌面目标为 Windows 10/11；本阶段也可在 Linux 运行。核心放在 desktop_app/core，界面依赖 PySide6。

完成范围：
- 复用 Android v2.1.0 SQLite v3、工资计算、Excel、备份校验、百度网盘服务与离线 AI 工具模块。
- Windows AppData 和 Linux XDG 数据路径。
- 1280×820 默认窗口、1024×680 最小窗口、可折叠侧栏、QPainter 矢量图标、浅深主题、QSettings 记忆和 Toast。
- 今日仪表盘、课程搜索/月筛选/登记/修改/右键软删除、薪资汇总及 Excel 导出、手机 JSON 导入导出。
- 日历和 AI 导航在 Stage 1 保留扩展接口与占位页。
- 自动化测试使用 pytest 临时目录和临时 SQLite。截图写入 docs/screens，使用虚构数据。
- 桌面 EXE 尚未打包。

测试数和截图路径由最终 Stage 1 报告记录。

在当前 WSL 中运行

    bash run_linux.sh
    bash run_linux.sh -m pytest -p no:cacheprovider tests
    bash run_linux.sh -m tools.render_check

启动图形窗口需要 WSLg 或可用的显示服务。离屏验收无需显示服务。
当前虚拟环境单独存放 libEGL.so.1，重建环境后需保证系统提供 libegl1。
Windows 使用独立 Python 3.11 环境安装 requirements.txt 后运行 python -m desktop_app。
手机端往返测试只读加载同级 AndroidCourseManager 源码，所有数据写入测试临时目录。
恢复会替换本地数据，建议先导出一份完整 JSON。旧版备份保留个人日程。
