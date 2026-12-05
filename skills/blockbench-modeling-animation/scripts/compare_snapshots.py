"""Read-only comparison of BB geometry, faces, hierarchy and embedded texture pixels."""
import argparse,base64,hashlib,io,json
from pathlib import Path
from PIL import Image

def canonical(m):
    textures=m.get('textures',[])
    def texid(v):
        return textures[v].get('uuid',str(v)) if isinstance(v,int) and 0<=v<len(textures) else v
    elements={}
    for e in m.get('elements',[]):
        d={k:e[k] for k in ['type','name','from','to','vertices','inflate','visibility','mirror_uv'] if k in e}
        d['type']=e.get('type','cube');d['rotation']=e.get('rotation',[0,0,0]);d['origin']=e.get('origin',[0,0,0])
        d['faces']={s:{**f,'texture':texid(f.get('texture'))} for s,f in e.get('faces',{}).items()}
        elements[e['uuid']]=d
    pixels=[]
    for t in textures:
        im=Image.open(io.BytesIO(base64.b64decode(t['source'].split(',',1)[1]))).convert('RGBA')
        pixels.append({'uuid':t.get('uuid'),'size':im.size,'uv':[t.get('uv_width'),t.get('uv_height')],
                       'sha256':hashlib.sha256(im.tobytes()).hexdigest()})
    return elements,pixels,m.get('outliner',[]),m.get('groups',[])

def compare(before,after):
    a,at,ao,ag=canonical(before);b,bt,bo,bg=canonical(after)
    changed=[{'uuid':k,'name':b[k].get('name'),'fields':[f for f in a[k].keys()|b[k].keys() if a[k].get(f)!=b[k].get(f)]} for k in a.keys()&b.keys() if a[k]!=b[k]]
    return {'added':list(b.keys()-a.keys()),'removed':list(a.keys()-b.keys()),'changed':changed,
            'textures_changed':at!=bt,'hierarchy_changed':ao!=bo or ag!=bg}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('before');p.add_argument('after');a=p.parse_args()
    result=compare(json.loads(Path(a.before).read_text('utf-8-sig')),json.loads(Path(a.after).read_text('utf-8-sig')))
    print(json.dumps(result,ensure_ascii=False,indent=2))
