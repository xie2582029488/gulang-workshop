"""Find local construction methods and reading by component name or block vocabulary."""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "assets/architecture-index.json"
RECIPE_FILE = ROOT / "knowledge/block-recipes.json"
CORE = "knowledge/core-theory.md"
ENCLOSURE = "knowledge/base-and-enclosure.md"
BRACKETS = "knowledge/tang-song/brackets.md"
END_FRAME = "knowledge/tang-song/end-frames.md"
ROOF = "knowledge/tang-song/roof-envelope.md"
BLOCKS = "references/block-craft.md"
ASSEMBLIES = "references/block-assemblies.md"
PALETTE = "references/tools/block-palette.md"
FORMATS = "references/tools/formats.md"
WORKFLOW = "references/workflow/workflow.md"
SOURCE_STUDY = "references/structure-study-libraries.md"
MICRO = "references/chisels-and-bits.md"

READING = (
    ("source-study", SOURCE_STUDY, "建筑存档 原档 原存档 整栋分析 整座原作 存档分析 存档研究 方块逆向".split()),
    ("structure", BRACKETS, ("斗栱 枓 栱 铺作 斗科 出跳 华栱 转角栱 栌斗 计心 偷心 补间 柱头科 角柱 三向承托 "
        "真下昂 华头子 昂尾 平棊枋 罗汉枋 相列 连栱交隐 交互斗 齐心斗 散斗 栱眼壁").split()),
    ("structure", END_FRAME, ("山面 山墙 墀头 推山 收山 出际 太平梁 歇山 山花 博风 递角 庑殿 悬山 硬山 卷棚 "
        "攒尖 攒顶 雷公柱 盝顶 盔顶 抹角 丁栿 系头栿 套方 假四垂 勾连搭 三川脊").split()),
    ("roof", ROOF, ("举折 举架 槫 檩 瓦垄 瓦陇 瓦沟 瓦当 滴水 鸱吻 正吻 正脊 鸱尾 翼角 角梁 屋面 屋盖 "
        "飞椽 飞子 连檐 椽槽 扶脊木 衬头木 筒瓦 板瓦 合瓦 分陇 窝角 窎角 天沟 围脊 当沟").split()),
    ("palette", PALETTE, "调色板 色板 配色 选色 色值 明度 色相 像素颜色 纹理统计 可见面 正投影 材料用量".split()),
    ("formats", FORMATS, "导入 导出 结构文件 点集 数据版本 原版模板 NBT Sponge schem NPZ Litematica 投影文件".split()),
    ("block-craft", BLOCKS, ("方块 原语 楼梯 半砖 台阶 活板门 铁轨 告示牌 按钮 拉杆 栅栏 木门 铁门 栅栏门 "
        "墙臂 石砖墙 围墙 原木 去皮木 横木 竖木 木纹 端纹 木板 漏斗 玻璃片 铁栏杆 铁栅栏 扁平物 "
        "灯笼 锁链 链条 拉手 门环 压力板 地毯 横幅 旗帜 末地烛 蜡烛 花盆 书架 旋转 镜像 朝向 纹理 "
        "像素 状态 水平轴 上半 下半 上皮 下皮 正放 倒置 半格 minecraft:").split()),
    ("assemblies", ASSEMBLIES, ("镂空 负形 层次 组合 薄边 窗棂 斗栱 剪影 重复 错层 阴影 接缝 "
        "节奏 墀头 鸱吻 檐灯 吊灯 灯笼 锁链 链条 匾额 牌匾 拉手 门环 墙臂 窗框 格栅").split()),
    ("enclosure", ENCLOSURE, ("柱础 基础 台基 台帮 台明 素台 台边 须弥座 月台 散水 磉墩 踏跺 "
        "门楼 门洞 门槛 门窗 槛墙 外墙 墙脚 下碱 槅扇 裙板 格心 窗棂 墀头").split()),
    ("design", CORE, ("柱 梁 枋 榀 间 跨 台基 柱网 柱础 门洞 用途 形制 选址 比例 分槽 减柱 移柱 "
        "正身 蜀柱 捧节 襻间 榀架 槫缝 驼峰 顺身串 顺脊串 抬梁 穿斗").split()),
    ("workflow", WORKFLOW, "建造 施工 放样 材分 材等 等第 选材等 方块尺度 编辑器 回读 验收 返工 复查 修改 分段".split()),
)
CHARACTERS = str.maketrans({"拱": "栱", "枓": "斗", "垅": "垄", "壟": "垄", "檁": "檩",
                             "鴟": "鸱", "頭": "头", "簷": "檐", "額": "额"})

