# 孤狼工坊 · Minecraft 模组开发作业包

一套让 AI 助手按统一规矩干 Minecraft 模组活的作业包：**一份作业约定（AGENTS.md）+ 12 个专业技 能 + 安装/使用说明 + MCP 配置模板**。

不是模组源码，是"怎么干活"的规范与工具书。装好之后，AI 会先定版本、先查证、按三视图建模、交付前自检，而不是凭记忆瞎写。

- 版本：v1.1（2026-12-05）
- 署名：孤独的狼
- 适用：Minecraft 1.20.1 Forge / 1.21.1 NeoForge / Fabric，Blockbench 建模，概念魔盒建筑

---

## 这个仓库是干什么的

| 你会遇到的事 | 这个包怎么解决 |
|---|---|
| AI 凭记忆写 API，编译一错再错 | `AGENTS.md` 规定"事实来源"：类名、方法签名必须查 MCP 或官方文档，禁止凭记忆 |
| AI 一上来就建模型，比例全错 | 强制先出三视图（正/右/背/俯），用户确认"开始动工"才允许动 Blockbench |
| 模型做完才发现不像 | 每完成一个部件就与三视图对照，交付前过六项自检（轮廓/精细度/结构/尺寸/导出/已知瑕疵） |
| 每次都要从头讲规矩 | 把 `AGENTS.md` 放进工程根，AI 自动读 |
| 建筑凭感觉堆方块 | 七步前置：读分析技能 → 读原版建筑技能 → 查参考 → 写开工简报 → 才允许落方块 |

## 仓库里有什么

```
AGENTS.md            作业约定（发布版 v1.1，14 节）
docs/
  安装说明.md       给 AI 看的执行手册：侦察→装软件→配 MCP→装技能→落规则→自检
  使用说明.md       给人看的首次使用引导：开工三件事、五问、三视图、验收
  更新说明-用户版.md
  更新说明-AI版.md
skills/              12 个技能（383 个文本文件）
mcp/
  claude_desktop_config.json
  cursor-mcp.json
```

## 仓库里没有什么（以及去哪拿）

GitHub 单文件上限 100 MB，下面这些体积超标，没有进仓库：

| 大件 | 体积 | 怎么拿 |
|---|---|---|
| Blockbench 客户端 + 插件 | 约 383 MB | 官网 https://www.blockbench.net 下载，再装 `mcp.js`（Blockbench MCP 桥）与 `geckolib.js` |
| 概念魔盒 v1.0.3 离线安装包 | 约 145 MB | 作者处获取（本机发布包含 `software\概念魔盒\`） |
| 完整发布包 zip | 约 369 MB | 作者处获取 |

仓库是"可版本化"的那一半：规则、技能、说明。软件是"装一次就不动"的那一半，走安装包。

## 怎么用（五步）

### 1. clone 下来

```powershell
git clone https://github.com/xie2582029488/gulang-workshop.git
```

### 2. 让 AI 读安装说明，按它执行

把这句话发给你的 AI（Claude Code / Cursor / 豆包等）：

> 读 `docs/安装说明.md`，按里面的步骤帮我装好孤狼工坊作业包，缺什么先告诉我再装。

安装说明里有侦察表、每步命令、九项自检和 15 条排障，AI 能自己走完。

### 3. 把作业约定放进你的模组工程根

```powershell
Copy-Item .\AGENTS.md 'E:\你的模组工程\AGENTS.md'
```

工程根有 `AGENTS.md`，AI 开工前会自动读，规矩就生效了。

### 4. 装技能

把 `skills\` 下的 12 个目录复制到你所用 AI 的技能目录（各平台路径不同，见 `docs/安装说明.md` 第 4 节）。装完 AI 才认得"三视图""YSM 版""概念魔盒"这些流程。

### 5. 配 MCP

`mcp\claude_desktop_config.json` 或 `cursor-mcp.json` 改成本机路径后合并进客户端配置。两个 MCP：

- **Blockbench MCP**：`http://localhost:3000/bb-mcp`（Blockbench 里开 MCP 插件后生效）
- **概念魔盒 MCP**：`http://127.0.0.1:38743/mcp?token=<48 位>`（令牌在 `%APPDATA%\概念魔盒\.cb-mcp-token`）

## 12 个技能是干嘛的

| 技能 | 用途 |
|---|---|
| `mc-blockbench-modeling` | Blockbench 开工程、选格式、排 UV、离屏出图、导出 |
| `blockbench-modeling-animation` | 照参考定形、自动配光重绘像素、接缝藏角、绑定；**YSM 版全套（几何/骨骼/挂点/UV/动画）** |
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

## 三条最容易踩的规矩（先知道能省很多返工）

1. **建模前必问五件事**：用哪个建模技能、贴图多少×多少、YSM 版还是原版、精细还是正常、三视图画质档（720P/1080P/2K/4K）。缺一样不许动 Blockbench。
2. **三视图上不标宽高、不标格数、不标块数**，只标部件名、朝向、YSM 挂点编号与 pivot 十字。出图后只问一句"开始动工，还是重新生成"。
3. **版本没定档不写业务代码**。MC 版本、加载器、加载器版本、modId 没填齐，只做调研。

## 更新节奏

这个仓库跟着发布包走，但**不是每次改动都推**：只在作者说"更新孤狼工坊"时同步一次，且每次必定更新 `docs/更新说明-用户版.md` 与 `docs/更新说明-AI版.md`（版本号、日期、改了什么、验证结果、已知限制）。

## 免责声明

- **概念魔盒（ConceptBox）由 GNwork 团队制作**，版权归 GNwork 团队所有。本仓库与配套发布包只是转载离线安装包、编写安装与使用说明，方便同好部署，**不是概念魔盒的作者，与 GNwork 团队没有隶属、合作或授权关系**。安装包的版权、版本更新与最终解释权均归 GNwork 团队。
- **Blockbench** 由 JannisX11 与社区贡献者开发，按其开源许可（GPL-3.0）分发；本包只做原样打包，未修改程序。
- **Minecraft** 是 Mojang Studios 的商标与作品，本项目与 Mojang、Microsoft 无任何关联。
- 本包**不含游戏本体、破解补丁或任何付费资源**，请支持正版。
- 作业规则、说明文档、技能正文由 **孤独的狼** 编写，转载或二次分发请注明出处。
- 本包按「现状」提供，不承诺适配所有环境；因使用本包造成的工程返工、数据丢失、时间损失，由使用者自行承担。装之前先备份工程。

## Disclaimer

- **ConceptBox is made by the GNwork team.** All rights belong to GNwork. This repository and its bundled package only redistribute the offline installer and provide installation and usage notes. We are **not the author of ConceptBox, and have no affiliation, partnership, or authorization from GNwork**. Copyright, updates, and final interpretation of ConceptBox belong to GNwork.
- **Blockbench** is developed by JannisX11 and community contributors, distributed under its open-source license (GPL-3.0). This package redistributes it unmodified.
- **Minecraft** is a trademark and work of Mojang Studios. This project is not affiliated with Mojang or Microsoft.
- This package contains **no game client, crack, or paid assets**. Please support official copies.
- The workflow rules, documentation, and skill bodies are written by **孤独的狼 (Lone Wolf)**. Please credit the source when redistributing.
- Provided **"as is"**, with no guarantee of compatibility with any particular setup. Any rework, data loss, or time cost caused by using this package is borne by the user. Back up your project before installing.
