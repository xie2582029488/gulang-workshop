"""Generate vanilla block placements from strokes, leaf sprays and explicit blocks."""
import argparse
import gzip
import json
import math
import random
from pathlib import Path
import numpy as np
from palette import read_json, resolve
from light import direction

def load_scene(path):
    rows=read_json(path)["blocks"];blocks={}
    for x,y,z,state in rows:
        p=(x,y,z)
        if not all(type(i) is int for i in p) or p in blocks:
            raise ValueError(f"Duplicate or nonintegral cell {p}")
        blocks[p]=state
    if not blocks:raise ValueError("Empty scene")
    return blocks

def save_scene(path,blocks):
    path=Path(path)
    opener=gzip.open if path.suffix==".gz" else open
    with opener(path,"xt",encoding="utf8") as f:
        json.dump({"blocks":[[*p,m] for p,m in sorted(blocks.items())]},f,separators=(",",":"))

def sweep(blocks,depth,stroke,sun):
    cps=np.asarray(stroke["points"],float)
    if cps.ndim!=2 or cps.shape[1]!=4 or len(cps)<2 or np.any(cps[:,3]<=0):
        raise ValueError("Each stroke needs two or more [x,y,z,radius] points")
    pad=np.vstack([cps[0],cps,cps[-1]]);pieces=[]
    for i in range(1,len(pad)-2):
        a,b,c,d=pad[i-1:i+3]
        t=np.linspace(0,1,max(4,math.ceil(np.linalg.norm(c[:3]-b[:3])*4)),endpoint=False)[:,None]
        pieces.append(.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t**3))
    samples=np.vstack([*pieces,cps[-1]]); xyz=samples[:,:3]
    length=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xyz,axis=0),axis=1))]
    if length[-1]<=0:raise ValueError("Zero-length stroke")
    ramp=stroke["ramp"]
    if not ramp:raise ValueError("Empty material ramp")
    for i,(x,y,z,r) in enumerate(samples):
        center=xyz[i];t=length[i]/length[-1]
        tangent=xyz[min(len(xyz)-1,i+1)]-xyz[max(0,i-1)]
        tangent/=max(np.linalg.norm(tangent),1e-9)
        axis="xyz"[abs(tangent).argmax()]
        longitudinal=(min(6,int(7*t))/6-.5)*stroke.get("along",.16)
        for xx in range(math.floor(x-r),math.ceil(x+r)+1):
         for yy in range(math.floor(y-r),math.ceil(y+r)+1):
          for zz in range(math.floor(z-r),math.ceil(z+r)+1):
            p=(xx,yy,zz);radial=np.asarray(p)-center;cover=r-np.linalg.norm(radial)
            if cover<0 or cover<=depth.get(p,-1):continue
            normal=radial-tangent*(radial@tangent)
            facing=(normal@sun)/max(np.linalg.norm(normal),1e-9)
            value=.5+stroke.get("cross",.45)*facing+longitudinal
            slot=min(len(ramp)-1,max(0,math.floor(value*len(ramp))))
            blocks[p]=ramp[slot].replace("{axis}",axis);depth[p]=cover

def spray(blocks,s,rng,sun):
    c=np.asarray(s["center"]);rx,ry,rz=s["radius"]
    if min(rx,ry,rz)<=0:raise ValueError("Nonpositive spray radius")
    base=rng.uniform(0,2*math.pi);arms=s.get("arms",8)
    def place(p,state):
        blocks.setdefault(tuple(np.floor(p+.5).astype(int).tolist()),state)
    for j in range(arms):
        a=base+2*math.pi*j/arms+rng.uniform(-.16,.16)
        bend=rng.uniform(-.5,.5);rise=rng.uniform(-.45,1);span=rng.uniform(.75,1.22)
        for t in np.linspace(.12,1,max(5,round((rx+rz)*1.1))):
            angle=a+bend*t;d=np.array([math.cos(angle),0,math.sin(angle)])
            p=c+d*[rx,0,rz]*span*t
            p[1]+=ry*(rise*t+.6*math.sin(math.pi*t)-.4*t*t)
            if t>.8 and rng.random()<.23:continue
            facing=["east","south","west","north"][round(angle/(math.pi/2))%4]
            choices=s.get("leaf",["fire_coral[waterlogged=false]","fire_coral_fan[waterlogged=false]","fire_coral_wall_fan[facing={facing},waterlogged=false]"])
            material=rng.choice(choices).replace("{facing}",facing)
            if t>.72 and rng.random()<s.get("tip_fraction",.32):
                tips=s.get("tips",["red_candle","orange_candle"])
                tip=tips[-1] if (d@sun)>.65 and rise>.45 else tips[0]
                material=f"{tip}[candles={rng.choice([1,2,2,3])},lit=false,waterlogged=false]"
            place(p,material)
            if .28<t<.8 and rng.random()<.45:
                side=np.array([-d[2],0,d[0]])*rng.choice([-1,1])
                place(p+side,rng.choice(choices).replace("{facing}",facing))

def build(spec):
    blocks={};depth={};sun=direction(*spec.get("sun",[45,45]))
    for stroke in spec.get("strokes",[]):sweep(blocks,depth,stroke,sun)
    for x,y,z,state in spec.get("blocks",[]):blocks[(x,y,z)]=state
    rng=random.Random(spec.get("seed",0))
    for s in spec.get("sprays",[]):spray(blocks,s,rng,sun)
    for s in set(blocks.values()):resolve(s)
    if not blocks:raise ValueError("Empty scene")
    if any(not all(isinstance(i,(int,np.integer)) for i in p) for p in blocks):raise ValueError("Nonintegral placement")
    return blocks

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("spec");p.add_argument("output")
    a=p.parse_args();blocks=build(read_json(a.spec));save_scene(a.output,blocks);print(len(blocks),"blocks")

