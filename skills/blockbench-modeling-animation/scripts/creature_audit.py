"""Read-only Cube audit with explicit semitransparent and binary-card UUID sets."""
import argparse,base64,copy,io,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from weapon_audit import check

def audit_model(m,meta):
    images=[np.array(Image.open(io.BytesIO(base64.b64decode(t['source'].split(',')[1]))).convert('RGBA')) for t in m['textures']];temps=[a.copy() for a in images]
    texmap={t.get('uuid'):i for i,t in enumerate(m['textures'])};allowed=set(meta.get('translucent',[]));cards=set(meta.get('cards',[]));seen=set();ranges=[];errors=[]
    if allowed & cards:errors.append('Card/translucent sets overlap')
    if not (allowed|cards)<={e['uuid'] for e in m['elements']}:errors.append('Unknown authorized UUID')
    for e in m['elements']:
        for side,f in e.get('faces',{}).items():
            if f.get('texture') is None:continue
            idx=f['texture'];idx=texmap.get(idx,int(idx) if idx.isdigit() else -1) if isinstance(idx,str) else idx
            if not isinstance(idx,int) or not 0<=idx<len(images):errors.append(e['uuid']+': unknown texture');continue
            a=images[idx];t=m['textures'][idx];x1,y1,x2,y2=f['uv'];sx=a.shape[1]/t.get('uv_width',m['resolution']['width']);sy=a.shape[0]/t.get('uv_height',m['resolution']['height']);xs=sorted([x1*sx,x2*sx]);ys=sorted([y1*sy,y2*sy])
            if xs[0]<0 or ys[0]<0 or xs[1]>a.shape[1]+1e-7 or ys[1]>a.shape[0]+1e-7:errors.append(e['uuid']+': out-of-range UV');continue
            sl=(slice(math.floor(ys[0]),math.ceil(ys[1]-1e-9)),slice(math.floor(xs[0]),math.ceil(xs[1]-1e-9)));alpha=a[sl][:,:,3]
            if not alpha.size:errors.append(e['uuid']+': empty UV');continue
            uid=e['uuid']
            if uid in allowed:
                seen.add(uid)
                if alpha.min()<=0 or alpha.max()>=255:errors.append(uid+': expected nonzero semitransparency on all enabled faces')
                ranges.append([int(alpha.min()),int(alpha.max())]);temps[idx][sl[0],sl[1],3]=255
            elif uid in cards:
                if not np.isin(alpha,[0,255]).all():errors.append(uid+': card alpha is not binary')
            elif np.any(alpha!=255):errors.append(uid+': unauthorized solid alpha')
    if seen!=allowed:errors.append('Authorized crystal without enabled faces')
    temp=copy.deepcopy(m)
    for t,a in zip(temp['textures'],temps):
        b=io.BytesIO();Image.fromarray(a).save(b,format='PNG');t['source']='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
    report=check(temp,cards);report['errors'].extend(errors);report['valid']=not report['errors'];report['translucent_cubes']=len(allowed);report['translucent_alpha_range']=[min(r[0] for r in ranges),max(r[1] for r in ranges)] if ranges else None
    report['authorization']='Explicit UUID metadata; actual alpha checked before temporary audit-copy conversion'
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--metadata',required=True,type=Path);p.add_argument('--report',type=Path);a=p.parse_args()
    if a.report and (a.report.exists() or a.report.resolve() in [a.input.resolve(),a.metadata.resolve()]):p.error('Report must use a new, separate path')
    r=audit_model(json.loads(a.input.read_text('utf-8-sig')),json.loads(a.metadata.read_text('utf-8-sig')));s=json.dumps(r,ensure_ascii=False,indent=2)
    if a.report:a.report.write_text(s,encoding='utf8')
    print(s);raise SystemExit(0 if r['valid'] else 1)
