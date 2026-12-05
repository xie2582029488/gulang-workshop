"""Read-only three-way preservation check: baseline, live snapshot, candidate.

No merging, editor writes or permission inference. Embedded textures with stable UUIDs
and unchanged UV usage support per-pixel checking. Repacking needs explicit review.
Exit 0: checked manual changes retained; 2: conflict/error; 3: incomplete coverage.
"""
import argparse,base64,copy,io,json,math
from pathlib import Path
import numpy as np
from PIL import Image

MISSING=object()
DEFAULTS={'type':'cube','rotation':[0,0,0],'origin':[0,0,0],
          'inflate':0,'visibility':True,'mirror_uv':False,'rescale':False,'box_uv':False}
UI={'selected','isOpen','uuid'}

def equal(a,b):
    if a is MISSING or b is MISSING:return a is b
    if isinstance(a,bool) or isinstance(b,bool):return type(a) is type(b) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):
        return math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-9)
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
    return type(a) is type(b) and a==b

def pixel_image(t):
    src=t.get('source','')
    if not src.startswith('data:'):raise ValueError('Only embedded textures can be compared automatically')
    with Image.open(io.BytesIO(base64.b64decode(src.split(',',1)[1]))) as im:
        return np.asarray(im.convert('RGBA')).copy()

def normalize(m,label,reviews):
    textures={};texture_ids=[]
    for i,t in enumerate(m.get('textures',[])):
        key=t.get('uuid')
        if not key:
            key='index:'+str(i);reviews.append({'code':'texture_identity_missing','input':label,'texture':key})
        if key in textures:raise ValueError('Duplicate texture identity: '+key)
        textures[key]=t;texture_ids.append(key)
    def texid(value):
        if type(value) is int and 0<=value<len(texture_ids):return texture_ids[value]
        return value
    elements={};groups={};parents={};usage={}
    for e in m.get('elements',[]):
        uid=e.get('uuid')
        if not uid or uid in elements:raise ValueError('Missing or duplicate element UUID')
        d={**copy.deepcopy(DEFAULTS),**{k:copy.deepcopy(v) for k,v in e.items() if k not in UI}}
        d['faces']={}
        for f,v in e.get('faces',{}).items():
            q={'rotation':0,**copy.deepcopy(v)};q['texture']=texid(q.get('texture'));d['faces'][f]=q
            if q['texture'] is not None:
                usage.setdefault(q['texture'],{})[uid+'/'+f]=q
        elements[uid]=d
    for g in m.get('groups',[]):
        uid=g.get('uuid')
        if not uid or uid in groups:raise ValueError('Missing or duplicate group UUID')
        groups[uid]={k:copy.deepcopy(v) for k,v in g.items() if k not in UI|{'children'}}
    seen=set()
    def walk(n,parent):
        uid=n if isinstance(n,str) else n.get('uuid')
        if not uid or uid in seen:raise ValueError('Missing or duplicate outliner reference')
        seen.add(uid);parents[uid]=parent
        if isinstance(n,str):
            if uid not in elements:raise ValueError('Outliner references unknown element')
            return
        groups.setdefault(uid,{}).update({k:copy.deepcopy(v) for k,v in n.items() if k not in UI|{'children'}})
        for ch in n.get('children',[]):walk(ch,uid)
    for n in m.get('outliner',[]):walk(n,None)
    for uid in elements:
        if uid not in seen:reviews.append({'code':'unparented_element','input':label,'uuid':uid})
    for g in groups.values():
        for k,v in {'origin':[0,0,0],'rotation':[0,0,0],'visibility':True}.items():g.setdefault(k,v)
    animations={}
    for a in m.get('animations',[]):
        key=a.get('uuid')
        if not key:raise ValueError('Animation UUID missing; map identities before checking')
        if key in animations:raise ValueError('Duplicate animation UUID')
        animations[key]={k:copy.deepcopy(v) for k,v in a.items() if k not in UI}
    # Format and shared texture resolution affect interpretation even with identical face UVs.
    settings={k:copy.deepcopy(m[k]) for k in ('meta','resolution','overrides','animation_variable_placeholders') if k in m}
    return {'elements':elements,'groups':groups,'parents':parents,'animations':animations,
            'settings':settings,'textures':textures,'usage':usage}

