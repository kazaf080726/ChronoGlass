# ChronoGlass P0-B 验收清单与自测结果

> 阶段：P0-B（可靠性核心 / 真实调度）  
> 版本：0.2.0  
> 环境：Windows 11 26H2 · Build 26300.9711 · Python 3.13.14 · PySide6 6.12.0  
> 日期：2026-11-09  
> **状态：P0 已通过。用户于 2026-11-09 20:08 确认“重启验收通过”；本清单保留为 P0 阶段记录。**

---

## 一、交付内容

- 真实调度器：星期、秒级时间、提前量、单次/每天/按星期、有效期
- 错过宽限、触发前文件预检、30 秒去重
- 任务新增/编辑/删除/禁用/跳过下一次
- 一键测试打开
- 托盘控制、下次倒计时、打开日志/配置目录、导入/导出配置、开机自启
- 双份自启、自启静默托盘、20 秒调度延迟、单实例
- 配置原子保存 + 3 版自动备份
- 按天轮转日志
- 原生 Toast + 托盘回退
- DWM 主路径 + 强制 Qt 回退

---

## 二、P0 验收项状态

| # | 验收项 | 状态 | 证据 |
|---|---|---|---|
| 1 | 新建任务后到点自动打开测试文件；提前量、星期、有效期生效 | **通过** | 实机 `.cmd` 被调度器通过默认关联执行并生成 marker；`test_occurrences` 覆盖提前量/星期/有效期 |
| 2 | 文件移动/删除；保存预检和触发前预检都能发现；日志 + 托盘提醒；不崩溃 | **通过** | UI smoke 的保存预检；live 测试的 `result=missing_file`；程序仍存活 |
| 3 | 错过宽限：窗口内补播、超出跳过 | **通过** | `test_scheduler.py::test_within_grace_fires_after_sleep`、`test_beyond_grace_skips_and_notifies` |
| 4 | 一键测试运行立即打开 | **通过** | UI smoke 编辑器测试打开；`manual_test` 走同一默认程序 launcher；实机默认打开已验证 |
| 5 | 同一任务 30 秒内不重复触发 | **通过** | `test_thirty_second_dedupe` |
| 6 | 全部暂停/恢复、托盘菜单与倒计时正确 | **通过** | UI smoke 持久化 + 托盘文字；托盘菜单下一次触发文本检查 |
| 7 | 日志轮转；记录计划/实际/结果/错误 | **通过** | `test_log_rotation_and_content`；`live_open.log` 中的 `scheduled=`/`actual=`/`result=`/`error=` |
| 8 | 配置导出后再导入任务完整恢复；自动备份 3 版 | **通过** | `test_config_store.py`；UI smoke 的导出/清空/导入；备份数量断言 |
| 9 | 开机自启在重启后生效，静默托盘，不弹主窗 | **通过** | 用户确认重启验收通过；重启后日志 `autostart_mode=True`、`Scheduler delayed for 20 seconds`、`Autostart: staying hidden in the system tray`；双实例静默退出 |
| 10 | 26H2 启动不崩溃；DWM 失败能降级不闪退 | **通过（含故障注入；真实 DWM 故障待实测）** | 26H2 实机正常启动；`CHRONOGLASS_FORCE_QT_FALLBACK=1` 下 `qtfk_native=False`，托盘/调度器正常 |

---

## 三、自测命令与结果

```powershell
cd "D:\Users\Administrator\Documents\DeepSeek Workspace\ChronoGlass"
$env:PYTHONUTF8="1"
.\.venv\Scripts\python.exe -m pytest tests -q
```

结果：**23 passed**，日志 [p0_test_results.log](p0_test_results.log)。

```powershell
.\.venv\Scripts\python.exe scripts\smoke_test_p0b.py
```

结果：**29 passed, 0 failed**，日志 [p0b_smoke_test.log](p0b_smoke_test.log)。

```powershell
.\.venv\Scripts\python.exe scripts\live_open_test.py
```

结果：

```text
marker_created: True
scheduler_opened_log: True
scheduler_missing_file_log: True
app_process_alive_after_trigger: True
```

日志：[p0b_live_open.log](p0b_live_open.log)。

强制 Qt 回退：

```powershell
$env:CHRONOGLASS_FORCE_QT_FALLBACK="1"
.\.venv\Scripts\python.exe scripts\ui_boot_check.py
```

结果：`qtfk_native False`，托盘/调度器正常，退出码 0。日志 [p0b_fallback.log](p0b_fallback.log)。

---

## 四、已实测细节

### 4.1 文件打开

- 用真实 `.cmd` 测试文件在设定时间通过 Windows 关联执行，生成 marker。
- 任务日志：

```text
TASK ... scheduled=2026-11-09T18:57:25 trigger=2026-11-09T18:57:25 actual=... result=opened
```

- 同一批次中另一个缺失文件任务：

