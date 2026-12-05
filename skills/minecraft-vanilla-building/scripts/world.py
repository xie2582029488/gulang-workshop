"""Export a new flat Java 1.21.1 display world and read its saved build back."""
import argparse
import collections
import gzip
import math
import os
from pathlib import Path
import struct
import io
import time
import zipfile
import zlib
import numpy as np
from build import load_scene
from palette import resolve, state_name
from nbt import B,C,I,L,LA,LS,S,root,packed,pack,readnbt

def state(s):
    r=resolve(s)
    d={"Name":S(r["id"])}
    if r["properties"]:d["Properties"]=C({k:S(v) for k,v in r["properties"].items()})
    return d

def flat(y):
    if y==-64:return "bedrock"
    if y<58:return "stone"
    if y<61:return "dirt"
    return "grass_block" if y==61 else "air"

def chunk(cx,cz,sections):
    result=[]
    for sy in range(-4,20):
        props=sections.get(sy,{})
        names=[props.get(i,flat(sy*16+i//256)) for i in range(4096)]
        palette=list(dict.fromkeys(names));idx={s:j for j,s in enumerate(palette)}
        entries=[]
        for s in palette:
            if s=="air":entries.append({"Name":S("minecraft:air")})
            else:entries.append(state(s))
        bs={"palette":LS(10,entries)}
        if len(palette)>1:bs["data"]=LA(packed([idx[n] for n in names],max(4,(len(palette)-1).bit_length())))
        result.append({"Y":B(sy),"block_states":C(bs),"biomes":C({"palette":LS(8,["minecraft:plains"])})})
    return root({"DataVersion":I(3955),"xPos":I(cx),"zPos":I(cz),"yPos":I(-4),"Status":S("minecraft:full"),
        "isLightOn":B(0),"LastUpdate":L(0),"InhabitedTime":L(0),"sections":LS(10,result),"Heightmaps":C({}),
        "structures":C({"starts":C({}),"References":C({})}),"PostProcessing":LS(9,[(2,[]) for _ in range(24)]),
        "block_entities":LS(10,[]),"block_ticks":LS(10,[]),"fluid_ticks":LS(10,[])})

def level(name,spawn,daytime):
    layers=[{"block":S("minecraft:"+b),"height":I(h)} for b,h in [("bedrock",1),("stone",121),("dirt",3),("grass_block",1)]]
    dims={"minecraft:overworld":C({"type":S("minecraft:overworld"),"generator":C({"type":S("minecraft:flat"),
          "settings":C({"biome":S("minecraft:plains"),"layers":LS(10,layers),"features":B(0),"lakes":B(0),"structure_overrides":LS(8,[])})})})}
    for dim,setting,source in [("the_nether","nether",{"type":S("minecraft:multi_noise"),"preset":S("minecraft:nether")}),("the_end","end",{"type":S("minecraft:the_end")})]:
        dims["minecraft:"+dim]=C({"type":S("minecraft:"+dim),"generator":C({"type":S("minecraft:noise"),"settings":S("minecraft:"+setting),"biome_source":C(source)})})
    x,z=spawn
    data={"DataVersion":I(3955),"version":I(19133),"Version":C({"Name":S("1.21.1"),"Id":I(3955),"Series":S("main"),"Snapshot":B(0)}),
          "LevelName":S(name),"GameType":I(1),"initialized":B(1),"allowCommands":B(1),"SpawnX":I(x),"SpawnY":I(62),"SpawnZ":I(z),
          "SpawnAngle":(5,180.),"DayTime":L(daytime),"Time":L(daytime),"LastPlayed":L(int(time.time()*1000)),
          "GameRules":C({k:S(v) for k,v in {"spawnRadius":"0","doMobSpawning":"false","doDaylightCycle":"false","doFireTick":"false","doWeatherCycle":"false","randomTickSpeed":"0"}.items()}),
          "WorldGenSettings":C({"seed":L(7084),"generate_features":B(0),"bonus_chest":B(0),"dimensions":C(dims)}),
          "DataPacks":C({"Enabled":LS(8,["vanilla"]),"Disabled":LS(8,[])}),"enabled_features":LS(8,["minecraft:vanilla"])}
    return gzip.compress(root({"Data":C(data)}))

def region(chunks):
    head=bytearray(8192);body=bytearray()
    for i,raw in sorted(chunks.items()):
        compressed=zlib.compress(raw);size=math.ceil((5+len(compressed))/4096)
        if size>255:raise ValueError("Chunk requires external storage")
        offset=2+len(body)//4096
        head[i*4:i*4+4]=pack("I",offset*256+size)
        head[4096+i*4:4100+i*4]=pack("I",int(time.time()))
        body.extend((pack("iB",len(compressed)+1,2)+compressed).ljust(size*4096,b"\0"))
    return head+body

def read_world(path):
    blocks={}
    with zipfile.ZipFile(path) as z:
        if z.testzip():raise ValueError("Damaged ZIP")
        levels=[k for k in z.namelist() if k.endswith("/level.dat")]
        if len(levels)!=1:raise ValueError("Expected a single world")
        if readnbt(gzip.decompress(z.read(levels[0])))["Data"]["DataVersion"]!=3955:raise ValueError("Version mismatch")
        prefix=levels[0][:-9]+"region/"
        for name in z.namelist():
            if not name.startswith(prefix) or not name.endswith(".mca"):continue
            buf=z.read(name)
            for i in range(1024):
                loc=int.from_bytes(buf[i*4:i*4+4],"big")
                if not loc:continue
                at=(loc//256)*4096;size=int.from_bytes(buf[at:at+4],"big")
                if buf[at+4]!=2 or size+4>4096*(loc%256):raise ValueError("Invalid chunk record")
                c=readnbt(zlib.decompress(buf[at+5:at+4+size]))
                for sec in c["sections"]:
                    y0=sec["Y"]*16
                    if y0+15<62:continue
                    bs=sec["block_states"];pal=[state_name(v["Name"],v.get("Properties",{})) for v in bs["palette"]]
                    if pal==["minecraft:air"]:continue
                    bits=max(4,(len(pal)-1).bit_length());per=64//bits
                    for j in range(4096):
                        y=y0+j//256
                        if y<62:continue
                        idx=(bs["data"][j//per]>>(j%per*bits))&((1<<bits)-1) if len(pal)>1 else 0
                        if pal[idx]!="minecraft:air":
                            blocks[c["xPos"]*16+j%16,y-62,c["zPos"]*16+j//16%16]=pal[idx]
    return blocks

def export(blocks,path,name,daytime,portal,light):
    path=Path(path)
    if path.exists():raise FileExistsError(path)
    sections=collections.defaultdict(lambda:collections.defaultdict(dict))
    materials={s:resolve(s) for s in set(blocks.values())}
    for s,r in materials.items():
        if r["permit"]=="须事先允许" and not portal:raise ValueError("Portal requires explicit approval")
        if r["permit"]=="仅补光" and not light:raise ValueError("Enable invisible light only for requested fill lighting")
    for (x,y,z),s in blocks.items():
        if not 0<=y<=257:raise ValueError("Local Y must be between 0 and 257 (ground surface +62)")
        wy=y+62;sections[x//16,z//16][wy//16][(wy%16)*256+(z%16)*16+x%16]=s
    regions=collections.defaultdict(dict)
    for (cx,cz),v in sections.items():regions[cx//32,cz//32][cx%32+32*(cz%32)]=chunk(cx,cz,v)
    xs,ys,zs=zip(*blocks);spawn=((min(xs)+max(xs))//2,max(zs)+max(8,(max(ys)-min(ys))//2))
    with io.BytesIO() as pending:

        with zipfile.ZipFile(pending,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("Build/level.dat",level(name,spawn,daytime))
            for (x,y),v in regions.items():z.writestr(f"Build/region/r.{x}.{y}.mca",region(v))
        expected={p:state_name(materials[s]["id"],materials[s]["properties"]) for p,s in blocks.items()}
        if expected!=read_world(pending):raise ValueError("Saved positions or states differ")
        pending.seek(0)
        with path.open("xb") as dest:
            import shutil
            shutil.copyfileobj(pending,dest)
    return len(blocks)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("scene");p.add_argument("output");p.add_argument("--name",default="方块建筑")
    p.add_argument("--daytime",type=int,default=3300);p.add_argument("--allow-portals",action="store_true");p.add_argument("--fill-light",action="store_true")
    a=p.parse_args();print("Verified",export(load_scene(a.scene),a.output,a.name,a.daytime,a.allow_portals,a.fill_light),"blocks")

