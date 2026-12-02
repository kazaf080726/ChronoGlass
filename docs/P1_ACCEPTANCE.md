# ChronoGlass P1 验收清单与自测结果

> 阶段：P1（内置播放器 / 播放列表 / 播放控制 / 冲突 / 热键）  
> 版本：0.3.0  
> 环境：Windows 11 26H2 · Build 26300.9711 · Python 3.13.14 · PySide6 6.12.0 · Qt FFmpeg 9.0.1  
> 日期：2026-11-09  
> **状态：P1 已通过。用户于 2026-11-09 21:02 确认“P1 验收通过”；主热键回退与单显示器多屏待实测作为已知环境限制记录。**

实机当前界面：[p1_main_live.png](images/p1_main_live.png)。

![P1 主面板](images/p1_main_live.png)

---

## 一、P1 验收项状态

| # | 验收项 | 状态 | 证据 |
|---|---|---|---|
| 1 | 每个任务可选系统默认程序或内置播放器；内置播放器可控音量/全屏/循环/关闭 | **通过** | 默认程序 P0 实机通过；内置播放器测试 20 项；循环/关闭测试 9 项 |
| 2 | 音频/视频任务可设初始音量和淡入 | **通过** | 播放器测试验证 30% 目标、1 秒淡入；UI 保存/回填 35%、2 秒 |
| 3 | 一个任务多文件，按间隔顺序播放 | **通过** | 播放器测试 2 个文件自动切换；实机内置播放 7/7 通过 |
| 4 | 播放前可选静音其它应用/阻止屏保；结束后恢复并通知 | **通过** | 播放器测试验证静音、屏保锁、恢复、完成通知；用户关闭也会恢复 |
| 5 | 冲突：排队顺序 / 只执行最高优先级 | **通过** | 调度器单元测试；队列 Service 测试；托盘菜单与配置持久化 UI 测试 |
| 6 | 全局热键 Ctrl+Alt+P 暂停 / Ctrl+Alt+R 恢复 | **部分通过（Ctrl+Alt+P 被占用）** | Ctrl+Alt+R 注册成功；Ctrl+Alt+P 返回 WinError 1409（已被其它程序注册）；自动回退 Ctrl+Alt+Shift+P，WM_HOTKEY 测试 5/5 |
| 7 | 可指定显示器/全屏；多显示器高级 | **部分通过（单显示器环境）** | 全屏启动/退出已实测；显示器下拉框已实现；本机只有 1 块屏幕，多显示器/指定第二屏**待实测** |

---

## 二、自测命令与结果

```powershell
cd "D:\Users\Administrator\Documents\DeepSeek Workspace\ChronoGlass"
$env:PYTHONUTF8="1"
.\.venv\Scripts\python.exe -m pytest tests -q
```

结果：**35 passed** → [p1_test_results.log](p1_test_results.log)

```powershell
.\.venv\Scripts\python.exe scripts\smoke_test_p0b.py
```

结果：P0 回归 **29 passed** → [p0b_smoke_test.log](p0b_smoke_test.log)

```powershell
.\.venv\Scripts\python.exe scripts\smoke_test_p1.py
```

结果：**21 passed, 0 failed** → [p1_ui_test.log](p1_ui_test.log)

```powershell
.\.venv\Scripts\python.exe scripts\player_test.py
```

结果：**20 passed, 0 failed** → [p1_player_test.log](p1_player_test.log)

```powershell
.\.venv\Scripts\python.exe scripts\player_controls_test.py
```

结果：**9 passed, 0 failed** → [p1_controls_test.log](p1_controls_test.log)

```powershell
.\.venv\Scripts\python.exe scripts\live_builtin_test.py
```

结果：调度器 → 内置播放器 → 两个文件 → 完成，7 项全 True → [p1_live_builtin.log](p1_live_builtin.log)

```powershell
.\.venv\Scripts\python.exe scripts\hotkey_test.py
```

结果：**5 passed, 0 failed** → [p1_hotkey_test.log](p1_hotkey_test.log)

---

## 三、实现说明

### 3.1 内置播放器

- QtMultimedia + FFmpeg 后端；音频用内置视觉面板，视频用 `QVideoWidget`。
- 控制条：播放/暂停、进度、音量、循环、全屏、关闭；空格播放/暂停，F 全屏，Esc 退出全屏/关闭。
- 多文件按顺序自动切换，间隔可设 0–3600 秒；循环会从第一首重新开始。
- 初始音量 0–100%，淡入 0–30 秒；用户拖动音量会立即停止淡入。

