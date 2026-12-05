# 孤狼工坊 · MC 模组工程作业包 v1.1

这是一套可以直接交给 AI 执行的《我的世界》模组工程作业约定，连同要用到的软件、MCP 与技能一起打包。
把这套东西丢给你自己的 AI（Claude Desktop / Cursor / Qoder / 豆包 / Cherry Studio 等），让它读 `安装说明.md` 自己装；装不了的步骤它会告诉你。

署名：孤独的狼　｜　包内文档与技能可自由用于自己的工程，转载注明出处。
更新记录：`更新说明-用户版.md`（人看）、`更新说明-AI版.md`（AI 看）。

---

## 一、包里有什么

| 路径 | 内容 | 体积 |
|---|---|---|
| `AGENTS.md` | 作业约定正文（定档、布局、事实来源、建模规程、建筑规程、交付标准、红线、特效路由、概念魔盒说明同步） | 约 34 KB |
| `安装说明.md` | **给 AI 读**：侦察环境 → 装软件 → 接 MCP → 装技能 → 落 AGENTS.md → 自检；装不了时给用户的逐步指引 | 约 20 KB |
| `使用说明.md` | **给 AI 读**：第一次带用户走完建模 / 建筑全流程，含注意事项与常用话术 | 约 15 KB |
| `更新说明-用户版.md` | 这版改了什么、怎么升级、已知限制 | 约 6 KB |
| `更新说明-AI版.md` | 版本矩阵、变更清单、不变量、同步文件、验证片段 | 约 10 KB |
| `software\概念魔盒\` | 概念魔盒 v1.0.3 离线安装包（自带客户端、MCP、Node 运行时、6 本建筑技能） | 约 145 MB |
| `software\Blockbench\` | Blockbench 客户端，`Blockbench.exe` 直接运行 | 约 380 MB |
| `software\Blockbench\plugins\` | 建模必需插件：`mcp.js`（MCP Server）、`geckolib.js`、`gltf_to_minecraft.js`、`palette_swap.js`、`colour_gradient_generator.js` | 约 1.6 MB |
| `skills\` | 12 个技能：6 个建模（`mc-blockbench-modeling`、`blockbench-modeling-animation`、`reference-model-rebuild`、`blockbench-animator`、`minecraft-humanoid-animation`、`mc-chief-engineer`）+ 6 本建筑（建筑分析、原版造景、中式、现代、西幻、地形） | 约 25 MB |
| `mcp\` | 各客户端 MCP 配置模板（Claude Desktop / Cursor / 通用） | 约 5 KB |
| `校验\` | 文件清单与 MD5，装完可核对有没有漏拷 | 约 200 KB |

**合计约 553 MB。** 概念魔盒客户端本体不展开在包里，随包附带离线安装包：`software\概念魔盒\概念魔盒_v1.0.3_离线安装包.exe`（双击安装，自带 MCP 与 Node 运行时）。包内不含概念魔盒历史补丁备份与构建产物。

---

## 二、三步上手

1. **装**：把整个 `孤狼工坊` 文件夹放到本机（建议 `D:\孤狼工坊`，路径尽量避免中文与空格），双击 `software\概念魔盒\概念魔盒_v1.0.3_离线安装包.exe` 安装概念魔盒（默认装到 `%LOCALAPPDATA%\Programs\ConceptBox`）。然后对 AI 说：
   > 读 `D:\孤狼工坊\安装说明.md`，按里面的步骤帮我装好，装完按第 7 节自检。
2. **定档**：在你的模组工程根目录放一份 `AGENTS.md`，把第一节的 MC 版本、加载器、版本号、modId 填上。没填完不许写业务代码。
3. **开工**：建模说「帮我做个 XX 的模型」，建筑说「用概念魔盒建个 XX」。AI 会按约定先问你该问的，再动手。

---

## 三、两条工具链

**建模链**：Blockbench + 内置 MCP 插件（默认 `http://localhost:3000/bb-mcp`）
能力：开工程、按三视图逐块搭、排 UV、离屏出图、导出 `modded_entity` / 基岩版几何、K 帧动画。

