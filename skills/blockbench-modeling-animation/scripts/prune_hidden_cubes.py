"""Conservative whole-volume hidden-Cube removal; dry run unless --output is given.

Only opaque closed solid Cubes are occluders. Coverage of a union is certified
by recursive convex subboxes, never by point samples or screenshots. Requires
numpy and Pillow. Unsupported transforms/animations are refused.
"""
import argparse,base64,copy,hashlib,io,itertools,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from cube_math import obb

SIDES=('north','south','east','west','up','down')
SIGNS=np.array(list(itertools.product([-1.,1.],repeat=3)))

def hierarchy(m):
    groups={g['uuid']:g for g in m.get('groups',[])};parents={};disabled=set()
    def walk(nodes,chain=(),blocked=False):
        for n in nodes:
            if isinstance(n,str):
                if n in parents:raise ValueError('Repeated outliner element reference')
                parents[n]=chain
                if blocked:disabled.add(n)
                continue
            g={**groups.get(n['uuid'],{}),**n}
            if any(abs(v)>1e-9 for v in g.get('rotation',[0,0,0])):
                raise ValueError('Rotated groups need world-transform support; no deletion performed')
            if any(abs(v-1)>1e-9 for v in g.get('scale',[1,1,1])):
                raise ValueError('Scaled groups unsupported')
            walk(n.get('children',[]),chain+(n['uuid'],),blocked or g.get('visibility') is False or g.get('export') is False)
    walk(m.get('outliner',[]));return parents,disabled

def opaque_hosts(m,disabled):
    textures=m.get('textures',[]);byid={t.get('uuid'):i for i,t in enumerate(textures)};images={};hosts=set();reasons={}
    for e in m['elements']:
        uid=e['uuid'];reason=None
        if uid in disabled or e.get('visibility') is False or e.get('export') is False:reason='hidden/non-exported'
        elif e.get('type','cube')!='cube':reason='not Cube'
        else:
            try:
                _,h,_=obb(e)
                if min(h)<=0:raise ValueError('thin/invalid geometry')
                for side in SIDES:
                    f=e.get('faces',{}).get(side,{})
                    idx=f.get('texture')
                    if idx is None or isinstance(idx,bool):raise ValueError('open/untextured face')
                    if isinstance(idx,str):idx=byid.get(idx,int(idx) if idx.isdigit() else -1)
                    if not isinstance(idx,int) or not 0<=idx<len(textures):raise ValueError('unknown texture')
                    t=textures[idx]
                    if t.get('visible') is False or t.get('opacity',1)!=1:raise ValueError('texture visibility/opacity')
                    if idx not in images:
                        if not t.get('source','').startswith('data:image/png;base64,'):raise ValueError('embedded PNG required')
                        images[idx]=np.asarray(Image.open(io.BytesIO(base64.b64decode(t['source'].split(',')[1]))).convert('RGBA'))
                    im=images[idx];uw=t.get('uv_width',m.get('resolution',{}).get('width',im.shape[1]));vh=t.get('uv_height',m.get('resolution',{}).get('height',im.shape[0]))
                    if min(uw,vh)<=0:raise ValueError('invalid UV dimensions')
                    x1,y1,x2,y2=f['uv'];xs=sorted([x1*im.shape[1]/uw,x2*im.shape[1]/uw]);ys=sorted([y1*im.shape[0]/vh,y2*im.shape[0]/vh])
                    if xs[0]<0 or ys[0]<0 or xs[1]>im.shape[1]+1e-8 or ys[1]>im.shape[0]+1e-8 or xs[1]<=xs[0] or ys[1]<=ys[0]:raise ValueError('UV outside/degenerate')
                    alpha=im[math.floor(ys[0]):math.ceil(ys[1]-1e-9),math.floor(xs[0]):math.ceil(xs[1]-1e-9),3]
                    if not alpha.size or np.any(alpha!=255):raise ValueError('alpha hole/translucent face')
            except (ValueError,KeyError,TypeError,IndexError) as exc:reason=str(exc)
        if reason:reasons[uid]=reason
        else:hosts.add(uid)
    return hosts,reasons

def certify(candidate,hosts,margin=1e-4,max_depth=12,max_nodes=8191):
    """A convex subbox lies inside one convex host iff all 8 corners do.

    A union is accepted only when every subbox gets its own complete-volume
    containment witness. Unresolved cells remain unknown, including touching
    host seams with no positive overlap. Return host witnesses that must survive.
    """
    c,h,R=candidate;nodes=0;used=set()
    def visit(lo,hi,depth,near):
        nonlocal nodes
        nodes+=1
        if nodes>max_nodes:return False
        points=((lo+hi)/2+SIGNS*(hi-lo)/2)@R.T+c
        for uid,(cc,hh,rr) in near:
            if np.all(abs((points-cc)@rr)<=hh-margin):used.add(uid);return True
        if depth>=max_depth:return False
        qmin=points.min(0);qmax=points.max(0)
        near=[(uid,g) for uid,g in near if np.all(g[0]+abs(g[2])@g[1]>=qmin) and np.all(g[0]-abs(g[2])@g[1]<=qmax)]
        if not near:return False
        axis=int(np.argmax(hi-lo));mid=(lo[axis]+hi[axis])/2;left=hi.copy();left[axis]=mid;right=lo.copy();right[axis]=mid
        return visit(lo,left,depth+1,near) and visit(right,hi,depth+1,near)
    covered=visit(-h,h,0,list(hosts))
    return covered,sorted(used) if covered else [],nodes

