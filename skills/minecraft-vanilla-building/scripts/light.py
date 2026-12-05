"""Estimate a dominant light from patches on one diffuse material with known normals."""
import argparse
import json
import math
from pathlib import Path
import numpy as np
from PIL import Image
from palette import read_json

def direction(azimuth,elevation):
    a,e=np.radians([azimuth,elevation])
    return np.array([np.sin(a)*np.cos(e),np.sin(e),np.cos(a)*np.cos(e)])

def fit(image, samples):
    rgb=np.asarray(Image.open(image).convert("RGB"))/255
    linear=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    lum=linear@np.array([.2126,.7152,.0722])
    observations=[];normals=[]
    for s in samples:
        x,y,w,h=s["rect"]
        if min(x,y)<0 or min(w,h)<1 or x+w>lum.shape[1] or y+h>lum.shape[0]:
            raise ValueError("Patch outside image")
        n=np.asarray(s["normal"],float)
        if n.shape!=(3,) or not np.isfinite(n).all() or np.linalg.norm(n)==0:
            raise ValueError("Expected a nonzero world-space normal")
        observations.append(float(np.median(lum[y:y+h,x:x+w])))
        normals.append(n/np.linalg.norm(n))
    y=np.asarray(observations);N=np.array(normals)
    if len(y)<4 or np.linalg.matrix_rank(N)<3 or np.ptp(y)<.015:
        return {"confidence":"不足","reason":"需要同材质、不同朝向且有亮度差的采样面","luminance":observations}
    fits=[]
    for az in range(-180,180,5):
        for el in range(-75,91,5):
            d=direction(az,el)
            design=np.column_stack([np.ones(len(y)),np.maximum(0,N@d)])
            if np.linalg.matrix_rank(design)<2:continue
            ambient,strength=np.linalg.lstsq(design,y,rcond=None)[0]
            if ambient<-.005 or strength<=0:continue
            err=np.sqrt(np.mean((np.maximum(ambient,0)+strength*design[:,1]-y)**2))
            fits.append((err,az,el,d))
    if not fits:return {"confidence":"不足","reason":"采样面无法用单主光解释"}
    fits.sort(key=lambda f:f[0]);err,az,el,d=fits[0]
    tolerance=max(.008,.05*np.ptp(y))
    cone=max(math.degrees(math.acos(np.clip(d@v,-1,1))) for e,_,_,v in fits if e<=err+tolerance)
    confidence="候选较集中" if cone<30 and err/np.ptp(y)<.15 else "方向不唯一或光照复杂"
    return {"confidence":confidence,"azimuth":az,"elevation":el,"to_light_xyz":d.round(4).tolist(),
            "sample_rmse":round(float(err),4),"candidate_spread_deg":round(cone,1),"luminance":observations}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image");p.add_argument("samples")
    a=p.parse_args();print(json.dumps(fit(a.image,read_json(a.samples)),ensure_ascii=False,indent=2))

