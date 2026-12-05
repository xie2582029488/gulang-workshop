# 按构件寻找原版方块

先确定构件需要的厚度、接面和观看方向，再查对应形状与材质。沿 X 轴的梁从东、西两头看见端面。坡面若要铺同材楼梯、半砖与整块，先查材料族实际有哪些成员，再按坡向设置每个方块的朝向、上下半和转角。

## 用本机客户端生成数据库

方块颜色、几何和接点工具会读取从原版模型及贴图生成的本地数据库。首次使用时，用 Python 安装[工具依赖](../../requirements.txt)，在本机找到已安装的 Minecraft Java 1.20.1 客户端 JAR。用压缩工具将它里面的 `assets/minecraft` 解压到工作目录，然后在技能目录执行下列命令，将 `./client-assets/assets/minecraft` 换成实际解压路径。所选目录应直接包含 `blockstates`、`models` 和 `textures`。

```text
python -X utf8 scripts/block_palette.py build --assets-root "./client-assets/assets/minecraft"
python -X utf8 scripts/block_palette.py metadata
```

也可用 `python -m zipfile -e "1.20.1.jar" "client-assets"` 解压本机客户端 JAR。默认数据库和清单会生成在技能的 `assets/block-palette/` 下。构建共用随包的 [1.20.1 注册表](../art-study-20261112/l01/registry-1.20.1.json)，完成后可用 `metadata` 核对 `minecraft_version` 和 `block_count`，对应 1.20.1 和 1003。把 `--db 路径` 放在子命令前可选择其他库。

## 查颜色、纹理和状态

建库后可在工程目录运行下面的 PowerShell 命令。若 Skill 安装在别处，将 `$skill` 改为实际目录。

```powershell
$skill = Join-Path $env:USERPROFILE '.agents/skills/minecraft-chinese-architecture'
$palette = Join-Path $skill 'scripts/block_palette.py'
python -X utf8 $palette query '#77766f' --shape stairs --face up --required-family-shapes full,slab,stairs --limit 3
python -X utf8 $palette family stone_bricks
python -X utf8 $palette inspect 'minecraft:oak_log[axis=x]' --face end
python -X utf8 $palette metadata
```

`query` 按实际模型面、面积、透明度和原始纹理的 OkLab 色彩分布寻找候选。`family` 列出现有成员及默认状态。`inspect` 接受一个合法 BlockState，返回完整属性、世界朝向、模型、纹理与 UV。群系染色面和含透明像素的面默认排除于颜色查询，可按需使用 `--include-tinted`、`--include-transparent` 并查看 `flags`。环境光、阴影、遮挡和着色器效果要在目标编辑器或游戏视图中判断。

## 比较整栋用量与各面所见

配色应按同一立面的**屋瓦、檐枋、柱廊、栏板**分开看。让主色沿一件长材或一列瓦连续，辅色可放在后退的板心和相邻高低面，亮色集中在卷端、边梃或少量接点。薄木只露一条边时，能让辅色出现而不切碎底色。比较两栋先按匾文或独有构件认同一面，再选同部位的前向和斜向画面。屏幕色比只描述所框区域在该机位、材质与光照下露出的颜色，整栋各材料用量另按存档清点。多色在暗檐下合成黑带时，在相同光照下改一次几何，在相同几何上改一次照明，分开看哪项真正让层次可读，也看补光是否在相邻素墙上留下抢眼的亮斑。

[整栋正投影统计](../../scripts/palette_projection.py) 读 `blocks[Y,Z,X]`、字符串 `palette`、世界 `origin[X,Y,Z]` 三项齐全的 NPZ。默认取六向，也可指定观察者所在方位。北侧向 +Z 看，东侧向 −X 看，`up` 从上向下看。建筑与前场若要分别比较，按同一源坐标边界裁出两份 NPZ，再各跑一次。

```powershell
$projection = Join-Path $skill 'scripts/palette_projection.py'
python -X utf8 $projection .\hall.npz --views north south east up --out .\hall-palette.json
```

每个格面均匀放置 16×16 条穿过子格中心的平行射线，由近及远确定首个覆盖的方块。楼梯的上下半、内外转角，活板门的 3/16 厚度，以及相邻方块的遮挡按对应状态的模型面计算。一格木板挡住后面的石砖时，两者各计一个用料格。改成上半台阶后，从侧面能看到下半格石砖。

- `nonair_blocks_by_id` 是整栋的各方块 ID 用量，双半砖状态占一格。来自其他版本的 NPZ 须保留原始状态与 Java 映射的来源记录。
- 各视向的 `known_fraction_of_footprint_by_block_id` 为已判定首中该 ID 的射线数，除以该方向视框中「已判定＋可能命中」射线数，背景另计。同一 ID 的纹理面归在一起。分母为零时无可比较的材料比例。
- `uncertain_fraction_of_footprint` 用相同分母。各 ID 已判定份额与不确定份额之和为 1。含透明或动画纹理的已支持模型面按该面投影保守计为不确定，同格重叠的不确定面保守优先。缺少状态属性、无模型或未支持形状按所属格估计不确定范围。水体、动态绘制、格外伸出部分、实体、资源包和游戏光影需另看实际画面。`first_uncertain_owner_samples_by_block_id` 与 `state_uncertainty_reasons` 可追到候选方块及原因。

## 记录材料的实际去向

[材料会话](../../scripts/palette_session.py) 可记录查询、选择、坐标和回读。下例在当前项目目录新建查询会话。记录作为工程产物保存。

```powershell
$session = Join-Path $skill 'scripts/palette_session.py'
'{"name":"minecraft:stone_brick_stairs","face":"up","limit":1}' | Set-Content -Encoding utf8 roof-query.json
python -X utf8 $session begin --request roof-query.json --out roof-session.json
python -X utf8 $session summary --session roof-session.json
```

`family` 以查询返回的 `query_id` 和 `block_id` 获取族成员。`select` 记录完整状态、构件角色和取舍理由，例如 `{"query_id":"q1","state":"minecraft:stone_brick_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]","role":"north_slope","reason":"坡向与样段一致"}`。这两个命令各自通过 `--decision 文件.json` 读入决定，均需 `--session roof-session.json`。候选有多个时用 `rejection_reason` 或逐项 `rejection_reasons` 说明淘汰原因。通过 `family_id` 可选择同族实际成员及合法的新状态。

`emit --cells 文件.json` 读取坐标数组，例如 `[{"xyz":[3,8,2],"state":"minecraft:stone_brick_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]","selection_id":"s1"}]`。在宿主编辑器实际应用后，用 `evidence --snapshot 回读.json --target 目标.json --provenance 来源.json --encoding dense` 核对同一项目、版本和空间范围。目标须与快照的 `target` 相同，快照须含 `complete: true`、`coverage` 两端坐标和 `cells`。来源对象用 `kind: editor_query_readback` 和 `source` 记真实读取入口。若由宿主查询契约保证范围内所有非空气方块枚举完整，可用 `sparse_nonair`。每次记录可用 `summary` 查看已选、已输出及坐标回读状态。

需要灰屋面搭暖木构架时，可从石砖、石头、磨制安山岩三个材料族各做一段同坡向样坡。近看水平砖缝与方形拼缝，退远看灰面上是否还能分清瓦垄。从檐下看光滑石半砖底面与梁枋的明暗分界，从山面看横梁端纹是否顺轴。各角色的候选 ID 与观察位置见[灰屋面与暖木材料组合](../../assets/block-palette/curated-palettes.json)。
