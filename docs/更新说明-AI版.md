# 孤狼工坊作业包 v1.2 更新说明（AI 版）

更新日期：2026-12-05
读取顺序：本文件 → `AGENTS.md` → `安装说明.md` → `使用说明.md`

---

## 零、v1.2 变更（与 v1.1 的差异）

**新增组件**

| 组件 | 版本 | 位置 | 说明 |
|---|---|---|---|
| MC AI 模组助手 MCP | 2.3.1（`mc-ai-coding-assistant-tool`） | 数据包 `mcai-mcp_v2.3.1.zip`（1.68 GB），装到用户指定目录（建议 `D:\mcai-mcp`） | 本地 stdio，89 工具，Node >= 22.5 |
| 安装脚本 | 1.0 | `software\MC-AI模组助手MCP\install-mcai-mcp.ps1` | 查 Node → 解压 → 改写 `run-mcp.cmd` → `node --check` → 打印配置 |
| 说明 | — | `software\MC-AI模组助手MCP\说明.md` | 安装、手动配置、数据补齐、四条常见问题 |

**不变量（v1.2 新增）**

1. 数据包与主包**分开压、分开传**：合并 2.05 GB 超 GitHub 单文件 2 GB 上限，不许合并。
2. MCP 启动路径必须由安装脚本改写：`MC_SKILL_DATA`、`MC_SKILL_COMMUNITY`、`node.exe`、`dist\index.js` 四处，缺一处启动失败。
3. Node 22.5–22.12 必须带 `--experimental-sqlite`；22.13+ 不带。脚本按版本自动判断，不要手改回去。
4. `activate_platform_pack` 默认 dryRun；真写要 `--dry-run=false --confirm`，且会改工程内 `.cursor\rules`、`CLAUDE.md`、`AGENTS.md`、`.claude\skills\` 等，属于会动用户工程的操作，先给用户看清单。
5. `generate_*` 默认只返回文本不写盘，与既有「写盘要确认」规则一致。
6. 数据只有 80 个版本目录时才算完备；缺档先 `diagnose_data_paths`，不许凭记忆补 API。

**必须同步的文件（v1.2 已同步）**

`README.md`（第三节三条链、四步上手、环境要求）、`安装说明.md`（1.3 节）、`使用说明.md`（八、写代码怎么走）、`AGENTS.md`（第三节事实来源）、`mcp\*.json`（加 `mcai-mcp` 条目）、`CHANGELOG.md`、本文件、用户版更新说明。

**验证片段**

```powershell
node -v                                              # >= v22.5
& 'D:\mcai-mcp\run-mcp.cmd'                          # 不立即退出即正常（stdio 等待）
node --check 'D:\mcai-mcp\node_modules\mc-ai-coding-assistant-tool\dist\index.js'
(Get-ChildItem 'D:\mcai-mcp\node_modules\mc-ai-coding-assistant-tool\data' -Directory).Count   # 期望 80
```

**已知坑**

- 宿主配置里 `cmd /c` 要用 args 数组，路径含中文/空格时整条加引号。
- 数据包解压后 3.1 GB，装到系统盘容易吃满；已有目录会被改名备份为 `<目录>.bak_时间戳`。
- 上游包若升级，先看其 CHANGELOG，再决定是否替换 `mcai-mcp_v<版本>.zip` 与脚本里的版本号。

---

## 一、版本矩阵（v1.1 基线）

| 组件 | 版本 | 位置 |
|---|---|---|
| 作业包 | v1.2 | `E:\BaiduNetdiskDownload\MCmod\孤狼工坊\` |
| AGENTS.md | v1.1（发布版） | 包根 + 工程根各一份，内容同源 |
| 概念魔盒 | 1.0.3 / 界面补丁 v24 | 离线安装包在 `software\概念魔盒\`，默认装到 `%LOCALAPPDATA%\Programs\ConceptBox` |
| 概念魔盒 MCP | 随安装包 | `<安装根>\MCP\conceptbox-mcp.mjs` + `<安装根>\node\node.exe` |
| Blockbench | 免安装副本 | `software\Blockbench\`，插件在 `software\Blockbench\plugins\` |
| 技能 | 12 个 | `skills\`（6 建模 + 6 建筑） |

概念魔盒安装包校验（来自 `版本信息.json`）：

```json
{
  "appVersion": "1.0.3",
  "uiPatch": "v24",
  "buildDate": "2026-12-05",
  "installerBytes": 151655223,
  "installerSha256": "0B4D43636FD0ECCA64886C0F860DE2691397ED78D2227A1BD3D5CA1DAAC2F1EF",
  "appAsarBytes": 7552124,
  "appAsarSha256": "F72A53507ECC4B30CE9D67B9E6CB2FB3F2F0D8244587247ADA5A8139A61E4D1D",
  "defaultInstallDir": "%LOCALAPPDATA%\\Programs\\ConceptBox"
}
```

---

## 二、本版变更摘要

### A. 发布形态

1. **移除展开的客户端副本**：删除 `software\概念魔盒\ConceptBox\`（原 340 MB 解压目录）与 `software\概念魔盒\MCP\` 副本；改为随包附带离线安装包 `software\概念魔盒\概念魔盒_v1.0.3_离线安装包.exe`，安装包内含 ConceptBox、MCP、Node 运行时、内置 6 本建筑技能。
2. 发布包体积从约 750 MB（含 340 MB 解压客户端）变为约 553 MB（含 145 MB 安装包）；压缩后 zip 约 360 MB。
3. 新增 `更新说明-用户版.md`、`更新说明-AI版.md`。

### B. AGENTS.md 建模段（0 / 0b / 0c / 1–5）

4. **开工四问 → 开工五问**，第 5 问是三视图画质档：
   - 720P 1280×720（最快，只看结构）
   - 1080P 1920×1080（默认推荐）
   - 2K 2560×1440
   - 4K 3840×2160（最清最慢）
   问的时候必须把四档的适用场景与代价一并说明，不许只丢分辨率。
5. **画质档与贴图档解耦**：画质档决定三视图 PNG 画布；贴图档决定模型 UV 密度（UV 空间 = 像素 ÷ 密度）。颗粒换算不变（密度 8 → 每 UV 单位 8 画布像素）。
6. **三视图禁止标注尺寸类信息**：不标宽高、不标格数、不标块数、不标总高数值；只留部件名、朝向、YSM 挂点编号 ①②③④⑤ 与 pivot 十字。分件图同理。
7. **删除「五张分件块数相加等于整体图」的验收条件**（图上已无块数，该条件无法执行也无意义），改为核对比例与接缝。
8. **确认闸口改为二选一**：每次出图后只问「开始动工，还是重新生成三视图？」；选「开始动工」才可动 Blockbench；选「重新生成」按问题重出并再次询问。`_定稿` 复用条件增加「同画质档」。
9. **第 2 条强化**：建模中途每完成一个部件即与三视图对照，轮廓/位置/数量任何不一致立刻改模型；三视图确实画错时先改图并重新确认，不许在模型里凭手感改。
10. **自检①补充**：中途对照过的部件，交付前整体复看一遍。
11. **YSM 默认技能**：选 YSM 版时默认 `blockbench-modeling-animation`（覆盖 YSM 几何、骨骼、挂点、UV、动画）；`mc-blockbench-modeling` 作为开工程/UV/导出补充；原版仍走 `mc-blockbench-modeling`。

### C. 第七节概念魔盒段

12. 版本标注 1.0.3 / v24；安装来源改为离线安装包，默认目录 `%LOCALAPPDATA%\Programs\ConceptBox`。
13. 新增 `/live/build` 与 `conceptbox_live_monitor` 的 `page: monitor|build`；`page=build` 锁镜头、拦截拖动/缩放/点击。
14. 分辨率口径：`/live/view` 上限 3200×2000、quality ≤ 97；监看默认 2560×1600（拖动降 1920×1200）；高清截图 3200×2000；`conceptbox_build_live` 过程图 2400×1500 并自动打开建造页。
15. 导出路径从硬编码 `E:\Users\AAA\Downloads` 改为 `%USERPROFILE%\Downloads\概念魔盒\`。
16. STDIO 说明改为安装根相对路径（安装包自带 Node），旧 `C:\ConceptBoxMCP` junction 作为兼容项保留。
17. 新增排障：页面 401 查 token 完整性；改补丁无效时结束所有 `ConceptBox.exe` 再启动。

### D. 文档一致性

18. 第三、四节对 MC Skill MCP 工具名加「若装了」限定，没装时查官方文档/源码，禁止凭记忆。
19. 0d 模型库改为「若装了」，不再写死本机绝对路径。
20. 发布版第十一、十二、十四节通用化：工程根由用户指定；技能变更改为登记制；三套说明同步保留为维护职责。

---

## 三、不变量（改文档前必须保持）

- 三视图固定四张 2×2：左上正面、右上右侧面、左下背面、右下俯视，位置不许换。
- 三视图必须是「MC 像素版高精细」：硬边色块、色阶 3～4 段、禁写实/抗锯齿/渐变。
- 没有「开始动工」四个字，不许动 Blockbench 第一个工具。
- 图上不出现宽高、格数、块数、总高数值。
- 画质档与贴图档是两个独立问题，不能合并成一个问题。
- YSM 版默认 `blockbench-modeling-animation`。
- 建模中途发现不一致立刻改，不许攒到交付。
- 概念魔盒七步建造前置一步不能少；`new_model/place_blocks/fill_box` 在简报之前禁用。
- `conceptbox_export` 之前必须做交付前复检并写自检记录。
- 两处 AGENTS.md（工程根与发布包）必须保持一致；改一处必须同步另一处并说明差异（发布版只做通用化措辞）。

---

## 四、改完必须同步的文件

1. `E:\BaiduNetdiskDownload\MCmod\AGENTS.md`（工程根，规则源）
2. `E:\BaiduNetdiskDownload\MCmod\孤狼工坊\AGENTS.md`（发布版）
3. `孤狼工坊\README.md`（体积、目录、三步上手）
4. `孤狼工坊\安装说明.md`（软件来源、默认安装目录、STDIO 路径、验证步骤）
5. `孤狼工坊\使用说明.md`（五问、画质档、二选一确认、YSM 默认技能）
6. 本文件与 `更新说明-用户版.md`
7. `校验\文件清单.csv`、`校验\MD5清单.txt`（重生成）

概念魔盒本体若有改动，另按 AGENTS.md 第十四节同步安装包下的六份说明文档。

---

## 五、验证片段

```powershell
# 1) 概念魔盒令牌与控制桥
$tok=(Get-Content "$env:APPDATA\概念魔盒\.cb-mcp-token" -Raw).Trim()
$tok.Length            # 期望 48
Invoke-RestMethod 'http://127.0.0.1:38742/health' -TimeoutSec 5

