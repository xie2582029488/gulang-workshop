# 工具入口和数据契约

建筑按十课选择核验方式：曲面和拱券看正侧视、俯视和斜视，小构件回读朝向与连接，玻璃、布局和焦点用同机位对照。[建筑十课](architecture/ten-lessons.md)

以下命令从技能根目录执行。Python 3.10+，依赖 NumPy、Pillow 和 openpyxl。Blender 仅用于带纹理的离线渲染，已验证 5.2。准备自己的 Java 1.21.1 客户端 JAR；模型与纹理直接从本机文件读取。示例中的 `work/` 为已有的可写目录，各输出使用新路径。

## 复核 Axiom 蓝图返修

在同一局部原点导出修复前后的两份 Axiom v2 蓝图。以下命令只读两个文件，逐节对齐 XYZ 坐标并比较方块 ID 与已存属性。已用 Java 1.21.11 的《烬海惊雷》蓝图验证。

```text
python scripts/blueprint_diff.py before.bp after.bp --protect water obsidian crying_obsidian magma_block ochre_froglight
```

`changed_cells` 统计全部变化。保护名单检查指定 ID 的全部状态，包含新增、移除和只改变属性的坐标。报告给出基线数量、受影响的总格数和最多八个坐标示例；保护项有变化或在基线中缺失时，命令返回非零。省略 `--protect` 可只统计整幅差异。两份文件须使用相同 Minecraft 数据版本。这里核对的是方块层，告示文字、容器内容和盔甲架姿态需另行核对实体数据。

JSON 网格或展示世界 ZIP 使用下节的 `audit.py`。随包色表和 `world.py` 对应 Java 1.21.1。

## 操作已确认的树

```text
python scripts/palette.py --rgb "#88242B" --use 树叶 --shape 不完全方块
python scripts/palette.py --state "fire_coral_wall_fan[facing=east,waterlogged=false]"
python scripts/extract.py assets/crimson-maple-1.21.1.zip work/maple.json.gz
python scripts/audit.py work/maple.json.gz --wood-baseline assets/crimson-maple-1.21.1.zip
python scripts/mesh.py work/maple.json.gz /path/to/1.21.1-client.jar work/mesh
blender -b --python-exit-code 1 -P scripts/render.py -- work/mesh work/front.png --sun 48 44 --view 4 6
blender -b --python-exit-code 1 -P scripts/render.py -- work/mesh work/back.png --sun 48 44 --view 145 15
python scripts/world.py work/maple.json.gz work/new-world.zip --name 丹枫复核
```

`palette.py` 区分默认和调试属性。省略属性时补入原版默认值；不存在或已排除的组合会报错。筛色结果按 CIE Lab 欧氏距离排列，显式传入类别和形体更适合建筑选材。查找特定调试组合用 `--state`，或在工作簿的“调试状态”页筛选。调试棒能改的属性、有时能自然形成的组合、受邻块更新影响的摆法要分别说明。

`extract.py` 读取本工具格式的平坦展示世界，输出本地坐标网格。文件结构为 `{"blocks":[[x,y,z,"方块ID[属性=值]"], ...]}`，后缀 `.json.gz` 自动压缩。一个坐标一个状态。坐标原点以地面上第一格为本地 y=0；允许负 X/Z。此格式只保存方块与属性。含地下建筑、玩家资料、容器内容、告示牌文字、自定义维度的现有游戏世界需另用适合的编辑器保护原数据。

`world.py` 由网格生成新的 Java 1.21.1 创造模式展示存档，本地 y=0–257 对应世界 y=62–319。写入真实区块调色板，导出时从 ZIP 解码全部建筑坐标与属性，与网格逐格比较。展示世界固定时间、关闭随机刻和火蔓延；这不阻止手动编辑触发邻块更新。操作存量工程应从现存版本提取，在独立输出完成核对。含受限传送面的建筑仅在用户已同意使用时加 `--allow-portals`。确需无形补光时用 `--fill-light`。地形的空气和基岩属于世界生成层。

`audit.py` 报告材质组成、XYZ 尺寸、悬空装饰及需要复核的相邻火／岩浆接触。它逐状态判断普通珊瑚、墙扇和蜡烛的支撑格是否为空；另一格里有方块也可能不具备合适的支撑面。火的报告只检查六邻格，实际蔓延还受距离、天气与游戏规则影响。`--wood-baseline` 按木制组逐格比较完整属性，含木栅栏左右连接、木纹轴向和台阶半部。

## 从参考图开始

- `python scripts/light.py reference.png samples.json`。样本是 JSON 数组，每条形如 `{"rect":[左,上,宽,高],"normal":[nx,ny,nz]}`。坐标从图片左上角起算，法线在世界坐标中指定。选择同一材质朝向已知的若干区域；至少四个区域且法线张成三维。有镜面反光、天空漏光和深缝的区域应避开。输出方位角、仰角、候选展宽和线性亮度残差。采样不足时会给出原因。[光照判断](light-and-gradient.md)
- `python scripts/build.py spec.json work/build.json.gz`。设计输入可包含 `sun:[方位角,仰角]`、`seed`、`strokes`、`blocks`、`sprays`。每条 stroke 的 `points` 是 `[x,y,z,半径]` 控制点，`ramp` 是同材质从暗到亮的方块状态序列。可用 `{axis}` 跟随切线选择轴向。工具采用 Catmull–Rom 平滑控制线、累计弧长七档和法线迎光选材；端点球冠也占体积。细至不足一格的分枝可用显式栅栏单元补足。显式 `blocks` 覆盖笔画，叶簇会保护先放的骨架。
- 每个 spray 使用 `center:[x,y,z]`、`radius:[rx,ry,rz]`；可调 `arms`、`leaf`、`tips`、`tip_fraction`。默认使用火珊瑚、地扇和随生长方向转向的墙扇；tips 选蜡烛品种，控制成组的未点燃梢饰。该工具生成局部叶簇；树的整体骨架、层距、留空和机位依据本次参考设计。
- `mesh.py` 烘焙状态模型到独立预览缓存；`render.py` 读取缓存，通过 `--sun` 和 `--view` 分别设置光位与机位。可用 `--size 宽 高` 改分辨率。预览采用原版几何、逐面纹理、透明像素和离线投影。变体取首个、动画取首帧，常见植被采用平原染色；UV 锁定旋转、动态实体和游戏光照仍可能有差异。实体渲染专用的无几何方块采用色值代理，列表见烘焙输出。存档使用的始终是原版方块状态。

