# 主路线：Minecraft 1.20.1 / Forge 47.x / Java 17

本技能的默认工程适配重点；**不是自动为任意工程安装依赖或替换玩家renderer**。未指定目标仍先独立预览。BB配方保持BB5语义，不因默认版本而改成ModelPart数据。

## 1. 最短决策路径

1. 读取目标工程构建声明，确认1.20.1、Forge47.x、Java17。辅助只读探测：
   ```text
   python scripts/forge_project_probe.py --project <工程目录> --output <不存在的report.json>
   ```
   输出静态声明与路径/行号证据。`forge1201_candidate`只是候选，不是解析依赖或游戏兼容证明；多模块、条件依赖、catalog、runtime mods需要进一步读取。
2. 明确对象：真实玩家、玩家外形Mob、自有普通人形、EpicFight角色、资源包。Voidboss属于玩家外形Mob，不是通用玩家动画框架。
3. 读取现有pose owner：库/Mixin/renderer/controller，不增加第二套时钟与重复注入。优先使用工程既有架构。
4. 真实玩家没有owner：先提供小范围接入提案，再经批准添加依赖/hook。不是在RenderPlayerEvent.Pre塞角度，更不是取消Pre自己画全套玩家。
5. 先上半身一个原创粗动作，保留vanilla下半身、头部策略和装备逻辑；再扩展状态、网络、第一人称。

## 2. Forge1.20.1 的库身份

|路线|对应身份|结论|
|---|---|---|
|KosmX minecraftPlayerAnimator|`dev.kosmx.playerAnim.*`，Modrinth `playeranimator`|实际有Forge1.20/1.20.1发行：`1.0.2-rc1+1.20-forge`，JAR `player-animation-lib-forge-1.0.2-rc1+1.20.jar`；依赖坐标/仓库需对照锁定发行源码与目标构建|
|现代 PlayerAnimationLibrary|`com.zigythebird.*`，Modrinth `player-animation-library`|学习快照1.2.8/MC26.3；不能当成上述KosmX库，不能混用包名、事件、JSON或第一人称接口|
|MoreRotation学习快照|1.1.0/MC26.2，PAL1.2.6+mc.26.2|没有由此证明Forge1.20.1可用，不能安装来“补肘膝”|
|EpicFight1.20.1|独立armature与animator|已有系统就遵循系统，不把vanilla六部件播放器叠在它上面|

