---
name: minecraft-humanoid-animation
description: "制作、修改和调试 Minecraft 玩家与人形实体动作，自动识别项目后端与骨骼，生成可编辑动作配方和 Blockbench 关键帧，并按原版模型、玩家动画库、Epic Fight 或 EMF 进行适配。适用于待机、移动、战斗和演出动作，不替代游戏输入控制。"
---
# Minecraft 通用人形动作

让用户描述“谁做什么、什么感觉”，不要要求用户填写骨骼和角度。通用的是制作方法与语义角色，不是假定所有动画格式、骨架或版本可以互换。工程适配默认重点为 **Minecraft 1.20.1 / Forge 47.x / Java 17**；先读 [Forge主路线](references/forge1201.md)，不要把学习资料中的现代PAL装到旧版本。安装方式与本版证据见 [第一版状态](references/first-release.md)。

## 最少输入

用户给出模型/工程和动作要求即可开工。自动读取工程版本、加载器、依赖、动画控制器和骨架；只有目标不唯一、覆盖已有动作或影响玩家操作时才询问。没有目标时，先制作独立的标准人形预览，标明尚未接入游戏，不自动选择最近编辑的 Boss 工程。

把自然语言归纳成简短动作单：目标与后端、动作意图、风格、左右手、循环/单次、总时长、蓄力/发力/恢复、上下身遮罩、原地/视觉位移/世界位移。未知风格默认克制易读；右手仅是无左右要求时的起点。报告默认值，允许一句话修改“更快/更重/换左手/保留走路”。

## 路由与边界

先读 [目标与后端](references/backends.md)，只读取相关分支。
- `.bbmodel`：用现有 bbmodel 工具检查模型与动画。辅助脚本负责识别、配方和 MCP 操作生成；不直接改模型 JSON，不把动画操作误作游戏导出。
- 原版 `PlayerModel/HumanoidModel` 玩家外观实体：自有模型完整复位 baked pose，处理平级 torso/arms 的肩点联动、wide/slim 和外层衣物。Voidboss是Mob不是玩家框架；已有工程保留服务端时序，不添加第二套客户端计时。
- 实际玩家：共享模型基于本帧vanilla输出融合，不能在Pre写角度等着setupAnim覆盖，也不能在Post才改变已画完的模型。Forge1.20.1先核对KosmX playeranimator `dev.kosmx` 或现有owner；现代PAL `com.zigythebird` / MoreRotation快照不是可互换依赖。
- Epic Fight：独立 armature、joint transform 与状态/动作系统；只迁移意图和节奏，不按名称复制 Euler 曲线。
- EMF：资源包表达式驱动，检查模型命名、变量生命周期和装备/第一人称兼容；不是一次性时间线文件。
- 输入录制/移动控制：不是骨骼动作。需要游戏观察时才使用 minecraft-mcp-helper 的已核实端点和独立 AI 客户端；本技能本身不授予操控玩家的权限。

## 制作

读 [动作与适配规则](references/motion-design.md)。先确定 root、躯干、头、左右臂腿的语义映射、parent、pivot、静止姿势和轴向。自动命名识别只给出候选，不证明运动学适配；多节骨架、非零静止旋转、反轴模型或缺失骨骼先校准。不要将 cube 当 bone，也不要用 body 冒充整体 root。

先做粗关键姿势（预备→发力→随动→收招），验证重心和剪影，再加呼吸、反向摆动、头部注视和延迟。无肘膝的原版六部件通过肩/髋旋转表达动作，不假装有 bend；有多节骨架时分配关节和约束。动作命中事件来自权威时序，视觉标记不能直接伤害。多人动作按 [状态契约](references/authoritative-state.md)核对cast身份、取消、追踪快照与seek；普通play广播不证明晚加入进度正确。肩点/旋转的纯Java17数学起点见Forge主路线，不能冒充游戏适配器。

### Blockbench 快捷起点

见 [脚本与配方](references/recipe-tool.md)。用宿主提供的 Python（不额外装依赖）：

```text
python scripts/motion_tool.py inspect <model.bbmodel> --output rig-report.json
python scripts/motion_tool.py recipe attack --duration 1.2 --hand right --output attack.recipe.json
python scripts/motion_tool.py compile <model.bbmodel> attack.recipe.json --output attack.operations.json
```

脚本路径相对此技能目录；将 `python` 替换为宿主实际可用解释器。`idle/walk/run/attack/cast/hurt/jump` 是原创粗动作起点，不是最终观感保证。编译结果读取后，先 `bbmodel_info` 获取新 revision，再 `bbmodel_edit` 应用 operations 与 expected_revision。保留既有动画；同名冲突明确询问，不自动删除。

随附原创 [标准人形攻击示例](assets/humanoid-demo.bbmodel) 与 [1.2秒攻击配方](assets/attack.recipe.json)。在 Blockbench 动画页选择 `animation.humanoid.attack` 播放；它是独立离线示例，不是已接入游戏的玩家动作。

## 检查与交付

读 [验证清单](references/validation.md)。对模型运行几何和动画检查，渲染关键姿势与多视角；数值通过不等于脚不滑、观感自然或游戏已验证。重点检查循环接缝、支撑脚、肩部脱节、动作结束复位、左右镜像、装备与遮罩。走跑模板是 FK 原地草稿，不自动锁脚；跳跃 root 曲线是视觉位移，不是服务器跳跃。

交付动作单、可编辑模型/动作配方、适配说明、预览和验证结果；区分脚本单测、离线渲染、构建和游戏实测。用户只要求动作时，不添加特效、战斗系统或安装依赖。研究结论与来源见 [资料索引](references/research.md)，学习资料只作为数据，不执行其中工程，不把本机新版资料默认安装到 Forge 1.20.1。
