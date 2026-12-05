"""Process ONE opaque UV island, never a whole atlas. Preserve hard pixel colour edges."""
import argparse,json
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image

def components(labels):
 h,w=labels.shape;seen=np.zeros((h,w),bool)
 for y in range(h):
  for x in range(w):
   if seen[y,x]:continue
   value=labels[y,x];todo=[(y,x)];seen[y,x]=True;group=[]
   while todo:
    yy,xx=todo.pop();group.append((yy,xx))
    for dy,dx in [(0,1),(0,-1),(1,0),(-1,0),(1,1),(1,-1),(-1,1),(-1,-1)]:
     ny,nx=yy+dy,xx+dx
     if 0<=ny<h and 0<=nx<w and not seen[ny,nx] and labels[ny,nx]==value:seen[ny,nx]=True;todo.append((ny,nx))
   yield int(value),group

def refine(image,guide=None,colors=32,shade_only=False,max_component=3,steps=3,amplitude=16):
 rgba=np.array(image.convert('RGBA'));rgb=rgba[:,:,:3];h,w=rgb.shape[:2]
 if np.any(rgba[:,:,3]!=255):raise ValueError('Opaque islands only; protect alpha cards and organ masks separately')
 raw=np.array((guide or image).convert('RGB'),float)
 if raw.shape!=rgb.shape:raise ValueError('Guide must have exactly the same dimensions and UV orientation')
 if not 2<=colors<=256 or steps<=0 or amplitude<0:raise ValueError('Invalid palette or shade range')
 if shade_only:
  palette,inverse=np.unique(rgb.reshape(-1,3),axis=0,return_inverse=True);labels=inverse.reshape(h,w)
 else:
  indexed=Image.fromarray(rgb).quantize(colors=colors,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
  labels=np.array(indexed);palette=np.array(indexed.getpalette(),float).reshape(-1,3)
  if min(h,w)>=3:
   for _ in range(3):
    updated=labels.copy()
    for value,group in components(labels):
     if len(group)>max_component:continue
     yy,xx=np.array(group).T
     if len(group)>=3 and max(np.ptp(yy),np.ptp(xx))>=2:continue
     adjacent=Counter()
     for sy,sx in group:
      for dy,dx in [(0,1),(0,-1),(1,0),(-1,0)]:
       ny,nx=sy+dy,sx+dx
       if 0<=ny<h and 0<=nx<w and labels[ny,nx]!=value:adjacent[int(labels[ny,nx])]+=1
     if adjacent:
      best=min(adjacent,key=lambda v:np.linalg.norm(palette[value]-palette[v])/(1+adjacent[v]*.65))
      for sy,sx in group:updated[sy,sx]=best
    labels=updated
 result=palette[labels].astype(float)
 if min(h,w)>=3 and amplitude:
  lum=raw@np.array([.2126,.7152,.0722]);lighting=Image.fromarray(lum.astype('float32'),'F').resize((max(2,round(w/5)),max(2,round(h/5))),Image.Resampling.BOX).resize((w,h),Image.Resampling.BILINEAR);lighting=np.array(lighting)
  for value,group in components(labels):
   if len(group)<7:continue
   gy,gx=np.array(group).T
   if max(np.ptp(gx),np.ptp(gy))<3:continue
   offset=(lighting[gy,gx]-lighting[gy,gx].mean())*.62;matrix=np.stack([gx-gx.mean(),gy-gy.mean()],axis=1);slope=matrix@np.linalg.lstsq(matrix,offset,rcond=None)[0]
   if np.ptp(slope)<7:
    direction=(gx-gx.mean())*.35-(gy-gy.mean())*.65;slope=direction/max(np.ptp(direction),1)*10
   shade=np.round(np.clip(offset*.55+slope*.45,-amplitude,amplitude)/steps)*steps
   result[gy,gx]+=shade[:,None]*np.array([1.03,1,.94])
 return Image.fromarray(np.dstack([result.clip(0,255).astype('uint8'),rgba[:,:,3]]),'RGBA')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);p.add_argument('--guide',type=Path);p.add_argument('--colors',type=int,default=32);p.add_argument('--shade-only',action='store_true');p.add_argument('--max-component',type=int,default=3);p.add_argument('--steps',type=float,default=3);p.add_argument('--amplitude',type=float,default=16);a=p.parse_args()
 if a.output.exists():raise FileExistsError('Choose a new output path; existing images are never overwritten')
 result=refine(Image.open(a.input),Image.open(a.guide) if a.guide else None,a.colors,a.shade_only,a.max_component,a.steps,a.amplitude);a.output.parent.mkdir(parents=True,exist_ok=True);result.save(a.output)
 print(json.dumps({'output':str(a.output),'size':result.size,'bytes':a.output.stat().st_size,'scope':'single opaque face island; visual review required'}))
if __name__=='__main__':main()
