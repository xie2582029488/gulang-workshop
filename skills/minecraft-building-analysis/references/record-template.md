# 分析与迁移记录

当次项目需要交付分析记录时，按任务选取字段。

```yaml
id: 本次项目内的观察标识
question: 本次要理解并迁移什么关系
source:
  author: 作者
  location: URL或本地来源
  version: 游戏版本/提交/访问日期
  rights: 已知许可或未明确授权
  read_scope: 实际视角/层/完整字幕或ASR与帧采样范围
survey:
  covered: 实际观察的立面、平面、剖面、内部结构及组团关系
  gaps: 未取得或被遮挡的证据
  new_questions: 从观察主动发现的特殊结构、材料或例外
observations:
  - locator: 时间码/视点/层坐标
    seen: 实际看到的体量或构件关系
    measurement: 数值、方法或未测量
    interpretation: 对设计作用的解释及置信度
    unknown: 未见/待核实内容
components:
  - id: 构件或模块标识
    locator: 宿主、开间、局部坐标与方向
    subparts_and_dimensions: 子件、尺寸比例、测量基准与占用
    block_states: 方块 ID、完整状态、朝向及状态证据
    role_and_connections: 职责、承接点、邻接、遮挡与保护空域
    repetition: 重复实例、镜像、变化与端角例外
    parameterization: 可提取部分、参数、依赖及生成条件
relations:
  - rule: 提取的比例、组合或设计规律
    evidence_and_comparison: 本次参考的方块位置及能区分适用边界的对照
    scope: 原作专属、候选规律或已验证的适用范围
chinese_architecture:
  - feature: 中国古建筑特征及对应资料定位
    mc_expression: 原作如何转译、合并、省略或借形
    inference: 结构推演的依据、条件及待核实部分
alternatives:
  - kind: 改进或 MC 原创
    diagnosis_or_intent: 问题位置、成因或新方案意图
    proposal: 保留或改变的部分及其影响
    expected_effect_and_test: 预期变化与验证办法
hypotheses:
  - claim: 待验的结构解释或设计效果
    evidence_needed: 能支持或推翻该假设的剖面、状态查询或实验
transfer:
  retained_relation: 保留的方法
  changed_context: 原创目标用途/尺度/风格变化
  style_handoff: 需调用的专长模块
  interfaces: 组件边界、支撑和保护空域
  prediction: 希望改善的可观察现象
validation:
  source_reproduction: 原作复原范围、对照结果或未做
  implementation: 已实现或仅方案
  technical: 实际检查及未覆盖项
  editor: 已亲自查看的真实视图
  issue_revision: 缺陷、修改、复验
  self_review: 主代理的评价与局限
  user_aesthetic: null
reuse:
  destination: 可迁移规则的现有方法页（仅有本作证据时留空）
  findings: 可迁移的构件组合、比例或设计方法
  scope: 已验证的适用范围
  failure_conditions: 反例及尚未解决问题
```