**建筑链**：概念魔盒 v1.0.3 + 本地 MCP（控制桥 `127.0.0.1:38742`，MCP `127.0.0.1:38743`）
能力：读写方块、区域填充、导入导出 `.schem` / `.litematic` / `.bp`、实时监看与建造分页（监看只读、建造锁镜头）、24 个工具。

两条链都不需要联网跑，只有查资料、找参考图时联网。

---

## 四、环境要求

- Windows 10/11 64 位（概念魔盒只有 Windows 版）
- 磁盘 ≥ 2 GB 空闲（作业包 553 MB + 概念魔盒安装后约 450 MB）
- 概念魔盒安装包自带 Node 运行时，**不需要另装 Node.js**
- 跑 MC 模组开发另需：JDK 17（1.20.1 Forge/Fabric）或 JDK 21（1.21.1 NeoForge）、对应版本 MDK
- Blockbench 需要能装插件（桌面版默认可以）

---

## 五、重要提醒

- 概念魔盒 MCP 令牌在 `%APPDATA%\概念魔盒\.cb-mcp-token`，**每台机器不同**，不要把别人的令牌抄进配置。
- 概念魔盒单次笔画上限 4096 格，超过会静默截断——AI 必须按 2000 格分批。
- 建模的三视图必须先出、先让你确认。AI 只问二选一：**「开始动工，还是重新生成三视图？」**——你没说「开始动工」，它不许开 Blockbench。
- 三视图上不会再出现宽高、格数、块数、总高数字；建模时按图的比例折算（1 格 = 16 像素）。
- 交付前必须过自检表（轮廓 / 精细度 / 结构 / 尺寸 / 导出 / 已知瑕疵），不接受「整体良好」这种结论。

---

## 六、目录结构

```
孤狼工坊\
├─ README.md              本文件
├─ AGENTS.md              作业约定（复制到你的工程根用）
├─ 安装说明.md            给 AI 的安装执行手册
├─ 使用说明.md            给 AI 的首次使用引导
├─ 更新说明-用户版.md      这版改了什么（人看）
├─ 更新说明-AI版.md        变更清单与不变量（AI 看）
├─ CHANGELOG.md           更新记录（每次改了什么、为什么、怎么验证）
├─ software\
│  ├─ 概念魔盒\           概念魔盒 v1.0.3 离线安装包
│  └─ Blockbench\         客户端 + plugins\
├─ skills\                12 个技能（每个一目录，含 SKILL.md）
├─ mcp\                   各客户端配置模板
└─ 校验\                  文件清单、MD5
```

## 七、免责声明

**概念魔盒（ConceptBox）由 GNwork 团队制作**，版权归 GNwork 团队所有。本包只转载其离线安装包并编写安装与使用说明，不是概念魔盒的作者，与 GNwork 团队无隶属、合作或授权关系；安装包的版权、版本更新与最终解释权均归 GNwork 团队。

Blockbench 由 JannisX11 与社区贡献者开发，按 GPL-3.0 原样分发，未修改程序。Minecraft 是 Mojang Studios 的商标与作品，本项目与其无关联。本包不含游戏本体、破解补丁或付费资源，请支持正版。作业规则与说明文档由孤独的狼编写，转载或二次分发请注明出处。本包按「现状」提供，因使用造成的工程返工、数据丢失、时间损失由使用者自行承担，装之前先备份工程。

## Disclaimer

**ConceptBox is made by the GNwork team.** All rights belong to GNwork. This package only redistributes the offline installer and provides installation and usage notes. We are **not the author of ConceptBox, and have no affiliation, partnership, or authorization from GNwork**. Copyright, updates, and final interpretation of ConceptBox belong to GNwork.

Blockbench is developed by JannisX11 and community contributors, distributed unmodified under GPL-3.0. Minecraft is a trademark and work of Mojang Studios; this project is not affiliated with Mojang or Microsoft. This package contains no game client, crack, or paid assets — please support official copies. The workflow rules and documentation are written by 孤独的狼 (Lone Wolf); credit the source when redistributing. Provided **"as is"**; any rework, data loss, or time cost caused by using this package is borne by the user. Back up your project before installing.
