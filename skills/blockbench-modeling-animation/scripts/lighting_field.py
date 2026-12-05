"""Shared linear lighting; caller supplies real visibility and later pixel-cluster design."""
import numpy as np
from lighting_plan import srgb_linear

def unit(x):
 x=np.asarray(x,float);return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-10)

def evaluate(points,normals,plan,visibility=None,element_uuids=None):
 """visibility(points, targets, light)->N weights; targets=None for directional.

 The callback receives light metadata so it can cast parallel directional rays.
 Without it, the returned status explicitly says shadows are unverified.
 """
 p=np.asarray(points,float);n=unit(normals)
 if p.ndim!=2 or p.shape[1]!=3 or n.shape!=p.shape:raise ValueError('points/normals must be Nx3')
 if not np.isfinite(p).all() or not np.isfinite(n).all():raise ValueError('points/normals must be finite')
 if element_uuids is not None and len(element_uuids)!=len(p):raise ValueError('One UUID per point is required')
 field=np.full_like(p,float(plan['ambient_linear']));sample_count=0
 for l in plan['lights']:
  if l.get('influence_uuids'):
   if element_uuids is None:raise ValueError('UUIDs required for restricted local light')
   include=np.isin(element_uuids,l['influence_uuids'])
  else:include=np.ones(len(p),bool)
  pos=np.asarray(l['position'],float);target=np.asarray(l.get('target',[0,0,0]),float)
  if l['type']=='area':
   axis=unit(target-pos);cross=np.cross(axis,[0,1,0])
   if np.linalg.norm(cross)<.01:cross=np.cross(axis,[1,0,0])
   u=unit(cross);v=unit(np.cross(axis,u));w,h=l['size']
   offsets=[(-.28,-.28),(.28,-.28),(-.28,.28),(.28,.28)] if l.get('shape')=='rectangle' else [(-.35355,0),(.35355,0),(0,-.35355),(0,.35355)]
   samples=[pos+u*a*w+v*b*h for a,b in offsets]
  else:samples=[pos]
  contribution=np.zeros_like(p)
  for lightpos in samples:
   if l['type']=='directional':dirs=np.broadcast_to(unit(pos-target),p.shape);atten=np.ones(len(p));targets=None
   else:
    vec=lightpos-p;distance=np.linalg.norm(vec,axis=1);dirs=unit(vec);targets=np.broadcast_to(lightpos,p.shape)
    rng=float(l['range']);atten=1/(1+(distance/rng)**2)
    if l['role']=='local_emission':atten*=np.clip(1-distance/rng,0,1)**2
   vis=np.ones(len(p)) if visibility is None else np.asarray(visibility(p,targets,l),float)
   if vis.shape!=(len(p),) or not np.isfinite(vis).all() or (vis<0).any() or (vis>1).any():raise ValueError('Visibility must be finite N weights 0..1')
   amount=np.maximum(np.sum(n*dirs,axis=1),0)*atten*vis*float(l['intensity'])*include
   contribution+=amount[:,None]*srgb_linear(np.array(l['color_srgb']))
   sample_count+=1
  field+=contribution/len(samples)
 return field,{'occlusion_evaluated':visibility is not None,'samples':sample_count,'linear_rgb':True}
