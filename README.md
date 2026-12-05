# 孤狼工坊 · MC 模组工程作业包 v1.2

把《我的世界》模组开发的一套作业规矩交给自己在用的 AI：定档、查证、按三视图建模、按前置规程建筑、发代码前查 API、交付前自检。配套 12 个技能、3 条工具链（Blockbench 建模 / 概念魔盒建筑 / MC AI 模组助手 MCP）、1 份可直接放的 `AGENTS.md`。

适用于 Claude Desktop、Cursor、Qoder、Claude Code、豆包、Cherry Studio 等支持 MCP 与技能/规则的宿主。

- 版本：v1.2（2026-12-05）
- 署名：孤独的狼
- 主要平台：Minecraft 1.20.1 Forge / 1.21.1 NeoForge / Fabric

---

## 这个仓库是什么

**仓库是"可版本化"的那一半**：作业规则、12 个技能、安装/使用/更新说明、MCP 配置模板。可以 clone、可以 diff、可以看每次改了什么。

**软件与大数据包在 Release**：Blockbench 客户端、概念魔盒离线安装包、MC AI 模组助手 MCP 全量数据，都超过 GitHub 单文件 100 MB 限制，放在 `v1.2` 的两个附件里。

| Release 附件 | 体积 | 内容 |
|---|---|---|
| `孤狼工坊_v1.2.zip` | 369.4 MB | 文档 + 12 个技能 + Blockbench + 概念魔盒 v1.0.3 安装包 + 校验清单 |
| `mcai-mcp_v2.3.1.zip` | 1.68 GB | MC AI 模组助手 MCP v2.3.1 全量：89 工具、80 个版本 API 库、16,474 个平台技能文件 |

两个附件分开，是因为合起来 2.05 GB，超过 GitHub 单文件 2 GB 上限。

## 仓库里有什么

```
AI-INSTALL.md        给 AI 的一键安装说明（一条命令装完，只剩三件人工事）
install.ps1          一键安装脚本（UTF-8 BOM，Windows PowerShell 5.1 可跑）
AGENTS.md            作业约定（发布版 v1.2，15 节）
README.md            本文件
docs/
  安装说明.md         给 AI 的执行手册：侦察→装软件→装 MCP→配宿主→装技能→落规则→自检
  使用说明.md         首次使用引导：开工三件事、五问、三视图、六查表、写代码怎么走
  更新说明-用户版.md
  更新说明-AI版.md
  AGENTS.md          与根目录同一份，方便 docs 内相互引用
skills/              12 个技能（383 个文本文件）
mcp/
  claude_desktop_config.json
  cursor-mcp.json
CHANGELOG.md         每次更新改了什么、为什么、怎么验证
```

## AI 一键安装（推荐）

不想一步步来，就把 [`AI-INSTALL.md`](AI-INSTALL.md) 交给你的 AI（Claude Code、Qoder、Cursor、豆包等能跑命令的宿主），它会照着一路装完。

也可以自己跑：

```powershell
# 在仓库目录里
powershell -ExecutionPolicy Bypass -File .\install.ps1 -InstallDir 'E:\孤狼工坊' -WithMcai -ProjectRoot 'E:\你的模组工程'
```

脚本自动做七件事：下载解压主包 → 静默装概念魔盒 → 复制 Blockbench 并铺插件 → 装模组助手 MCP（1.68 GB 数据包）→ 装 12 个技能 → 落 `AGENTS.md` → 生成 `mcp-config.generated.json` 并自检。

只剩三件必须人做的：**启动一次概念魔盒**（生成令牌）、**在 Blockbench 里 MCP → Start Server**、**把生成的配置合并进宿主客户端并重启**。三件的原话在 `AI-INSTALL.md` 第 4 节。

先看计划不写盘：加 `-DryRun`。

## 怎么用（五步）

### 1. clone 或下载

```powershell
git clone https://github.com/xie2582029488/gulang-workshop.git
```

