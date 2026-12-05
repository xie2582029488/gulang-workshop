"""TL-09 relationship study: two single-gong outward jumps, not a whole roof.

Local X follows the eave; local +Z is outward. This is an original discretized
teaching host, not source-model reconstruction or a structural simulation.
"""
def bujian_bay_cells(first='counted',jump=3,spacing=14,turns=0,origin=(0,0,0)):
 if first not in ('counted','stolen'):raise ValueError('first jump counted/stolen only')
 if jump not in (3,4) or spacing not in (14,20):raise ValueError('Unstudied teaching dimensions')
 if turns not in range(4) or len(origin)!=3 or any(type(v)!=int for v in origin):raise ValueError('Integer origin and quarter turn')
 d={};roles={}
 def put(x,y,z,st,role):
  p=(x,y,z);st='minecraft:'+st
  if p in d and d[p]!=st:raise ValueError(('Ambiguous shared cell',p,d[p],st,roles[p],role))
  d[p]=st;roles.setdefault(p,set()).add(role)
 def box(a,b,st,role):
  for x in range(a[0],b[0]+1):
   for y in range(a[1],b[1]+1):
    for z in range(a[2],b[2]+1):put(x,y,z,st,role)
 def arm(cx,y,cz,r,axis,role):
  for q in range(-r,r+1):
   if abs(q)==r:st='spruce_slab[type=top,waterlogged=false]'
   elif abs(q)==r-1:
    face=('west' if q>0 else 'east') if axis=='x' else ('north' if q>0 else 'south')
    st='spruce_stairs[facing='+face+',half=top,shape=straight,waterlogged=false]'
   else:st='spruce_planks'
   put(cx+(q if axis=='x' else 0),y,cz+(q if axis=='z' else 0),st,role)
 def hua(cx,y,end,role):
  for z in range(-1,end+1):
   st=('spruce_slab[type=top,waterlogged=false]' if z==end else
    'spruce_stairs[facing=north,half=top,shape=straight,waterlogged=false]' if z==end-1 else 'spruce_planks')
   put(cx,y,z,st,role)
 def dou(cx,y,z,role):put(cx,y,z,'oak_planks',role)
 centers=(-spacing//2,spacing//2);edge=spacing//2+9
 for cx in centers:
  tag='set'+str(cx)
  # Large lower dou: explicit flared seat, narrower root. No skirt on posts.
  put(cx,12,0,'spruce_planks',tag+'/lu-dou')
  put(cx,13,0,'spruce_planks',tag+'/lu-dou')
  for dx,dz,face in [(-1,0,'east'),(1,0,'west'),(0,-1,'south'),(0,1,'north')]:
   put(cx+dx,13,dz,'spruce_stairs[facing='+face+',half=top,shape=straight,waterlogged=false]',tag+'/lu-dou')
  for dx in [-1,1]:
   for dz in [-1,1]:put(cx+dx,13,dz,'spruce_slab[type=top,waterlogged=false]',tag+'/lu-dou')
  arm(cx,14,0,3,'x',tag+'/ni-dao-gong')
  hua(cx,14,jump,tag+'/hua-1')
  for dx in [-2,0,2]:dou(cx+dx,15,0,tag+'/axis-dou')
  dou(cx,15,jump,tag+'/jump-1-center-dou')
  hua(cx,16,2*jump,tag+'/hua-2')
  if first=='counted':
   arm(cx,16,jump,3,'x',tag+'/jump-1-gua-gong')
   for dx in [-2,2]:dou(cx+dx,17,jump,tag+'/jump-1-san-dou')
  # The tail and terminal remain axially supported in BOTH first-jump choices.
  dou(cx,17,jump,tag+'/tail-seat')
  dou(cx,17,2*jump,tag+'/terminal-center-dou')
  box((cx,18,jump),(cx,18,2*jump),'spruce_planks',tag+'/shua-tou-tail')
  put(cx,18,2*jump+1,'spruce_slab[type=top,waterlogged=false]',tag+'/shua-tou-tip')
  arm(cx,18,2*jump,3,'x',tag+'/ling-gong')
  for dx in [-2,2]:dou(cx+dx,19,2*jump,tag+'/terminal-san-dou')
  arm(cx,20,2*jump,4,'x',tag+'/ti-mu')
 # Shared ties are single pieces, not duplicated per set.
 box((-edge-1,16,0),(edge+1,16,0),'spruce_planks','shared/column-head-fang')
 if first=='counted':box((centers[0]-2,18,jump),(centers[1]+2,18,jump),'spruce_planks','shared/luo-han-fang')
 box((centers[0]-4,21,2*jump),(centers[1]+4,21,2*jump),'stripped_spruce_log[axis=x]','shared/eave-purlin')
 dirs=['north','east','south','west'];result=[]
 for (x,y,z),st in sorted(d.items()):
  rr=sorted(roles[(x,y,z)])
  for _ in range(turns):x,z=-z,x
  if 'facing=' in st:
   for face in dirs:
    if 'facing='+face in st:
     st=st.replace('facing='+face,'facing='+dirs[(dirs.index(face)+turns)%4]);break
  if turns%2:st=st.replace('axis=x','axis=z')
  result.append({'xyz':[x+origin[0],y+origin[1],z+origin[2]],'state':st,'role':rr[0] if len(rr)==1 else 'joint/'+'+'.join(rr),'participants':rr})
 return result

def verified_bujian_bay_cells(first='counted',jump=3,spacing=14,turns=0,origin=(0,0,0)):
 """Only the three practiced configurations; translation preserves interfaces.

 The caller supplies the documented T-shaped beam at local Y11 and preserves
 its columns. No automatically inferred inner branch, roof or column-top set.
 """
 if (first,jump,spacing,turns) not in {('counted',3,14,0),('stolen',3,14,0),('counted',4,20,1)}:
  raise ValueError('This host/jump/spacing/direction combination has no editor evidence')
 return bujian_bay_cells(first,jump,spacing,turns,origin)