def check(baseline,live,candidate):
    reviews=[];conflicts=[];manual_fields=0;manual_pixels=0
    b,l,c=[normalize(m,name,reviews) for name,m in [('baseline',baseline),('live',live),('candidate',candidate)]]
    def fields(a,x,y,path):
        nonlocal manual_fields
        if equal(a,x):return
        if isinstance(x,dict) and (isinstance(a,dict) or a is MISSING) and isinstance(y,dict):
            a={} if a is MISSING else a
            for k in sorted(a.keys()|x.keys()):fields(a.get(k,MISSING),x.get(k,MISSING),y.get(k,MISSING),path+'/'+str(k))
        else:
            manual_fields+=1
            if not equal(x,y):conflicts.append({'code':'manual_field_changed','path':path,'live_deleted':x is MISSING,'candidate_deleted':y is MISSING})
    for key in ('elements','groups','parents','animations','settings'):fields(b[key],l[key],c[key],key)
    for uid in sorted(b['textures'].keys()|l['textures'].keys()):
        bt=b['textures'].get(uid);lt=l['textures'].get(uid);ct=c['textures'].get(uid)
        if lt is None:
            if ct is not None:conflicts.append({'code':'deleted_texture_restored','texture':uid})
            continue
        def props(t):return {k:t[k] for k in ('name','uv_width','uv_height','render_sides','frame_count','frame_order') if k in t} if t else MISSING
        fields(props(bt),props(lt),props(ct),'textures/'+uid)
        try:
            li=pixel_image(lt);bi=pixel_image(bt) if bt else None
            if bi is not None and bi.shape!=li.shape:
                if ct is None:conflicts.append({'code':'resized_live_texture_missing','texture':uid})
                else:reviews.append({'code':'live_texture_resized','texture':uid})
                continue
            changed=np.ones(li.shape[:2],dtype=bool) if bi is None else np.any(bi!=li,axis=2)
            count=int(changed.sum());manual_pixels+=count
            if not count:continue
            if ct is None:
                conflicts.append({'code':'painted_texture_missing','texture':uid,'pixels':count});continue
            ci=pixel_image(ct)
            # Absolute atlas coordinates cease to be trustworthy once mapping changes.
            if ci.shape!=li.shape or not equal(l['usage'].get(uid,{}),c['usage'].get(uid,{})) or not equal(l['settings'].get('resolution'),c['settings'].get('resolution')) or not equal(props(lt),props(ct)):
                reviews.append({'code':'painted_texture_mapping_changed','texture':uid,'pixels':count});continue
            lost=changed&np.any(li!=ci,axis=2)
            if lost.any():
                conflicts.append({'code':'manual_pixels_changed','texture':uid,'pixels':int(lost.sum()),
                    'alpha_pixels':int((lost&(li[:,:,3]!=ci[:,:,3])).sum()),
                    'transparent_rgb_pixels':int((lost&(li[:,:,3]==0)&(ci[:,:,3]==0)).sum())})
        except (ValueError,OSError,IndexError,TypeError) as ex:
            reviews.append({'code':'texture_unmeasured','texture':uid,'reason':str(ex)})
    return {'status':'fail' if conflicts else 'needs_review' if reviews else 'pass_preservation',
        'manual_fields_checked':manual_fields,'manual_pixels_checked':manual_pixels,
        'conflicts':conflicts,'review':reviews,
        'limits':['Read-only; no automatic merge or overwrite authorization.',
                  'Stable UUIDs and embedded RGBA textures required; repacked UVs require mapping review.',
                  'Lists such as keyframe arrays are conservative conflict units; reconcile intentional overlaps explicitly.',
                  'This checks preservation relative to supplied snapshots, not whether the editor has changed since capture.',
                  'Art quality, alpha continuity and arbitrary-pose clipping are outside this check.']}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','live','candidate'):p.add_argument(name,type=Path)
    p.add_argument('--report',type=Path);a=p.parse_args()
    try:
        paths=[a.baseline,a.live,a.candidate];r=check(*(json.loads(f.read_text('utf-8-sig')) for f in paths))
        if a.report:
            if a.report.resolve() in {f.resolve() for f in paths}:raise ValueError('Report must not overwrite inputs')
            a.report.parent.mkdir(parents=True,exist_ok=True)
            with a.report.open('x',encoding='utf8') as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)
        print(json.dumps(r,ensure_ascii=False));raise SystemExit({'pass_preservation':0,'fail':2,'needs_review':3}[r['status']])
    except (ValueError,OSError,TypeError,KeyError) as ex:p.exit(2,str(ex)+'\n')
if __name__=='__main__':main()
