# ChronoGlass 0.4.2 更新功能验收（固定更新源版，已通过）

> 版本：0.4.2.0  
> 验收时间：2026-11-10 02:14（Asia/Shanghai）  
> 环境：Windows 11 26H2 · Build 26300.9711 · 单屏 BenQ 1600×900 · DPI 100%  
> 结论：**更新源固定为 `kazaf080726/ChronoGlass`，用户无需填写；本地 mock 20/20 + 真实 GitHub 公网 11/11 通过。用户已确认；最终验收已通过。**

---

## 1. 修正内容

用户指出：检查更新不应要求用户填写来源，更新来源是固定的。

已修正：

- 删除更新弹窗中的 `owner/repo` 和自定义 feed 输入框；
- 删除“保存更新源”按钮；
- 更新源硬编码为 `kazaf080726/ChronoGlass`；
- “检查更新”和启动后自动检查都直接使用固定源；
- 最终包配置 `update_repo` 默认即为固定仓库；
- 仅保留隐藏的 `CHRONOGLASS_UPDATE_FEED_URL` 环境变量供开发/本地 mock 测试，普通用户完全不可见。

---

## 2. 交付物

| 项目 | 路径 / 值 |
|---|---|
| 最终绿色版 | `D:\Users\Administrator\Desktop\ChronoGlass-0.4.2-win64\` |
| 文件数 / 大小 | 103 个文件 / 约 136.2 MB |
| exe 版本 | `0.4.2.0` |
| exe SHA256 | `1597D50AF2D0313B5E73151F64AD95E2B133F9E9C739C86832402169D9FBC91C` |
| 更新包 | `packaging\update_assets\ChronoGlass-0.4.2-win64.zip` |
| 更新包大小 | 56,297,464 字节 |
| 更新包 SHA256 | `72C9707FE84E0D8FC05D8917E7A580AFA480405CB417930EAA361074B5A63956` |
| 官方更新源 | https://github.com/kazaf080726/ChronoGlass |
| 官方 Release | https://github.com/kazaf080726/ChronoGlass/releases/tag/v0.4.2 |
| 当前运行进程 | PID 19172（最终验收后补启动，托盘运行），`ChronoGlass-0.4.2-win64\ChronoGlass.exe` |
| 数据 / 日志 | `data\config.json`、`logs\chronoglass.log` 均在 exe 旁 |
| 自启 | HKCU Run + 启动文件夹均指向 0.4.2 exe，参数 `--autostart` |

最终 app 启动后自动检查已执行：

```text
Auto update check: 已经是最新版本
```

---

## 3. 逐项验收

| 项目 | 状态 | 证据 |
|---|---|---|
| 更新源固定、用户无需填写 | ✅ 弹窗无仓库/URL 输入框 | 代码 + UI 测试 |
| “检查更新”使用固定官方源 | ✅ | 真实 GitHub 公网 11/11 |
| 启动后自动检查固定源 | ✅ 最终 app 启动日志显示“已经是最新版本” | 最终 app 日志 |
| GitHub Releases 解析 | ✅ 真实 `kazaf080726/ChronoGlass` | `docs/update_github_e2e_test.log` |
| 下载进度、大小校验 | ✅ 56,297,464 字节 | e2e |
| SHA256 校验 | ✅ `72c9707f…a63956` | e2e |
| 缺失/错误哈希拒绝 | ✅ | 单元测试 |
| 路径穿越 / 符号链接拒绝 | ✅ | 单元测试 |
| 暂存 `updates\staging-<版本>` | ✅ | e2e |
| 备份 `updates\backup-旧版本` | ✅ | e2e |
| `.cmd` 等待旧进程退出 | ✅ | e2e + 独立 helper 测试 |
| 覆盖程序文件 | ✅ | e2e |
| 保留 `data\` / `logs\` / 配置 | ✅ | e2e |
| 重启新版本 | ✅ 0.4.1 → 0.4.2 | e2e |
| `startup_ok.json` 启动成功标记 | ✅ | e2e |
| 失败自动回滚 | ✅ 本地 mock 回滚 e2e | `docs/update_e2e_rollback.log` |
| 回滚保留数据/配置/旧日志 | ✅ | e2e |
| 成功/回滚 Toast 代码路径 | ✅ 日志验证；视觉截图未自动捕获 | e2e 日志 |
| 最终包启动、自启双写、单实例 | ✅ | 最终 app PID 17772 |
| P0 / P1 回归 | ✅ 29 / 21 | 现有日志 |

---

## 4. 自测汇总

```text
单元测试：                         45 passed
P0 UI 回归：                       29 passed
P1 UI / 播放列表 / 冲突：          21 passed
更新弹窗检查/下载（固定源）：       8 passed
独立 .cmd 更新器 detached：         6 passed
本地 mock 更新 e2e：               20 passed, 0 failed
真实 GitHub 公网 e2e（固定源）：    11 passed, 0 failed
```

复跑命令见 [README.md](../README.md) 的“自测结果”一节。

---

## 5. 真实 GitHub 公网 e2e（固定源）

- 固定仓库：`kazaf080726/ChronoGlass`（公开）
- Release：`v0.4.2`
- 资产：`ChronoGlass-0.4.2-win64.zip`
- 大小：56,297,464 字节
- GitHub API digest：`sha256:72c9707fe84e0d8fc05d8917e7a580afa480405cb417930eaa361074b5a63956`
- 测试基线：0.4.1 打包版（同一源码的固定源版本），直接请求官方 `releases/latest`，无 Token；
- 下载、SHA256/大小校验、暂存、helper 覆盖、重启 0.4.2、启动标记、data/logs/配置保留、备份全部通过；
- 结果：**11 passed, 0 failed**，见 [update_github_e2e_test.log](update_github_e2e_test.log)。

测试结束后，最终安装的 0.4.2 app 已正常启动；自动检查官方源返回“已经是最新版本”。

---

## 6. 已知限制 / 待实测

1. **UI“立即更新”按钮未做自动点击。**
   - 更新弹窗的检查/下载/校验已自动测试；
   - “下载后启用立即更新”与核心 apply 路径由 e2e test hook 覆盖；按钮点击本身未用 UI 自动化点击。
2. **Toast 视觉未截图。**
   - 成功/回滚 Toast 代码路径和日志已验证；实际弹出截图未自动捕获。
3. **0.4.2 新路径重启自启。**
   - 双保险已写入 0.4.2 路径；真实重启需要用户确认。
4. 旧环境限制不变：`Ctrl+Alt+P` 被第三方占用，使用 `Ctrl+Alt+Shift+P`；多显示器/真实 DPI 待实测。
5. 之前的公开测试仓库 `kazaf080726/ChronoGlass-Update-Test` 已归档；Release/标签已删除，可手动删除仓库。

---

## 7. 用户确认

- [x] 更新功能通过（固定源、无输入框、本地 mock 20/20 + 真实 GitHub 11/11）？
- [x] 0.4.2 新路径重启自启确认（2026-11-15 15:30 日志）？
- [x] 进入最终验收？

最终验收已通过，详见 [FINAL_ACCEPTANCE.md](FINAL_ACCEPTANCE.md)。