官方证据：[KosmX项目](https://github.com/KosmX/minecraftPlayerAnimator)、[Modrinth版本API（Forge+1.20.1）](https://api.modrinth.com/v2/project/playeranimator/version?game_versions=%5B%221.20.1%22%5D&loaders=%5B%22forge%22%5D)。官方Maven POM坐标为`dev.kosmx.player-anim:player-animation-lib-forge:1.0.2-rc1+1.20`。本轮只读核验官方sources.jar（97451bytes，SHA1 `a74454fce9e10704b335862781a94e73266becee`）及官方.sha1；AnimationJson/KeyframeAnimationPlayer/PlayerAnimationFactory与以下固定commit换行规范化后匹配。但Maven与Modrinth同名二进制大小/hash不同，未执行两种JAR交叉行为验证，不能把来源匹配当实际客户端兼容认证。

精确API、layer资源路径、第一人称过滤与库无内建技能网络见 [KosmX专用契约](kosmx1201.md)。

### 旧 emote JSON 与新版 PAL JSON 不同

[2023源码候选 AnimationJson.java](https://github.com/KosmX/minecraftPlayerAnimator/blob/b9f6beb0c5d01521a073be97bc523cb0cfed19e3/coreLib/src/main/java/dev/kosmx/playerAnim/core/data/gson/AnimationJson.java)：`version:3` + `emote.moves`，不是现代PAL `animations`字典。

- tick是ticks，不是秒；度数默认开启，但最终旋转为弧度。
- rightArm/leftArm/rightLeg/leftLeg是camelCase；`torso`是ModelPart body，`body`是整体PoseStack根变换。
- emote部件xyz为绝对ModelPart pivot；整体body平移为blocks。不能把BB本地position偏移写进去，也不能对所有位置统一/16。
- loader `fullyEnableParts()`导致某部件任意轴写入后整部件所有轴均启用；“只写pitch就透明保留其余轴”的现代mask假设不成立。必须检查默认pivot/rotation与部位enabled语义。
- `returnTick`直接进入returnToTick；循环end包含，周期`end-return+1`。不能照搬浮点秒模板端点语义。
- 本技能没有BB→该格式自动导出器。适配时先创建**专用ModelPart空间动作**并对发行loader往返验证，不伪造万能转换。

## 3. 真实玩家渲染顺序

实际顺序：PlayerRenderer设visibility/ArmPose→RenderPlayerEvent.Pre→LivingEntityRenderer prepareMobModel/setupAnim→身体绘制→layers→Post。

所以：Pre改骨骼会被setupAnim覆盖；Post已经晚于身体和装备绘制。Pre取消也会取消Post，不要将Post当必达的finally。

采用精确库版本已有hook，或已核验的setupAnim最终pose阶段注入。不同Mixin同时写同一件模型要明确顺序与owner；无法确认时先报告冲突，不盲叠加。不得未经许可取消renderer或替换全部渲染。

## 4. 基础pose、混合与复位

### 自有PlayerModel实体

可掌握整个setupAnim时：完整恢复baked pivot/rotation/scale→生成vanilla基础pose（如果需要）→确定被动作替代的部分→应用自有姿势→附件。不要把移动曲线vanilla叠一次、动作叠一次；需要保留部分时mask定义清楚。

### 共享真实玩家模型

模型被多个玩家复用。基于**本帧vanilla输出**融合动作；没有动作就保持本帧vanilla，不重置成T-pose。缓存按UUID与世界/连接生命周期隔离，不能在共享PlayerModel存“当前玩家”的持久姿势。

`resetPose`恢复pivot/rotation并把scale设1；它不恢复visible/skipDraw，`copyFrom`也不复制可见性。动作不能setAllVisible(true)覆盖皮肤层设置、旁观者或隐身策略。

- override：基础pose与目标pose按weight混合；position线性，rotation明确shortest-arc quaternion NLERP/SLERP，不能把Euler相加当override。
- additive：另定义局部增量及乘法顺序；不混称override。已有库按其实际混合算法，不擅自替换。
- mask：上身/下身/头/根等角色与**库实际支持的部位/轴能力**对应。先确认旧emote是否整部件启用。
- 武器使用、盾、望远镜、crouch/riding/swim/fallFlying/sleep/death：写冲突策略（让位、拒绝、限制mask或平滑退回），不把它们视作都能叠加的独立动作。

## 5. 肩与髋的空间校准

vanilla head/body/arms/legs是root的兄弟，不是示例BB的parent-child树。wide肩x±5,y2；slim baked肩y2.5，vanilla某setup分支仍改为y2；leg约x±1.9,y12。示例BB肩±4、髋±2且torso在髋，不能只做deg→rad。

先选baked肩还是本帧vanilla肩，明确torso绕哪一个pivot转，避免vanilla攻击肩已经绕腰后又转一次。ModelPart渲染使用Rz·Ry·Rx、弧度、position/16。

原创数学内核：[HumanoidPoseMath.java](../assets/forge1201-src/HumanoidPoseMath.java)，纯Java17无MC/JOML依赖，输入全部已校准的ModelPart局部单位/弧度：

```text
pShoulder = hipPivot + torsoTranslation + Rtorso * (bakedShoulder - hipPivot)
QArm = QTorso * QLocalArm
```

`transformShoulder`返回RigidPose；`Quat.fromEulerZYX(x,y,z)`、`multiply(right)`（right先作用）、`blendRotation`（shortest-arc NLERP）、`blendOverride`均严格验证finite/权重/退化quat。

此内核不负责renderer、BB retarget或Quaternion→ModelPart Euler适配。写回时按目标JOML/API核实EulerZYX，单测还原矩阵，不仅比较Euler数值；如果目标树本身已经继承torso，禁止二次应用。

## 6. 外衣、装备与第一人称

- 最终body/arms/legs/head后再复制hat/jacket/sleeves/pants；后置hook若发生在PlayerModel原copyFrom之后，必须重新同步外衣。
- vanilla HumanoidArmorLayer先从parent复制再走Forge自定义armor hook。标准盔甲能跟随不等于自定义盔甲全部兼容。
- ItemInHandLayer从HumanoidArm与主副手挑选部件；左惯用手mainhand在左臂。slim translateToHand还有临时±0.5握点校正。不要自行重画武器丢掉此路径。
- cape/elytra/头部附件等各有layer，不用“全部copy body”解决。
- 第一人称renderHand另运行setupAnim（参数全0，attackTime0/crouch false），之后强制arm/sleeve.xRot=0；第三人称pose通过不等于第一人称通过。
- 默认第一人称保留vanilla。若需专用表现，先核验库版本真实第一人称选项或Forge独立手臂/物品hook，分别验证手臂与手持物，不拿第三人称画面冒充。

## 7. 时间与网络

见[服务端状态契约](authoritative-state.md)。服务端决定start、release、cancel、伤害和移动；客户端用权威start tick+同步时间估算+partial tick采样。UUID、dimension、cast serial、revision避免旧包重启与实体ID复用。

纯客户端播放只可承诺本地视觉；有广播包但没有start/seek/replay也不能承诺中途追踪正确进度。现有Voidboss保留它的时序，不自动将改进方案侵入工程。

## 8. 接入验收

最低：A有动作B无动作交替渲染；wide/slim；左右惯用手与主副手；衣物开关、旁观者、隐身；标准/自定义盔甲；握点；冲突状态；资源重载与世界切换；第三/第一人称分开；取消/重复包/中途追踪与多人延迟。

先输出构建结果，再按minecraft-mcp-helper确认已核实实例与独立AI客户端做游戏检查。不自动控制人类玩家。当前交付是探测工具、数学内核和源码证据指南，**未编译Forge动作接入、未游戏验收**。
