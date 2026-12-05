# 把构件点集交给原版结构方块或编辑器

有 Chisels & Bits 构件时使用[微雕交付路径](../chisels-and-bits.md#工程数据与验收)，保留每个雕件的方块实体与内部材质表。下文的普通方块导出器用于纯原版方块几何。

Java 1.20.1 原版结构文件用 `.nbt`，支持 Sponge 的编辑器可收 `.schem`。两个导出入口都写 DataVersion 3465，重新读取成品比对方块、状态和坐标后才交出文件。运行依赖见[依赖表](../../requirements.txt)。这些命令在当前工作目录产生文件。

## 用现有配方导出局部样段

`$skill` 指向实际安装的技能目录。以下生成一段亭檐柱间构件。

```powershell
$skill = Join-Path $env:USERPROFILE '.agents/skills/minecraft-chinese-architecture'
$tools = Join-Path $skill 'scripts'
'{"span":8,"origin":[-4,3,7],"turns":0}' | Set-Content -Encoding utf8 params.json
python -X utf8 "$tools/construction_session.py" emit --recipe layered-pavilion-bay --params params.json --out bay.json
python -X utf8 "$tools/validate_registry.py" from-cells bay.json --out bay.nbt
python -X utf8 "$tools/validate_registry.py" from-cells bay.json --out bay.schem
```

手工设计也可直接传 `[{"xyz":[-4,3,7],"state":"minecraft:spruce_stairs[facing=east,half=top,shape=outer_left,waterlogged=false]"}]` 或含有同一数组的 `{"cells":[...]}`。XYZ 为构件设计坐标。显式方块状态保留，省略的合法属性按该版本补全，重复坐标须先解决归属。

| 输出 | 文件中的原点 | 空气和落位 |
|---|---|---|
| Java 结构 `.nbt` | 点集最小角归到文件中的 `[0,0,0]`。命令输出的 `input_min_xyz` 保留设计最小角 | 仅保存给出的坐标。显式 `minecraft:air` 可清空目标，未给出的坐标不写入模板。无旋转、镜像时，要将设计原点放在 P，模板最小角应放在 P 加 `input_min_xyz`。 |
| Sponge v2 `.schem` | `Offset` 写设计最小角，数组内第一个方块仍是局部 `[0,0,0]`。存储顺序为 X 最快、再 Z、最后 Y | 点集包围盒内全部位置写入，未列格按空气。宿主的剪贴板粘贴锚点需另看导入器；WorldEdit 7.2 读取没有 `WEOffsetX/Y/Z` 的文件时取最小角为剪贴板原点。 |

上例传入的构件放样原点为 `[-4,3,7]`，向外挑的薄片伸到 Z6，实际最小角是 `[-4,3,6]`。希望设计坐标零点落在 `[100,70,200]`，原版模板加载坐标就是 `[96,73,206]`。在 Java 1.20.1 已有数据包中，文件放为 `data/example/structures/bay.nbt`，模板名为 `example:bay`。在获准操作的目标世界中，结构方块可按该名加载，或用 `/place template example:bay 96 73 206`。放置后重看会自动更新的楼梯形状、墙臂和栅栏连接。[原版模板放置命令](https://feedback.minecraft.net/hc/en-us/articles/6731464524941-Minecraft-Java-Edition-1-19) · [Sponge v2 格式](https://github.com/SpongePowered/Schematic-Specification/blob/master/versions/schematic-2.md) · [WorldEdit 7.2 读取实现](https://github.com/EngineHub/WorldEdit/blob/version/7.2.x/worldedit-core/src/main/java/com/sk89q/worldedit/extent/clipboard/io/SpongeSchematicReader.java)

## 从已有结构读成分析模型

```powershell
python -X utf8 "$tools/import_structure.py" bay.schem --out bay-model.npz
python -X utf8 "$tools/validate_registry.py" check bay-model.npz
python -X utf8 "$tools/validate_registry.py" retarget bay-model.npz --out bay-checked.schem
```

导入器支持 Sponge v2/v3、Java 结构 NBT 及 Litematica v5/v6。多区域 Litematica 先用 `--list-regions`，再用 `--region 名称` 读取指定区域；Java 结构有多套调色板时用 `--palette-index 数字`。对应的 `.import.json` 记有版本、偏移、来源、选择的区域和省略的实体数量。NPZ 以 Y、Z、X 储存数组，`origin` 仍为 XYZ。重导出的 Sponge 文件保留该模型的最小角偏移。旧的直接 Python 调用 `from generate_hall import write_schematic` 仍可用；直接调用时显式传 `data_version=3465`，需要记录偏移时传 `offset=[x,y,z]`。

这些模型只携带方块几何和状态。导入已有模板时，分析模型会把未列位置、洞穴空气和虚空空气归为空气。先读成 NPZ 再转 Sponge 会把整盒写成稠密结构；需要保留模板中未列出的坐标时，应从原点集直接导出 Java NBT。告示牌文字、箱内物品、实体、生物群系和方块实体 NBT 需另存原文件，本工具的来源记录仅用来追溯。
