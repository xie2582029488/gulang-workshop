"""Propose shared lights from reference highlights and material cues; never paint source RGB."""
import argparse,hashlib,json,math
from pathlib import Path
import numpy as np
from PIL import Image

MATERIALS={'cloth':(.85,'area'), 'skin':(.75,'area'), 'hair':(.55,'area'),
 'wood':(.8,'area'),'bone':(.7,'area'),'stone':(.85,'area'),'leather':(.65,'area'),
 'metal':(.25,'point'),'glass':(.15,'area'),'emissive':(.5,'point'),'paint':(.8,'area')}

def srgb_linear(c):
 c=np.asarray(c,float);return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)

def rectangle(shape,roi):
 h,w=shape;r=np.array(roi,float)
 if r.shape!=(4,) or not np.isfinite(r).all() or (r<0).any() or (r[:2]+r[2:]>1.000001).any() or min(r[2:])<=0:raise ValueError('ROI must be normalized [x,y,width,height] within image')
 x,y,rw,rh=r;mask=np.zeros((h,w),bool)
 mask[max(0,int(y*h)):min(h,max(int(y*h)+1,math.ceil((y+rh)*h))),max(0,int(x*w)):min(w,max(int(x*w)+1,math.ceil((x+rw)*w)))]=True
 return mask

def analyze_image(item,base):
 path=(base/item['path']).resolve();im=Image.open(path).convert('RGBA');im.thumbnail((256,256))
 a=np.array(im);rgb=a[:,:,:3]/255.;mask=a[:,:,3]>127
 if item.get('highlight_roi') is not None:mask &= rectangle(mask.shape,item['highlight_roi'])
 for roi in item.get('exclude_rois',[]):mask &= ~rectangle(mask.shape,roi)
 if not mask.any():raise ValueError('No reference pixels after ROI exclusions')
 lum=srgb_linear(rgb)@[.2126,.7152,.0722];lo,hi=np.quantile(lum[mask],[.10,.92]);bright=mask&(lum>=hi)
 ys,xs=np.nonzero(bright);points=np.column_stack([xs/im.width,ys/im.height]);center=points.mean(0)
 cov=np.cov(points.T) if len(points)>2 else np.eye(2)*1e-4
 eigen=np.maximum(np.linalg.eigvalsh(cov),1e-6);aspect=float(np.sqrt(eigen[1]/eigen[0]))
 extent=[float(np.ptp(xs)/im.width+1/im.width),float(np.ptp(ys)/im.height+1/im.height)]
 # 8-connected components: multiple highlights only count if spatially separated
 # and large enough. Small noisy bright texels are not separate lamps.
 seen=np.zeros(bright.shape,bool);components=[]
 for y,x in zip(ys,xs):
  if seen[y,x]:continue
  stack=[(y,x)];seen[y,x]=True;cc=[]
  while stack:
   yy,xx=stack.pop();cc.append((yy,xx))
   for dy in [-1,0,1]:
    for dx in [-1,0,1]:
     ny,nx=yy+dy,xx+dx
     if 0<=ny<im.height and 0<=nx<im.width and bright[ny,nx] and not seen[ny,nx]:seen[ny,nx]=True;stack.append((ny,nx))
  if len(cc)>=max(6,int(mask.sum()*.004)):components.append(len(cc))
 reliable=bool(item.get('neutral_highlight',False) and hi-lo>.04)
 color=np.median(rgb[bright],axis=0);color=color/max(float(color.max()),1e-6)
 return {'image_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'contrast_linear_Y':float(hi-lo),
 'center':center.tolist(),'extent':extent,'aspect':aspect,'bright_components':len(components),
 'light_rgb_candidate':color.tolist(),'light_color_reliable':reliable,
 'inference':'neutral-highlight candidate' if reliable else 'ambiguous pigment/background; neutral fallback'}

def finite_positive(value,name):
 x=float(value)
 if not math.isfinite(x) or x<=0:raise ValueError(name+' must be positive and finite')
 return x

