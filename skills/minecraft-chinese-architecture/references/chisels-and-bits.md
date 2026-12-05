# 用 Chisels & Bits 做古建细部

先用全尺寸的柱网、梁架和屋盖定轮廓，站到来路看哪处构件会因一格太粗而失去辨识度。把这些部位列为雕件，保留其邻近完整方块、楼梯、半砖与空气作为实尺边界。下列操作对应 **Minecraft Java 1.20.1、Fabric、Chisels & Bits 20.1.20** 的默认每边 16 位。其他版本先核模组注册、网格和图样行为。[本版发布文件](https://www.curseforge.com/minecraft/mc-mods/chisels-bits-for-fabric/files/7620766)

## 定形与选材

给已有原档加雕纹时，从可见面沿内外方向读相邻数格的完整状态。找到真正露出的门板、挑头或筒瓦端，再画浅刻的范围；隔格出现的把手、钟和连接栏保留原宿主及依附面。跨缝先对两侧 16×16 接面，把需要贯通的空隙和必须压实的承面同时标出。重搭校形分别核两件事：雕刻范围外逐格对原档，范围内对雕刻设计逐位验材质与空气，并从原机位辨轮廓与前后层次。

| 部位 | 先留住的形体 | 可以细刻的可见面 |
|---|---|---|
| 柱头、补间与转角 | 标斗底、承口上皮、栱心和出跳，保留每根长材穿过交心的截面。转角先接相邻两面及斜向，枋下留出栱眼。 | 顺栱端削出卷杀，逐层减少外露端面的宽厚。雕斗耳时保住两侧实座。从檐下斜看，确认几道挑头之间仍有光缝。 |
| 瓦当、滴水与剪边 | 按相邻两列瓦的高低和坡向定端面，后端贴回瓦皮，沟口保持出水空间。 | 筒瓦端用同轴半圆轮廓和浅凸缘，下排滴水沿外面逐步收尖。窄檐控制纹样明度，退远先见一道连贯檐线。 |
| 脊吻、脊砖和小刹 | 在整楼上标脊座宽度、头尾转折、仰看时的透空和次要尖梢，先用粗轮廓试摆。 | 在同一截面逐层掏出卷尾内孔，嘴与鳃分前后，鳞片贴着躯干转面。釉色先分主色、次色和少量亮边。到普通视距时，细纹可并回色面。 |
| 窗、门与影壁 | 先定框梃、板心深度、门扇分缝和洞内背景。通行门保留相应的原版交互，固定雕面核实玩家净空。 | 窗棂从边框向内生根，两端接框或横梃。门环留真孔并接在挂耳上。墙雕跨块时让同一条曲线与背景在相邻面继续，斜墙逐段校准转折。 |

选材料看实际露出的纹理面。在这版用放大镜检查目标方块是否可凿，原木先摆好轴向再取 bit。挑色用完整木石、陶与釉色相近的材料；需要板、阶或镂空的形状可在已验证可凿的材料上切出。对需要开合、悬挂、发光或存物的原有部件先核行为，替换为微雕后须实测其用途。

## 雕刻、复制和转向

1. **按局部轴放样。** 记录 X、Y、Z、外立面、可见端纹、与上下游相接的面。每格在各轴使用 0…15 共 16 个位置。跨格时越过 15 的下一位落在相邻宿主的 0 位。先搭实体和承座，再削轮廓、挖孔，最后添浮雕与颜色。
2. **按切削方向选工具。** 手持凿子用默认 `R` 切模式，左击切料，换成手持相应材料 bit 右击补料。画长方体取榫口，画线拖出两点之间的斜向，Line 模式沿命中面法线，Plane 逐层收面。Connected Plane 选同状态的相连平面；Extrude 的搜索可跨过空气选到同材细件，先看高亮。Replace 用手持 bit 操作。薄棱的最后一位用 Single Bit 修。[官方工具导航](https://wiki.chisels-and-bits.com/docs/players/chiselmodes/)
3. **制作可复用的母件。** 羽毛笔配纸对已雕宿主取单块图样，需反复放置时用封存剂制成可复用图样。Placement 用于空位，覆盖、合并与移除模式要先在副本辨明图样实位的作用。对多种材料使用凿刻站时，本版只读取左、右、后三个紧邻材料库，逐一核材料状态和出件位数；缺料会滤掉相应位点。[本版凿刻站源码](https://github.com/ChiselsAndBits/Chisels-and-Bits/blob/97a7ab0e25f8806ccb0fa483d5cbe40b181c8756/core/src/main/java/mod/chiselsandbits/block/entities/ChiseledPrinterBlockEntity.java)
4. **整座构件一起转。** 先确定共同转心。同时旋转各宿主位置与每块内部的微格，镜像核手性。扳手作用于已经摆下的雕刻块，未封存图样可用修改台换方向。原木等材料的状态要再核一次，这版旋转内部几何会保留原材料的 `axis`。若梁已转向而端纹仍朝旧面，按新方向的材料状态重刻或重新赋材。[本版存储变换](https://github.com/ChiselsAndBits/Chisels-and-Bits/blob/97a7ab0e25f8806ccb0fa483d5cbe40b181c8756/core/src/main/java/mod/chiselsandbits/block/entities/storage/SimpleStateEntryStorage.java)

## 工程数据与验收

- 每个雕刻位置保留世界方块坐标、完整的局部 16³ 材质和空气。原版骨架常用 YZX 数组，下面的适配器以 XYZ 寻址微格，可先用不对称、三轴不同的样件对齐。若全空则还原空气，若全格为同一材料则可归并为普通方块。
- 本版的雕刻宿主为 `chiselsandbits:chiseled`，方块实体为 `chiselsandbits:chiseled_block`。交付保存真实方块实体。普通几何 NPZ 与只导出 BlockState 的编辑器会漏掉内部雕刻。对已有世界且含其他种类的方块实体时，应从能保留原 NBT 的世界或编辑器处理。
- 程序构建可使用[微雕结构适配器](../scripts/bits_bridge.py)。其 Python 环境另需 NumPy、nbtlib 2.0.4 和 lz4 4.4.5。用 `read_scene(path)` 取得尺寸、普通方块、按位置索引的 XYZ 微格数组与材质表；`write_schem(path, size_xyz, blocks, microblocks, materials)` 导出含微雕的 Sponge v2，`python bits_bridge.py inspect 文件.schem` 读回统计。此接口适用于默认 16³、这版 C&B 和所列文件格式；普通实体、稀疏结构的未写位置、作者偏移锚点等有专项要求时保留原容器并单独核对。
- 适配器为已知的原版不透明实材计算光照、碰撞等缓存。要用新材质状态，先用模组在独立宿主的局部 Y=0 层放一个该材料的 bit，由游戏保存样件；运行 `python bits_bridge.py profiles 原生样件.nbt 物性.json`，转出时传 `convert 输入.npz 输出.schem --profiles 物性.json`。用不同方向的原木时保留完整状态。通过放大镜的可凿判定之后，仍须在读档时核实物性和几何。
- 这个版本读取雕件有异步初始化。在原版结构放置命令路径中，即使原生模板也可能在载入完成前被更新为空。整栋交付可写入独立区块存档，待模组对象初始化后按位查询，保存关服再重开复查。使用游戏原生微雕操作、其他编辑器或粘贴器时也用一件多材非对称试件验证该路径。
- 先验单件再验整栋。正视辨轮廓和透空，斜视辨起伏、雕面厚度与材质侧纹，整栋验重复节奏。比对每组朝向、各分块在缝两边的 16×16 接面及必留空气，实际加载成品、保存、重开，读回宿主和微格。原生渲染远看与贴近各留同机位画面。静态预览、文件对读、真实模组逻辑和游戏帧各注明实际验过的范围。

把技能的 `scripts` 加入 Python 的导入路径后，可直接从空格建造。以下两格外挑木舌沿 X 出挑。第一格留完整的后段，第二格依次收底，横纹贯过共同端面。薄唇的明暗须放回相邻木构后决定。

```python
import numpy as np
from bits_bridge import read_scene, write_schem

materials = ["minecraft:air", "minecraft:oak_log[axis=x]"]
root = np.zeros((16, 16, 16), dtype=np.uint8)
tip = np.zeros_like(root)
root[:, 8:16, 4:12] = 1
tip[:8, 8:16, 4:12] = 1
tip[8:12, 10:16, 4:12] = 1
tip[12:, 13:16, 5:11] = 1
parts = {(0, 0, 0): root, (1, 0, 0): tip}
write_schem("timber.schem", (2, 1, 1), {}, parts, materials)
_, _, saved, palette = read_scene("timber.schem")
for pos, expected in parts.items():
    assert np.array_equal(np.asarray(palette)[saved[pos]], np.asarray(materials)[expected])
```
