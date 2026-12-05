# AI 一键安装（给 AI 读）

> 你是被用户叫来装「孤狼工坊」的 AI。这份文档只讲一件事：**怎么用一条命令把整套包装完，剩下的只有三件必须人来做的操作。**
>
> 仓库：`https://github.com/xie2582029488/gulang-workshop`
> 版本：v1.2（2026-12-05）
> 适用：Windows 10/11 x64

---

## 30 秒结论

1. 打开一个 **PowerShell 窗口**（普通权限即可，不要管理员）。
2. 跑下面这条命令（把路径换成用户实际情况）：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -InstallDir 'E:\孤狼工坊' -WithMcai -ProjectRoot 'E:\用户的模组工程'
```

3. 脚本会自己：下载并解压主包（369 MB）→ 静默装概念魔盒 → 复制 Blockbench 并铺插件 → 装模组助手 MCP（含 1.68 GB 数据包）→ 把 12 个技能装进宿主技能目录 → 落 `AGENTS.md` → 生成 `mcp-config.generated.json` → 自检。
4. 只有三件事要交给用户：**首次启动概念魔盒**、**在 Blockbench 里开 MCP Server**、**把 MCP 配置合并进宿主并重启客户端**。三件事的原话在第 4 节，直接转发。

**执行纪律**：每步看脚本输出，`[X]` 才算失败；不许口头宣布成功；不许把 token 打印给用户；不许要求管理员权限（整套不需要）。

---

## 1. 三种拿到脚本的方式

**A. 已经 clone 了仓库**（推荐）

```powershell
cd 仓库目录
powershell -ExecutionPolicy Bypass -File .\install.ps1 -InstallDir 'E:\孤狼工坊' -WithMcai
```

**B. 只有用户给的一个链接 / 只有仓库地址**

```powershell
$u = 'https://raw.githubusercontent.com/xie2582029488/gulang-workshop/main/install.ps1'
$p = Join-Path $env:TEMP 'gulang-install.ps1'
Invoke-WebRequest $u -OutFile $p -UseBasicParsing
powershell -ExecutionPolicy Bypass -File $p -InstallDir 'E:\孤狼工坊' -WithMcai
```

> 脚本检测到同目录没有 `skills\` 时，会自动去 Release 下 `v1.2` 的主包再解压，不用你手动下。

**C. 主包已经在本机**（比如从网盘拿的 zip）

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -PackageZip 'D:\下载\孤狼工坊_v1.2.zip' -InstallDir 'E:\孤狼工坊' -WithMcai
```

---

## 2. 参数表

| 参数 | 默认 | 说明 |
|---|---|---|
| `-InstallDir` | `%USERPROFILE%\孤狼工坊` | 主包解压与产物目录，建议非系统盘 ASCII 路径 |
| `-PackageZip` | 空 | 指定主包 zip；不填则同目录找，找不到就去 Release 下 |
| `-SkillTarget` | 自动探测 | 技能安装目录。自动顺序：豆包 `.user_skills` → `~\.claude\skills` → `-InstallDir\skills` |
| `-ProjectRoot` | 空 | 用户模组工程根，填了就把 `AGENTS.md` 直接落进去 |
| `-WithMcai` | 关 | 装 MC AI 模组助手 MCP（1.68 GB 数据包） |
| `-McaiZip` | 自动找 | 数据包 zip 路径；不填则找同级目录，找不到就去 Release 下 |
| `-McaiInstallDir` | `D:\mcai-mcp`（D 盘存在时） | 模组助手解压位置，解压后约 3.1 GB |
| `-SkipConceptBox` / `-SkipBlockbench` | 关 | 跳过对应软件 |
| `-DryRun` | 关 | 只打印计划不写盘，**首次接单先跑一遍这个**，把计划说给用户听 |

---

## 3. 脚本自动做的七件事

