# ChronoGlass 打包说明（构建完成，待重启确认）

> 阶段：standalone 绿色文件夹交付  
> 版本：0.3.0  
> 目标：不依赖本机 Python，复制到干净目录可运行；`data/`、`logs/` 位于 exe 旁。

---

## 一、工具链

- Nuitka **4.1.1**（固定）
- pyside6-deploy **6.12.0**（随 PySide6 6.12.0 提供）
- CPython 3.13.14
- MSVC C 编译器：cl 14.5（Nuitka 自动检测）
- 构建入口：`pysidedeploy.spec`
- 一键构建：`packaging\build_standalone.cmd`

Nuitka 构建参数（由 pyside6-deploy 生成）：

```text
--standalone
--enable-plugin=pyside6
--windows-console-mode=disable
--windows-icon-from-ico=assets\chronoglass.ico
--include-package=qtframelesskit
--include-package=pycaw
--include-package=comtypes
--include-package=psutil
--include-package=windows_toasts
--include-package=winrt
--include-qt-plugins=multimedia,networkinformation,platforminputcontexts
--output-filename=ChronoGlass.exe
--output-folder-name=ChronoGlass
```

运行库依赖（QtMultimedia、FFmpeg、Toast/WinRT、Core Audio）由对应插件与 include-package 带入，将在干净目录测试中逐项确认。

---

## 二、standalone vs onefile

正式交付采用 **standalone 绿色文件夹**，原因：

| 维度 | standalone | onefile |
|---|---|---|
| 启动速度 | 快 | 每次启动自解压，慢 |
| 杀毒误报 | 相对低 | 自解压行为更容易被拦截 |
| 更新 | 目录级文件替换清晰 | 单文件替换简单，但运行中锁定、回滚差 |
| 数据位置 | 稳定在 exe 旁 | 解压临时目录，数据路径需额外处理 |
| 体积 | 一个文件夹，文件多 | 单个大文件，体积相近 |
| 问题排查 | DLL/插件可见 | 需解包，排查困难 |

**不把 onefile 作为正式更新目标。** 如后续提供，仅作为“便携单文件”附加选项，并明确启动慢、误报、临时解压、更新回滚风险。

---

## 三、Frozen 路径约定

- 打包后 `sys.executable` 为 `ChronoGlass.exe`，程序检测非 `python.exe` 即进入 frozen 模式。
- `data/` 与 `logs/` 固定放在 **exe 所在目录**，不依赖当前工作目录。
- 测试可用环境变量覆盖：
  - `CHRONOGLASS_DATA_DIR`
  - `CHRONOGLASS_LOG_DIR`
  - `CHRONOGLASS_INSTANCE_KEY`
- 开机自启使用 exe 绝对路径 + `--autostart`，工作目录为 exe 目录。

---

## 四、构建命令

```powershell
cd "D:\Users\Administrator\Documents\DeepSeek Workspace\ChronoGlass"
.\packaging\build_standalone.cmd
```

产物预期：

```text
deployment\ChronoGlass.dist\
  ChronoGlass.exe
  ... Qt/Python 运行库 ...
```

构建日志：`packaging\nuitka_build.log`。

---

## 五、干净目录验收（已完成）

1. 把 `build\ChronoGlass.dist` 复制到无项目文件、无 `.venv` 的临时目录。
2. `PATH` 仅保留 `C:\Windows\System32;C:\Windows`，清空 `PYTHONHOME/PYTHONPATH`。
3. 运行 `ChronoGlass.exe`：主窗口、托盘、data/log 均正常。
4. 写入一个内置播放任务（WAV+MP4）并等待触发：
   - QtMultimedia/FFmpeg 正常
   - pycaw 静音/恢复正常
   - WinRT/托盘完成通知正常
   - data/log 位于 exe 旁
5. 无 python.exe 子进程。

结果：**13/13 通过**，日志 [packaging_clean_test.log](packaging_clean_test.log)。  
完整报告：[PACKAGING_ACCEPTANCE.md](PACKAGING_ACCEPTANCE.md)。

---

## 六、交付结构（已生成）

```text
D:\Users\Administrator\Desktop\ChronoGlass-0.3.0-win64\
  ChronoGlass.exe
  README.txt
  data\config.json
  logs\chronoglass.log
  ... 全部运行库 ...
```

- 104 个文件，142,332,662 字节（约 135.7 MB）
- exe SHA256：`81BDA6927D277908397BE0182EF9E58F9D5944F9BD201AFAEFCDB02DC2E50A81`
- 打包版自启已改写为 exe 绝对路径 + `--autostart`；从启动文件夹启动实测静默托盘、20 秒延迟。
- **真实重启仍待用户确认。**

不包含：`.venv`、源码、测试、P0/P1 验收媒体、构建中间产物。

---

## 七、已知风险

- 未做代码签名，SmartScreen 可能提示“未知发布者”。
- 首次启动 Windows Defender 可能扫描较大目录，稍慢。
- 系统音频会话（pycaw）和 WinRT Toast 必须在干净目录中确认。
- 打包后 `Ctrl+Alt+P` 仍可能被第三方程序占用，回退逻辑保留。
- 多显示器/真实系统 DPI 仍待实机。
