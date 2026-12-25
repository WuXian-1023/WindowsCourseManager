# 第三阶段 · AI 与百度网盘

- 在「AI 助手」顶部切换 13 个预设模型。在「服务设置」内可输入自定义模型、恢复默认服务地址以及填写或清除 API Key。新配置默认留空 Key。切换模型会开启新对话。
- 「本机查询」无需网络。在线发送会将用户输入和工具生成的统计摘要提交给所选 HTTPS 服务，课程明细从本机展示。对话不写入备份。
- 在「备份与设置 → 管理网盘备份」中可设置 AppKey、应用目录与 SecretKey。默认目录为 `/apps/课程管家`。在浏览器授权后粘贴整个回调地址，或填写同一页的 code 与 state。授权凭证和 AI Key 保存在应用数据目录，网盘备份不会包含它们。
- 网盘识别手机端新旧备份文件名。上传前确认内容，恢复前预览记录数量。需再次确认才会应用，沿用本地恢复规则，包括旧版备份保留现有日程。
- 离屏与 WSLg 截图使用虚构数据。网盘授权、列举、上传、下载与在线 AI 调用使用模拟响应验收。服务端是否接受某个模型或授权配置需在实际账户中验证。
- 桌面日程暂不触发系统通知。SQLite v3、工资计算和 Android JSON 结构维持兼容。

## 验证

    bash run_linux.sh -m pytest -o addopts='' -q -p no:cacheprovider tests
    bash run_linux.sh -m tools.render_connections

截图在 `docs/screens/connections`。

## Windows 打包

用已安装 Python 3.11 的 Windows 执行 `tools/build_windows.ps1`。脚本会在 Windows 临时目录下载打包依赖并生成单文件 EXE。默认使用临时 SQLite 库执行窗口启动检查，随后将 EXE 保存到项目的 `dist/windows-日期时间/`。构建临时目录会自动清理。从 WSL 开发时可将 PowerShell 脚本复制到 Windows 本地，并通过 `-SourceRoot` 指定项目目录。无需修改 PowerShell 的执行策略。

本次构建已在当前 Windows 主机通过原生启动检查。生成文件为 [CourseManager.exe](../dist/windows-20261224-224822/CourseManager.exe)，约 38 MiB，SHA-256 为 `a759f6cb2023a38725c8632052b9095dd3ece194a1330dce0d155edf4d4bd172`。这是未签名的本地构建。

Windows 日常运行请使用 `D:\WindowsCourseManager\windows-20261224-224822\CourseManager.exe`。已核对 D 盘副本的 SHA-256 与项目产物一致，并从 D 盘完成第二次原生启动检查。直接从 WSL 共享路径执行时曾超时。
