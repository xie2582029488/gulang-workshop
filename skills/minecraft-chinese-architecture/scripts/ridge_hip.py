"""Bounded ridge-end / upper-hip co-edit, not a whole-roof generator.

origin is the OLD ridge axis at geometric upper surface of its purlin.
Positive X is outward. Two fixed lower anchors are (+17,-14,+/-17).
Profiles preserve measured half-block source contours except the documented
lower seat closure. A two-cell X ribbon is an ORIGINAL continuity adaptation.
Only push=0/4 is practiced. No source world is read by this emitter.
"""
BOTTOM=(55.5,56,57,57.5,58,59,59.5,60,61,62,63,64,65,66,67,68,68,69)
TOP=(59,60,60.5,61.5,62,63,63.5,64.5,65,66,67,68,69,70,71,72,73,74)

def ridge_hip_parts(origin,push=0):
    if len(origin)!=3 or any(type(v) is not int for v in origin):raise ValueError('integer XYZ required')
    if push not in (0,4):raise ValueError('Only practiced endpoint displacements 0/4 are supported')
    ox,oy,oz=origin;ridge={};hips={};paths=[]
    # A small chamfered ridge purlin; central support x=-1..1 is kept solid.
    for x in range(-8,push+3):
      for y in range(-3,0):
       for z in (-1,0,1):
        st='minecraft:dark_oak_planks'
        if x not in (-1,0,1) and y in (-3,-1) and z!=0:
            face='south' if z<0 else 'north';half='top' if y==-3 else 'bottom'
            st=f'minecraft:dark_oak_stairs[facing={face},half={half},shape=straight,waterlogged=false]'
        ridge[(ox+x,oy+y,oz+z)]=st
    for sign in (-1,1):
      path=[]
      for i in range(18):
        x=int((17-i+push*i/17)+.5);z=sign*(17-i)
        lo=(55 if i==0 else BOTTOM[i])-69;hi=TOP[i]-69
        path.append({'i':i,'axis':[ox+x,oy+lo,oz+z],'upper_y':oy+hi})
        # width two along X ensures a shared face at each adjacent Z step.
        for xx in (x,x+1):
          for h in range(round(2*lo),round(2*hi)):
            p=(ox+xx,oy+h//2,oz+z)
            hips.setdefault(p,set()).add(h%2)
      paths.append(path)
    cells={};solid_joints=[]
    for p,halves in hips.items():
        if p in ridge:
            # A chamfer is suitable on an exposed contour, not underneath a
            # new full timber intersection. Preserve purlin ownership/material,
            # but make this specific interface solid instead of leaving a hole.
            if len(halves)==2 and '_stairs[' in ridge[p]:
                ridge[p]='minecraft:dark_oak_planks';solid_joints.append(list(p))
            continue
        st='minecraft:spruce_planks' if len(halves)==2 else 'minecraft:spruce_slab[type='+('bottom' if 0 in halves else 'top')+',waterlogged=false]'
        cells[p]=st
    return {'ridge':ridge,'hips':cells,'paths':paths,'new_axis':[ox+push,oy,oz],
            'physical_ridge_last_x':ox+push+2,'fixed_lower_axes':[[ox+17,oy-14,oz-17],[ox+17,oy-14,oz+17]],'solid_joints':solid_joints}

def ridge_hip_cells(origin,push=0):
    p=ridge_hip_parts(origin,push);merged=dict(p['ridge']);merged.update(p['hips'])
    return [{'xyz':list(k),'state':v} for k,v in sorted(merged.items())]
