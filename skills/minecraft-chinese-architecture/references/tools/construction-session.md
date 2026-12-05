# 局部方块和接点的工具入口

## 正身方块放样

放样使用 Python 和 NumPy，调色板查询还使用 Pillow；用能导入这些包的解释器运行。[依赖列表](../../requirements.txt)

若选定**等步、无铺作、对称双坡的单层抬梁正身**，可用 [timber_bent.py](../../scripts/timber_bent.py) 搭出可编辑的累积方块模型。从当前工程运行。以下为 PowerShell 示例。若 Skill 安装在工程内，将 `$skill` 设为实际目录。按本案更改尺寸和材质。

```powershell
$skill = Join-Path $env:USERPROFILE '.agents/skills/minecraft-chinese-architecture'
$tools = Join-Path $skill 'scripts'
python -X utf8 "$tools/timber_bent.py" ./bent-out --bays 7 6 --step 4 --tops 8 10 13 --overhang 3 --wood spruce
```

`--bays` 是沿 X 各开间的柱心距，可各不相同。`--step` 是沿 Z 相邻檩站的共同轴距。`--tops` 从前檐写到脊，数值为本工程已经定出的整格檩上皮绝对 Y 坐标。先据[地盘与正身剖面](../../knowledge/core-theory.md)和[举折或举架](../../knowledge/tang-song/roof-envelope.md)求标高。进深为两倍半坡的步数乘实定步距。半格檩顶、不等步、铺作承檐或不同柱列的扇架应依实际断面另排。换柱距时用新输出目录生成，逐步打开柱础立柱、横架、纵檩、薄椽四个 NPZ，先看横梁两端，再看沿脊跨过相邻榀的檩和上部椽背。山面、交角、围护由各自工序接入。

## 接点量测

先[生成方块数据库](block-palette.md#用本机客户端生成数据库)。把下面的内容存为 `joint.json`，在工程内运行 `python -X utf8 "$tools/check_joint.py" joint.json`。下层格的上半砖托住上一格原木，两个模型共享的面是 16×16，单位为一格面宽的十六分之一。只将 `type=top` 改为 `type=bottom` 再测，接点间多出半格。上方加瓦或背景填墙后从相同位置再查一次，防止别的构件抢走承面。

```json
{
  "blocks": [
    {"xyz": [0,0,0], "state": "minecraft:oak_slab[type=top,waterlogged=false]"},
    {"xyz": [0,1,0], "state": "minecraft:stripped_oak_log[axis=y]"}
  ],
  "contacts": [[[0,0,0], [0,1,0]]]
}
```

检查薄屏接框时换为目标朝向的活板门，把相邻框料的坐标也放进清单。工具计算指定共面的模型面积；遇链片等未覆盖形状会报告未知。门的上下两半须同时列出，双扇门可用 `double_doors` 指定一对下半坐标。原版邻接更新、门开启后的走位及实际视觉回到游戏或编辑器核对。

## 从样段到局部改动

以 `python -X utf8 "$tools/construction_session.py" emit --recipe <id> --params params.json --out cells.json` 生成一个构件样段。用 `python -X utf8 "$tools/architecture_memory.py" recipes "薄檐"` 查询参数与原点；再读相应条目的 example_parameters、承接条件和输出范围。坐标是 XYZ，宿主若用数组须核实 YZX 等存储顺序。先看输出占据的全部位置，包括要求清空的格；将共享木件归于具体接头，保住原有门洞与必需承面。

在同一局部反复改造，可用 `init` 建立完整有界快照，用 `preview` 核现状和构件归属，`apply` 应用到本地会话，`export-patch` 输出改动。各命令的输入文件和参数以 `--help` 为准。与实际编辑器衔接时，先读取目标工程和修订，再提交所读范围内的方块。提交后查询最终坐标的状态，同一视点复看。地形坐标、材质表或已有修订不同的时候，应回到原工程解差异。[施工工序](../workflow/workflow.md) · [编辑器审阅](../workflow/editor-review.md)
