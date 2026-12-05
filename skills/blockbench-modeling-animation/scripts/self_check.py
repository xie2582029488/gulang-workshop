"""Small behavioral verification of read-only audit and PNG compaction."""
import base64,copy,io
import numpy as np
from PIL import Image
from weapon_audit import check
from compact_model import compact

def fixture(alpha=255):
    b=io.BytesIO();Image.new('RGBA',(2,2),(110,112,115,alpha)).save(b,format='PNG')
    return {'meta':{'format_version':'5.0','model_format':'free'},'resolution':{'width':2,'height':2},'elements':[{'uuid':'one','type':'cube','name':'solid','from':[0,0,0],'to':[1,1,1],'faces':{s:{'texture':0,'uv':[0,0,1,1]} for s in ['north','south','east','west','up','down']}}],'outliner':['one'],'textures':[{'uuid':'t','width':2,'height':2,'uv_width':2,'uv_height':2,'source':'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()}]}

good=fixture();assert check(good)['valid']
hole=copy.deepcopy(good);hole['elements'][0]['faces']['north']['texture']=None;assert check(hole)['missing_exposed_faces']
stretch=copy.deepcopy(good);stretch['elements'][0]['faces']['north']['uv']=[0,0,2,1];assert not check(stretch)['valid']
assert check(fixture(0))['transparent_solid_faces']
rot=copy.deepcopy(good);rot['elements'][0]['rotation']=[12,7,23];assert check(rot)['valid']
for alpha in [0,128,255]:
    m=fixture(alpha);before=copy.deepcopy(m['elements']);compact(m)
    out=np.asarray(Image.open(io.BytesIO(base64.b64decode(m['textures'][0]['source'].split(',')[1]))).convert('RGBA'))
    assert np.all(out[:,:,3]==alpha) and m['elements']==before
card=fixture();card['elements'][0]['to']=[1,1,0]
for s,f in card['elements'][0]['faces'].items():f['texture']=0 if s=='south' else None
assert not check(card)['valid']
assert check(card,allow_cards=['one'])['valid']
stretched=copy.deepcopy(card);stretched['elements'][0]['faces']['south']['uv']=[0,0,2,1]
assert not check(stretched,allow_cards=['one'])['valid']
double=copy.deepcopy(card);double['elements'][0]['faces']['north']['texture']=0
assert not check(double,allow_cards=['one'])['valid']
print('PASS: solids, missing/transparent faces, uniform UV, rotated Cube, alpha compression; explicit card authorization, card density and single-face rule')
