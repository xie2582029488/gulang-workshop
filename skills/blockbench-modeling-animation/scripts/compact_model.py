"""Preserve geometry and UV; optimize embedded PNG and compact JSON to new file."""
import argparse,base64,io,json
from pathlib import Path
import numpy as np
from PIL import Image

def compact(m,colors=255,max_error=5):
    logs=[]
    for t in m.get('textures',[]):
        if not t.get('source','').startswith('data:image/png;base64,'):continue
        old=base64.b64decode(t['source'].split(',')[1]);a=np.asarray(Image.open(io.BytesIO(old)).convert('RGBA'));im=Image.fromarray(a)
        buf=io.BytesIO();im.save(buf,format='PNG',optimize=True);best=buf.getvalue();log={'before':len(old),'palette':False}
        if np.isin(a[:,:,3],[0,255]).all():
            q=im.convert('RGB').quantize(colors=min(255,colors),method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
            indices=np.asarray(q).copy();indices[a[:,:,3]==0]=255;palim=Image.fromarray(indices,'P');pal=q.getpalette();palim.putpalette(pal+[0]*(768-len(pal)));palim.info['transparency']=255
            qa=np.asarray(palim.convert('RGBA'));opaque=a[:,:,3]>0
            err=abs(qa[:,:,:3].astype(float)-a[:,:,:3]);p95=float(np.quantile(err[opaque],.95)) if opaque.any() else 0
            assert np.array_equal(qa[:,:,3],a[:,:,3])
            qb=io.BytesIO();palim.save(qb,format='PNG',optimize=True)
            if p95<=max_error and len(qb.getvalue())<len(best):best=qb.getvalue();log.update(palette=True,p95_channel_error=p95)
        if len(best)<len(old):t['source']='data:image/png;base64,'+base64.b64encode(best).decode()
        else:best=old
        log['after']=len(best);logs.append(log)
    return logs

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);p.add_argument('--colors',type=int,default=255);p.add_argument('--max-p95-error',type=float,default=5);a=p.parse_args()
    if a.output.exists():p.error('Output exists; choose a new candidate path')
    if not 2<=a.colors<=255:p.error('colors must be 2..255')
    m=json.loads(a.input.read_text('utf-8-sig'));protected={k:v for k,v in m.items() if k!='textures'};before=json.dumps(protected,sort_keys=True)
    logs=compact(m,a.colors,a.max_p95_error);assert json.dumps({k:v for k,v in m.items() if k!='textures'},sort_keys=True)==before
    a.output.write_text(json.dumps(m,ensure_ascii=False,separators=(',',':')),encoding='utf8');print(json.dumps({'before_bytes':a.input.stat().st_size,'after_bytes':a.output.stat().st_size,'textures':logs},ensure_ascii=False))
if __name__=='__main__':main()