# These are representative, executable uses of the named primitive. A material
# appearing incidentally somewhere in a complete roof does not qualify.
PRIMITIVES = {
    "chamfered-timber": "楼梯 倒楼梯 倒置楼梯 上半楼梯 楼梯削角",
    "alternating-eave": "楼梯 活板门 檐口错层 倒楼梯端部",
    "half-offset-arm": "半砖 上半砖 下半砖 水平原木 半格错位",
    "paired-efang": "半砖 半格 叠枋",
    "red-white-motif": "半砖 上半砖 下半砖 纹理 背板",
    "red-frame-window": "栅栏 窗棂 木框 直棂窗",
    "pixel-contour-rail": "栅栏 铁栏杆 铁栅栏 栅栏连接",
    "hosted-openwork-grille": "栅栏 栅栏门 格心 格栅 木格栅 花格 窗格 透空窗格",
    "hosted-window-expression": "格栅 格子窗 窗格子 木棂 木格窗",
    "layered-eave-and-plinth-edges": "薄檐 薄檐口 檐边 檐口薄边 薄边 檐口减薄",
    "serrated-pavilion-eave": "檐口 锯齿檐 檐齿 檐口齿",
    "railing-and-window-openwork": "镂空 透空 真开孔 玻璃片 墙柱窗棂",
    "gable-enclosure": "山墙 山花 封山 山墙填心",
    "paired-course-corner-layers": "檐角 起翘 翘角 翼角上翘",
    "roof-family-tile-language": "排瓦 瓦沟 瓦行 瓦坡 屋顶瓦",
    "framed-balustrade": "栅栏门 竖原木 半砖柱帽",
    "thin-frieze": "栅栏门 石砖墙 墙臂 栏片",
    "polychrome-rail": "压力板 压板 栅栏门 柱帽",
    "four-sided-cross-ridge-pavilion": "漏斗 灯笼",
    "grouped-platform-eave-brackets": "按钮 活板门",
}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def normalized(text):
    return text.strip().casefold().translate(CHARACTERS)


def interior_requested(query):
    text = re.sub(r"(?:不(?:要|用|做|研究|学习|需要|含|涉及)?|无需|暂不|跳过)"
                  r"(?:进行|任何|考虑)?\s*(?:内饰|室内装修|室内陈设|家具)", "", normalized(query))
    return any(word in text for word in ("内饰", "室内装修", "室内陈设", "家具", "interior"))


def rank(rows, query, limit):
    query = normalized(query)
    if not query:
        return rows[:limit]
    result = []
    for row in rows:
        terms = [row["id"], row.get("name", ""), row.get("function", ""),
                 *row.get("keywords", []), *row.get("subtypes", [])]
        if "implementation" in row:
            terms.append(row.get("role", ""))
            terms.extend(PRIMITIVES.get(row["id"], "").split())
        matched = {}
        for term in terms:
            word = normalized(term)
            if word and word in query:
                matched.setdefault(word, term)
        if not matched:
            continue
        direct = any(normalized(word) in query for word in (row["id"], row.get("function", row["id"])))
        if not direct and any(normalized(w) in query for w in row.get("exclude_keywords", [])):
            continue
        context = {normalized(word) for word in row.get("context_keywords", [])}
        contextual = any(word in query for word in context)
        # A source-specific roof or pavilion should come after a general joint
        # unless the brief names its context or its exact method.
        score = sum(min(len(word), 14) ** 2 for word in matched)
        if direct:
            score += 1000
        if query in matched:
            score += 30
        if context:
            score = score + 20 if contextual else score / 3
        result.append((score, dict(row, matched=list(matched.values()))))
    result.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return [row for _, row in result[:limit]]


def building_types(query="", limit=5):
    if interior_requested(query):
        return []
    return rank(load(INDEX)["families"], query, limit)


def components(query="", limit=8):
    if interior_requested(query):
        return []
    return rank(load(INDEX)["components"], query, limit)


def recipes(query="", limit=5):
    if interior_requested(query):
        return []
    catalog = load(RECIPE_FILE)
    query = normalized(query)
    for previous, current in catalog.get("legacy_ids", {}).items():
        if previous in query:
            query = query.replace(previous, current)
    return rank(catalog["recipes"], query, limit)


def craft_mode(query):
    bits = r"(?:chisels?\s*(?:&|and|[- ]and[- ])\s*bits|c\s*&\s*b|微雕|雕凿工艺)"
    excluded = r"(?:纯原版|仅用原版|只用原版|不装模组|无模组|vanilla[- ]only)"
    negated_bits = rf"(?:不(?:用|使用|借助|安装|启用|要)|禁用|without|no)\s*(?:这个|该)?\s*{bits}"
    if re.search(excluded + "|" + negated_bits, query, re.I):
        return "vanilla"
    return "bits" if re.search(bits, query, re.I) else "vanilla"


