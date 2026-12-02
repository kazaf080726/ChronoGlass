# ChronoGlass 最终验收报告（已通过）

> 最终版本：**0.4.2.0**  
> 报告时间：2026-11-16 18:27（Asia/Shanghai）  
> 环境：Windows 11 26H2 · Build 26300.9974 · 单屏 BenQ 1600×900 · DPI 100%  
> 当前状态：**最终验收通过（用户确认 2026-11-16）**。

---

## 1. 最终交付

| 项目 | 值 |
|---|---|
| 绿色版目录 | `D:\Users\Administrator\Desktop\ChronoGlass-0.4.2-win64\` |
| 文件数 / 大小 | 103 个 / 约 136.2 MB |
| 版本 | 0.4.2.0 |
| exe SHA256 | `1597D50AF2D0313B5E73151F64AD95E2B133F9E9C739C86832402169D9FBC91C` |
| 运行进程 | PID 19172，0.4.2 exe，托盘后台运行、响应正常（最终验收后补启动） |
| 数据 / 日志 | `data\`、`logs\` 均在 exe 旁 |
| 自启 | HKCU Run + 启动文件夹，均指向 0.4.2，参数 `--autostart` |
| 官方更新源 | https://github.com/kazaf080726/ChronoGlass |
| 官方 Release | https://github.com/kazaf080726/ChronoGlass/releases/tag/v0.4.2 |
| 更新包 | 56,297,464 字节；SHA256 `72C9707FE84E0D8FC05D8917E7A580AFA480405CB417930EAA361074B5A63956` |

---

## 2. 阶段验收

| 阶段 | 状态 | 说明 |
|---|---|---|
| P0 调度/托盘/自启/日志 | ✅ 已通过 | 用户已确认重启自启静默托盘 |
| P1 内置播放器/播放列表/冲突/热键 | ✅ 已通过 | 用户已确认 |
| 打包（0.3.0） | ✅ 已通过 | 用户已确认打包版重启自启 |
| 更新功能（0.4.2） | ✅ 用户已确认固定源符合 | 本地 mock 20/20 + 真实 GitHub 公网 11/11 |
| 最终 0.4.2 包安装/启动 | ✅ | 当前 PID 19172，后台托盘运行 |
| 0.4.2 重启自启 | ✅ 已实测 | 2026-11-15 15:15 重启；15:30 自动启动，`autostart_mode=True`，隐藏托盘，20 秒调度延迟，自动检查官方源为最新 |

---

## 2.1 重启自启证据（2026-11-15）

```text
系统启动：2026-11-15 15:15:29
应用启动：2026-11-15 15:30:24
autostart_mode=True
Autostart enable: registry=True shortcut=True
Scheduler delayed for 20 seconds (autostart)
Autostart: staying hidden in the system tray
Auto update check: 已经是最新版本
```

同一时间 HKCU Run 和启动文件夹双入口各启动一次，第二个实例被单实例保护静默退出，符合设计。

---

## 3. 自测汇总

```text
单元测试：                         45 passed
P0 UI 回归：                       29 passed
P1 UI / 播放列表 / 冲突：          21 passed
内置播放器：                       20 passed
循环 + 关闭：                       9 passed
实机内置播放：                      7/7 checks true
热键消息：                          5 passed
打包版干净目录：                   13/13 checks true
更新弹窗（固定源）：                8 passed
独立 .cmd 更新器：                  6 passed
本地 mock 更新 e2e：               20 passed, 0 failed
真实 GitHub 公网 e2e：              11 passed, 0 failed
```

---

## 4. 更新功能最终状态

- 更新源已固定为 `kazaf080726/ChronoGlass`；
- 用户不需要填写 owner/repo、URL 或 Token；
- 检查更新与启动后自动检查均使用固定源；
- 官方 v0.4.2 资产已发布，最终 app 启动后自动检查日志：

```text
Auto update check: 已经是最新版本
```

- 0.4.1 固定源包 → 官方 0.4.2：11/11 通过；
- 本地 mock 回滚 10/10 通过。

证据：

- [UPDATE_ACCEPTANCE.md](UPDATE_ACCEPTANCE.md)
- [update_github_e2e_test.log](update_github_e2e_test.log)
- [update_e2e_test.log](update_e2e_test.log)

---

## 5. 已知限制

1. UI“立即更新”按钮未自动点击；检查/下载/核心 apply/回滚已 e2e 覆盖。
2. 成功/回滚 Toast 代码路径和日志已验证，视觉截图未自动捕获。
3. `Ctrl+Alt+P` 被第三方占用，使用备用 `Ctrl+Alt+Shift+P`；多显示器/真实 DPI 未全部实测。
4. exe 未代码签名，SmartScreen 可能提示“未知发布者”。

---

## 6. 验收结论

- [x] 是否已完成一次真实重启，并确认 0.4.2 自动启动到托盘？ **是（2026-11-15 15:30 日志）**
- [x] 是否确认最终验收通过？ **是（用户 2026-11-16 确认）**

**最终验收通过。** 剩余项仅为“UI 自动点击/Toast 截图/多屏与真实 DPI”等非阻塞增强，不改变本次交付结论。
