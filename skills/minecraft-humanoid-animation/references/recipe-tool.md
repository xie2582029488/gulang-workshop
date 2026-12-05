# 配方工具：无需填骨骼角度的起点

工具只依赖 Python 3 标准库（本机 Python 3.12 验证）。命令从技能目录运行；由代理寻找实际解释器，不让用户手动安装库。工具不会修改输入模型，输出文件已存在时拒绝覆盖；输出目录须已存在且可写。

## 三步

```text
python scripts/motion_tool.py inspect <model.bbmodel> --output rig-report.json
python scripts/motion_tool.py recipe attack --duration 1.2 --intensity 1 --hand right --output attack.recipe.json
python scripts/motion_tool.py compile <model.bbmodel> attack.recipe.json --output attack.operations.json
```

1. 读取 report 的 errors/warnings、bones 与 mapping：检查真实 group、parent、origin、rest_rotation、in_outliner。confidence 是命名来源评分，不是运动学正确性概率。任何 errors 都先修复；非零静止旋转必须校准轴，不直接套角度。
2. 选择模板，再根据用户意图编辑配方。`--duration` 生成范围0.1–30秒，`--intensity` 0.1–2，`--hand left` 做完整镜像。
3. 读取 operations 的数组；先 `bbmodel_info` 获取最新 revision，再 `bbmodel_edit(file=目标绝对路径, expected_revision=最新revision, operations=数组)`。大批操作按工具上限分批，每批重新读取revision。同名动画冲突时改 `--name` 或先获得替换许可，不自动删动画。

文件参数建议绝对路径：bbmodel MCP 的首个 workspace root 可能是 models 子目录，不能假定与命令行 cwd 相同。MCP应用后先检查数值，再检查画面。BB4输入不手工翻符号；输出始终是BB5-local MCP参数，不是可直接写进BB4 JSON的keyframe。

## 七个模板

|preset|默认时长|用途/限制|
|---|---:|---|
|idle|3s|循环，轻微呼吸与重心旋转|
|walk|1s|循环原地FK，未锁脚|
|run|0.65s|循环原地FK，未绑定世界速度|
|attack|0.8s|预备/发力/随动/恢复，不假设武器|
|cast|1.6s|上身施法，不生成伤害或特效|
|hurt|0.55s|上身受击草稿|
|jump|1s|共享root视觉升降，要求真正整体root；不是游戏跳跃|

模板只提供粗动作；不同身体比例、骨架、装备、混合层和插值会改变观感。cast/hurt未写腿轨道，不代表游戏中自动获得“保留走路”mask；后端适配必须落实。

## 显式映射

自动识别精确常用别名，包括 Body/Head/RightArm/LeftArm/RightLeg/LeftLeg、对应snake_case及“身体/头/右臂/左臂/右腿/左腿”。不按模糊子串猜左右。

`--map rig-map.json` 在 inspect 和 compile 都可用。内容为扁平对象，值为真实group UUID或唯一精确名称：

```json
{
  "body": "torso",
  "head": "head",
  "arm_right": "right_arm",
  "arm_left": "left_arm",
  "leg_right": "right_leg",
  "leg_left": "left_leg",
  "root": "root"
}
```

六必需角色不可缺失或复用同一group。root可省略，必须为outliner中的顶层共同祖先，不能是body别名。多节spine/upper/lower limb检测会要求六角色全部显式选定；这仅选择个别group，**没有链条重定向、IK或bend生成**。无法识别的多节命名也需代理自行核实，检测器不是通用骨架分类器。block模型格式拒绝骨骼动画编译。

## 配方v1契约

```json
{
  "schema": "mc-humanoid-motion/1",
  "basis": "blockbench-5-local",
  "units": {"time": "seconds", "rotation": "degrees", "position": "model_units"},
  "name": "animation.humanoid.custom",
  "duration": 1,
  "loop": "once",
  "tracks": [{
    "bone": "arm_right",
    "channel": "rotation",
    "keyframes": [
      {"time": 0, "value": [0, 0, 0], "interpolation": "linear"},
      {"time": 0.4, "value": [-60, 0, 10], "interpolation": "linear"},
      {"time": 1, "value": [0, 0, 0], "interpolation": "linear"}
    ]
  }],
  "events": [{"id": "release", "time": 0.4, "kind": "visual_marker"}]
}
```

bone只能为root或六角色；channel为rotation/position/scale，scale各轴>0。loop为once/loop/hold；插值支持linear/step/catmullrom。键时刻在[0,duration]且同轨不重复；循环各轨须有0与duration键、端点连续（rotation可差整周）。这只证明端点数值连续，不证明速度连续或无插值过冲。

events只是动作设计元数据，编译不输出事件：不暗中造粒子、伤害或声音。总时长改变必须同比例改变key和events，不只改length。

标准库可导入API：`inspect_model(model, mapping=None)`、`generate_recipe(preset, duration=None, intensity=1.0, hand="right")`、`validate_recipe(recipe)`、`mirror_recipe(recipe)`、`scale_recipe(recipe, duration)`、`compile_recipe(model, recipe, mapping=None, name=None)`。函数不改变输入对象；API compile返回operations列表，CLI包装为`{"operations": [...]}`。镜像交换左右臂腿、position.X取负、rotation.Y/Z取负、正scale不变，仅适用于已校准的本地轴。

## 失败时

输出冲突换新文件名；骨骼歧义查报告后显式map；跳跃缺root先设计真实父节点（改模型需确认）；权限失败走宿主审批，不改路径绕过；渲染失败报告具体原因，不把数值验证写成画面已验收。