def lookup(query, limit=5, craft="auto"):
    if interior_requested(query):
        return {"query": query, "modules": [], "read_paths": [], "recipes": [],
                "components": [], "building_types": [], "cases": [],
                "scope_note": "本技能讨论建筑外观、必要承托、通行和室外附物。"}
    modules = [{"id": module, "path": path, "keywords": terms}
               for module, path, terms in READING]
    selected = rank(modules, query, len(modules))
    matched_recipes = recipes(query, limit)
    matched_components = components(query, limit)
    paths = [row["path"] for row in selected]
    if matched_recipes or matched_components:
        paths.append(ASSEMBLIES)
    if not paths:
        paths.extend((CORE, BLOCKS, ASSEMBLIES))
    craft = craft_mode(query) if craft=="auto" else craft
    if craft=="bits":
        paths.insert(0, MICRO)
        selected.insert(0, {"id":"micro-craft", "path":MICRO, "matched":["Chisels & Bits"]})
    return {"query": query, "craft_mode":craft, "modules": selected, "read_paths": list(dict.fromkeys(paths)),
            "recipes": matched_recipes, "components": matched_components,
            "building_types": building_types(query, limit), "cases": []}


def route(query, mode="auto", craft="auto"):
    """Return search suggestions; the user's request determines actual work."""
    result = lookup(query, craft=craft)
    if mode == "auto":
        if re.search(r"只(?:做|要|需).*?(?:方案|设计|草图)|施工前.*?(?:方案|设计|草图)", query):
            mode = "plan"
        elif re.search(r"实建|动手|照方案施工|在编辑器[^。！？；\n]*?(?:搭(?!配)|建(?!筑)|修(?!饰))|交付[^。！？；\n]{0,30}(?:存档|结构文件)|制作|(?:方块|微雕|模组)做|搭骨架|建造|搭建|搭(?:一座|一栋|一跨|转角|牌楼|楼阁|门楼|斗[栱拱])|修建|修补|修复|落块|复原|复刻|重建", query):
            mode = "build"
        elif re.search(r"复查|审查|验收|检查", query):
            mode = "review"
        elif re.search(r"研究|考证|查证|学习|分析", query):
            mode = "research"
        else:
            mode = "plan"
    if "scope_note" not in result and mode in ("build", "review") and WORKFLOW not in result["read_paths"]:
        result["read_paths"].append(WORKFLOW)
    if ("scope_note" not in result and mode in ("research", "review")
            and re.search(r"存档|原档|原件|原作|世界文件", query)
            and SOURCE_STUDY not in result["read_paths"]):
        result["read_paths"].insert(0, SOURCE_STUDY)
    result.update(mode=mode, candidate_recipes=result["recipes"],
                  candidate_components=result["components"],
                  candidate_types=result["building_types"], candidate_cases=[],
                  construction_session={"required": False, "tool": "scripts/construction_session.py"})
    return result


def validate():
    """Verify live lookup targets and emitter signatures without historical logs."""
    errors = []
    seen = set()
    catalog = load(RECIPE_FILE)
    rows = catalog["recipes"]
    for row in rows:
        name = row["id"]
        if name in seen:
            errors.append("Duplicate recipe ID: " + name)
        seen.add(name)
        path = (ROOT / row["implementation"]).resolve()
        if not path.is_relative_to(ROOT / "scripts") or not path.is_file():
            errors.append("Missing emitter: " + name)
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        if not any(isinstance(n, ast.FunctionDef) and n.name == row["function"] for n in tree.body):
            errors.append("Unknown function: " + name)
    for previous, current in catalog.get("legacy_ids", {}).items():
        if previous in seen or current not in seen:
            errors.append(f"Invalid recipe alias {previous} -> {current}")
    for section in ("argument_names", "argument_values"):
        for recipe_id in catalog.get(section, {}):
            if recipe_id not in seen:
                errors.append(f"Unknown recipe {recipe_id} in {section}")
    for component in components(limit=100):
        for recipe in component["bounded_recipe_ids"]:
            if recipe not in seen:
                errors.append(f"Unknown recipe {recipe} in {component['id']}")
    for _, path, _ in READING:
        if not (ROOT / path).is_file():
            errors.append("Missing reference: " + path)
    return {"passed": not errors, "errors": errors, "block_recipes": len(rows),
            "building_families": len(building_types(limit=100)), "component_families": len(components(limit=100))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    searches = {"lookup": lookup, "recipes": recipes, "components": components, "types": building_types}
    for name in searches:
        command = sub.add_parser(name)
        command.add_argument("query", nargs="?", default="")
        command.add_argument("--limit", type=int, default=5 if name in ("recipes", "lookup") else 30)
    router = sub.add_parser("route")
    router.add_argument("query")
    router.add_argument("--craft", choices=("auto","vanilla","bits"), default="auto",
                        help="Select the craft process explicitly when it comes from the host or commission")
    router.add_argument("--mode", choices=("auto", "build", "review", "research", "plan", "maintain"), default="auto")
    sub.add_parser("validate")
    args = parser.parse_args()
    if args.command in searches:
        if args.limit < 1:
            parser.error("limit must be positive")
        result = searches[args.command](args.query, args.limit)
    elif args.command == "route":
        result = route(args.query, args.mode, args.craft)
    else:
        result = validate()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command == "validate" and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
