"""Bounded static window expressions. Caller owns jambs, head, sill and clearance.
See the recipe catalogue for host, ranges and clearance.
"""
import construction_session as cs

def canon(st):return cs.canonical(st if ':' in st else 'minecraft:'+st)
def put(d,xyz,st):
 k=tuple(xyz);st=canon(st)
 if k in d and d[k]!=st:raise ValueError(('conflict',k))
 d[k]=st

def window_cells(width=5,height=4,method='wood',origin=(0,0,0),turns=0,mirror=False):
 """Opening only, +Z front. Host owns full jambs, sill and lintel around it."""
 if width<3 or height<3 or width%2!=1:raise ValueError('Odd width >=3, height >=3 required')
 d={}
 for y in range(height):
  for x in range(width):
   st='air'
   if method=='wood-lattice':
    connect='true' if y==height-1 else 'false'
    st='spruce_fence[north=false,south=false,east='+connect+',west='+connect+']'
   elif method in ['wood','wood-divided']:
    # Fine verticals + one top rail; closed gates are horizontal visual panels, not doors.
    cross_row=y==height-1 or (method=='wood-divided' and y==1)
    if x%2==0:
     st='spruce_fence[north=false,south=false,east='+('true' if cross_row and x<width-1 else 'false')+',west='+('true' if cross_row and x>0 else 'false')+']'
    elif cross_row:st='spruce_fence_gate[facing=south,in_wall=false,open=false]'
    # Paired step-shaped reveals return to the full jamb, preserving the central opening.
    if x in [0,width-1] and y in [0,height-1]:
     st='spruce_stairs[facing='+('west' if x==0 else 'east')+',half='+('bottom' if y==0 else 'top')+',shape=straight]'
   else:raise ValueError(method)
   put(d,[x,y,0],st)
 # Exact rotate of coordinates and state horizontal connections; mirror swaps left/right shape.
 result={}
 dirs=['north','east','south','west']
 for (x,y,z),st in d.items():
  full=cs.canonical(st);name,_,tail=full.partition('[');p=dict(item.split('=') for item in tail.rstrip(']').split(',')) if tail else {};x=width-1-x if mirror else x
  def tf(face):
   if mirror:face={'east':'west','west':'east'}.get(face,face)
   return dirs[(dirs.index(face)+turns)%4]
  p={tf(k) if k in dirs else k:(tf(v) if k=='facing' and v in dirs else v) for k,v in p.items()}
  if mirror and p.get('shape','').endswith(('left','right')):
   p['shape']=p['shape'].replace('left','TEMP').replace('right','left').replace('TEMP','right')
  if turns%2 and p.get('axis') in ['x','z']:p['axis']={'x':'z','z':'x'}[p['axis']]
  for _ in range(turns%4):x,z=-z,x
  text=name+('['+','.join(k+'='+v for k,v in sorted(p.items()))+']' if p else '')
  put(result,[x+origin[0],y+origin[1],z+origin[2]],text)
 return result

def window_expression_cells(width=5,height=4,method=None,origin=(0,0,0),turns=0,mirror=False):
 if method not in ['wood','wood-divided','wood-lattice']:raise ValueError('Only three bounded wood expressions; use a separate experiment for new grammar')
 if (width,height) not in [(5,4),(7,5)]:raise ValueError('Unverified size: test as an experiment before extending supported scope')
 return [{'xyz':list(p),'state':st} for p,st in sorted(window_cells(width,height,method,origin,turns,mirror).items()) if st!=cs.AIR]