1. **环境检查**：系统位数、目标盘剩余空间（建议 ≥ 6 GB）。
2. **准备主包**：定位 / 下载 / 解压 `gulang-workshop_v1.2.zip`。
3. **概念魔盒**：包内 `software\概念魔盒\*.exe` 静默 `/S` 安装到 `%LOCALAPPDATA%\Programs\ConceptBox`；已装则跳过。
4. **Blockbench**：`robocopy` 到 `D:\Blockbench`（无 D 盘则 `-InstallDir\Blockbench`），并把 `plugins\`（MCP / GeckoLib / GLTF / 调色板等）复制到 `%APPDATA%\Blockbench\plugins`。
5. **模组助手 MCP**：查 Node ≥ 22.5 → 调包内 `install-mcai-mcp.ps1` 解压数据包 → 改写 `run-mcp.cmd` → `node --check` 自检。
6. **技能**：把 `skills\` 里 12 个目录整目录复制到目标技能目录，并数一遍带 `SKILL.md` 的目录数。
7. **规则与配置**：把 `AGENTS.md` 落到 `-ProjectRoot`；生成 `mcp-config.generated.json`（conceptbox / blockbench / mcai-mcp 三个 server，令牌从 `%APPDATA%\概念魔盒\.cb-mcp-token` 读，读不到就写占位）。

---

## 4. 必须用户亲手做的三件事（照抄转发）

> **第 1 件**：打开开始菜单里的 **ConceptBox**（概念魔盒），等 10–20 秒，看到窗口就算好。然后回我一句「开好了」。
>
> **第 2 件**：打开 `D:\Blockbench\Blockbench.exe` → 顶部菜单 **File → Plugins**，确认 **MCP Server** 是启用的（首次会问是否允许，点允许）→ 再点菜单 **MCP → Start Server**。
>
> **第 3 件**：把下面文件里的内容合并进你用的 AI 客户端的 MCP 配置，然后**完全退出客户端再打开**：
> `E:\孤狼工坊\mcp-config.generated.json`
> - Claude Desktop：`%APPDATA%\Claude\claude_desktop_config.json`
> - Cursor：设置 → MCP → Add
> - Qoder / 豆包 / Cherry Studio：设置里的 MCP / 连接器面板，粘贴 JSON
> 不确定就把它发我，我给你指位置。

三件都完成后，脚本会打印的 `conceptbox_status`、`get_capabilities`、`detect_mod_project` 三个工具就能返回数据。

---

## 5. 装完怎么验证（AI 自己调，别问用户）

| # | 调什么 | 通过标准 |
|---|---|---|
| 1 | `conceptbox_status` | 返回当前文档名、尺寸、方块数、包围盒 |
| 2 | `get_capabilities`（Blockbench） | 返回工具清单 / 版本 |
| 3 | `detect_mod_project`（mcai-mcp） | 认出工程平台与精确版本 |
| 4 | `diagnose_data_paths` | 报出数据完备度，缺哪档会点名 |
| 5 | 技能目录 | 12 个目录都有 `SKILL.md` |
| 6 | 工程根 | 有 `AGENTS.md`，第一节定档表已提醒用户填 |

任一项不通 → 看第 6 节，不许猜。

---

## 6. 常见失败对照

| 现象 | 原因 | 处理 |
|---|---|---|
| 脚本中文乱码 / 引号报错 | 脚本被存成 UTF-8 无 BOM，被 PowerShell 5.1 按 ANSI 读 | 重新从仓库下载原版（仓库里的带 BOM）；不要用记事本另存 |
| `curl 下载失败` | 网络到 GitHub 不稳 / 代理 | 换 `-PackageZip` 用本地包；或让用户开代理后重跑 |
| 概念魔盒静默安装后没主程序 | 旧安装进程占用 / SmartScreen 拦 | 结束 `ConceptBox.exe`，让用户双击安装包手动装 |
| 找不到令牌 | 客户端没启动过 | 让用户启动一次 ConceptBox，再重跑脚本（会重新读令牌） |
| `/health` 超时 | 主进程卡死 / 端口被占 | `Get-Process ConceptBox \| Stop-Process -Force` 后重启 |
| Blockbench MCP 起不来 | 插件没启用 / 3000 被占 | 插件面板启用；`设置 → MCP → Port` 换端口，同步改客户端 URL |
| Node 低于 22.5 | 系统 Node 太旧 | 让用户装 22 LTS 后重跑；脚本会跳过模组助手并提示 |
| 技能不生效 | 目录多套了一层 | 必须是 `<技能目录>\<技能名>\SKILL.md` |
| `-WithMcai` 解压很慢 | 3.1 GB、上万小文件 | 正常，等；放非系统盘 |
| 数据包下载 1.68 GB 很慢 | GitHub 上行/下行受限 | 实测约 0.7–1 MB/s，给用户报「约 30–40 分钟」，别中断重试 |

---

## 7. 装完对用户说的三句话

1. 「装好了：概念魔盒 v1.0.3、Blockbench + MCP 插件、模组助手 MCP、12 个技能都到位了。」
2. 「开工前先定档：MC 版本、加载器、加载器版本、modId，填进工程根的 `AGENTS.md` 第一节。没填完我不写业务代码。」
3. 「第一次用直接说『帮我做个 XX 模型 / 建个 XX 建筑 / 加个方块』，我会按规程先问该问的（建模一共五问，含三视图画质档 720P/1080P/2K/4K）。」

---

## 8. 环境与体积

- 磁盘：主包解压约 553 MB + 概念魔盒约 450 MB + 模组助手解压 3.1 GB，合计 **≥ 6 GB**。
- Node.js：**≥ 22.5**（22.5–22.12 由安装脚本自动加 `--experimental-sqlite`）。
- 端口：概念魔盒 38742（控制桥）/ 38743（MCP）；Blockbench 3000。
- 令牌：`%APPDATA%\概念魔盒\.cb-mcp-token`，每台机器不同，**不许写进仓库、不许发给别人**。
- JDK：1.20.1 Forge/Fabric 用 JDK 17，1.21.1 NeoForge 用 JDK 21（脚本不装 JDK，按需提醒用户）。

---

## 9. 回滚 / 卸载

```powershell
# 停掉进程
Get-Process ConceptBox,Blockbench -ErrorAction SilentlyContinue | Stop-Process -Force
# 删安装目录（默认示例）
Remove-Item 'E:\孤狼工坊' -Recurse -Force
Remove-Item 'D:\mcai-mcp' -Recurse -Force
# 技能：只删本包装进去的 12 个目录，别整目录删
```

宿主里把 `conceptbox` / `blockbench` / `mcai-mcp` 三个 server 条目删掉即可。

---

## 10. 手工兜底

脚本做不了（非 Windows、企业策略禁脚本、需要逐条解释）时，走 [`docs/安装说明.md`](docs/安装说明.md)：侦察 → 装软件 → 配 MCP → 装技能 → 落规则 → 九项自检，逐步执行。

---

## English quick start

Run one command in PowerShell (no admin needed):

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -InstallDir 'E:\GulangWorkshop' -WithMcai -ProjectRoot 'E:\YourModProject'
```

It downloads and unpacks the main package, installs ConceptBox silently, copies Blockbench with plugins, installs the MC AI Mod Assistant MCP (Node >= 22.5 required), deploys the 12 skills, drops `AGENTS.md`, and writes `mcp-config.generated.json`. Only three manual steps remain: launch ConceptBox once, start the MCP server inside Blockbench, and merge the generated MCP config into your AI client, then restart it.

Disclaimer: ConceptBox is made by the **GNwork** team; Blockbench by JannisX11 and contributors (GPL-3.0); MC AI Mod Assistant MCP by its own author. This package only redistributes them with installation notes. See `README.md` for the full disclaimer.
