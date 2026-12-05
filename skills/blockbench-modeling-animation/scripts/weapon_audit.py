"""Read-only Cube weapon surface/UV audit; does not establish visual fidelity."""
import argparse,base64,io,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from model_audit import audit
from cube_math import obb,face_frame

NORMALS={'north':[0,0,-1],'south':[0,0,1],'east':[1,0,0],'west':[-1,0,0],'up':[0,1,0],'down':[0,-1,0]}
def check(m,allow_cards=()):
    structural=audit(m,material_side='double');errors=list(structural['errors']);warnings=list(structural['warnings'])
    if structural['meshes']:errors.append('Mesh not allowed')
    groups=list(m.get('groups',[]))
    def walk(nodes):
        for n in nodes:
            if isinstance(n,dict):groups.append(n);walk(n.get('children',[]))
    walk(m.get('outliner',[]))
    if any(max(map(abs,g.get('rotation',[0,0,0])))>1e-8 for g in groups):errors.append('Rotated groups require world-transform audit; unsupported here')
    if errors:return {'valid':False,'errors':errors,'warnings':warnings,'structural':structural}
    images=[np.asarray(Image.open(io.BytesIO(base64.b64decode(t['source'].split(',')[1]))).convert('RGBA')) for t in m['textures']]
    texmap={t.get('uuid'):i for i,t in enumerate(m['textures'])}
    geo={};cardgeo={};missing=[];alpha=[];dens=[];hidden=0
    for e in m['elements']:
        if e.get('type','cube')!='cube':continue
        try:
            g=obb(e)
            if min(g[1])<=0:
                if e['uuid'] not in allow_cards:errors.append(e['name']+': non-solid Cube')
                else:
                    if sum(g[1]==0)!=1 or min(g[1])<0:errors.append(e['name']+': card must have exactly one zero dimension')
                    else:cardgeo[e['uuid']]=g
            else:geo[e['uuid']]=g
        except ValueError as exc:errors.append(e['name']+': '+str(exc))
    for e in m['elements']:
        iscard=e['uuid'] in cardgeo
        if e['uuid'] not in geo and not iscard:continue
        c,h,R=(cardgeo if iscard else geo)[e['uuid']]
        if iscard and sum(f.get('texture') is not None for f in e.get('faces',{}).values())!=1:
            errors.append(e['name']+': double-sided card must enable exactly one face')
        for side,n in NORMALS.items():
            a,u,v=face_frame(side,h);f=e.get('faces',{}).get(side,{})
            if f.get('texture') is None:
                if iscard:continue
                q=np.array([a,a+u,a+u+v,a+v])@R.T+c+np.array(n)@R.T*.0001
                covered=any(k!=e['uuid'] and (np.abs((q-cc)@rr)<=hh+2e-6).all() for k,(cc,hh,rr) in geo.items())
                if covered:hidden+=1
                else:missing.append([e['uuid'],e['name'],side])
                continue
            idx=f['texture'];idx=texmap.get(idx,idx) if isinstance(idx,str) else idx
            image=images[idx];t=m['textures'][idx]
            uw=t.get('uv_width',m.get('resolution',{}).get('width',image.shape[1]));vh=t.get('uv_height',m.get('resolution',{}).get('height',image.shape[0]))
            sx=image.shape[1]/uw;sy=image.shape[0]/vh
            x1,y1,x2,y2=f['uv'];du=abs(x2-x1)*sx;dv=abs(y2-y1)*sy
            rot=f.get('rotation',0)%360
            if rot not in [0,90,180,270]:errors.append(e['name']+': unsupported UV rotation')
            if rot in [90,270]:du,dv=dv,du
            if min(np.linalg.norm(u),np.linalg.norm(v))<=0:
                errors.append(e['name']+': enabled degenerate face');continue
            dens.extend([du/np.linalg.norm(u),dv/np.linalg.norm(v)])
            xx=sorted([x1*sx,x2*sx]);yy=sorted([y1*sy,y2*sy]);tile=image[math.floor(yy[0]):math.ceil(yy[1]-1e-9),math.floor(xx[0]):math.ceil(xx[1]-1e-9)]
            if iscard:
                if not tile.size or not np.isin(tile[:,:,3],[0,255]).all():errors.append(e['name']+': pixel card needs binary alpha')
            elif not tile.size or np.any(tile[:,:,3]!=255):alpha.append([e['uuid'],side])
    if missing:errors.append('Missing faces without single-solid coverage: '+str(len(missing)))
    if alpha:errors.append('Transparent solid faces: '+str(len(alpha)))
    spread=max(dens)/min(dens)-1 if dens and min(dens)>0 else None
    if spread is None or spread>1e-5:errors.append('Unequal physical pixel density')
    return {'valid':not errors,'cubes':structural['cubes'],'meshes':structural['meshes'],'triangles':structural['total_triangles'],'authorized_cards':len(cardgeo),'verified_buried_faces':hidden,'missing_exposed_faces':missing,'transparent_solid_faces':alpha,'pixel_density_spread':spread,'errors':errors,'warnings':warnings,'limits':'Single-OBB sufficient coverage only; no proof of connectivity, all-angle occlusion, Z-fighting, silhouette or performance.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--report',type=Path);p.add_argument('--allow-card',action='append',default=[],help='Explicitly authorized thin blade/decoration Cube UUID')
    a=p.parse_args();r=check(json.loads(a.input.read_text('utf-8-sig')),a.allow_card);r['bytes']=a.input.stat().st_size
    text=json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False)
    if a.report:a.report.write_text(text,encoding='utf8')
    print(text);raise SystemExit(0 if r['valid'] else 1)
if __name__=='__main__':main()
