# 学习资料：研究摘要与来源

本技能基于已有 minecraft-mcp-helper 的安全观察方式、voidboss-phase-one 的权威时序/姿势复位方法，结合动作目录六份 ZIP 的静态源码研究。未执行 ZIP 工程，未修改原资料。本机资料不是通用动画文件库。

|资料|提炼内容|关键边界|
|---|---|---|
|PlayerAnimationLibrary|资源加载、动作层、mask、淡入淡出、时间/轴单位|本快照 1.2.8/MC26.3；loader 不是 `.bbmodel` importer|
|MoreRotation|bend三轴扩展、sidecar与播放指令|本快照 1.1.0/MC26.2/PAL1.2.6+mc.26.2；私有 Mixin ABI 与 PAL root 已不同|
|EpicFight 1.20.1|joint/bind、攻击阶段、事件分端|20骨不是六部件；nlerp不是Euler/slerp；美术资产保留所有权利|
|FA Player v1.1|运动相位、权重滤波、同帧防重入、衣物跟随|CEM逐渲染表达式；需要EMF+ETF；不是固定clip|
|EMF master|模型/部件映射、表达式与资源加载|快照3.3.11/ETF7.2.2；纯客户端视觉不新增服务端技能|
|playercontrolpp|输入录制与回放边界、停止清理|`.pcr`为压缩NBT，位置为世界blocks；不是骨骼动作|

## Forge 1.20.1 深化研究

主路线见 [Forge适配](forge1201.md) 与 [权威状态](authoritative-state.md)。真实可发布的KosmX `playeranimator`（`dev.kosmx`）与现代PAL（`com.zigythebird`）不同；已核验官方Maven1.0.2-rc1+1.20的POM与source jar，不宣称两渠道二进制等价或已安装。

- 本地MC/Forge渲染顺序：Pre不是最终pose入口；setupAnim以后且draw以前融合，外衣/盔甲/握点/第一人称分开验收。
- Voidboss实际Mob工程：原子SkillFrame和服务器窗口值得复用，但缺cast serial，取消会清frame跳pose，没有Armor/ItemInHand层。
- 学习资料GoeticLegacy：revision/serial/UUID/dimension/StartTracking快照可作对照；发送时年龄没有补传输时间，pending actor也需验证。只静态研究，不打包其All Rights Reserved素材。
- 新增只读工程探测CLI与纯Java17肩点/ZYX/shortest-arc NLERP数学内核；不是Forge renderer或万能格式导出器。

## 必须保留的契约（下列PAL条目仅现代学习快照）

- PAL JSON时间秒×20→内部ticks，rotation/bend度→弧度，position模型单位渲染/16；ModelPart Y桥取负，body和旧emote还有特殊变换。不能仅替换字段名。
- PAL资源 ID 来自 animations 字典键；层 priority 小到大覆盖，同priority先加者更优先。默认未修改轴保留下层，不等于默认加法混合。
- MoreRotation payload只发entityID/animationID/stop/controllerID，未发服务器起始tick/进度/速度；不能保证晚加入补播或严格锁步。
- EpicFight真实树的 Knee/Leg、Elbow/Hand 是兄弟，不应按名字猜成串联。视觉刀光元数据不等于真实攻击窗口。
- FA/EMF 静态rotate为度，动态rx为弧度；frame_time秒与age/time tick语义不同；列表求值顺序与跨帧变量都影响结果。
- FA引用 player_face.jpm，但本ZIP不含它：需检查目标资源堆栈与回退，既不能宣称自足，也不能因此认定整个包必然失败。

## 许可

EpicFight `LICENSE-ASSETS` 将包含动画/模型的assets标为All rights reserved；使用、修改、分发等需书面许可。FA条款限制Bedrock移植、未改资产收录和付费用途等，且官方页面条款优先。**本技能只提炼方法，自写动作数值、模型和工具，不把这些资料资产打包成模板。** 本地研究提取副本不加入技能发行包。直接复用时须重新核实当前许可；本技能不授予第三方资产许可。

## 本机完整证据（不随发行包携带）

- [PAL / MoreRotation / playercontrolpp报告](<C:/Users/33140/Documents/deepseek-harness/default-workspace/humanoid-animation-research/reports/player-libraries.md>)：版本树、API、格式例子与50个源码证据条目。
- [EpicFight / FA / EMF报告](<C:/Users/33140/Documents/deepseek-harness/default-workspace/humanoid-animation-research/reports/combat-resourcepacks.md>)：原ZIP路径和源行号、单位、插值、事件、资源依赖及许可。

- [Forge1.20.1玩家库发布源证据](<C:/Users/33140/Documents/deepseek-harness/default-workspace/humanoid-animation-research/reports/forge1201-player-integration.md>)：官方Maven/source jar、真实API、第一人称与旧emote语义。
- [Voidboss/Goetic权威时序与分层](<C:/Users/33140/Documents/deepseek-harness/default-workspace/humanoid-animation-research/reports/forge1201-timing-layers.md>)：阶段窗口、取消、装备、late join、风险与验收。
- [本地玩家渲染管线审阅](<C:/Users/33140/Documents/deepseek-harness/default-workspace/humanoid-animation-research/reports/forge1201-render-pipeline.md>)：Pre/setupAnim/layers/Post、wide/slim、reset与第一人称。

以上仅静态研究；未证明档案二进制组合可运行。换机器时无需这些本机路径也能使用技能；需要深层接口依据时重新读取目标工程与其版本源码，不凭本机报告猜另一版本API。
