"""ZYX cube helpers. Angles in degrees, world transforms use row vectors."""
import itertools
import numpy as np

def rotation(degrees):
    x,y,z=np.radians(degrees);cx,sx=np.cos(x),np.sin(x);cy,sy=np.cos(y),np.sin(y);cz,sz=np.cos(z),np.sin(z)
    return np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]])@np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]])@np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]])

def euler_zyx(R):
    R=np.asarray(R,float)
    if not np.allclose(R.T@R,np.eye(3),atol=1e-6) or not np.isclose(np.linalg.det(R),1):
        raise ValueError('Expected a right-handed orthonormal basis')
    y=np.arcsin(np.clip(-R[2,0],-1,1))
    if abs(np.cos(y))>1e-6:x=np.arctan2(R[2,1],R[2,2]);z=np.arctan2(R[1,0],R[0,0])
    else:x=0.;z=np.arctan2(-R[0,1],R[1,1])
    return np.degrees([x,y,z]).tolist()

def segment(a,b,width,depth,extension=0):
    a=np.asarray(a,float);b=np.asarray(b,float);length=np.linalg.norm(b-a)
    if length<1e-8 or width<=0 or depth<0 or length+extension<=0:raise ValueError('Invalid segment dimensions')
    y=(b-a)/length;x=np.array([1.,0,0]);x-=y*np.dot(x,y)
    if np.linalg.norm(x)<.05:x=np.array([0.,0,1]);x-=y*np.dot(x,y)
    x/=np.linalg.norm(x);R=np.stack([x,y,np.cross(x,y)],axis=1)
    c=(a+b)/2;size=np.array([width,length+extension,depth])
    return {'from':(c-size/2).tolist(),'to':(c+size/2).tolist(),'origin':c.tolist(),'rotation':euler_zyx(R)}

def obb(element):
    if element.get('rescale') or element.get('inflate',0):raise ValueError('Inflate/rescale not supported by OBB culling')
    lo=np.array(element['from']);hi=np.array(element['to']);p=np.array(element.get('origin',[0,0,0]));R=rotation(element.get('rotation',[0,0,0]));center=(lo+hi)/2
    return (center-p)@R.T+p,(hi-lo)/2,R

def face_frame(face,h):
    x,y,z=h
    return tuple(map(np.array,{'north':([x,y,-z],[-2*x,0,0],[0,-2*y,0]),'south':([-x,y,z],[2*x,0,0],[0,-2*y,0]),'east':([x,y,z],[0,0,-2*z],[0,-2*y,0]),'west':([-x,y,-z],[0,0,2*z],[0,-2*y,0]),'up':([-x,y,-z],[2*x,0,0],[0,0,2*z]),'down':([-x,-y,z],[2*x,0,0],[0,0,-2*z])}[face]))

def contains(points,geometry,margin=.015):
    c,h,R=geometry
    return bool((h>0).all() and (np.abs((points-c)@R)<h-margin).all())