# 2) 监看页 / 建造页
Invoke-WebRequest "http://127.0.0.1:38742/live?token=$tok" -UseBasicParsing | Select-Object StatusCode
Invoke-WebRequest "http://127.0.0.1:38742/live/build?token=$tok" -UseBasicParsing | Select-Object StatusCode

# 3) 离线安装包校验
(Get-FileHash 'E:\BaiduNetdiskDownload\MCmod\概念魔盒安装包\概念魔盒_v1.0.3_离线安装包.exe' -Algorithm SHA256).Hash
# 期望 0B4D43636FD0ECCA64886C0F860DE2691397ED78D2227A1BD3D5CA1DAAC2F1EF

# 4) 两处 AGENTS.md 差异检查（应只在通用化措辞上有差异）
Compare-Object (Get-Content 'E:\BaiduNetdiskDownload\MCmod\AGENTS.md') (Get-Content 'E:\BaiduNetdiskDownload\MCmod\孤狼工坊\AGENTS.md') | Select-Object -First 20
```

MCP 调用前先 `initialize` 取 `Mcp-Session-Id`，再 `tools/call`；Bearer token 从令牌文件读取。

---

## 六、已知坑

- 概念魔盒安装版按 `<安装根>` 推 MCP/Node 路径，换盘符、换用户名不用改配置；旧文档里写死的 `D:\概念魔盒`、`C:\ConceptBoxMCP` 只对本机旧装有效。
- 改 `app.asar` 后必须完全结束 `ConceptBox.exe` 再启动，否则仍是旧页面。
- 建造页截图可能残留测试 activity；交付截图前先重启或发 `done` 事件。
- Blockbench 插件必须落在 `%APPDATA%\Blockbench\plugins`，程序目录下的 `plugins` 不会被加载。
- 4K 三视图生成慢且更易失败；失败先降档重试，不要反复同一档硬撞。
- 发布包不含概念魔盒历史 `*.bak`；需要回滚旧 asar 时从自己的安装目录或上一版安装包取。
