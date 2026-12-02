# ChronoGlass 打包验收报告（standalone）

> 阶段：打包交付  
> 版本：0.3.0  
> 日期：2026-11-09  
> 环境：Windows 11 26H2 · Build 26300.9711 · CPython 3.13.14  
> **状态：打包验收通过。用户于 2026-11-09 21:56 确认“打包验证通过”。**

---

## 一、交付物

```text
D:\Users\Administrator\Desktop\ChronoGlass-0.3.0-win64\
  ChronoGlass.exe
  README.txt
  data\config.json        （autostart=true，空任务）
  ... 全部 Qt / Python / FFmpeg / WinRT 运行库 ...
```

- 文件数：104
- 文件夹大小：142,332,662 字节（约 135.7 MB）
- exe 大小：19,409,408 字节
- exe SHA256：`81BDA6927D277908397BE0182EF9E58F9D5944F9BD201AFAEFCDB02DC2E50A81`
- exe 版本信息：0.3.0.0，产品 ChronoGlass
- 不包含 `.venv`、源码、测试、验收媒体

当前程序已经从此文件夹运行。

---

## 二、工具链

- Nuitka **4.1.1**
- pyside6-deploy **6.12.0**（随 PySide6 6.12.0）
- MSVC cl 14.5
- 构建配置：`pysidedeploy.spec`
- 构建脚本：`packaging\build_standalone.cmd`
- 构建日志：`packaging\nuitka_build.log`

关键参数：

```text
--standalone
--enable-plugin=pyside6
--windows-console-mode=disable
--windows-icon-from-ico=assets\chronoglass.ico
--include-package=qtframelesskit,pycaw,comtypes,psutil,windows_toasts,winrt
--include-qt-plugins=multimedia,networkinformation,platforminputcontexts
--output-filename=ChronoGlass.exe
```

Qt 侧实际带入的插件：`iconengines,imageformats,multimedia,networkinformation,platforminputcontexts,platforms,styles,tls`。

---

## 三、干净目录实测（无 Python）

使用 `scripts\package_clean_test.py`：

- 把 `build\ChronoGlass.dist` 复制到临时干净目录
- 子进程 `PATH` 仅保留 `C:\Windows\System32;C:\Windows`
- 清空 `PYTHONHOME / PYTHONPATH`
- 仅用包内 `ChronoGlass.exe` 启动
- 本地 WAV + MP4 播放列表，启动后 8 秒触发

结果 **13/13 通过**：

```text
app_process_alive=True
window_visible=True
window_titles=['ChronoGlass · 时序播放器']
no_python_descendant=True
data_next_to_exe=True
log_next_to_exe=True
builtin_started=True
track1=True
track2=True
finished=True
audio_mute_restored=True
screensaver_released=True
completion_notify=True
process_alive_after_playback=True
```

日志：[packaging_clean_test.log](packaging_clean_test.log)

这同时证明：

- QtMultimedia/FFmpeg 视频与 PCM WAV 正常
- pycaw 音频会话静音与恢复正常
- WinRT/托盘完成通知正常
- `SetThreadExecutionState` 屏保抑制与释放正常
- `data\`、`logs\` 位于 exe 旁，不依赖当前工作目录
- 无 Python 子进程依赖

---

## 四、打包版自启

### 4.1 修复的打包专属问题

Nuitka 运行时 `sys.executable` 可能是 `...\python.exe` 且 `__main__.__file__` 是 `...\main.py`，即使真实入口是 `ChronoGlass.exe`。  
第一次打包启动因此把自启写成了不存在的 `python.exe main.py --autostart`。

已修复：自启解析现在优先使用 `sys.argv[0]`/`__main__.__file__`/同目录 `ChronoGlass.exe`，只接受真实存在的非 python exe，并记录解析结果。重新打包后：

```text
Packaged executable resolved: argv0='...\ChronoGlass.exe' ... -> ...\ChronoGlass.exe
Autostart enable: registry=True shortcut=True command="...\ChronoGlass.exe" --autostart
```

### 4.2 注册表 + 启动文件夹

实际回读：

```json
{
  "registry_command": "\"D:\\Users\\Administrator\\Desktop\\ChronoGlass-0.3.0-win64\\ChronoGlass.exe\" --autostart",
  "registry_ok": true,
  "shortcut_target": "D:\\Users\\Administrator\\Desktop\\ChronoGlass-0.3.0-win64\\ChronoGlass.exe",
  "shortcut_arguments": "--autostart",
  "ok": true
}
```

证据：[packaging_evidence.log](packaging_evidence.log)

### 4.3 从启动文件夹实际启动

- 进程命令行：`ChronoGlass.exe --autostart`
- 无可见主窗口
- 日志：`autostart_mode=True`
- 日志：`Scheduler delayed for 20 seconds (autostart)`
- 日志：`Autostart: staying hidden in the system tray`
- 单实例正常

**真实重启后自启仍在等待用户确认**（路径已从 dev 改为 Desktop 打包版）。

### 4.4 单实例

打包版运行中再次双击 `ChronoGlass.exe`：

- 第二个进程退出
- 仍只有一个 ChronoGlass 进程
- 原窗口显示到前台

日志：`Another ChronoGlass instance is running; requested show`。

---

## 五、onefile 取舍（未作为正式交付）

| 维度 | standalone（正式） | onefile |
|---|---|---|
| 启动 | 快 | 每次自解压，慢 |
| 杀软 | 相对低误报 | 自解压行为更易被拦 |
| 更新 | 目录替换清晰 | 单文件替换，运行锁定/回滚差 |
| 数据路径 | 固定在 exe 旁 | 临时解压目录，需额外处理 |
| 排查 | DLL/插件可见 | 需解包 |
| 体积 | 135.7 MB 文件夹 | 相近的单文件 |

**正式更新目标仍是 standalone 绿色文件夹。** 不把 onefile 作为默认推荐；如后续提供，只作为“便携单文件”体验选项并明确风险。

---

## 六、未通过 / 待确认

| 项目 | 状态 |
|---|---|
| 打包版真实重启自启 | 通过（用户已确认） |
| 代码签名 | 未签名；SmartScreen 可能提示未知发布者 |
| 多显示器/指定第二屏 | 单屏环境，待实测 |
| 真实系统 DPI 125/150/200 | 待实测 |
| 设置页/日志页/自定义托盘面板 | 后续 UI 阶段 |
| GitHub Releases 自动更新 | 下一阶段，尚未开始 |

---

## 七、当前结论

- 构建：**通过**
- 干净目录无 Python 运行：**通过**
- 打包版内置播放/静音/屏保/通知：**通过**
- 打包版自启路径与隐藏启动：**通过**
- 打包总体验收：**通过（用户已确认重启自启）**
- 下一阶段：**GitHub Releases 自动更新**
