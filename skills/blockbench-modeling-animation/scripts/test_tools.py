"""Behavioral tests run entirely in a temporary directory, never in MCP."""
import base64,io,json,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from cube_math import segment,obb,rotation
from bbmodel_tools import compact,audit
from argparse import Namespace

def fixture(alpha=False):
    im=Image.new('RGBA',(8,8),(110,100,80,255))
    im.putpixel((0,0),(225,50,30,0 if alpha else 255));buf=io.BytesIO();im.save(buf,format='PNG')
    def cube(name,lo,hi):return {'uuid':name,'name':name,'type':'cube','from':lo,'to':hi,'origin':[0,0,0],'rotation':[0,0,0],'box_uv':False,'faces':{f:{'texture':0,'uv':[0,0,8,8]} for f in ['north','south','east','west','up','down']}}
    es=[cube('outer',[-3,-3,-3],[3,3,3]),cube('inner',[-1,-1,-1],[1,1,1]),cube('card',[4,0,0],[6,2,0])]
    for f in ['up','down','east','west']:es[2]['faces'][f]['texture']=None
    es[0]['faces']['south']['uv']=[8,0,0,8]
    return {'meta':{'model_format':'free','format_version':'4.10'},'elements':es,'outliner':[e['uuid'] for e in es],'resolution':{'width':8,'height':8},'textures':[{'uuid':'texture','source':'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode(),'width':8,'height':8,'uv_width':8,'uv_height':8}]}

def main():
    a=np.array([1.,2,3]);b=np.array([5.,8,1]);e=segment(a,b,2,1);c,h,R=obb(e)
    assert np.allclose(c+R[:,1]*h[1],b) and np.allclose(c-R[:,1]*h[1],a)
    with tempfile.TemporaryDirectory(prefix='cube-pixel-skill-') as tmp:
        d=Path(tmp);inp=d/'source.bbmodel';cards=d/'cards.json'
        cards.write_text(json.dumps({'card':{'pixels':['S.S','.S.'],'palette':{'.':[100,90,70,0],'S':[120,100,80,255]},'flip_faces':['south']}}),encoding='utf8')
        def run(name,m):
            inp.write_text(json.dumps(m),encoding='utf8')
            return compact(Namespace(input=str(inp),output=str(d/name),density=2,width=64,max_height=128,colors=32,cards=str(cards),binary_alpha=True,cull_internal=True))
        report=run('opaque.bbmodel',fixture());assert len(report['hidden_internal_faces'])==6
        m=json.loads((d/'opaque.bbmodel').read_text());im=Image.open(d/'opaque.png').convert('RGBA');es={e['name']:e for e in m['elements']}
        assert all(f['texture'] is None for f in es['inner']['faces'].values())
        n=im.crop(es['card']['faces']['north']['uv']);s=im.crop(es['card']['faces']['south']['uv']);assert n.size==(3,2) and set(np.unique(np.array(n)[:,:,3]))=={0,255};assert np.array_equal(np.array(n)[:,::-1],np.array(s))
        transparent=run('transparent.bbmodel',fixture(True));assert len(transparent['hidden_internal_faces'])==0
        animated=fixture();animated['animations']=[{'name':'move'}]
        try:run('animated.bbmodel',animated)
        except ValueError as exc:assert 'static' in str(exc)
        else:raise AssertionError('Animation culling was not refused')
        # Orientation-preserving flipped UV survives resampling.
        mf=json.loads((d/'opaque.bbmodel').read_text());outer=mf['elements'][0];nf=im.crop(outer['faces']['north']['uv']);sf=im.crop(outer['faces']['south']['uv']);assert np.array_equal(np.array(nf)[:,::-1],np.array(sf))
        report2=run('second.bbmodel',fixture());assert report2['output_bytes']>0
    print('PASS: segment endpoints, opaque containment, alpha-aware culling, card pixels, mirrored UVs, animated rejection, file readback')
if __name__=='__main__':main()
