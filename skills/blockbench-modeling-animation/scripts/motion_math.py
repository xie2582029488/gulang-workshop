import numpy as np

def qm(q):
 q=np.asarray(q,float);q=q/np.linalg.norm(q,axis=-1,keepdims=True);x,y,z,w=np.moveaxis(q,-1,0)
 return np.stack([1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)],-1).reshape(q.shape[:-1]+(3,3))

def fk(p,r,parents):
 wp=np.empty_like(p);wr=np.empty_like(r)
 for i,pa in enumerate(parents):
  if pa<0:wp[...,i,:]=p[...,i,:];wr[...,i,:,:]=r[...,i,:,:]
  else:wp[...,i,:]=wp[...,pa,:]+np.einsum('...ij,...j->...i',wr[...,pa,:,:],p[...,i,:]);wr[...,i,:,:]=wr[...,pa,:,:]@r[...,i,:,:]
 return wp,wr

def eulers(m):
 out=[];prev=np.zeros(3)
 for a in m:
  y=np.arcsin(np.clip(-a[2,0],-1,1));x=np.arctan2(a[2,1],a[2,2]);z=np.arctan2(a[1,0],a[0,0]);v=np.array([x,y,z]);alt=np.array([x+np.pi,np.pi-y,z+np.pi]);v+=np.round((prev-v)/(2*np.pi))*2*np.pi;alt+=np.round((prev-alt)/(2*np.pi))*2*np.pi
  if np.linalg.norm(alt-prev)<np.linalg.norm(v-prev):v=alt
  out.append(v);prev=v
 return np.degrees(out)

def quats(e):
 h=np.radians(e)/2;s=np.sin(h);c=np.cos(h);sx,sy,sz=s.T;cx,cy,cz=c.T
 q=np.stack([sx*cy*cz-cx*sy*sz,cx*sy*cz+sx*cy*sz,cx*cy*sz-sx*sy*cz,cx*cy*cz+sx*sy*sz],1)
 for i in range(1,len(q)):
  if q[i-1]@q[i]<0:q[i]*=-1
 return q

def slerp(q0,q1,t):
 dot=q0@q1
 if dot<0:q1=-q1;dot=-dot
 if dot>.9995:
  q=q0[None]*(1-t[:,None])+q1[None]*t[:,None];return q/np.linalg.norm(q,axis=1)[:,None]
 theta=np.arccos(np.clip(dot,-1,1));return (np.sin((1-t)*theta)[:,None]*q0+np.sin(t*theta)[:,None]*q1)/np.sin(theta)

def reduce(values,times,rot,tol):
 if len(values)<3:return list(range(len(values))),0.
 raw=quats(values) if rot else values;keep={0,len(values)-1};stack=[(0,len(values)-1)];maxerr=0.
 while stack:
  a,b=stack.pop()
  if b-a<=1:continue
  t=(times[a+1:b]-times[a])/(times[b]-times[a])
  if rot:
   pred=slerp(raw[a],raw[b],t);err=np.degrees(2*np.arccos(np.clip(np.abs(np.sum(pred*raw[a+1:b],1)),-1,1)))
  else:err=np.linalg.norm(raw[a,None]*(1-t[:,None])+raw[b,None]*t[:,None]-raw[a+1:b],axis=1)
  j=int(np.argmax(err));error=float(err[j])
  if error>tol:
   i=a+1+j;keep.add(i);stack.extend([(a,i),(i,b)])
  else:maxerr=max(maxerr,error)
 return sorted(keep),maxerr

def evaluate(keys,times,rot):
 if not keys:return np.broadcast_to(np.eye(3),(len(times),3,3)).copy() if rot else np.zeros((len(times),3))
 kt=np.array([k['time'] for k in keys]);v=np.array([[float(k['data_points'][0][ax]) for ax in 'xyz'] for k in keys]);q=quats(v) if rot else None
 if len(keys)==1:return np.repeat(qm(q) if rot else v,len(times),axis=0)
 out=np.empty((len(times),3,3) if rot else (len(times),3))
 ix=np.clip(np.searchsorted(kt,times,side='right')-1,0,len(keys)-2)
 for a in np.unique(ix):
  mask=ix==a;t=np.clip((times[mask]-kt[a])/(kt[a+1]-kt[a]),0,1)
  out[mask]=qm(slerp(q[a],q[a+1],t)) if rot else v[a]*(1-t[:,None])+v[a+1]*t[:,None]
 return out
