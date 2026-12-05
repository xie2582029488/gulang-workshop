"""Read-only structural audit for static/mixed bbmodels; no visual or FPS claims."""
import argparse,base64,io,json,math
from collections import Counter
from pathlib import Path
from PIL import Image

def load(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def finite(values):return all(isinstance(x,(int,float)) and math.isfinite(x) for x in values)
def audit(m,thin_limit=0,material_side='unknown'):
    errors=[];warnings=[];textures=m.get('textures',[]);texmap={t.get('uuid'):i for i,t in enumerate(textures) if t.get('uuid')}
    sizes=[]
    for i,t in enumerate(textures):
        try:
            source=t.get('source','')
            if not source.startswith('data:image/png;base64,'):raise ValueError('Embedded PNG required')
            image=Image.open(io.BytesIO(base64.b64decode(source.split(',',1)[1],validate=True)));image.load()
            uvw=t.get('uv_width',m.get('resolution',{}).get('width',image.width));uvh=t.get('uv_height',m.get('resolution',{}).get('height',image.height))
            if not finite([uvw,uvh]) or min(uvw,uvh)<=0:raise ValueError('Invalid UV dimensions')
            sizes.append({'image':list(image.size),'uv':[uvw,uvh]})
        except Exception as exc:errors.append(f'texture {i}: {exc}');sizes.append(None)
    elements=m.get('elements',[]);ids=[e.get('uuid') for e in elements]
    if None in ids or len(set(ids))!=len(ids):errors.append('Missing/duplicate element UUID')
    refs=[];groups={g['uuid'] for g in m.get('groups',[]) if g.get('uuid')};tree_groups=set()
    def walk(nodes):
        for n in nodes:
            if isinstance(n,str):refs.append(n)
            elif isinstance(n,dict):
                if n.get('uuid') in tree_groups:errors.append('Repeated outliner group UUID')
                tree_groups.add(n.get('uuid'))
                if not n.get('name') and n.get('uuid') not in groups:errors.append('Outliner group lacks metadata: '+str(n.get('uuid')))
                walk(n.get('children',[]))
            else:errors.append('Invalid outliner node')
    walk(m.get('outliner',[]))
    if set(refs)!=set(ids) or len(refs)!=len(ids):errors.append('Outliner element references are missing/duplicated/unknown')
    counts=Counter();cube_faces=mesh_polygons=mesh_triangles=cards=0;dual=[];uv_outside=[]
    pairs=[('west','east'),('down','up'),('north','south')]
    for e in elements:
        typ=e.get('type','cube');counts[typ]+=1;name=e.get('name',e.get('uuid','?'))
        if not finite(e.get('rotation',[0,0,0])+e.get('origin',[0,0,0])):errors.append(name+': invalid transform')
        if typ=='cube':
            size=[b-a for a,b in zip(e.get('from',[]),e.get('to',[]))]
            if len(size)!=3 or not finite(size) or min(size)<0 or size.count(0)>1:errors.append(name+': invalid Cube dimensions');continue
            cards+=size.count(0)==1;axis=min(range(3),key=lambda k:size[k]);enabled=[k for k,f in e.get('faces',{}).items() if f.get('texture') is not None]
            cube_faces+=len(enabled)
            if size[axis]<=thin_limit and all(e.get('faces',{}).get(k,{}).get('texture') is not None for k in pairs[axis]):dual.append({'uuid':e['uuid'],'name':name,'axis':axis,'thickness':size[axis]})
        elif typ=='mesh':
            if any(len(p)!=3 or not finite(p) for p in e.get('vertices',{}).values()):errors.append(name+': invalid Mesh vertex')
        else:warnings.append(name+': unsupported element type '+str(typ));continue
        for key,f in e.get('faces',{}).items():
            if f.get('texture') is None:continue
            idx=f['texture'];idx=texmap.get(idx,idx) if isinstance(idx,str) else idx
            if not isinstance(idx,int) or isinstance(idx,bool) or not 0<=idx<len(textures):errors.append(name+': invalid texture reference');continue
            if typ=='mesh':
                vi=f.get('vertices',[]);uv=f.get('uv',{})
                if len(vi) not in [3,4] or len(set(vi))!=len(vi) or any(k not in e.get('vertices',{}) or k not in uv for k in vi):errors.append(name+': invalid Mesh face '+str(key));continue
                mesh_polygons+=1;mesh_triangles+=len(vi)-2;points=[uv[k] for k in vi]
            else:
                uv=f.get('uv',[])
                if len(uv)!=4:errors.append(name+': invalid Cube UV');continue
                points=[uv[:2],uv[2:]]
            if any(len(p)!=2 or not finite(p) for p in points):errors.append(name+': nonfinite UV');continue
            if sizes[idx]:
                w,h=sizes[idx]['uv']
                if any(x<-.001 or y<-.001 or x>w+.001 or y>h+.001 for x,y in points):uv_outside.append([e['uuid'],str(key)])
    if dual:warnings.append(('Duplicate layers likely with double-sided material' if material_side=='double' else 'Opposite thin faces: check actual material side')+f': {len(dual)}')
    if uv_outside:warnings.append(f'UV outside declared range (may be intentional tiling): {len(uv_outside)}')
    return {'valid':not errors,'errors':errors,'warnings':warnings,'cubes':counts['cube'],'meshes':counts['mesh'],'zero_thickness_cards':cards,'enabled_cube_faces':cube_faces,'mesh_polygons':mesh_polygons,'mesh_triangles':mesh_triangles,'total_triangles':cube_faces*2+mesh_triangles,'textures':sizes,'thin_opposite_faces':dual,'uv_outside':uv_outside,'material_side_evidence':material_side,'visual_review_required':True,'performance_measured':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input');p.add_argument('--thin-limit',type=float,default=0);p.add_argument('--material-side',choices=['unknown','double','front'],default='unknown');p.add_argument('--report')
    a=p.parse_args()
    if a.thin_limit<0:p.error('thin-limit must be nonnegative')
    r=audit(load(a.input),a.thin_limit,a.material_side);r['bytes']=Path(a.input).stat().st_size
    if a.report:
        out=Path(a.report)
        if out.exists():raise FileExistsError(out)
        out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['valid'] else 1)
if __name__=='__main__':main()