def plan(data,base=Path('.')):
 height=finite_positive(data.get('model_height',32),'model_height');pitch=finite_positive(data.get('pixel_pitch',.5),'pixel_pitch')
 mats=data.get('materials',[{'kind':'cloth','weight':1}]);weights=[];roughs=[]
 if not mats:raise ValueError('At least one material is required')
 for m in mats:
  if m['kind'] not in MATERIALS:raise ValueError('Unsupported material: '+m['kind'])
  weights.append(finite_positive(m.get('weight',1),'material weight'));roughs.append(float(m.get('roughness',MATERIALS[m['kind']][0])))
 if any(not math.isfinite(r) or not 0<=r<=1 for r in roughs):raise ValueError('roughness must be 0..1')
 rough=float(np.average(roughs,weights=weights));evidence=[analyze_image(i,base) for i in data.get('references',[])]
 cues=data.get('cues',{});cue=cues.get('source','auto')
 if cue not in ['auto','window','sunset','overcast','point','strip','emissive']:raise ValueError('Unknown source cue')
 best=next((e for e in evidence if e['light_color_reliable']),None)
 obs=best or (max(evidence,key=lambda e:e['contrast_linear_Y']) if evidence else None)
 x,y=(obs['center'] if obs else [.28,.20]);pos=[float((x-.5)*height*5),float((.5-y)*height*4+height*.5),-height*2.5]
 rgb=best['light_rgb_candidate'] if best else [1.,.98,.95]
 rgb=np.clip(rgb,.65,1.).tolist();typ='area' if rough>.45 else 'point';shape='rectangle' if obs and obs['aspect']>2.3 else 'disk'
 size=height*(.65 if rough>.65 else .28 if rough>.4 else .08)
 if obs and best:size=height*float(np.clip(max(obs['extent']),.12,1.1))*(.8 if rough>.45 else .35)
 if cue=='sunset':typ='directional';rgb=[1.,.76,.48];size=0.
 elif cue in ['window','overcast']:typ='area';shape='rectangle' if cue=='window' else 'disk';size=height*(.8 if cue=='window' else 1.5)
 elif cue in ['point','emissive']:typ='point';size=0.
 elif cue=='strip':typ='area';shape='rectangle';size=height*.9
 if cues.get('color') is not None:
  rgb=list(map(float,cues['color']))
  if len(rgb)!=3 or any(not math.isfinite(v) or not 0<=v<=1 for v in rgb):raise ValueError('Light color must be RGB 0..1')
 ratio=float(np.clip(obs['aspect'],1,5)) if obs else (4 if cue=='strip' else 1)
 if cue=='strip':ratio=max(4,ratio)
 key={'role':'key','type':typ,'shape':shape if typ=='area' else typ,'position':pos,'target':[0,height*.25,0],
 'size':[size,size/ratio] if typ=='area' else [0,0],'color_srgb':rgb,'intensity':1.,'range':height*6}
 lights=[key]
 lights.append({'role':'fill','type':'area','shape':'disk','position':[height*1.8,height*.7,-height*2],
 'target':[0,height*.25,0],'size':[height,height],'color_srgb':[.94,.97,1.], 'intensity':.22 if rough<.5 else .32,'range':height*6})
 multi=bool(cues.get('multiple_directions',False) or (best and best['bright_components']>=2) or any(m['kind'] in ['glass','metal'] for m in mats))
 if multi:lights.append({'role':'rim','type':'area','shape':'rectangle','position':[height*1.3,height*.9,height*1.9],
  'target':[0,height*.3,0],'size':[height*.45,height*.8],'color_srgb':[.87,.94,1.],'intensity':.45,'range':height*5})
 emitters=data.get('emitters',[])
 for e in emitters:
  p=np.asarray(e['position'],float);c=np.asarray(e['color_srgb'],float)
  if p.shape!=(3,) or c.shape!=(3,) or not np.isfinite(p).all() or not np.isfinite(c).all() or (c<0).any() or (c>1).any():raise ValueError('Invalid emitter vectors')
  scope=e.get('influence_uuids',[])
  if not isinstance(scope,list) or any(not isinstance(x,str) or not x for x in scope):raise ValueError('influence_uuids must be a list of nonempty strings')
  lights.append({'role':'local_emission','type':'point','shape':'point','position':p.tolist(),'target':[0,0,0],'size':[0,0],
   'color_srgb':c.tolist(),'intensity':finite_positive(e.get('intensity',.4),'emitter intensity'),
   'range':finite_positive(e.get('range',height*.15),'emitter range'),'influence_uuids':e.get('influence_uuids',[])})
 return {'schema':'shared-lighting-plan/1','version':'1.3.3','pixel_pitch':pitch,'model_height':height,
 'lights':lights,'light_count':len(lights),'ambient_linear':.12 if rough<.45 else .18,'material_roughness':rough,
 'source_evidence':evidence,'assumptions':['Image illumination is underdetermined; this is a proposal, not physical reconstruction.',
 'No source diffuse pixels are copied into a texture.','Use whole-model coordinates; no per-cube or upper/lower light reset.'],
 'painting':{'mode':'pixel-redraw','basecolor':{'source':'captured-pigment','group_by':['element_uuid','texture'],'per_channel_tolerance_8bit':3,'compare':'base-before-light','exclude':['protected','transparent','translucent','emissive','data_maps']},'normal_detail':'verified-structure-or-authored','helper':'k4_color','auto_apply_to_existing_textures':False},
 'verification_required':['real visibility rays','shared light continuity','pigment masks','skin sentinel UUIDs','pixel pitch and UV phase','native views']}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('request',type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
 result=plan(json.loads(a.request.read_text('utf-8-sig')),a.request.resolve().parent)
 with a.output.open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
 print(json.dumps({'plan':str(a.output),'lights':len(result['lights']),'materials':result['material_roughness']},ensure_ascii=False))
if __name__=='__main__':main()
