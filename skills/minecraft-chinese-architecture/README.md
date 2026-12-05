# Minecraft 中式建筑 Skill 6.0.0

把中国古建筑的柱网、梁架、斗栱和屋盖转为 Minecraft 施工步骤。支持原版方块与 Chisels & Bits 微雕。包内有营造参考、构件配方、屋顶和铺作样段，以及分析与结构文件工具。

## 安装与启用

解压 ZIP，将整个 `minecraft-chinese-architecture` 文件夹放到 Codex 的个人 Skills 目录 `~/.agents/skills/` 下。Windows 对应 `%USERPROFILE%\.agents\skills\`。也可放在某个工程的 `.agents/skills/` 下，仅供该工程使用。安装后在 Codex 中点名 `$minecraft-chinese-architecture`。

例如：

> 用 $minecraft-chinese-architecture 设计一座原版方块的三开间前殿。先定柱网和剖面，再做一跨柱枋、铺作和瓦面的样段。

## 运行随包工具

建筑工作流由 [SKILL.md](SKILL.md) 带入。需要运行配方、放样或文件转换脚本时，用 Python 3.12 或更新版本，在技能目录执行 `python -m pip install -r requirements.txt`。查询方块颜色和几何、量测接点、做投影配色统计之前，按[方块数据库生成步骤](references/tools/block-palette.md#用本机客户端生成数据库)用自己的 Java 1.20.1 客户端建一次库。

需要运行微雕适配器时，再执行 `python -m pip install nbtlib==2.0.4 lz4==4.4.5`。其已记录的游戏适配版本见[Chisels & Bits 微雕](references/chisels-and-bits.md)。

上游许可文字保存在 [LICENSE.upstream.txt](LICENSE.upstream.txt)，注册表的来源和校验信息保存在[注册表来源记录](references/art-study-20261112/l01/registry-1.20.1.source.json)。
