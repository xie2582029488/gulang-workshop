"""Summarize geometry, unsupported decorative states and local fire conflicts."""
import argparse
import collections
import json
from pathlib import Path
from build import load_scene
from palette import resolve,state_name
from world import read_world

def load(path):
    return read_world(path) if Path(path).suffix==".zip" else load_scene(path)

def wood(blocks):
    return {p:state_name(r["id"],r["properties"]) for p,s in blocks.items() if (r:=resolve(s))["use"]=="木制"}

def audit(blocks):
    materials={s:resolve(s) for s in set(blocks.values())}
    count=collections.Counter();unsupported=collections.Counter();near=[];hazards=0
    behind={"north":(0,1),"south":(0,-1),"east":(-1,0),"west":(1,0)}
    for (x,y,z),s in blocks.items():
        r=materials[s];name=r["id"].split(":")[1];count[name]+=1
        if name.endswith("_coral_wall_fan"):
            dx,dz=behind[r["properties"]["facing"]];support=(x+dx,y,z+dz)
        elif name.endswith(("_coral","_coral_fan","_candle")) or name=="candle":
            support=(x,y-1,z)
        else:support=None
        if support and support not in blocks:unsupported[name]+=1
        if name in ("fire","lava"):
            for dx,dy,dz in [(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)]:
                neighbor=blocks.get((x+dx,y+dy,z+dz))
                if neighbor and materials[neighbor]["fire"] not in ("—","可引燃周围易燃物","灵魂火通常不蔓延"):
                    hazards+=1
                    if len(near)<8:near.append([x,y,z,neighbor])
    bounds=list(zip(*blocks))
    return {"blocks":len(blocks),"size_xyz":[max(a)-min(a)+1 for a in bounds],
            "materials":count,"designated_support_cell_empty":unsupported,
            "fire_or_lava_face_contacts_to_review":hazards,"contact_examples":near}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("scene");p.add_argument("--wood-baseline")
    a=p.parse_args();data=load(a.scene);report=audit(data)
    if a.wood_baseline:
        before=wood(load(a.wood_baseline));after=wood(data)
        changed=sum(before.get(k)!=after.get(k) for k in before.keys()|after.keys())
        report["changed_wood_cells"]=changed
    print(json.dumps(report,ensure_ascii=False,indent=2))

