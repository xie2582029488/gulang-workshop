"""Bake vanilla JSON model geometry and local JAR textures into a Blender preview cache."""
import argparse, json, math, zipfile
from pathlib import Path
from functools import lru_cache
import numpy as np
from palette import resolve
from build import load_scene

def clean(s):return s.removeprefix('minecraft:')
@lru_cache(None)
def resource(p):return json.loads(jar.read('assets/minecraft/'+p+'.json'))
@lru_cache(None)
def model(s):
    d=resource('models/'+clean(s));base=model(d['parent']) if 'parent' in d and not 'builtin/' in d['parent'] else {}
    return {**base,**d,'textures':{**base.get('textures',{}),**d.get('textures',{})}}
def test(condition,props):
    for k,v in condition.items():
        if k=='OR':
            if not any(test(a,props) for a in v):return False
        elif k=='AND':
            if not all(test(a,props) for a in v):return False
        elif props.get(k) not in v.split('|'): return False
    return True
def groups(n,props):
    st=resource('blockstates/'+n)
    if 'variants' in st:
        entries=[v for k,v in st['variants'].items() if test(dict(t.split('=') for t in k.split(',') if t),props)]
    else:entries=[v['apply'] for v in st['multipart'] if test(v.get('when',{}),props)]
    return [v if isinstance(v,list) else [v] for v in entries]
def texref(m,s):
    if s in m.get('textures',{}):s=m['textures'][s]
    while s.startswith('#'):s=m['textures'][s[1:]]
    return clean(s)
def facegeom(lo,hi,f):
    x,y,z=lo;X,Y,Z=hi
    return {'north':[(X,Y,z),(x,Y,z),(X,y,z)],'south':[(x,Y,Z),(X,Y,Z),(x,y,Z)],'east':[(X,Y,Z),(X,Y,z),(X,y,Z)],'west':[(x,Y,z),(x,Y,Z),(x,y,z)],'up':[(x,Y,z),(X,Y,z),(x,Y,Z)],'down':[(x,y,Z),(X,y,Z),(x,y,z)]}[f]
def uvdefault(lo,hi,f):
    x,y,z=lo;X,Y,Z=hi
    return {'down':[x,16-Z,X,16-z],'up':[x,z,X,Z],'north':[16-X,16-Y,16-x,16-y],'south':[x,16-Y,X,16-y],'west':[z,16-Y,Z,16-y],'east':[16-Z,16-Y,16-z,16-y]}[f]
def rot(axis,a):
    a=math.radians(a);i='xyz'.index(axis);j=(i+1)%3;k=(i+2)%3
    m=np.eye(3);m[j,j]=m[k,k]=math.cos(a);m[k,j]=math.sin(a);m[j,k]=-math.sin(a);return m
@lru_cache(None)
def parse(s):
    r=resolve(s)
    return r['id'][10:],r['properties']

