# ChronoGlass · 时序播放器

> **版本：0.4.2 · 更新功能（固定官方源 / 校验 / 覆盖 / 回滚）**  
> Windows 11 26H2 · Python 3.13.14 · PySide6 6.12.0 · qtframelesskit 0.2.0

ChronoGlass 是一个常驻托盘的定时播放器：到点后可以用 **Windows 默认关联程序** 打开文件，也可以交给 **内置播放器** 播放音频/视频。P0、P1、打包和 0.4.2 固定官方更新源已完成自测。

![P1 实机主面板](docs/images/p1_main_live.png)

---

## 阶段状态

- **P0：已通过。** 用户已确认重启后自启静默托盘；详见 [P0B_ACCEPTANCE.md](docs/P0B_ACCEPTANCE.md)。
- **P1：已通过。** 用户已确认；详见 [P1_ACCEPTANCE.md](docs/P1_ACCEPTANCE.md)。主热键回退与多屏待实测作为已知环境限制。
- **打包：已通过。** 用户已确认 0.3.0 打包版重启自启；详见 [PACKAGING_ACCEPTANCE.md](docs/PACKAGING_ACCEPTANCE.md)。
- **更新功能：0.4.2 固定官方源、无输入框，本地 mock 20/20 + 真实 GitHub 公网 11/11 通过，待用户确认。** 官方源为 `kazaf080726/ChronoGlass`；用户只点“检查更新”，不填仓库/URL/Token。测试仓库 `ChronoGlass-Update-Test` 已归档，官方 Release 保留。详见 [UPDATE_ACCEPTANCE.md](docs/UPDATE_ACCEPTANCE.md)。
- **最终验收：已通过（用户确认 2026-11-16）。** 最终包 0.4.2 已安装；2026-11-15 真实重启后自动启动到托盘、20 秒延迟、自动检查官方源均通过。详见 [FINAL_ACCEPTANCE.md](docs/FINAL_ACCEPTANCE.md)。

---

## 功能

### P0 · 调度与可靠性

- 秒级触发、星期多选、每天/按星期/单次、提前量、有效期
- 错过触发宽限、触发前文件预检、保存时文件预检
- 同一任务 30 秒防重复
- 任务新增/编辑/删除/禁用/跳过下一次
- 一键测试播放/打开
- 托盘：暂停/恢复、下次倒计时、打开日志/配置目录、导入/导出、开机自启、退出
- 配置原子保存 + 最近 3 版备份
- 日志按天轮转，保留 30 天
- HKCU Run + 启动文件夹双保险自启，静默托盘，20 秒调度延迟
- 单实例；双保险同时触发不会弹两个窗口
- 26H2 Mica 主路径 + 强制 Qt 回退

### P1 · 播放能力

- 每个任务可选 **系统默认程序** 或 **内置播放器**
- 内置播放器：播放/暂停、进度、音量、循环、全屏、关闭
- 初始音量 0–100%、淡入 0–30 秒
- 多文件播放列表：按选择顺序、可设间隔 0–3600 秒
- 播放前可选静音其它应用（不静音自己）、阻止屏保/睡眠；结束恢复
- 播放完成托盘通知
- 同时到点冲突：排队依次执行 / 只执行优先级最高（优先级 0–9）
- 全局热键：`Ctrl+Alt+P` 暂停 / `Ctrl+Alt+R` 恢复；冲突时自动回退并显示实际组合
- 内置播放器指定显示器/全屏（多屏待实测）
- 音频/视频由 QtMultimedia + FFmpeg 解码；默认程序仍适用于 PPT/PDF/任意关联文件

### 0.4.2 · 更新

- 更新源固定为官方 `kazaf080726/ChronoGlass`，用户不需要填写任何来源
- 托盘“检查更新…”直接请求官方 GitHub Releases；启动后自动检查也走同一固定源
- 检查 GitHub Releases（可选预发布），展示版本/发布说明/包大小
- 下载进度；严格校验包大小与 SHA256（asset digest、release 正文 64 位哈希、`.sha256` 旁车）
- 拒绝符号链接、路径穿越、缺少 SHA256 的包
- 下载后暂存到 `updates\staging-<版本>`；备份旧程序到 `updates\backup-<旧版本>`
- `.cmd` 更新器等待旧进程退出，`robocopy /E` 覆盖程序文件；明确排除 `data\`、`logs\`、`updates\`
- 新版本启动后写 `updates\startup_ok.json`，更新器确认成功并写 `updates\last_result.json`
- 新版本 90 秒内未启动成功则自动回滚并启动旧版本，状态 Toast/通知
- 更新成功/回滚后保留配置、调度状态、日志和更新记录
- 更新来源、自动检查、预发布、跳过版本写入 `data\config.json`（schema 3）

### 当前 UI

主面板、任务编辑器、播放选项、Toast、托盘菜单可用。更新弹窗已可用；设置页、日志页、自定义玻璃托盘面板仍属于后续 UI 完善阶段。

---

## 绿色版交付（0.4.2）

```text
D:\Users\Administrator\Desktop\ChronoGlass-0.4.2-win64\
  ChronoGlass.exe
  README.txt
  data\  logs\  ...运行库...
