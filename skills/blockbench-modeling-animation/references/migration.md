# 原功能迁移表

读取门禁：旧真实人脸拟合资料只在用户主动要求该功能时读取；普通人物任务不要沿本索引展开该分支，先用[默认人物方法](defaults/默认人物抽象与模板.md)。

旧入口已重写为共用能力与对象方案。下表说明主要归属；源文档的历史细节可通过来源索引查到，不将旧限制继续作为新指令。

| 原包／文档 | 新主要入口 |
|---|---|
| blockbench-cube-pixel-workflow/blockbench-native-editing.md | [capabilities/intake](capabilities/intake.md) |
| blockbench-cube-pixel-workflow/case-study.md | [cases/index](cases/index.md) |
| blockbench-cube-pixel-workflow/cube-reconstruction.md | [capabilities/geometry](capabilities/geometry.md) |
| blockbench-cube-pixel-workflow/decision-and-evidence.md | [options](options.md) |
| blockbench-cube-pixel-workflow/geometry.md | [methods/continuous-surfaces](methods/continuous-surfaces.md) |
| blockbench-cube-pixel-workflow/human-head-cubes.md | [recipes/characters](recipes/characters.md) |
| blockbench-cube-pixel-workflow/human-statue-mesh.md | [recipes/statues](recipes/statues.md) |
| blockbench-cube-pixel-workflow/lessons.md | [cases/index](cases/index.md) |
| blockbench-cube-pixel-workflow/material-library.md | [methods/pixel-materials](methods/pixel-materials.md) |
| blockbench-cube-pixel-workflow/pixel-material-validation.md | [capabilities/verification](capabilities/verification.md) |
| blockbench-cube-pixel-workflow/pixel-material.md | [methods/pixel-materials](methods/pixel-materials.md) |
| blockbench-cube-pixel-workflow/plugins-and-archives.md | [provenance](provenance.md) |
| blockbench-cube-pixel-workflow/surface-and-performance.md | [methods/continuous-surfaces](methods/continuous-surfaces.md) |
| blockbench-cube-pixel-workflow/textures.md | [methods/pixel-materials](methods/pixel-materials.md) |
| blockbench-cube-pixel-workflow/tools.md | [tools](tools.md) |
| blockbench-cube-pixel-workflow/validation.md | [capabilities/verification](capabilities/verification.md) |
| blockbench-cube-pixel-workflow/workflow.md | [capabilities/intake](capabilities/intake.md) |
| weapon-mesh-to-cube/advanced-script-map.md | [provenance](provenance.md) |
| weapon-mesh-to-cube/advanced-weapon-lessons.md | [recipes/weapons](recipes/weapons.md) |
| weapon-mesh-to-cube/case-study.md | [cases/index](cases/index.md) |
| weapon-mesh-to-cube/crystal-and-engraved-weapons.md | [recipes/weapons](recipes/weapons.md) |
| weapon-mesh-to-cube/ds3-latest-axes-and-materials.md | [recipes/weapons](recipes/weapons.md) |
| weapon-mesh-to-cube/geometry-and-surfaces.md | [methods/continuous-surfaces](methods/continuous-surfaces.md) |
| weapon-mesh-to-cube/gif-character-and-solid-cloth.md | [recipes/characters](recipes/characters.md) |
| weapon-mesh-to-cube/image-armor-and-self-review.md | [recipes/characters](recipes/characters.md) |
| weapon-mesh-to-cube/image-model-cases.md | [recipes/image-props](recipes/image-props.md) |
| weapon-mesh-to-cube/lessons-and-history.md | [cases/index](cases/index.md) |
| weapon-mesh-to-cube/live-edits-and-local-color.md | [capabilities/intake](capabilities/intake.md) |
| weapon-mesh-to-cube/minimal-pixel-and-image-modeling.md | [recipes/image-props](recipes/image-props.md) |
| weapon-mesh-to-cube/parent-and-sources.md | [provenance](provenance.md) |
| weapon-mesh-to-cube/pixel-and-material.md | [methods/pixel-materials](methods/pixel-materials.md) |
| weapon-mesh-to-cube/recent-weapons.md | [recipes/weapons](recipes/weapons.md) |
| weapon-mesh-to-cube/slender-blade-and-grip.md | [recipes/weapons](recipes/weapons.md) |
| weapon-mesh-to-cube/stylized-anime-models.md | [recipes/weapons](recipes/weapons.md) |
| weapon-mesh-to-cube/stylized-tools-and-live-merge.md | [capabilities/intake](capabilities/intake.md) |
| weapon-mesh-to-cube/tools-and-scripts.md | [tools](tools.md) |
| weapon-mesh-to-cube/translucent-blade-and-inlay.md | [methods/pixel-materials](methods/pixel-materials.md) |
| creature-mesh-to-cube/anatomy-and-lessons.md | [recipes/dragons](recipes/dragons.md) |
| creature-mesh-to-cube/c4901-case.md | [cases/index](cases/index.md) |
| creature-mesh-to-cube/c7511-case.md | [cases/index](cases/index.md) |
| creature-mesh-to-cube/c7541-case.md | [cases/index](cases/index.md) |
| creature-mesh-to-cube/dragon-body-wings.md | [methods/deforming-surfaces](methods/deforming-surfaces.md) |
| creature-mesh-to-cube/dragon-case-selection.md | [recipes/dragons](recipes/dragons.md) |
| creature-mesh-to-cube/dragon-head-sculpting.md | [recipes/dragons](recipes/dragons.md) |
| creature-mesh-to-cube/dragon-tools.md | [tools](tools.md) |
| creature-mesh-to-cube/hidden-cube-optimization.md | [methods/continuous-surfaces](methods/continuous-surfaces.md) |
| creature-mesh-to-cube/jellyfish-materials.md | [recipes/aliens](recipes/aliens.md) |
| creature-mesh-to-cube/jellyfish-workflow.md | [recipes/aliens](recipes/aliens.md) |
| creature-mesh-to-cube/live-and-delivery.md | [capabilities/verification](capabilities/verification.md) |
| creature-mesh-to-cube/parent-and-tools.md | [provenance](provenance.md) |
| creature-mesh-to-cube/pixel-crystals-teeth.md | [recipes/dragons](recipes/dragons.md) |

全部原顶层可执行工具迁移见 [脚本映射](script-migration.json)。重复文件仅保留一个实现；原包名字、固定项目队列与父包依赖不再成为执行规则。

## 覆盖验收边界

脚本迁移有哈希及回归验证；文档功能按本表核对。Blender区域减面、实时MCP回写、源游戏解码和完整动作重生成需要对应运行环境与模型，不能用本次离线测试冒称全部视觉复验通过。