### 3.2 静音与屏保

- “静音其它应用”通过 Windows Core Audio 会话实现：只静音其他进程的音频会话，**不静音 ChronoGlass 自己**，所以内置播放器仍有声音。
- 结束、用户关闭、播放错误或程序退出时都会恢复原静音状态。
- 播放期间调用 `SetThreadExecutionState` 阻止屏保/睡眠，结束释放。

### 3.3 播放列表

- 编辑器支持多选或拖入多个文件，选择顺序即播放顺序；可清空重选。
- 所有文件在保存时逐个预检；触发时再次逐个预检，任一缺失则整次任务不执行并通知。
- 默认程序模式的播放列表按间隔依次调用 ShellExecute；无法获知外部播放器何时结束，因此完成通知以“最后一个文件已交给系统”为界。

### 3.4 冲突策略

- 托盘菜单 → **同时到点的任务**：
  - 排队依次执行（默认）
  - 只执行优先级最高
- 优先级 0–9 在编辑器的播放选项中设置。
- 优先级模式会消费低优先级 occurrence 并写 `conflict_skipped` 日志，绝不重试。
- 排队模式把后续任务交给 PlaybackService 队列，当前播放结束后再执行。

### 3.5 热键

- 先尝试 `Ctrl+Alt+P` / `Ctrl+Alt+R`。
- 本机 `Ctrl+Alt+P` 被其他程序注册（WinError 1409），ChronoGlass 自动改用 `Ctrl+Alt+Shift+P` 并把实际组合显示在托盘菜单。
- `Ctrl+Alt+R` 正常。
- 这是本机第三方程序冲突，不是代码崩溃；如果你关闭占用 `Ctrl+Alt+P` 的程序，下次启动会自动恢复主组合。

---

## 四、本机预置的 P1 验收任务

本次启动前会写入 3 个 P1 任务（均为一次性，时间在生成后约 10/12/14 分钟）：

1. **P1 验收 · 内置音视频播放**：WAV + MP4，内置播放器，音量 40%、淡入 2 秒、间隔 2 秒、静音其它应用、阻止屏保、完成通知。
2. **P1 验收 · 默认文本**：TXT，系统默认程序，用于确认 P0 路径没有回归。
3. **P1 验收 · 全屏视频**：MP4，内置播放器，全屏、指定主显示器。

可随时点任务卡播放按钮立即测试，或右键托盘改冲突策略。

---

## 五、待实测 / 未通过

| 项目 | 原因 | 处理 |
|---|---|---|
| **Ctrl+Alt+P 主热键** | WinError 1409，第三方程序占用 | 已自动回退 Ctrl+Alt+Shift+P；关闭占用程序后自动恢复；严格的主组合在本机未通过 |
| **多显示器 / 指定第二屏** | 本机只有一块 1600×900 屏幕 | 已实现显示器选择与单屏全屏；多屏待实测 |
| 真实系统 DPI 125/150/200 | 本机 100% | 后续 UI/兼容阶段 |
| 非 H.264/AAC 的视频编码 | 只测了 H.264/AAC MP4 与 PCM WAV | 依赖 Qt FFmpeg，后续可按你的媒体再测 |

---

## 六、请你验收

1. 看主面板新的 3 个 P1 验收任务。
2. 点“内置音视频播放”卡的播放按钮：
   - 播放器出现，先音频后视频；
   - 调音量、切全屏、开/关循环、关闭；
   - 关闭后托盘/日志应恢复静音状态。
3. 点“全屏视频”播放按钮，确认任务设置的全屏生效。
4. 右键托盘：
   - 同时到点的任务 → 排队 / 只执行优先级最高
   - 全局热键 → 查看当前实际组合
5. 按 `Ctrl+Alt+R` 恢复；按 `Ctrl+Alt+Shift+P` 暂停（主 `Ctrl+Alt+P` 被占用）。
6. 如果你有第二块显示器，编辑任务 → 播放选项 → 指定显示器，测试第二屏全屏。
7. 回复“P1 验收通过”或具体问题。

---

## 七、结论

- P1 功能实现：**完成**
- P1 自测：**功能项通过**
- P1 总体验收：**通过（用户已确认）**
- 已知环境限制：`Ctrl+Alt+P` 被第三方占用，自动回退；本机单显示器，多屏待实测
- 下一步：**standalone 绿色版打包**