@lru_cache(None)
def faces(s):
    n,p=parse(s); out=[]
    for opts in groups(n,p):
        opt=opts[0];m=model(opt['model']);tm=rot('y',-opt.get('y',0))@rot('x',-opt.get('x',0))
        for e in m.get('elements',[]):
            lo=e['from'];hi=e['to']
            for f,fd in e['faces'].items():
                pp=np.array(facegeom(lo,hi,f),float);a,b,c=pp;pp=np.array([a,c,c+b-a,b])
                if 'rotation' in e:
                    rr=e['rotation'];axis=rr['axis'];ang=rr['angle'];o=np.array(rr['origin'])
                    sc=np.ones(3)
                    if rr.get('rescale'):sc[:]=1/np.cos(np.radians(ang));sc['xyz'.index(axis)]=1
                    pp=((pp-o)@rot(axis,ang).T)*sc+o
                pp=((pp-8)@tm.T+8)/16
                uv=fd.get('uv',uvdefault(lo,hi,f));u,v,U,V=uv;uv=np.array([(u,v),(u,V),(U,V),(U,v)],float)/16
                uv=np.roll(uv,fd.get('rotation',0)//90,axis=0);uv[:,1]=1-uv[:,1]
                dr=None
                if 'cullface' in fd:
                    d={'north':[0,0,-1],'south':[0,0,1],'east':[1,0,0],'west':[-1,0,0],'up':[0,1,0],'down':[0,-1,0]}[fd['cullface']]
                    dr=np.rint(tm@d).astype(int).tolist()
                tex=texref(m,fd['texture']).split('/')[-1]
                out.append((pp,uv,dr,tex))
    return out
"""Produce a geometry cache with the actual state outlines; flag entity-only models."""
def bake(scene_path,client,cache):
    global jar
    from PIL import Image
    import io
    cache=Path(cache)
    cache.mkdir(parents=True,exist_ok=True)
    world=load_scene(scene_path)
    if (cache/"mesh.npz").exists():raise FileExistsError(cache/"mesh.npz")
    verts=[];uvs=[];mats=[];textures={};fallback=set()
    states={s:resolve(s) for s in set(world.values())}
    with zipfile.ZipFile(client) as jar:
        if json.loads(jar.read("version.json"))["world_version"]!=3955:
            raise ValueError("A Java 1.21.1 client JAR is required")
        model.cache_clear();resource.cache_clear();faces.cache_clear()
        for (x,y,z),s in world.items():
            r=states[s];n=r["id"][10:]
            if n=="light":continue
            geometry=faces(s)
            if not geometry:
                if n=="moving_piston":continue
                if groups(n,r["properties"]) and any(model(o["model"]).get("elements") for group in groups(n,r["properties"]) for o in group):
                    continue
                if not groups(n,r["properties"]):continue
                fallback.add(n)
                # Missing block-entity/fluid geometry is represented by a visible colour proxy.
                geometry=[]
                for face,dr in [('down',(0,-1,0)),('up',(0,1,0)),('east',(1,0,0)),('west',(-1,0,0)),('north',(0,0,-1)),('south',(0,0,1))]:
                    a,b,c=np.array(facegeom([0,0,0],[1,1,1],face),float)
                    geometry.append((np.array([a,c,c+b-a,b]),np.array([[0,1],[0,0],[1,0],[1,1]]),dr,'proxy_'+n))
            for vs,uv,delta,tex in geometry:
                if delta:
                    neighbor=world.get((x+delta[0],y+delta[1],z+delta[2]))
                    if neighbor is not None:
                        other=states[neighbor]["id"][10:]
                        if other.endswith(('_wool','_wood','_log','_planks','_coral_block')) or other in ('stone','cobblestone','bricks'):
                            continue
                if tex not in textures:
                    textures[tex]=len(textures)
                    if tex.startswith('proxy_'):Image.new('RGB',(16,16),r["hex"] or "#808080").save(cache/(tex+".png"))
                    else:
                        im=Image.open(io.BytesIO(jar.read("assets/minecraft/textures/block/"+tex+".png"))).convert("RGBA")
                        if im.height>im.width:im=im.crop((0,0,im.width,im.width))
                        tint={'grass_block_top':(145,189,89),'grass_block_side_overlay':(145,189,89),'oak_leaves':(119,171,47),'acacia_leaves':(119,171,47),'birch_leaves':(128,167,85),'spruce_leaves':(97,153,97),'dark_oak_leaves':(119,171,47),'jungle_leaves':(119,171,47),'mangrove_leaves':(119,171,47),'short_grass':(145,189,89),'fern':(145,189,89),'vine':(119,171,47)}.get(tex)
                        if tint:
                            arr=np.array(im);arr[:,:,:3]=(arr[:,:,:3]*(np.array(tint)/255)).astype('uint8');im=Image.fromarray(arr)
                        im.save(cache/(tex+".png"))
                q=vs+[x-.5,y,z-.5];verts.append(q[:,[0,2,1]]*[1,-1,1]);uvs.append(uv);mats.append(textures[tex])
    if not verts:raise ValueError("No visible geometry")
    np.savez(cache/'mesh.npz',v=np.array(verts,'f'),uv=np.array(uvs,'f'),m=np.array(mats,'i'),names=list(textures))
    print("Faces",len(verts),"; colour proxies:",sorted(fallback))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scene');p.add_argument('client_jar');p.add_argument('cache')
    a=p.parse_args();bake(a.scene,a.client_jar,a.cache)

