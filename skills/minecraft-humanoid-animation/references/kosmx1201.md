# KosmX PlayerAnimator Forge1.20.1 专用契约

先读[Forge主路线](forge1201.md)。以下以官方Maven `dev.kosmx.player-anim:player-animation-lib-forge:1.0.2-rc1+1.20` 的sources.jar和固定commit `b9f6beb0c5d01521a073be97bc523cb0cfed19e3` 为证据。未解析目标工程依赖，未编译以下库调用示例，未游戏实测。所有Java库包以`dev.kosmx.playerAnim`开头，不是现代PAL。

## 候选依赖（先批准，未执行）

```groovy
repositories { maven { url = 'https://maven.kosmx.dev/' } }
dependencies {
    implementation fg.deobf('dev.kosmx.player-anim:player-animation-lib-forge:1.0.2-rc1+1.20')
}
```

MC1.20.1/Forge47.x/Java17；必须核对ForgeGradle/refmap实际生成路径，不机械复制其他项目配置。不要shaded多份库。bend可选依赖未在本技能核验，不使用新MoreRotation替代。

## 客户端层生命周期

真实API：
- `PlayerAnimationFactory.ANIMATION_DATA_FACTORY.registerFactory(@Nullable ResourceLocation id, int priority, @NotNull PlayerAnimationFactory factory)`；factory `@Nullable IAnimation invoke(@NotNull AbstractClientPlayer player)`。
- `PlayerAnimationAccess.getPlayerAssociatedData(player).get(id)`返回可空IAnimation；associated data仅存储，不自动add layer。factory登记的层由其机制加入。
- `PlayerAnimationRegistry.getAnimation(ResourceLocation)`返回可空KeyframeAnimation。
- `new KeyframeAnimationPlayer(animation)` / `(animation, int t)` / `(animation, int t, boolean mutable)`，t为起始tick。
- `ModifierLayer<T>.setAnimation(@Nullable T animation)`；`replaceAnimationWithFade(AbstractFadeModifier, @Nullable T newAnimation[, boolean fadeFromNothing])`。
- `AbstractFadeModifier.standardFadeIn(int length, Ease ease)`，length ticks且必须正数。

仅物理客户端初始化、早于玩家构造，每玩家创建独立`new ModifierLayer<IAnimation>()`。客户端包处理切主线程后，重新取当前玩家关联层与registry资源；不要在ServerPlayer上调用，不保留旧世界玩家对象。

priority从小到大，高值后覆盖；同priority先加入者后采样，避免重复priority。1000不是“全模组永远最高”。

### 资源

旧emote建议路径`assets/<namespace>/player_animation/<file>.json`（单数），ID是namespace+内容name，不是文件名。强制version3。现代`player_animations`目录和controller/triggerAnimation接口不适用。

旧emote只写一个轴也会fullyEnableParts启用整个部件；精确透明轴mask需在独立mutableCopy构建的数据中明确disable轴，再build，或用mutable player copy设置状态。禁止修改registry共享immutable资产。未写腿才可靠让腿走下层。

fade是Vec3欧拉/位置分量混合，不是本技能数学内核的四元数NLERP；不要擅改库算法。跨±π、fade长度、modifier顺序都需验证。取消可fade到null（下层/vanilla），不是继续active伤害。

## 第一人称

`FirstPersonMode`：NONE、VANILLA、THIRD_PERSON_MODEL、DISABLED；默认NONE。

THIRD_PERSON_MODEL及`FirstPersonConfiguration`只配置showRightArm/showLeftArm/showRightItem/showLeftItem，默认arms=false/items=true。链式setter由Lombok生成，未在本技能编译验证。

此pass取消原版renderHandsWithItems，重走玩家pass，但只保留PlayerItemInHandLayer，过滤盔甲/披风/其他layers。没有showArmor开关；不能承诺第三人称盔甲会在第一人称出现。VANILLA源码自身警告不稳定；默认策略仍是保留原版第一人称，另提专门适配。

## 网络与seek

此发行没有已注册的Forge技能播放广播通道。NetworkHelper/AnimationBinary/NBSPacket是数据工具，不是动作同步。mods.toml BOTH不证明自动同步。

项目自建经批准的SimpleChannel/状态协议，见[权威契约](authoritative-state.md)。StartTracking快照按已校准server时钟求elapsed，再用起始tick构造器；过期one-shot先拒绝。构造器即使起点>=stop也先isRunning=true，到下tick才stop；循环构造器取模但不设置isLoopStarted，跨界插值需额外验证。这不是持续锁步承诺。

## 仍然拒绝“BB万能导出”

BB5 parent-chain、Yup、pivot和rotation不能改字段名变成旧emote。后者six parts平级、absolute pivot、torso/body区别、全身body block单位。先专用ModelPart空间作者资产+单轴标定；肩点跟随需要绝对pivot及复合旋转或专用IAnimation，不能Euler相加。

## 固定官方源码

- [Factory/关联数据](https://github.com/KosmX/minecraftPlayerAnimator/blob/b9f6beb0c5d01521a073be97bc523cb0cfed19e3/minecraft/common/src/main/java/dev/kosmx/playerAnim/minecraftApi/PlayerAnimationFactory.java)
- [KeyframeAnimationPlayer/起点与采样](https://github.com/KosmX/minecraftPlayerAnimator/blob/b9f6beb0c5d01521a073be97bc523cb0cfed19e3/coreLib/src/main/java/dev/kosmx/playerAnim/api/layered/KeyframeAnimationPlayer.java)
- [ModifierLayer/fade](https://github.com/KosmX/minecraftPlayerAnimator/blob/b9f6beb0c5d01521a073be97bc523cb0cfed19e3/coreLib/src/main/java/dev/kosmx/playerAnim/api/layered/ModifierLayer.java)
- [PlayerModelMixin/衣物同步前应用](https://github.com/KosmX/minecraftPlayerAnimator/blob/b9f6beb0c5d01521a073be97bc523cb0cfed19e3/minecraft/common/src/main/java/dev/kosmx/playerAnim/mixin/PlayerModelMixin.java)
- [第一人称layer过滤](https://github.com/KosmX/minecraftPlayerAnimator/blob/b9f6beb0c5d01521a073be97bc523cb0cfed19e3/minecraft/common/src/main/java/dev/kosmx/playerAnim/mixin/firstPerson/LivingEntityRendererMixin.java)

后端API仍以目标工程实际artifact为最终依据。源码审阅不是已安装或运行证明。
