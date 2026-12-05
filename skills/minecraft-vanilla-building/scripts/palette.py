"""Read the bundled workbook and resolve Java 1.21.1 block states."""
import argparse
import json
import gzip
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"

def read_json(path):
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig") as f:
        return json.load(f)

def properties(text):
    if text in (None, "", "—"):
        return {}
    return dict(pair.split("=", 1) for pair in text.split(","))

def state_name(block, state):
    if not state:
        return block
    return block + "[" + ",".join(f"{k}={v}" for k,v in sorted(state.items())) + "]"

@lru_cache(maxsize=1)
def catalog():
    import openpyxl
    book = openpyxl.load_workbook(ASSETS/"block-colors-1.21.1.xlsx", read_only=True, data_only=True)
    default = {}
    states = {}
    def add(name, block, props, shape, use, hexcolor, emission, permit, risk):
        key = state_name(block, props)
        states[key] = dict(id=block, name=name, properties=props, shape=shape, use=use,
                           hex=hexcolor, emission=emission, permit=permit, fire=risk)
        return key
    try:
        for row in book["方块色表"].iter_rows(min_row=5, max_col=16, values_only=True):
            if row[4]:
                default[row[4]] = add(row[3],row[4],properties(row[12]),row[1],row[2],row[5],row[13],row[14],row[15])
        for row in book["调试状态"].iter_rows(min_row=5,max_col=15,values_only=True):
            if row[2]:
                add(row[1],row[2],properties(row[3]),row[4],row[5],row[6],row[10],row[11],row[12])
    finally:
        book.close()
    return default, states

@lru_cache(None)
def resolve(token):
    block, sep, rest = token.partition("[")
    if ":" not in block:
        block = "minecraft:" + block
    if sep and not rest.endswith("]"):
        raise ValueError(f"Invalid state: {token}")
    props = properties(rest[:-1]) if sep else {}
    if block == "minecraft:light":
        state = {"level":"15","waterlogged":"false", **props}
        if set(state) != {"level","waterlogged"} or state["waterlogged"] not in ("true","false") or state["level"] not in map(str,range(16)):
            raise ValueError(f"Invalid light: {token}")
        return dict(id=block,properties=state,hex=None,permit="仅补光",fire="—",emission=int(state["level"]),use="补光")
    default, states = catalog()
    if block not in default:
        raise ValueError(f"Excluded or unknown block: {block}")
    merged = {**states[default[block]]["properties"], **props}
    key = state_name(block, merged)
    if key not in states:
        raise ValueError(f"State outside the bundled building palette: {key}")
    return states[key]

def lab(hexcolor):
    rgb=[int(hexcolor[i:i+2],16)/255 for i in (1,3,5)]
    r,g,b=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
    xyz=[(.4124564*r+.3575761*g+.1804375*b)/.95047,.2126729*r+.7151522*g+.072175*b,
         (.0193339*r+.119192*g+.9503041*b)/1.08883]
    x,y,z=[v**(1/3) if v>(6/29)**3 else (v/(3*(6/29)**2)+4/29) for v in xyz]
    return 116*y-16,500*(x-y),200*(y-z)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rgb",help="sRGB hex, e.g. #80242D")
    p.add_argument("--use",choices=["木制","树叶","石质","其他"])
    p.add_argument("--shape",choices=["完全方块","不完全方块"])
    p.add_argument("--state",help="Lookup a specific ID and optional properties")
    p.add_argument("--limit",type=int,default=8)
    a=p.parse_args()
    if a.state:
        print(json.dumps(resolve(a.state),ensure_ascii=False));return
    if not a.rgb:p.error("--rgb or --state required")
    target=lab("#"+a.rgb.lstrip("#"));default,states=catalog()
    rows=[states[key] for key in default.values()]
    rows=[r for r in rows if r["hex"] and r["permit"]=="常规" and (not a.use or r["use"]==a.use) and (not a.shape or r["shape"]==a.shape)]
    for r in sorted(rows,key=lambda r:sum((x-y)**2 for x,y in zip(lab(r["hex"]),target)))[:a.limit]:
        print(r["id"], r["name"], r["hex"], r["shape"], r["use"], r["fire"], sep="\t")

if __name__=="__main__":
    main()