```text
TASK ... result=missing_file error='文件不存在'
```

程序没有崩溃，继续运行。

### 4.2 自启双保险

实际写入并回读成功：

- Registry: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\ChronoGlass`
- Startup: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ChronoGlass.lnk`
- 命令带引号，参数 `--autostart`。
- 详情：[p0b_autostart_details.json](p0b_autostart_details.json)

实际从 Startup 快捷方式启动：

- 无可见 ChronoGlass 窗口
- 进程带 `--autostart`
- 日志显示 `Scheduler delayed for 20 seconds (autostart)`
- 日志显示 `Autostart: staying hidden in the system tray`
- `autostart=True`，双保险回写 `registry=True shortcut=True`

真实重启后（20:02）：

- 进程命令行 `...pythonw.exe ...main.py --autostart`
- 无可见主窗口
- 日志：`autostart_mode=True`、`Scheduler delayed for 20 seconds (autostart)`、`Autostart: staying hidden in the system tray`
- 双保险第二次启动的实例日志：`Another ChronoGlass instance is running; autostart duplicate exits silently`
- 用户确认：**“重启验收通过”**

### 4.3 单实例

- 正常实例运行中启动第二个实例：第二个退出码 0，没有出现第二个窗口。
- 第二个实例发送 `show`，第一个实例显示主窗。
- `--autostart` 重复实例静默退出，避免双保险在开机时弹出主窗。

### 4.4 配置与日志

- 原子写 JSON；自动备份最多 3 个。
- 导入前自动备份当前配置；导入非法文件会报错而不破坏当前配置。
- 日志：`logs/chronoglass.log`，TimedRotatingFileHandler；测试验证了轮转文件与字段。

---

## 五、未通过 / 待实测

| 项目 | 原因 | 需要做什么 |
|---|---|---|
| **重启后自启实际生效** | 本会话内无法安全重启并继续观察 | 请你重启 Windows；确认没有主窗弹出、托盘存在、20 秒后调度启动，然后反馈 |
| 真实 DWM 调用失败 | 26H2 本机 DWM 正常，无法自然制造失败；已用强制 Qt 回退注入验证 | 最终报告标注“故障注入通过；真实 DWM 故障待实测”，不计为自然故障通过 |
| 真实 125%/150%/200% 系统 DPI | 本机 1600×900/100%，此前为模拟 | 后续 UI 阶段实测；不属于 P0 功能验收 |
| 多显示器/全屏 | P1 | 后续 |
| 托盘自定义玻璃面板/设置页/日志页 | 后续 UI 阶段 | 后续 |

---

## 六、请你验收的步骤

实机当前截图：[p0b_main_live.png](images/p0b_main_live.png)（程序已在本机桌面运行，含 3 个验收任务）。

### 现在（程序已在桌面）

1. 看主面板 3 张验收卡和倒计时。
2. 点任意任务卡右侧的播放按钮，验证立即测试打开。
3. 点“全部暂停”，确认倒计时环、托盘菜单文字变化；再恢复。
4. 关闭主窗口，确认托盘仍在；右键托盘菜单检查：
   - 下一次触发
   - 打开日志目录
   - 打开配置目录
   - 导出配置 / 导入配置
   - 开机自启（已勾选）
   - 退出
5. 等待验收卡到点，或编辑时间到 1 分钟后，观察默认程序打开；缺失文件卡应产生日志 + Toast。
6. 查看 `logs/chronoglass.log` 与 `data/config.json`。

### 重启验收（最后一项）

1. 确保托盘中有 ChronoGlass（重启前不用手动启动也无妨；它由启动项拉起）。
2. 重启 Windows。
3. 登录后观察：
   - **不应自动弹出主窗口**
   - 任务栏托盘区应有 ChronoGlass（可能被 Windows 折叠到 `^`）
   - 约 20 秒后调度器才开始工作
4. 查看 `logs/chronoglass.log` 应含：
   - `autostart_mode=True`
   - `Scheduler delayed for 20 seconds (autostart)`
   - `Autostart: staying hidden in the system tray`
5. 回复“重启验收通过 / 不通过 + 现象”。

---

## 七、验收结论

- P0 功能与自动化测试：**通过**
- P0 总体验收：**通过（用户已确认重启自启）**
- 阶段结果：**P0 关闭，进入 P1**

---

## 八、验收后清理

本机预置了 3 个验收任务和 `acceptance/` 测试文件。验收完成后，你可以在界面中删除这些任务；如需完全重置：

```powershell
# 先退出 ChronoGlass（托盘 -> 退出）
Remove-Item "data\config.json","data\state.json" -Force -ErrorAction SilentlyContinue
Remove-Item "data\backups\*" -Force -ErrorAction SilentlyContinue
Remove-Item "acceptance\*" -Force -ErrorAction SilentlyContinue
```
