"""Read-only texture/alpha/layer inventory for bbmodel; not a geometry validator."""
import argparse,base64,io,json,math
from collections import Counter
from pathlib import Path
from PIL import Image

def decode(source):
    if not source.startswith('data:image/png;base64,'):
        raise ValueError('Embedded PNG required')
    im=Image.open(io.BytesIO(base64.b64decode(source.split(',',1)[1],validate=True))).convert('RGBA')
    im.load()
    return im

def alpha_info(im):
    counts=Counter(im.getchannel('A').getdata())
    return {'levels':sorted(counts),'zero_pixels':counts[0],
            'opaque_pixels':counts[255],
            'semi_pixels':sum(n for a,n in counts.items() if 0<a<255)}

def inventory(model):
    textures=model.get('textures',[]);mapping={t.get('uuid'):i for i,t in enumerate(textures) if t.get('uuid')}
    images=[];rows=[];issues=[];cards=[];types=Counter();orders=Counter()
    for i,t in enumerate(textures):
        try:
            im=decode(t.get('source',''));images.append(im)
            layers=[]
            for layer in t.get('layers',[]):
                item={k:layer[k] for k in ['name','uuid','visible','opacity'] if k in layer}
                if layer.get('data_url'):item['alpha']=alpha_info(decode(layer['data_url']))
                layers.append(item)
            rows.append({'index':i,'uuid':t.get('uuid'),'name':t.get('name'),
                         'image':list(im.size),'uv':[t.get('uv_width',model.get('resolution',{}).get('width',im.width)),t.get('uv_height',model.get('resolution',{}).get('height',im.height))],
                         'render_mode':t.get('render_mode','default'),'layers':layers,
                         'alpha':alpha_info(im),'referenced_faces':0,'sampled_face_alpha':Counter()})
        except Exception as exc:
            if len(images)<=i:images.append(None)
            rows.append({'index':i,'error':str(exc)});issues.append(f'texture {i}: {exc}')
    for e in model.get('elements',[]):
        typ=e.get('type','cube');types[typ]+=1;orders[e.get('render_order','default')]+=1
        enabled=[(side,f) for side,f in e.get('faces',{}).items() if f.get('texture') is not None]
        if typ=='cube' and sum(a==b for a,b in zip(e.get('from',[]),e.get('to',[])))==1:
            cards.append({'uuid':e.get('uuid'),'name':e.get('name'),'enabled_faces':[s for s,_ in enabled],'render_order':e.get('render_order','default')})
        for side,f in enabled:
            idx=f['texture'];idx=mapping.get(idx,idx) if isinstance(idx,str) else idx
            if not isinstance(idx,int) or isinstance(idx,bool) or not 0<=idx<len(rows) or 'error' in rows[idx]:
                issues.append(f'{e.get("name")}/{side}: unresolved texture');continue
            row=rows[idx];row['referenced_faces']+=1
            if typ!='cube':continue
            uv=f.get('uv',[])
            if len(uv)!=4 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in uv):
                issues.append(f'{e.get("name")}/{side}: invalid UV');continue
            im=images[idx];uw,vh=row['uv']
            if not uw or not vh or uw<0 or vh<0:issues.append(f'texture {idx}: invalid UV dimensions');continue
            xx=sorted([uv[0]*im.width/uw,uv[2]*im.width/uw]);yy=sorted([uv[1]*im.height/vh,uv[3]*im.height/vh])
            bounds=(math.floor(xx[0]),math.floor(yy[0]),math.ceil(xx[1]-1e-9),math.ceil(yy[1]-1e-9))
            if bounds[0]<0 or bounds[1]<0 or bounds[2]>im.width or bounds[3]>im.height or bounds[2]<=bounds[0] or bounds[3]<=bounds[1]:
                issues.append(f'{e.get("name")}/{side}: UV outside image or empty; tiling not sampled');continue
            info=alpha_info(im.crop(bounds));levels=info['levels']
            kind='semi' if info['semi_pixels'] else 'opaque' if levels==[255] else 'empty' if levels==[0] else 'cutout'
            row['sampled_face_alpha'][kind]+=1
    return {'element_types':dict(types),'render_orders':dict(orders),'zero_thickness_cards':cards,'textures':rows,'issues':issues,
            'limits':'Read-only texture inventory. Per-face rectangular UV bounds, mesh face alpha not sampled; no topology, inlay containment, rendering order correctness or game-runtime proof.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--report',type=Path);a=p.parse_args()
    result=inventory(json.loads(a.input.read_text('utf-8-sig')));text=json.dumps(result,ensure_ascii=False,indent=2)
    if a.report:
        with a.report.open('x',encoding='utf8') as f:f.write(text)
    print(text)
    return 1 if result['issues'] else 0

if __name__=='__main__':raise SystemExit(main())
