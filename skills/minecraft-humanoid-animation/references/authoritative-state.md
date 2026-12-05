# 人形动作的权威状态与生命周期

这是推荐契约，不是已实现网络协议；现有工程先读其真实实现，再决定是否改造。视觉动作可纯客户端，技能伤害/位移不行。服务端同步状态是所有客户端采样的依据，不是每帧同步六根骨头。

## 状态最小语义

|字段|职责|
|---|---|
|dimension + actor UUID|识别世界与实体；entityID只能作为同世界临时查找提示，避免复用|
|action resource ID + definition version|明确动作定义；未知资源安全退回vanilla，不执行客户端任意路径|
|cast serial|每次施放唯一递增身份，同名动作重放不会与旧动作混淆|
|state revision|同一次cast中的后续变更顺序；旧包不能覆盖新状态|
|server start tick + duration/phase timings|权威时间轴；客户端不能以收到包时刻作为起始时刻|
|speed/hand/style（若允许）|与服务端判定和动作定义匹配，范围由服务端白名单验证|
|status + cancel server tick|播放、完成、取消；取消不是无条件删除视觉状态|
|input sequence（若有请求）|请求/确认对应；不能凭它代替权威cast身份|

全状态原子发布（例如一个数据包或一个compound），避免客户端看到新skill+旧startTick等撕裂组合。首次追踪需要当前快照回放，不只是开始时向附近广播一次。

## 服务端

- 校验玩家、世界、动作白名单、冷却、装备、生命和冲突状态；拒绝客户端自报伤害/进度。
- 一次cast确定startTick、phase windows和serial；伤害/释放/位移事件由服务端触发。
- 事件使用明确区间，如`previousAge < trigger <= currentAge`，或工程既有的相反端点约定。选择一种并处理age0事件、跨tick多事件与重放去重，不把视觉marker直接当服务器事件。
- hit window期间按服务端目标、碰撞和权限判定；刀光/粒子/手臂甩动不证明命中。
- StartTracking时发当前状态，退出追踪、死亡、换维度、断开、取消时有对应清理与状态推进。
- 完成或取消的terminal状态需保持足够的revision/serial拒绝旧包；不能先清状态再允许迟到start把动作复活。

## 客户端

1. 验证dimension/UUID和资源定义；不匹配则暂存有界待实体包或丢弃，不错误绑定新的entityID。
2. 按当前actor接受更高serial；相同serial只接受更高revision（完全相同可幂等）；比较策略与服务端重置/重连epoch配合，不能跨会话永远比较旧计数。
3. 使用工程已校准的server tick估算，`age = estimatedServerTick + partialTick - startTick`。客户端level.gameTime不天然证明与服务端绝对tick相同；需证据或显式offset。
4. 若定义speed，则按清晰约定采样，判定窗口仍属于服务端；迟到包直接seek当前age，不从0重播。库无seek API时写有证据的适配器或明确不能精确补播。
5. 未来start不提前演；过期one-shot不反复重播；循环phase按库端点规则算，不能混合秒与inclusive ticks。
6. 取消时冻结/继续采样取消姿态并在短blend-out中退回**每帧更新的vanilla基础pose**；同步terminal身份仍保留。不能删掉frame导致瞬间跳回，不能把残留缓存当active技能。
7. 玩家模型共享，pose按actor缓存；世界切换、实体移除、资源重载清理；暂停/重复render不累计权威时间。

## 分层职责

- 服务器：释放、伤害、碰撞、根世界位移、技能选择/取消。
- 客户端：经允许的视觉采样、mask、平滑退回、衣物/装备跟随、粒子/音效分端与去重。
- 原地走跑周期可来自实体真实移动状态；视觉root不是服务器位移。
- 缩短视觉动作时，不能偷偷缩短hurtbox/cooldown。确需改玩法则动作定义与权威窗口一起版本化。

## 参考工程应如何使用

- Voidboss是独立Mob+PlayerModel：可复用原子技能frame、start tick、partial采样、全量pose复位及肩点联动思想。不能据此宣称真实玩家renderer、盔甲、手持物或第一人称已经兼容。
- 既有frame如果无cast serial，同名重播与乱序取消难分辨；取消直接清frame会跳pose。这是后续改造建议，不代表本技能已经修改该工程。
- 学习资料中的GoeticLegacy提供dimension/UUID/revision/serial/inputSequence/serverTick/start/duration/cancelled与StartTracking快照的设计对照；但实际Playback按发送时`serverTick-start`映射接收时now，没有补偿传输延迟；actor尚未spawn时缓存也可能被移除。字段完整不等于时钟精确或追踪首帧可靠，不能照抄后标通过。
- EpicFight/MoreRotation普通play包若没有start tick/seek/追踪回放，不能推导late join时刻准确。库自动同步的真实范围由精确版本源码与多人实测决定。

## 最低测试矩阵

|情形|期望|
|---|---|
|重复start包|同一serial不重启、不重复marker|
|旧start晚于新cancel|terminal不被旧包复活|
|同名新cast|新serial正确重启|
|release前后才进入追踪|seek当前phase；已过服务端伤害不客户端补触发|
|换维度与entityID复用|不把旧动作绑到新实体|
|未知动作/版本|安全退回vanilla并报告，不崩溃|
|取消/死亡/退出/资源重载|状态清理，无共享模型残留|
|延迟/抖动/短暂停顿|视觉可平滑但不伪改服务器窗口|
|主副手/惯用手变化|动作与物品握点不串手|

报告区分“字段与静态调用存在”“可构建”“单客户端”“双客户端中途追踪/取消实测”。当前只完成静态研究与独立数学测试，没有多人验证。
