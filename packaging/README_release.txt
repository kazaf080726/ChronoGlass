ChronoGlass 0.4.2 · 时序播放器
================================

Windows 11 26H2 / 64 位
不依赖本机 Python。整个文件夹可以复制到任意位置运行。

启动
----
双击 ChronoGlass.exe。

关闭主窗口 = 隐藏到托盘，调度继续。
右键托盘图标：暂停/恢复、下次触发、冲突处理、全局热键、检查更新、打开日志/配置、导入/导出、开机自启、退出。

更新（0.4.2）
--------------
托盘菜单 →“检查更新…”：
- 更新源已固定为官方 GitHub Releases：`kazaf080726/ChronoGlass`
- 不需要填写仓库、URL 或 Token；
- 点“检查更新”→ 发现新版本后“下载并安装”→ 校验通过后“立即重启并安装”。

安装过程：
- 备份旧程序到 updates\backup-旧版本\；
- 用新版本覆盖程序文件；
- 保留 data\、logs\ 和 updates\；
- 自动重启新版本；
- 90 秒内没有启动成功标记会自动回滚并通知。

当前 0.4.2 是官方最新版，检查更新会显示“已经是最新版本”。

更新包要求（发布者）：
- 文件名 ChronoGlass-x.y.z-win64.zip；
- Release 资产带 digest: sha256:...，或正文含 64 位 SHA256，或同名 .sha256；
- 包根目录直接是 ChronoGlass.exe，不含 data/logs/updates，不含符号链接。

数据
----
data\config.json      任务配置（自动备份最近 3 版到 data\backups\）
data\state.json       已处理触发记录
logs\chronoglass.log  日志（按天轮转，保留 30 天）

data\ 和 logs\ 就在 exe 旁边；复制/移动整个文件夹即可一起带走。
更新时这两个目录会被明确保留。

开机自启
--------
本版本已写入：
- HKCU\Software\Microsoft\Windows\CurrentVersion\Run\ChronoGlass
- 启动文件夹\ChronoGlass.lnk

命令带 --autostart，启动后静默托盘，约 20 秒后开始调度。
如果移动了程序文件夹，请重新在托盘菜单勾选一次“开机自启”。

热键
----
Ctrl+Alt+R  恢复调度
Ctrl+Alt+P  暂停调度

如果 Ctrl+Alt+P 被其它软件占用，程序会自动使用 Ctrl+Alt+Shift+P，
并在托盘菜单显示实际组合。关闭占用程序后重启 ChronoGlass 可恢复主组合。

播放
----
每个任务可选“系统默认程序”或“内置播放器”。
内置播放器支持音频/视频、播放列表、初始音量、淡入、循环、全屏、指定显示器。
播放前可静音其它应用，结束后恢复；可阻止屏保/睡眠；完成时托盘通知。

注意
----
- 未做代码签名，Windows SmartScreen 可能提示“未知发布者”；请确认文件名后运行。
- 内置播放器依赖 Qt FFmpeg，已验证 H.264/AAC MP4、PCM WAV。
- 多显示器和真实系统 DPI 尚未在本机全部实测。
- 如果移动文件夹，开机自启路径需要重新写入。
- 官方更新仓库：https://github.com/kazaf080726/ChronoGlass

版本：0.4.2
