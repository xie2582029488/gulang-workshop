# 工具入口与运行边界

运行需要 Python 3、numpy、Pillow。依赖见包根 requirements.txt。普通命令不会联网安装依赖。Blender脚本另需带bpy的Blender环境；实时MCP命令需已启用的Blockbench端口与已确认UUID。

`python scripts/bbtool.py list` 列出按六种能力分类的工具。
`python scripts/bbtool.py run audit --help` 查看所选工具真实参数。工具仍可直接调用，所有共用脚本仅保留一份；此入口不会自动授权或自动运行整个流程。

| 能力 | 工具与限制 |
|---|---|
| 工程 | project_options.py 配置增量；mcp_client.py 活动快照与原生接口；compare_snapshots.py 差异；manual_edit_guard.py 三方手改保留检查；compare_native.py 原生规范化比对库 |
| 几何 | surface_tools.py 单层／表面合并；cube_math.py 旋转块几何；prune_hidden_cubes.py 隐块证明候选；wing_surface_utils.py 共享面网格；simplify_mesh_regions.py 需Blender |
| 外观 | material_inventory.py 材质清点；pixel_material.py 保图案去噪；compact_model.py 不改几何UV的PNG量化；bbmodel_tools.py Cube图集重排 |
| 绑定 | check_protected_region.py 保护区域及祖先变换比对；骨架映射与变形方法详见04和案例原文，不宣称任意骨架一键适配 |
| 动作 | motion_math.py 提供FK、四元数插值和关键帧候选数学；完整源转换按source-motion方法适配输入，游戏解码器不随包提供 |
| 核验 | model_audit.py 通用；weapon_audit.py 实体／透明覆盖；creature_audit.py 元数据分组专项；style_audit.py 像素尺度与眼部限制；package_skill.py 清单及ZIP完整性 |

## 新约束检查

`python scripts/manual_edit_guard.py baseline.bbmodel live.bbmodel candidate.bbmodel --report manual-guard.json`

只读检查当前手动修改是否保留：元素增删与属性、骨骼父链、已有动作字段，以及稳定纹理UUID／UV下的逐像素RGBA。不会写回、自动合并或判断覆盖授权。`pass_preservation`仅针对提供的快照，应用前仍需检查实时状态；`fail`表示候选与手工修改存在冲突；`needs_review`表示外部贴图、UV重排或身份／尺寸变化等无法自动确认。涉及同一关键帧数组的改动采用保守冲突单位，需要显式合并核对。

工具不验证连续曲面的整边alpha、像素网格相位、美术质量或任意姿态穿模。历史 `compare_snapshots.py` 只辅助定位差异，不能单凭它的纹理布尔结果证明手绘像素已保留。

`python scripts/style_audit.py model.bbmodel --config project-options.json --report style-report.json`

返回 fail 表示已发现违反；needs_review 表示信息或运行环境不足；pass_numeric 表示支持范围内数值通过，仍需视觉核验。所有支持的像素风格均检查统一密度，高模／低模方向不改变这个规则。检查静态Cube／Mesh局部UV雅可比，可识别镜像UV、UV旋转、inflate和图集尺度。未知纹理、特殊缩放、动画动态面和未确认眼部语义均不冒称通过。
眼部元素通过配置semantics指定，名称仅给候选；对象识别证据、眼片用途、圆柱式搭建及实际画面仍由助手多角度确认。工具不能从一个名字自动证明“这是雕像”。

## 安全使用现有工具

- 隐块工具默认只报告，输出候选必须显式指定，拒绝覆盖源；动画、旋转组、透明遮挡体均有适用限制。
- surface_tools 只处理指定UUID，single-layer要求确认双面材质；合并保留UV和分组条件。不能对未授权眼部运行转换。
- bbmodel_tools compact为Cube专用，重排会重新采样。它不自动满足严格等大像素，必须对候选执行style_audit并看图；失败不交付。纯压缩优先compact_model。
- pixel_material的自动色阶与去噪参数只是候选，禁止全局模糊毁铭文；必须用原图/导引图及局部对比。
- 旋转/法线/阴影在编辑器与游戏导出不同，不能仅靠离线检查声称游戏无缝。

## 验证与打包

### v1.2：明文 YSM 与量化绘制