要装软件与大包，去 [Releases](https://github.com/xie2582029488/gulang-workshop/releases) 下 `v1.2` 的两个附件。

### 2. 装软件

- 概念魔盒：双击 `software\概念魔盒\概念魔盒_v1.0.3_离线安装包.exe`，默认装到 `%LOCALAPPDATA%\Programs\ConceptBox`，自带 MCP 与 Node 运行时。
- Blockbench：直接运行 `software\Blockbench\Blockbench.exe`，插件已在 `plugins\`。
- MC AI 模组助手 MCP：先装 **Node.js ≥ 22.5**（建议 22.13+），再跑安装脚本（发布包里在 `software\MC-AI模组助手MCP\`，只 clone 仓库时在 `mcp\mcai-mcp\`）：
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\mcp\mcai-mcp\install-mcai-mcp.ps1 -InstallDir 'D:\mcai-mcp' -PackageZip '下载目录\mcai-mcp_v2.3.1.zip'
  ```
  脚本会解压、改写启动路径、自检，并打印可粘贴的 MCP 配置。数据包 zip 放脚本同目录时可省掉 `-PackageZip`。

### 3. 配 MCP

`mcp\claude_desktop_config.json` 或 `cursor-mcp.json` 改成本机路径后合并进客户端配置：

- `conceptbox`：`http://127.0.0.1:38743/mcp?token=<48 位>`（令牌在 `%APPDATA%\概念魔盒\.cb-mcp-token`）
- `blockbench`：`http://localhost:3000/bb-mcp`（Blockbench 里开 MCP 插件后生效）
- `mcai-mcp`：`cmd /c D:\mcai-mcp\run-mcp.cmd`（stdio）

### 4. 落规则

```powershell
Copy-Item .\AGENTS.md 'E:\你的模组工程\AGENTS.md'
```

工程根有 `AGENTS.md`，AI 开工前会自动读。同时把 `skills\` 下 12 个目录复制到宿主技能目录（各平台路径见 `docs\安装说明.md`）。

### 5. 让 AI 走一遍自检

> 读 `docs\安装说明.md`，按里面的步骤装好，装完按第 7 节自检。

---

## 三条工具链

| 链 | 组成 | 能力 |
|---|---|---|
| 建模 | Blockbench + `mcp.js` 插件 | 开工程、按三视图逐块搭、排 UV、离屏出图、导出 `modded_entity` / 基岩版几何、K 帧动画 |
| 建筑 | 概念魔盒 v1.0.3 + 本地 MCP（38742 / 38743） | 放方块、区域填充、`.schem` / `.litematic` / `.bp` 导入导出、监看页只读 / 建造页锁镜头，24 工具 |
| 模组工程 | MC AI 模组助手 MCP v2.3.1（stdio，89 工具） | `detect_mod_project` 认平台 → `query_api` / `search_*_docs` 查 API 与文档 → `generate_*` 出骨架 → `analyze_build_log` / `crash_analyze` 排错 → `check_publish_ready` 发布体检 |

三条链都能离线跑，只有查资料、找参考图时联网。

## 12 个技能是干嘛的

| 技能 | 用途 |
|---|---|
| `mc-blockbench-modeling` | Blockbench 开工程、选格式、排 UV、离屏出图、导出 |
| `blockbench-modeling-animation` | 照参考定形、配光重绘、接缝藏角、绑定；**YSM 版全套（几何/骨骼/挂点/UV/动画）** |
| `reference-model-rebuild` | 从参考图倒推形体：视角校准、逐部件描形、叠图修正 |
| `blockbench-animator` | 生物动作片段：idle / walk / attack / hurt / death |
| `minecraft-humanoid-animation` | 人形动作，适配原版、玩家动画库、Epic Fight、EMF |
| `mc-chief-engineer` | MC 域总入口：定档、规划、该用哪套技能 |
| `minecraft-building-analysis` | 建筑分析：现状拆解、参考拆解、构件清单、问题清单 |
| `minecraft-vanilla-building` | 原版建筑：形体、比例、落块顺序、做旧判光、验收 |
| `minecraft-chinese-architecture` | 中国古建：形制、斗拱、举折、屋面 |
| `mc-modern-architect` | 现代建筑：体块、开窗、材质 |
| `mc-western-fantasy-architect` | 西幻建筑：城堡、教堂、塔楼 |
| `mc-western-fantasy-terrain-dlc` | 西幻地形：山体、崖壁、植被分布 |

模组助手 MCP 还自带 16,474 个平台技能文件（8 个平台档 + 36 份常用库技能 + 61 个工作流模板），随数据包走，`mcskill://skill/*` 读取，不用单独装。

## 四条最容易踩的规矩

1. **建模前必问五件事**：用哪个建模技能、贴图多少×多少、YSM 版还是原版、精细还是正常、三视图画质档（720P/1080P/2K/4K）。缺一样不许动 Blockbench。
2. **三视图上不标宽高、格数、块数**，只标部件名、朝向、YSM 挂点编号与 pivot 十字。出图后只问一句「开始动工，还是重新生成」。
3. **版本没定档不写业务代码**。MC 版本、加载器、加载器版本、modId 缺一项，只做调研。
4. **API 不靠记忆**。先 `detect_mod_project`，再 `query_api` / `search_*_docs`；查不到就说查不到。

## 环境要求

- Windows 10/11 64 位（概念魔盒只有 Windows 版）
- 磁盘 ≥ 6 GB（主包 553 MB + 概念魔盒约 450 MB + 模组助手解压 3.1 GB）
- **Node.js ≥ 22.5**（仅模组助手 MCP 需要；22.5–22.12 由安装脚本自动加 `--experimental-sqlite`）
- JDK 17（1.20.1 Forge/Fabric）或 JDK 21（1.21.1 NeoForge）、对应 MDK

## 更新节奏

跟着发布包走，**不是每次改动都推**：只在作者说「更新孤狼工坊」时同步一次，且每次必定更新 `CHANGELOG.md`、`docs/更新说明-用户版.md`、`docs/更新说明-AI版.md`，版本号与日期对齐，Release 两个附件同时替换。

## 免责声明

- **概念魔盒（ConceptBox）由 GNwork 团队制作**，版权归 GNwork 团队所有。本仓库与配套发布包只转载离线安装包并编写安装与使用说明，**不是概念魔盒作者，与 GNwork 团队无隶属、合作或授权关系**；版权、更新与最终解释权归 GNwork。
- **MC AI 模组助手 MCP（`mc-ai-coding-assistant-tool` v2.3.1）由其作者发布**，本包只做原始打包分发；程序版权与最终解释权归原作者，版本问题请找上游。
- **Blockbench** 由 JannisX11 与社区贡献者开发，按 GPL-3.0 原样分发，未修改程序。
- **Minecraft** 是 Mojang Studios 的商标与作品，本项目与 Mojang、Microsoft 无关联。
- 本包不含游戏本体、破解补丁或付费资源，请支持正版。
- 作业规则、说明文档、技能正文由 **孤独的狼** 编写，转载或二次分发请注明出处。
- 按「现状」提供，不承诺适配所有环境；工程返工、数据丢失、时间损失由使用者自行承担。装之前先备份工程。

### English Disclaimer

- **ConceptBox is created and owned by the GNwork team.** This repository and the companion release packages only redistribute its offline installer with installation/usage notes. We are **not** the author and have **no affiliation, partnership, or authorization** from GNwork.
- **MC AI Mod Assistant MCP (`mc-ai-coding-assistant-tool` v2.3.1) is published by its own author**; this project only redistributes it unmodified. All rights belong to the upstream author.
- **Blockbench** is developed by JannisX11 and community contributors, distributed unmodified under GPL-3.0.
- **Minecraft** is a trademark and work of Mojang Studios. This project is not affiliated with Mojang or Microsoft.
- No game client, crack, or paid assets are included. Please support the official release.
- The working rules, documentation, and skill texts are written by **孤独的狼 (Lone Wolf)**; credit the source when redistributing.
- Provided "as is", without warranty of any kind; any rework, data loss, or time cost is borne by the user. Back up your project before installing.
