# 更新日志

## v2.4.0（2026-12-25）

### 一、重点改进

#### 1. 完善「记住登录」产品闭环与安全性（P0）

- 将此前未发版的「记住登录」改动正式纳入 v2.4.0 构建与白名单（含 `拾文-仅本次登录.cmd`）。
- Windows 上改用 **DPAPI**（当前 Windows 用户密钥）加密并原子写入 `~/.config/shiwen/weread_auth.json`，兼容读取并自动迁移旧版明文 JSON；非 Windows 环境回退为 `0600` 权限文件。
- 扫码弹窗与「管理微信读书连接」弹窗新增「记住登录（下次启动免扫码）」开关，并明确区分「仅断开连接」（清内存）与「断开并忘记登录」（调用 `/reader/forget` 彻底删除本地凭据）。
- 统一 `reader.py` 与 `directory.py` 的 token 刷新重试逻辑（`call_with_refresh`），修复临时网络超时误删本地凭据的问题。
- 修正界面、`connect.html` 与使用说明中「仅保留内存」的过时描述。

#### 2. 修复同步遇重复页卡死问题（P0）

- 针对实时文库中「八十年代的风」遇到的重复页暂停（`cursor=276, total=236`）问题，在 `channels` 表平滑增加 `dups`、`lastlen` 列（兼容旧库自动识别历史重复暂停记录）。
- 同步条新增「跳过重复页」（按实际返回条数推进游标并继续）和「标记暂告结束」（无损保留已有文章，随时可全量复查）两个安全出口。

#### 3. 多账号总览与顺序一键查新（P1）

- 升级「全部账号」弹窗为多账号管理面板，展示篇数、日期范围、原文链接缺口、同步状态和更新时间。
- 新增顺序查新队列（`/archive/queue`），严格保持单账号串行与 75 秒分页限频（账号间另留 12 秒间隔），仅对已到末页的账号一键查新，遇登录失效或 -2014/-2041 限流立即停止。

#### 4. 版本与文档统一（P1）

- 统一升级至 v2.4.0（`server.py` `APP_VERSION=2.4.0` / `VERSION=shiwen.local.6`、`Launcher.cs` 2.4.0.0、`package.py` `VER=2.4.0`）。
- 保持 `/instance` 返回格式不变，确保与现有 MCP 客户端协议兼容；`/state` 新增 `appVersion` 字段。
- 帮助弹窗展示 v2.4.0 版本标识与更新要点；同步更新 `使用说明.txt`、`MCP接入说明.txt` 与 `构建说明.txt`。
- 清理 `outputs/程序` 中遗留的 `.bak_20261224` 文件（原 2.3.0 代码与 SQLite 备份存于 `work/backup-2.3.0`）。

### 二、测试与发布校验

- JS 语法检查（`node --check`）：全部通过。
- `check_v24.py`（6/6）、`check_archive.py`（6/6）、`check_word.py`（4/4）、`check_instances.py`、`check_v3.py`（3/3）、`check_mcp.py`：全部通过。
- `check_release.py`：SHA-256 全部一致，源码包 50 个文件、免安装版 1792 个文件，无个人路径 / 数据 / 凭据泄露；现有 749 篇文库完好。
- 静默解包验证（`/S /NOINTEGRATION`）：内置 Python 3.13.17 启动、`/instance`、`/state`、`/reader/status`、`/archive/queue`、`SHIWEN_NO_SAVE=1` 与 MCP 构建全部通过。

### 三、校验值（SHA-256）

| Release 附件 | 本地原文件名 | SHA-256 |
| --- | --- | --- |
| `Shiwen-2.4.0-Windows-x64-Setup.exe` | 拾文-2.4.0-Windows-x64-安装.exe | `aee2b2a98f3367857f5031e334cce6de0bddec076ffbcc958e9c593acf58db88` |
| `Shiwen-2.4.0-Windows-x64-Portable.zip` | 拾文-2.4.0-Windows-x64-免安装.zip | `3df8784d5fbafb80c21e2ec9cefc9b14ca5b834852aa4dc7251af1b8423e9393` |

> 上表对应 GitHub Releases 中 v2.4.0 的两个附件（GitHub 附件文件名只接受 ASCII 字符，故使用英文名）；可在 PowerShell 用 `Get-FileHash` 核对。

### 四、使用提醒

- 升级前或迁移到 `%LOCALAPPDATA%\Shiwen` 时，请先退出本地服务并保留 / 迁移「数据」文件夹。
- 分享给朋友时仅发送 `拾文-2.4.0-Windows-x64-安装.exe` 或 `拾文-2.4.0-Windows-x64-免安装.zip`，勿包含「数据」文件夹或本机 `~/.config/shiwen`。
- 打开「八十年代的风」后，可直接点击同步条中的「标记暂告结束」或「跳过重复页」解除暂停状态。