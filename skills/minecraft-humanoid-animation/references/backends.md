# 目标选择与后端适配

## 先调查，不猜版本

读取构建配置、依赖锁定/版本目录、加载器元数据、renderer/model 注册和动画控制器；找出目标是实际玩家、玩家外形实体、普通人形实体还是资源包。多个工程时由用户选择，不默认修改 Voidboss。没有工程先做独立 `.bbmodel` 粗动作。

本版可执行工具只生成 Blockbench 5 语义配方与 MCP 操作。下面的其他分支是工程适配指南，不是已实现导出器。不存在“给一个 JSON 就自动兼容所有 MC 动作”的保证。

## Blockbench / 普通人形实体

`bbmodel_info`→outline/animations→角色映射→粗动作→关键姿势验证→目标引擎控制器。旧 4.x 和 5.x 的 group 存储不同；只有 MCP 编译操作统一，模型文件本身不强行升级。java_block 不应作人形动画工程；确认格式允许 bone 动画。

GeckoLib / Bedrock 分支先读项目已有动画/控制器接口与命名。确认模型父子结构、动画局部轴、loop、transition 与播放状态，检查 root 与皮肤/道具绑定。现有工具没有配方直出 GeckoLib/Bedrock animation JSON 的实现；通过正确版本 Blockbench codec 或经核实的工程适配器导出，再实际构建测试。geometry 导出不包含动画控制器。

## 原版 PlayerModel / HumanoidModel

Forge1.20.1优先读 [主路线与实际渲染顺序](forge1201.md)，多人状态见 [权威状态](authoritative-state.md)。Pre/Post不是最终骨骼入口。

适用于使用原版部件的玩家外观实体，也适用于已拥有自定义 renderer 的项目；不自动替换真实玩家 renderer。

- 自有模型evaluate/setup可从baked pose复位pivot/rotation/scale；真实玩家后置融合基于本帧vanilla结果，无动作必须保留vanilla。resetPose不恢复visibility，不能setAllVisible覆盖皮肤开关。防止vanilla动作与自定义动作双叠加。
- body 与 arms 常为平级：在 torso pivot 周围旋转原始肩点，torso quaternion × localArm quaternion；不是仅把 torso Euler 加到 arm Euler。根据实际旋转顺序与库方法验证。
- wide/slim 各自保留 baked shoulder；hat、jacket、sleeves、pants 在最终基础部件姿势后 copyFrom。盔甲 renderer 和手持物 layer 另验收。
- 源坐标与 `ModelPart` 角度一般是弧度；不得原样塞入配方的度数。模型空间与世界空间也不混用。
- 单一服务端技能时序：渲染使用同步的 skill frame/cast age + partial tick；释放/伤害权威在服务器。动作强度或缩时提案不得偷偷变更技能判定。

已有 voidboss-phase-one 工程继续按其工程规范；复用的是时序、完整复位与肩点联动思想，不复制 Boss 专属技能内容到其他项目。

## Player Animation Library / MoreRotation

**Forge1.20.1：KosmX minecraftPlayerAnimator (`dev.kosmx.playerAnim.*`) 与现代PAL (`com.zigythebird.*`) 是不同契约。** 已核实发行 `1.0.2-rc1+1.20-forge`；其旧emote loader有整部件fullyEnableParts、绝对pivot与全身body语义，不能按现代PAL透明轴直接转BB。具体见 [Forge指南](forge1201.md)。

先核对该项目具体版本 API，再确认资源读取、动画播放器、layer/mask/fade、第一人称和网络同步实现。学习目录的 main/master 不是稳定版本契约：本次 PAL 根配置 1.2.8 / MC 26.3，MoreRotation 根配置 1.1.0 / MC 26.2、PAL 1.2.6+mc.26.2，不能直接配套，更不能默认安装到 Forge 1.20.1。

原始关键帧结构及转换与 BB 工程不等价。读取 loader 的 format/version、默认 pose、time unit、轴/角度符号、rotation 与 bend 规则；与真实版本的最小动画样例对照。MoreRotation 的三轴 bend/排序依赖 loader/controller Mixin 私有结构，不能说它是通用 quaternion importer；以该版本源码为准。

客户端调用 play 只证明本机调用；多人还需确认发送、接收、服务端转发、追踪对象、取消和重播生命周期。不得依赖不存在于当前依赖版本的方法。

## Epic Fight

它是 joint armature + bind/local transforms + animation state 系统，不是 vanilla 六件模型。识别 joints 层级、逆绑定变换、root coordinate transform，以及同一姿势在 armature 与可视模型之间的约定。资料中的 matrix 轨道需转置，root 绕 X -90°，并结合逆绑定局部矩阵；不能只用骨骼名称匹配复制三轴角。

此资料版本 JointTransform 对平移/缩放线性插值，旋转使用 shortest-arc normalized quaternion lerp，而非直接 Euler 插值，也不是 slerp。遵守实际 runtime；普通配方迁移先重建相同关键姿态和节奏，再定义状态优先级、事件、移动与 root 的归属，验证游戏相同观察结果。

## EMF / FA Player 资源包

CEM `.jem/.jpm` 的表达式每渲染帧求值，不是 timeline。确认 target model identifier、部件路径、变量、单位、渲染重复次数、暂停和状态切换。FA 样例使用 frame_counter 防同帧累计、frame_time 积分和 head_pitch 度转弧度等规则；复杂动作需要状态机与局部 pose blend，不能把关键帧时间直接替换 frame counter。

打包时验证被 include 的 JPM、overlay 与实际 MC pack format；FA 包引用的 player_face.jpm 本档案中缺失，需依赖或回退，不能宣称包独立可用。实际 MC/EMF 版本、皮肤、第一人称与模组装备兼容必须实测。

## playercontrolpp / MCP 输入

录制键鼠、世界位置和输入控制不是骨骼动画。可作为动作在游戏中的观察/回归工具，但不替代 limb pose、关节层级或动画数据。MCP 控制遵守 minecraft-mcp-helper：核实端点与进程/实例，优先独立 AI 身份客户端，避免操控人类玩家；FakePlayer 不保证真实相机、路径或客户端画面。
