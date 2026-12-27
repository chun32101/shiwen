# 拾文 · 公众号历史文章

> 一个跑在自己电脑上的微信公众号文章工具：**历史目录同步 → 批量下载 Word → 关键词检索 → 阅读量整理 → MCP 接入**。

拾文（Shiwen）是一个 Windows 本地应用。打开后在浏览器里使用（默认 `http://127.0.0.1:18736/`），所有数据都存在本机。

- 用手机微信扫码连接**微信读书**，按公众号同步历史文章目录（约 75 秒/页限频）；
- 把公开文章逐篇抓取并按公文版式排版，批量导出 **Word（.docx）**；
- 按关键词检索公众号文章（搜狗微信、墨鱼公开榜单），补录/OCR 阅读量；
- 给文章打标签、写个人笔记、标记阅读状态；
- 通过 **MCP（stdio）** 把本地文库开放给支持 MCP 的 AI 客户端查询。

---

## 目录

- [功能特性](#功能特性)
- [下载与安装](#下载与安装)
- [从源码运行](#从源码运行)
- [项目结构](#项目结构)
- [MCP 接入](#mcp-接入)
- [打包构建](#打包构建)
- [数据与隐私](#数据与隐私)
- [使用须知与免责声明](#使用须知与免责声明)
- [致谢](#致谢)

---

## 功能特性

### 1. 公众号历史目录（同步）

- 输入公众号名称（或含 `__biz` 的微信文章长链接）查找公众号，确认名称、简介和账号编号后开始同步；
- 通过**微信读书**授权读取目录：手机微信扫一扫确认即可，**不需要公众号管理员身份，也不需要公众号后台密码**；
- 分页限频约 75 秒/页，支持**暂停 / 继续**、**查新文章**（一页遇到 ≥3 篇已收录即停）、**全量复查**、**补齐原文链接**；
- 「全部账号」总览面板：篇数、日期范围、链接缺口、同步状态；已到末页的账号可一键顺序查新；
- 目录和原文链接分开保存，可断点续传。

### 2. 批量下载 Word / 离线转换

- 「批量下载」会打开独立的 **WebView2 阅读窗口**，逐篇打开原文（篇间至少间隔 6 秒），抓取正文与图片；
- 也可以用「选择本地网页」把已保存的 HTML / HTM / MHTML / MHT 离线转为 Word（推荐单文件 MHTML）；
- 生成**公文版式** `.docx`：A4，上下左右边距 3.7 / 3.5 / 2.8 / 2.6 厘米，22 行 × 28 字网格；标题居中（方正小标宋简体二号，固定 34 磅），正文仿宋_GB2312 三号（固定 28 磅、首行缩进 32 磅），一、/（一）分别用黑体和楷体_GB2312；图片按原顺序居中；
- 每篇一份 `YYYY-MM-DD_标题.docx`，输出 CSV 清单，可一键打包 ZIP。

### 3. 关键词搜索与阅读量整理

- 「关键词搜索」：最多同时输入 5 组词，分别查询**搜狗微信**并合并保存到本机；
- 首次打开会加载**墨鱼数据**公开榜单；
- 阅读量补录：手动填写、批量粘贴、**截图 OCR 识别**（Windows 中文 OCR）、表格回填，也支持导入带阅读量字段的网页 HTML；
- 「1.2万」「10万+」等展示值会折算成数值排序，未知阅读量始终排在最后。

### 4. 文章整理与导入导出

- 阅读状态（未读 / 待读 / 已读）、标签、个人笔记、收藏；
- 导入：XLSX / XLS / CSV / TSV / TXT / JSON，以及搜狗微信搜索结果 HTML、墨鱼榜单 HTML、部分微信文章 HTML；
- 导出：Excel / CSV / JSON、离线网页（不含个人笔记）以及 Markdown 笔记；
- 网页底部支持多条件筛选、按月份查看发文概览与高频词。

### 5. MCP 接入

- 内置 stdio MCP Server：默认 3 个只读工具（`shiwen_accounts`、`shiwen_search`、`shiwen_article`）；
- 可选开启 `--export`（导出 xlsx / csv / json）与 `--online`（联网查号、同步目录）。

### 6. 本地优先

- 本地服务只监听 `127.0.0.1`，所有文库数据保存在 `数据\拾文.sqlite3`；
- 微信读书登录凭证默认用 Windows **DPAPI**（当前用户密钥）加密后写入 `~/.config/shiwen/weread_auth.json`；
- 双击 `拾文-仅本次登录.cmd`（`SHIWEN_NO_SAVE=1`）时，登录状态严格只留在内存中。

---

## 下载与安装

到 [Releases](../../releases) 下载最新安装包（当前为 **v2.4.0**）：

| Release 附件 | 说明 |
| --- | --- |
| `Shiwen-2.4.0-Windows-x64-Setup.exe`（安装版，即 2.4.0 版本说明里的 `拾文-2.4.0-Windows-x64-安装.exe`） | 向导式安装到当前用户 `%LOCALAPPDATA%\Shiwen`，带桌面 / 开始菜单快捷方式 |
| `Shiwen-2.4.0-Windows-x64-Portable.zip`（免安装版，即 `拾文-2.4.0-Windows-x64-免安装.zip`） | 解压到可写目录后双击其中的 `拾文.exe` |

> GitHub Releases 的附件文件名只接受 ASCII 字符，中文名会被过滤，所以 Releases 上使用上面的英文文件名；内容与 2.4.0 版本说明中的安装包完全一致，SHA-256 见 [CHANGELOG.md](CHANGELOG.md)。

- 系统要求：**Windows 10 / 11 x64**（在线阅读窗口需要已安装的 Microsoft Edge WebView2 Runtime，Windows 11 通常自带）；
- 安装包**自带 Python 运行环境与依赖**，无需另装 Python / Anaconda；
- 安装包**未做发布者数字签名**，Windows SmartScreen 可能提示，请以 Releases 页的 SHA-256 校验值为准；
- 每个使用者需用自己的手机微信扫码授权；
- 完整使用手册见仓库根目录的 [`使用说明.txt`](使用说明.txt)。

### 从旧版本迁移

1. 退出拾文本地服务与 MCP 客户端；
2. 备份旧目录里的 `数据` 文件夹；
3. 在新安装目录中把已有 `数据` 改名留存，再把备份的 `数据` 解压到安装目录（`%LOCALAPPDATA%\Shiwen`）；
4. 启动拾文即可看到原有文库。

> ⚠️ 分享给朋友时**只发安装 exe 或免安装 zip**，不要发 `数据` 文件夹、备份或 `~/.config/shiwen`。

---

## 从源码运行

源码版需要本机有 Python（建议 3.12+，纯源码运行不需要打包环境）：

```powershell
# 1) 安装依赖（建议在虚拟环境中）
python -m pip install -r 程序\requirements.txt

# 2) 启动本地服务（默认 http://127.0.0.1:18736/ ）
python -B -X utf8 程序\server.py
```

或双击根目录的 `拾文.exe`（启动器，由 `程序\Launcher.cs` 编译）：它会优先找 `runtime\pythonw.exe`，其次 PATH 中的 `pythonw.exe`；找不到时会回退尝试 `D:\anaconda3\pythonw.exe`（开发者本机路径，可自行修改后重新编译，见「打包构建」）。

- 源码目录里的 `程序\web\` 是前端页面（原生 JS / CSS，无需构建）；
- `程序\wordview\` 是 WebView2 阅读窗口的 C# 源码与 DLL（随附 WebView2 SDK 组件，许可见 `程序\wordview\LICENSE.txt`、`NOTICE.txt`）；
- 运行后数据保存在 `数据\`（与 `拾文.exe` 同级）。

---

## 项目结构

```text
.
├─ README.md                本文件
├─ CHANGELOG.md             更新日志
├─ 使用说明.txt             面向使用者的完整手册
├─ MCP接入说明.txt          MCP 接入说明
├─ 拾文.exe                 Windows 启动器（Launcher.cs 的编译产物）
├─ 拾文-仅本次登录.cmd      以“严格仅内存保存登录状态”启动（SHIWEN_NO_SAVE=1）
├─ 程序/                    应用源码
│  ├─ server.py             本地 HTTP 服务入口（127.0.0.1:18736）
│  ├─ reader.py             微信读书连接：扫码登录、token 刷新、DPAPI 记住登录
│  ├─ directory.py          目录访问封装
│  ├─ sync_engine.py        目录同步引擎（75 秒/页限频、翻页、查新）
│  ├─ archive_jobs.py       同步任务队列
│  ├─ archive_store.py      目录存储
│  ├─ accounts.py           公众号账号（MP_WXS_…）识别
│  ├─ original.py           原文链接补全
│  ├─ articles.py           文章查询 / 统计 / 导入导出
│  ├─ library.py            文库数据库（SQLite）访问层
│  ├─ notebook.py           标签 / 笔记 / 阅读状态
│  ├─ pocket.py             收藏
│  ├─ word_doc.py           Word（公文版式）排版
│  ├─ word_source.py        本地网页 / 原文抓取来源
│  ├─ word_jobs.py          批量下载任务
│  ├─ wordview/             WebView2 阅读窗口（C# + WebView2 SDK）
│  ├─ shiwen_mcp.py         MCP Server 实现
│  ├─ mcp_config.py         MCP 配置生成
│  ├─ web/                  前端页面（index.html / app.js / archive.js / desk.js / word.js / *.css）
│  ├─ Launcher.cs           启动器源码（含截图 OCR 的 --ocr 模式）
│  ├─ build.ps1             编译启动器与阅读窗口（.NET Framework csc）
│  ├─ 诊断启动.cmd          排查启动失败
│  ├─ requirements.txt      Python 依赖
│  └─ LICENSE-weread-omni.txt  weread-omni 的 MIT 许可
└─ 构建/                    安装包 / 免安装包打包脚本
   ├─ package.py            打包主脚本（组装 runtime、wheel、NSIS）
   ├─ setup.nsi             NSIS 安装脚本
   ├─ wheels.lock           锁定版本的依赖清单（带哈希）
   └─ 构建说明.txt           构建步骤
```

---

## MCP 接入

1. 打开拾文 → 右上角 `?` → 「MCP 配置」；
2. 按需勾选「允许导出文件」/「允许联网查号和管理同步」，选择 JSON 或 TOML，复制；
3. 合并到支持 stdio 的 MCP 客户端（已有 `mcpServers` 时只添加 `shiwen` 项），重启连接。

详细说明、工具列表与示例参数见 [`MCP接入说明.txt`](MCP接入说明.txt)。

---

## 打包构建

打包流程（安装包 / 免安装 zip / 源码包）见 [`构建/构建说明.txt`](构建/构建说明.txt)。概要：

1. 准备 Python 3.13.17 embed 版、NSIS 3.13、按 `wheels.lock` 下载的 wheel；
2. PowerShell 7 运行 `程序\build.ps1` 编译启动器与阅读窗口；
3. `python -B -X utf8 构建\package.py` 生成 `输出到 outputs\`。

---

## 数据与隐私

- 所有数据只保存在本机：`数据\拾文.sqlite3`（文章、笔记、标签等）、`~/.config/shiwen/weread_auth.json`（加密的登录凭证，可随时“断开并忘记登录”）；
- 本地服务只监听 `127.0.0.1`，不提供任何公网访问；
- 程序不会自动上传文库；MCP 也只会在你明确开启后导出到 `数据\MCP导出`；
- 网络请求仅发生在：微信读书（查询公众号 / 目录 / 原文链接）、搜狗微信（关键词搜索）、墨鱼数据（公开榜单）、微信原文页（WebView2 逐篇读取）；
- 任何“数据”文件夹、备份 ZIP、`~/.config/shiwen` 都含个人数据，请勿公开分享。

---

## 使用须知与免责声明

- 本项目仅用于**个人学习、研究与资料备份**，请只保存你有权保存的公开内容，并遵守微信、微信读书、搜狗微信等来源网站的条款与访问限制；
- 工具通过非官方客户端方式连接微信读书，可能因腾讯调整接口或风控而失效，本项目与腾讯、微信、微信读书、搜狗、墨鱼数据均无关联；
- 程序按来源页面的实际公开内容工作：已删除 / 隐藏 / 未收录的文章无法获取，遇到验证码或访问限制时需自行处理或暂停；
- 安装包未经数字签名，请自行核对 SHA-256 并评估风险后使用；因使用本工具产生的一切后果由使用者自行承担。

---

## 致谢

- 微信读书扫码连接参考 [teng-lin/weread-omni](https://github.com/teng-lin/weread-omni)（MIT，许可见 `程序/LICENSE-weread-omni.txt`）
- 目录分页规则参考 [Yyh3/crawl-wechat-articles](https://github.com/Yyh3/crawl-wechat-articles)
- 数据来源：[微信读书](https://weread.qq.com/)、[搜狗微信](https://weixin.sogou.com/)、[墨鱼数据](https://www.moyudata.com/hot/wechat)
- `程序/wordview/` 含 Microsoft Edge WebView2 SDK 组件（见 `程序/wordview/LICENSE.txt`、`NOTICE.txt`）

本项目除第三方组件外未声明单独的开源许可证；如需转载或复用，请先联系仓库作者。