```

- 103 个文件，约 136.2 MB
- 版本 0.4.2.0
- exe SHA256：`1597D50AF2D0313B5E73151F64AD95E2B133F9E9C739C86832402169D9FBC91C`
- 干净目录无 Python 运行：沿用 0.3.0 的 13/13；0.4.2 主程序已启动验证
- 自启双写已指向 0.4.2；**新路径重启自启待用户确认**
- 更新包：`packaging\update_assets\ChronoGlass-0.4.2-win64.zip`（56,297,464 字节，SHA256 `72C9707FE84E0D8FC05D8917E7A580AFA480405CB417930EAA361074B5A63956`）
- 官方 Release：https://github.com/kazaf080726/ChronoGlass/releases/tag/v0.4.2

详见 [PACKAGING_ACCEPTANCE.md](docs/PACKAGING_ACCEPTANCE.md) 与 [UPDATE_ACCEPTANCE.md](docs/UPDATE_ACCEPTANCE.md)。

---

## 快速启动

双击：

```text
ChronoGlass\run_chronoglass.cmd
```

需要看错误时：

```text
ChronoGlass\run_chronoglass_debug.cmd
```

托盘：

- 左键显示主窗口
- 右键：暂停/恢复、下次触发、播放状态、冲突处理、全局热键、打开日志/配置、导入/导出、开机自启、退出

---

## 当前验收任务

0.4.2 交付配置为空任务列表。P0/P1 验收媒体仍保留在 `acceptance/`，需要时可手动添加任务测试；更新功能的检查/下载/回滚由 `docs/UPDATE_ACCEPTANCE.md` 中的自动化证据覆盖。

---

## 数据与日志

| 内容 | 路径 |
|---|---|
| 配置（schema 3） | `data/config.json` |
| 自动备份 | `data/backups/`（保留 3 版） |
| 调度状态 | `data/state.json` |
| 日志 | `logs/chronoglass.log`（按天轮转，30 天） |
| 验收媒体 | `acceptance/` |
| 环境变量覆盖 | `CHRONOGLASS_DATA_DIR` / `CHRONOGLASS_LOG_DIR` / `CHRONOGLASS_INSTANCE_KEY` |

---

## 自测结果

```text
单元测试：45 passed
P0 UI 回归：29 passed
P1 UI / 播放列表 / 冲突：21 passed
内置播放器：20 passed
循环 + 关闭：9 passed
实机内置播放：7/7 checks true
热键消息：5 passed
打包版干净目录：13/13 checks true
更新弹窗检查/下载：8 passed
独立 .cmd 更新器：6 passed
更新 e2e（成功 + 回滚）：20 passed, 0 failed
真实 GitHub 公网 e2e：11 passed, 0 failed
```

证据：

- [P1 验收清单](docs/P1_ACCEPTANCE.md)
- [P1 单元测试](docs/p1_test_results.log)
- [P1 UI 测试](docs/p1_ui_test.log)
- [内置播放器测试](docs/p1_player_test.log)
- [循环/关闭测试](docs/p1_controls_test.log)
- [实机内置播放](docs/p1_live_builtin.log)
- [热键测试](docs/p1_hotkey_test.log)
- [打包验收报告](docs/PACKAGING_ACCEPTANCE.md)
- [打包干净目录测试](docs/packaging_clean_test.log)
- [打包自启证据](docs/packaging_evidence.log)
- [更新功能验收报告](docs/UPDATE_ACCEPTANCE.md)
- [最终验收报告](docs/FINAL_ACCEPTANCE.md)
- [更新弹窗测试](docs/update_ui_test.log)
- [独立更新器测试](docs/update_helper_detached_test.log)
- [更新 e2e 汇总](docs/update_e2e_test.log)
- [更新成功 e2e](docs/update_e2e_success.log)
- [更新回滚 e2e](docs/update_e2e_rollback.log)
- [真实 GitHub 公网 e2e](docs/update_github_e2e_test.log)

复跑：

```powershell
cd "D:\Users\Administrator\Documents\DeepSeek Workspace\ChronoGlass"
$env:PYTHONUTF8="1"
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe scripts\smoke_test_p0b.py
.\.venv\Scripts\python.exe scripts\smoke_test_p1.py
.\.venv\Scripts\python.exe scripts\player_test.py
.\.venv\Scripts\python.exe scripts\player_controls_test.py
.\.venv\Scripts\python.exe scripts\live_builtin_test.py
.\.venv\Scripts\python.exe scripts\hotkey_test.py
.\.venv\Scripts\python.exe scripts\update_ui_test.py
.\.venv\Scripts\python.exe scripts\update_helper_detached_test.py
```

---

## 热键冲突说明

`Ctrl+Alt+P` 在本机返回 WinError 1409（已被其它程序注册）。ChronoGlass 会：

1. 保留 `Ctrl+Alt+R` 恢复；
2. 自动使用 `Ctrl+Alt+Shift+P` 暂停；
3. 在托盘菜单显示实际组合，并通知一次。

关闭占用 `Ctrl+Alt+P` 的程序后，下次启动会自动恢复主组合。

---

## 开机自启

已通过 P0 重启验收：

- `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\ChronoGlass`
- `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ChronoGlass.lnk`

两处都带 `--autostart`；启动后静默托盘，20 秒后再启动调度器。P1 版本继续沿用。

---

## 项目结构（0.4.2）

```text
ChronoGlass/
├── main.py
├── pysidedeploy.spec               # Nuitka / pyside6-deploy 构建配置
├── assets/chronoglass.ico          # exe 图标
├── packaging/                      # 构建脚本、README、更新包与 Nuitka 日志
├── run_chronoglass.cmd / run_chronoglass_debug.cmd
├── chronoglass/
│   ├── core/
│   │   ├── models.py               # schema 3：播放选项/冲突/更新字段
│   │   ├── occurrences.py / scheduler.py
│   │   ├── config_store.py / state_store.py / launcher.py
│   │   ├── notifications.py / autostart.py / single_instance.py / log_setup.py
│   │   ├── audio_control.py        # 静音其它应用音频会话
│   │   ├── execution_state.py      # 阻止屏保/睡眠
│   │   ├── hotkeys.py              # 全局热键 + 备用组合
│   │   └── updater.py              # GitHub Releases 检查/下载/校验/暂存/.cmd/回滚
│   ├── playback_service.py         # 默认程序/内置播放/队列/完成恢复
│   ├── ui/
│   │   ├── main_window.py / task_editor.py
│   │   ├── player_window.py        # 内置音频/视频播放器
│   │   ├── update_dialog.py        # 更新来源/检查/下载/立即更新
│   │   ├── update_worker.py        # 更新检查/下载线程
│   │   ├── widgets.py / painting.py / icons.py / theme.py
│   │   └── prototype_data.py
│   └── platform_info.py / version.py
├── tests/                          # 44 个测试
├── scripts/                        # P0/P1/更新自测与视觉脚本
├── acceptance/                     # 测试媒体
├── data/ / logs/
└── docs/
```

---

## 依赖

运行时：

- PySide6 6.12.0（含 QtMultimedia / QtMultimediaWidgets）
- qtframelesskit 0.2.0
- pywin32 312
- pycaw 20260927 / comtypes 1.4.17 / psutil 7.2.2（系统音频会话）
- windows-toasts 1.3.1 / winrt 3.2.1

开发：pytest 9.2.0、pytest-qt 4.5.0、Pillow 13.0.0、imageio-ffmpeg 0.8.1（生成测试视频）。

安装：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
```