`python scripts/bbtool.py run ysm source.geo.json --texture skin.png` 清点明文几何；`--root 骨骼名 --exclude 排除骨骼 --output 新文件.json` 提取子树并保留空祖先，拒绝覆盖。`.ysm` 文件在读取前被拒绝并提示 YSMParser。该工具不是完整导入器，无解密功能；原生导入及运行时边界见[YSM 方法](methods/YSM导入与数据保护.md)。

`python scripts/bbtool.py run palette candidate.png --mask faces.png --before baseline.png --roi editable.png --report new-report.json`

只读统计有效面的实际 RGBA 色数/占比、线性亮度、OKLab 明度/色度、固定50度暖轴、亮暗占比、图集四连通同色面积，检查范围外 RGBA 改动。依赖 numpy、Pillow；报告只写新文件。`--before` 与 `--roi` 须成对，单图分析可同时省略。

`faces.png` 是排除 padding 的有效 UV 面二值掩码，`editable.png` 是允许修改区域；黑0/白255、全不透明、无抗锯齿，与纹理同尺寸。工具不会从图集自动猜可见区域。对应 UV 必须一致，重排后先建立对应。范围外检查也包含透明 RGB、alpha 与 padding；失败返回2。测量不含表面积加权，不测UV密度、网格相位或实际屏幕外观；半透明 RGB 不做背景合成，另用原生场景检查透明效果。色表最多展示占比最大的256项，总色数仍完整。

`--dark 0.25 --highlight 0.85` 默认使用 OKLab L 阈值，可按基线调整但比较前后须固定。指标定义、建议幅度和限制见[像素色阶与冷暖约定](methods/像素色阶与冷暖约定.md)。它不自动重绘、不强制量化，也不替代 `style-audit` 或三方手改保护。

`python scripts/test_palette_audit.py` 检查颜色计算、有效区域、透明度与范围保护；`python scripts/ysm/回归检查.py` 检查加密总文件拒绝、坐标、旋转、镜像UV边界、子树和禁止覆盖。

### 原有工具回归与发布

`python scripts/test_tools.py`、`python scripts/test_surfaces.py`、`python scripts/self_check.py`、`python scripts/test_prune_hidden_cubes.py`、`python scripts/test_dragon_tools.py` 保留原有行为验证。
`python scripts/test_unified.py` 检查新配置、像素/眼部审计和纯动作数学。

`python scripts/test_manual_edit_guard.py` 检查手调变换、增删、父链、手绘颜色与alpha、PNG重编码、UV重排及已有动作保留；只读工具的覆盖边界见上文。
`python scripts/package_skill.py verify` 核对发布清单；`archive 新ZIP路径` 创建校验包。安装命令只接受不存在的新目录，不替换当前三包，也不自动改任何模型。

本版实测结果与未实测环境见 [交付验证记录](release.md)。

## v1.3 默认绘制与只读参考

- `bbtool run lighting 自动配光输入.json --output 新配光计划.json`：读取图像高光证据与材质描述，配置共享光源形状、RGB、尺寸、数量及位置。不会复制源贴图或修改BB工程。输入图片路径相对于输入JSON。
- `lighting_field.evaluate(points, normals, plan, visibility=callback, element_uuids=...)`：计算线性RGB整体光照场；无callback时返回 occlusion_evaluated=false。场只是绘制依据，仍须在统一像素网格概括色阶／色簇。
- `bbtool run reference list|verify`：检查匿名模板完整性；`reference preview 02 --output 项目检查区/只读预览.js` 生成内存预览脚本，再通过已确认的BB MCP执行。不要将模板路径交给编辑器写回。
- `bbtool run color-helper --output 项目检查区/颜色状态.js`：生成插件只读检查代码；没有配灯或自动画图API，不读取顶点插件。
- `python scripts/test_default_painting.py`：材料配光、颜色证据排除、点／方向衰减、遮挡边界、局部光限制、模板几何UV与匿名元数据检查。

本版模板尺寸仅教学；重建目标模型时另定比例。脚本输出使用新文件，技能安装与模板维护不冒充模型任务授权。新功能接入六个共享能力及各对象recipe；旧工具参数仍保留，默认绘制路由以 v1.3 为准。
