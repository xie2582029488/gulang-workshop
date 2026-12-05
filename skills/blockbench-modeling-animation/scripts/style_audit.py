"""Read-only static texel mapping audit and evidence-aware eye-card checks.

Does not infer artistic correctness, source anatomy or permission from a name.
Exit 0: numeric checks passed; 2: violation; 3: requires review.
"""
import argparse, base64, io, json, math, re
from pathlib import Path
import numpy as np
from PIL import Image
from project_options import validate

NUMERIC_RTOL=1e-5
AXES={'north':(0,1),'south':(0,1),'east':(2,1),'west':(2,1),'up':(0,2),'down':(0,2)}

def audit(m,c,base=Path('.')):
    c=validate(c)
    errors=[];reviews=[];metrics=[]
    def fail(code,**kw): errors.append({'code':code,**kw})
    def review(code,**kw): reviews.append({'code':code,**kw})
    expected=c.get('pixel_size')
    if expected is None: review('pixel_size_unset')
    groups=m.get('groups',[])
    group_map={g.get('uuid'):g for g in groups}
    blocked=set()
    def scaled(node):
        return node.get('rescale') or any(k in node and not np.allclose(node[k],[1,1,1],atol=1e-10) for k in ('scale','scaling'))
    def walk(nodes,parent_bad=False):
        for n in nodes:
            if isinstance(n,str):
                if parent_bad:blocked.add(n)
            else:
                g=dict(group_map.get(n.get('uuid'),{}));g.update(n)
                walk(n.get('children',[]),parent_bad or scaled(g))
    walk(m.get('outliner',[]))
    textures=m.get('textures',[]);cache={}
    def texture(tid):
        key=str(tid)
        if key in cache:return cache[key]
        if isinstance(tid,int) and not isinstance(tid,bool) and 0<=tid<len(textures):t=textures[tid]
        else:t=next((t for t in textures if t.get('uuid')==tid),None)
        if t is None:raise ValueError('Texture reference missing')
        src=t.get('source','')
        if src.startswith('data:'):
            with Image.open(io.BytesIO(base64.b64decode(src.split(',',1)[1]))) as im:
                w,h=im.size;pixels=np.asarray(im.convert('RGBA')).copy()
        else:
            # Only resolve files explicitly referenced by this model.
            path=t.get('path') or src
            if not path:raise ValueError('No decodable texture')
            p=Path(path);p=p if p.is_absolute() else base/p
            with Image.open(p) as im:w,h=im.size;pixels=np.asarray(im.convert('RGBA')).copy()
        if t.get('frame_count',1)>1 or t.get('frame_order') or t.get('animated'):
            raise ValueError('Animated texture needs explicit frame-window review')
        r=m.get('resolution',{})
        uw=t.get('uv_width',r.get('width',w));uh=t.get('uv_height',r.get('height',h))
        if not uw or not uh:raise ValueError('Invalid UV dimensions')
        logical=c.get('logical_pixel_scale',{}).get(str(t.get('uuid')),c.get('logical_pixel_scale',{}).get(key,1))
        if logical>1:
            # A declaration must describe an actual nearest-neighbour integer upscale.
            # Otherwise finer RGB/alpha details could hide mixed density from the numeric audit.
            if w%logical or h%logical:
                fail('unproven_logical_upscale',texture=t.get('uuid',key),reason='Image size is not divisible by logical scale')
            else:
                blocks=pixels.reshape(h//logical,logical,w//logical,logical,4)
                if not np.all(blocks==blocks[:,0:1,:,0:1,:]):
                    fail('unproven_logical_upscale',texture=t.get('uuid',key),reason='RGB/alpha detail exists inside declared logical pixels')
        cache[key]=np.array([w/uw,h/uh],float)/logical
        return cache[key]

    def record(uid,face,singular):
        s=np.asarray(singular,float)
        if not np.isfinite(s).all() or min(s)<=1e-12:
            fail('degenerate_mapping',uuid=uid,face=face);return
        metrics.append({'uuid':uid,'face':face,'model_units_per_logical_pixel':s.tolist()})
        if not np.isclose(s[0],s[1],rtol=NUMERIC_RTOL,atol=1e-8):fail('pixel_stretch_or_shear',uuid=uid,face=face,scales=s.tolist())
        if expected is not None and not np.allclose(s,expected,rtol=NUMERIC_RTOL,atol=1e-8):
            fail('unequal_pixel_size',uuid=uid,face=face,scales=s.tolist(),expected=expected)

    semantics=c.get('semantics',{})
    confirmed_statue=c['object']['kind']=='statue' and c['object']['confirmed'] and c['object']['evidence']
    permits={p['uuid'] for p in c.get('eye_card_permissions',[]) if p['model_id']==c.get('model_id')}
    declared_cards=set(c.get('card_elements',[]))
    elements=m.get('elements',[]);ids={e.get('uuid') for e in elements}
    for uid in set(semantics)|declared_cards|permits:
        if uid not in ids:review('stale_element_reference',uuid=uid)
    if not c.get('eye_review',{}).get('complete'): review('eye_semantics_not_reviewed')
    for uid,method in c.get('construction',{}).items():
        if method=='polygon_cylinder_substitute':fail('forbidden_cylinder_substitution',uuid=uid)
    for e in elements:
        uid=e.get('uuid',e.get('name','unnamed'));typ=e.get('type','cube');sem=semantics.get(uid)
        name=e.get('name','')
        candidate=bool(re.search(r'eye|眼|瞳',name,re.I))
        if candidate and sem in {None,'unknown'}: review('possible_eye_needs_identification',uuid=uid,name=name)
        if sem=='unknown':review('unknown_semantics',uuid=uid)
        card=uid in declared_cards;thin=False
        if typ=='cube':
            size=np.abs(np.array(e['to'],float)-e['from'])+2*float(e.get('inflate',0))
            card=card or bool(np.min(size)<=1e-8)
            thin=np.min(size)/max(np.max(size),1e-8)<.04
        elif typ=='mesh':
            verts=np.array(list(e.get('vertices',{}).values()),float)
            if len(verts)>=3:
                sv=np.linalg.svd(verts-verts.mean(0),compute_uv=False)
                card=card or len(sv)<3 or sv[-1]<=1e-8
                thin=len(sv)>=3 and sv[-1]/max(sv[0],1e-8)<.04
        if sem in {'eye','eyelid'} and not confirmed_statue and uid not in permits:
            if card:fail('unauthorized_eye_card',uuid=uid)
            elif thin:review('thin_eye_geometry_may_be_card',uuid=uid)
        if uid in blocked or scaled(e):
            review('scaled_or_rescaled_geometry_not_supported',uuid=uid);continue
        if typ not in {'cube','mesh'}:review('unsupported_element_type',uuid=uid,type=typ);continue
        for face,f in e.get('faces',{}).items():
            if f.get('texture') is None:continue
            try:
                factor=texture(f['texture'])
                if typ=='cube':
                    if face not in AXES:raise ValueError('Unknown cube face')
                    axes=AXES[face];lengths=size[list(axes)]
                    # Degenerate cube side walls are non-rendering; the active card face remains measured.
                    if min(lengths)<=1e-10:continue
                    uv=np.asarray(f['uv'],float)
                    span=np.abs(uv[2:]-uv[:2])*factor
                    rot=float(f.get('rotation',0))%360
                    if rot not in {0,90,180,270}:raise ValueError('Unsupported UV rotation')
                    if rot in {90,270}:span=span[::-1]
                    if min(span)<=1e-12:fail('collapsed_uv',uuid=uid,face=face);continue
                    record(uid,face,lengths/span)
                else:
                    keys=f['vertices'];v=e['vertices'];uv=f['uv']
                    for j in range(1,len(keys)-1):
                        tri=[keys[0],keys[j],keys[j+1]]
                        xyz=np.array([v[k] for k in tri],float)
                        tex=np.array([uv[k] for k in tri],float)*factor
                        U=(tex[1:]-tex[0]).T;P=(xyz[1:]-xyz[0]).T
                        if abs(np.linalg.det(U))<1e-12:fail('collapsed_uv',uuid=uid,face=face);continue
                        jac=P@np.linalg.inv(U)
                        record(uid,str(face)+':'+str(j),np.linalg.svd(jac,compute_uv=False))
            except (ValueError,KeyError,TypeError,OSError,np.linalg.LinAlgError) as ex:
                review('unmeasured_face',uuid=uid,face=face,reason=str(ex))
    if not metrics:review('no_textured_surface_measured')
    if m.get('animations'):review('animated_surface_requires_pose_review')
    if c.get('model_id') and m.get('uuid') and c['model_id']!=m['uuid']:fail('model_identity_mismatch')
    return {'status':'fail' if errors else 'needs_review' if reviews else 'pass_numeric',
            'errors':errors,'review':reviews,'measured_faces':len(metrics),'metrics':metrics,
            'limits':['Static local UV mapping only; no arbitrary pose simulation.',
                      'Semantic claims require reference/visual review, not name-only inference.',
                      'Numeric mapping does not prove pixel-art quality or absence of cylinder-like construction.']}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('model',type=Path);p.add_argument('--config',required=True,type=Path);p.add_argument('--report',type=Path);a=p.parse_args()
    try:
        m=json.loads(a.model.read_text('utf-8-sig'));c=json.loads(a.config.read_text('utf-8-sig'));r=audit(m,c,a.model.parent)
        if a.report:
            if a.report.resolve() in {a.model.resolve(),a.config.resolve()}:raise ValueError('Report must not overwrite inputs')
            a.report.parent.mkdir(parents=True,exist_ok=True)
            with a.report.open('x',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)
        print(json.dumps({k:v for k,v in r.items() if k!='metrics'},ensure_ascii=False))
        raise SystemExit({'fail':2,'needs_review':3,'pass_numeric':0}[r['status']])
    except (ValueError,OSError,TypeError) as e:p.exit(2,str(e)+'\n')
if __name__=='__main__':main()