---

## 尚未完成

- **固定官方更新源：已通过。** 官方源 `kazaf080726/ChronoGlass`，真实 GitHub 公网 e2e 11/11；用户无需填写来源。
- **UI“立即更新”按钮自动点击、成功/回滚 Toast 截图：未自动化。** 核心 apply/回滚路径已由 e2e 覆盖。
- **0.4.2 新路径重启自启：已通过。** 2026-11-15 15:15 重启，15:30 自动启动到托盘，20 秒后调度；日志 `autostart_mode=True`。
- 设置页、日志页、自定义托盘面板的完整视觉实现。
- 真实系统 DPI 125/150/200 实测。
- 真实 DWM 故障环境（已用强制 Qt 回退注入验证）。
- 多显示器/指定第二屏实测。
- 历史公开测试仓库 `ChronoGlass-Update-Test` 已归档，可手动删除；官方仓库保留 Release。

---

## 技术限制

- 默认程序播放列表无法感知外部播放器何时结束；完成通知以“最后一个文件已交给系统”为界。
- 内置播放器解码能力取决于 Qt FFmpeg；已实测 H.264/AAC MP4、PCM WAV。
- “静音其它应用”使用 Windows 音频会话，不改变主音量，也不会静音 ChronoGlass 自己。
- Windows 原生外窗圆角半径约 8px，设计 token 16px 无法通过公开 DWM API 强制。
- 未签名 exe 可能触发 SmartScreen；打包阶段说明。