def plan(m,protect=(),only=(),cross_groups=False,margin=1e-4,max_depth=12):
    if m.get('animations'):raise ValueError('Animated model: use a static review copy; removal across poses is not proven')
    if not math.isfinite(margin) or margin<=0:raise ValueError('margin must be positive')
    if not 0<=max_depth<=20:raise ValueError('max_depth must be 0..20')
    ids=[e['uuid'] for e in m['elements']]
    if len(set(ids))!=len(ids):raise ValueError('Duplicate element UUID')
    parents,disabled=hierarchy(m)
    if set(parents)!=set(ids):raise ValueError('Missing or unknown outliner element references')
    if any(any(abs(v-1)>1e-9 for v in e.get(k,[1,1,1])) for e in m['elements'] for k in ['scale','stretch']):raise ValueError('Element scale/stretch unsupported')
    hostids,reasons=opaque_hosts(m,disabled);geo={};skipped={}
    for e in m['elements']:
        u=e['uuid']
        try:
            if e.get('type','cube')!='cube' or u in disabled or e.get('visibility') is False or e.get('export') is False:raise ValueError('non-rendered/non-Cube')
            g=obb(e)
            if not all(np.isfinite(v).all() for v in g) or min(g[1])<=0:raise ValueError('non-solid/invalid')
            geo[u]=g
        except ValueError as exc:skipped[u]=str(exc)
    protected=set(protect);only=set(only)
    if (protected|only)-set(ids):raise ValueError('Unknown requested UUID')
    locked=set(protected);removed=set();proof=[];suspects=[]
    byid={e['uuid']:e for e in m['elements']}
    for uid in sorted(geo,key=lambda u:float(np.prod(geo[u][1]))):
        if uid in locked or (only and uid not in only):continue
        a=geo[uid];extent=abs(a[2])@a[1]
        hosts=[(k,geo[k]) for k in sorted(hostids & geo.keys()-removed-{uid})
               if (cross_groups or parents.get(k,())==parents.get(uid,())) and np.all(abs(a[0]-geo[k][0])<=extent+abs(geo[k][2])@geo[k][1])]
        if not hosts:continue
        yes,witness,nodes=certify(a,hosts,margin,max_depth)
        if yes:
            removed.add(uid);locked.update(witness)
            proof.append({'uuid':uid,'name':byid[uid].get('name'),'opaque_retained_hosts':witness,'certified_subdivision_nodes':nodes})
        else:
            # Triage only: point coverage cannot authorize deletion.
            samples=np.array(list(itertools.product([-1,0,1],repeat=3)))*a[1]@a[2].T+a[0]
            coverage=np.zeros(len(samples),bool)
            for _,(cc,hh,rr) in hosts:coverage|=np.all(abs((samples-cc)@rr)<=hh-margin,axis=1)
            if coverage.mean()>=.7:suspects.append({'uuid':uid,'name':byid[uid].get('name'),'sample_fraction':float(coverage.mean()),'action':'keep; insufficient full-volume evidence'})
    out=copy.deepcopy(m);out['elements']=[e for e in out['elements'] if e['uuid'] not in removed]
    def prune(nodes):
        return [dict(n,children=prune(n.get('children',[]))) if isinstance(n,dict) else n for n in nodes if not isinstance(n,str) or n not in removed]
    out['outliner']=prune(out.get('outliner',[]))
    for key in ['groups','collections']:
        for g in out.get(key,[]):
            if 'children' in g:g['children']=prune(g['children'])
    triangles=lambda model:2*sum(f.get('texture') is not None for e in model['elements'] if e.get('type','cube')=='cube' for f in e.get('faces',{}).values())
    report={'removed':proof,'removed_count':len(removed),'kept_witnesses':sorted(locked-protected),'review_candidates':suspects,'ineligible_occluders':reasons,'skipped_candidates':skipped,'before_elements':len(m['elements']),'after_elements':len(out['elements']),'before_cube_triangles':triangles(m),'after_cube_triangles':triangles(out),'margin':margin,'cross_groups_static':cross_groups,'limit':'Only fully embedded volume certified. Enclosed cavities, open shells, alpha hosts, rotated groups and animations need separate review. No FPS claim.'}
    assert not removed.intersection(locked)
    return out,report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--report',required=True,type=Path);p.add_argument('--output',type=Path,help='New candidate file; never overwrites');p.add_argument('--protect',action='append',default=[]);p.add_argument('--only',action='append',default=[]);p.add_argument('--static-cross-groups',action='store_true');p.add_argument('--margin',type=float,default=1e-4);p.add_argument('--max-depth',type=int,default=12);a=p.parse_args()
    paths=[a.input.resolve(),a.report.resolve()]+([a.output.resolve()] if a.output else [])
    if len(set(paths))!=len(paths):p.error('Input/report/output paths must differ')
    if a.output and a.output.exists():p.error('Output exists; choose a new candidate path')
    if a.report.exists():p.error('Report exists; choose a new report path')
    raw=a.input.read_bytes();m=json.loads(raw.decode('utf-8-sig'))
    out,r=plan(m,a.protect,a.only,a.static_cross_groups,a.margin,a.max_depth);r['input_sha256']=hashlib.sha256(raw).hexdigest();r['dry_run']=a.output is None
    if a.output:a.output.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf8');r['output_bytes']=a.output.stat().st_size
    a.report.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps({k:r[k] for k in ['removed_count','before_elements','after_elements','dry_run']},ensure_ascii=False))
if __name__=='__main__':main()
