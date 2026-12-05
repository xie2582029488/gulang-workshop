# v2 Forge1.20.1 深化版：状态与使用

## 开箱使用

将发行ZIP中的 `minecraft-humanoid-animation` 目录放入宿主扫描的skills目录。若与本机参考技能使用同一位置，目标为 `C:\Users\AAA\Doubao\skills\minecraft-humanoid-animation`。不要覆盖同名目录；已有版本先比较。宿主重新扫描/新会话后确认技能出现在列表，再调用：

> 用 $minecraft-humanoid-animation 给这个模型做一个1.2秒右手攻击，蓄力明显、收招干净。

也可以说“换左手”“更快一点”“上半身施法，下半身继续走路”。代理把要求转成配方与后端适配；用户不用填写骨骼角度。没有指定模型时先做独立标准人形，不修改现有Boss项目。

本次交付只在工作区创建技能和ZIP，**未自动写入全局skills目录，未验证宿主已发现技能**。解压安装后新会话验证；不同宿主的扫描目录以其配置为准。

## 已完成

- 六份学习档案的静态研究，含版本、单位、骨架、事件、网络边界与许可；两份完整研究报告另在工作区。
- SKILL入口、后端路由、动作设计、配方CLI、验证指南与资料摘要。
- 标准库Python工具：inspect / recipe / compile；七个原创基础动作、左右镜像和缩时、安全检查。
- 原创七group六cube标准人形及1.2秒攻击示例；六动画骨骼30键（加clip共31个MCP操作）。事件strike在0.576秒，仅视觉标记。

## v2 新增

- 默认重点Forge1.20.1/47.x/Java17；细分真实玩家与玩家外形Mob，精确区分KosmX1.20发行和现代PAL/MoreRotation。
- Forge渲染顺序、vanilla基础pose、肩点校准、mask/override、衣物/盔甲/握点/第一人称独立指南。
- 服务端serial/revision/快照、取消fade、late join seek、时钟误差和多actor生命周期契约（建议，不是已实现协议）。
- `forge_project_probe.py`：只读有界工程配置扫描，输出证据/未知项，不运行Gradle。实际Voidboss声明MC1.20.1/Forge47.4.0；库无命中只是静态未知，不是解析依赖结论。
- `HumanoidPoseMath.java`：纯Java17、无Minecraft/Forge/JOML依赖，ZYX、锚定肩点、shortest-arc NLERP和override，严格拒绝非有限值/非法权重/退化quat。不是自动retargeter或MC动作播放器。

## 验证证据与限制

|检查|结果|
|---|---|
|动作工具纯逻辑回归|24/24再次通过：七模板、镜像、时长、配方校验、BB4/BB5映射、冲突、root与outliner等|
|工程探测纯快照测试|10/10通过；版本/loader/现代库边界/混合owner/证据行号与不变输入|
|数学内核|Java17以`--release 17 -Xlint:all -Werror`编译；独立main 518断言通过，含ZYX oracle、wide/slim锚点、不交换乘法、短弧与非法输入|
|完整单测|27项执行，24通过、3项文件IO错误；Windows sandbox拒绝TemporaryDirectory中新建文件，批准workspace-write重试仍被拒绝，未绕过|
|普通工作区CLI示例|inspect→recipe→compile成功；输出用于攻击示例|
|模型静止几何|0错误/0警告；6个适用gate自测均能区分注入缺陷，block_limits对free格式不适用|
|攻击动画数值|60Hz采样；骨骼存在、键时刻、ground_sink、detachment全部通过；0错误/0警告|
|离线渲染|未完成：系统Application Control阻止webgpu原生模块（ERR_DLOPEN_FAILED）；没有声称画面已验收|
|Blockbench网页|生成本地HTML启动链接，可打开完整模型；未声称已人工播放检查|
|官方skill quick_validate|未运行完成：环境无yaml模块；未额外装依赖，改用标准库检查受限元数据、UI字符串及本地链接，不等同完整YAML解析|
|构建/游戏/联网|未执行；未接入任何实际MC项目|

走跑不锁脚，jump仅视觉root位移，无通用IK/任意骨架重定向；PAL/EpicFight/EMF等目前是工程适配指导，不是自动导出器。需要后续指定实际模型、MC版本和后端，再做游戏端落地与视觉验收。

## 回归命令（研发工作区）

```text
python -m unittest discover -s tests -p test_motion_tool.py -k RecipeTests -k MappingTests -k CompileTests -v
python -m unittest discover -s tests -p test_motion_tool.py -v
python -m unittest discover -s tests -p test_forge_project_probe.py -v
javac --release 17 -Xlint:all -Werror -d tests/java-out-math skills/minecraft-humanoid-animation/assets/forge1201-src/HumanoidPoseMath.java tests/java/HumanoidPoseMathTest.java
java -cp tests/java-out-math dev.humanoid.motion.HumanoidPoseMathTest
```

测试源码是研发工件，不是运行技能必需文件；发行包只含技能文档、工具与原创示例，不包含研究档案源码或第三方动画/模型资产。
