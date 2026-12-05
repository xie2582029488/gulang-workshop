"""TL10 eave-to-inner-column teaching sections, not a whole building."""
def column_frame_cells(span=12,turns=0,origin=(0,0,0)):
 if span not in (12,18) or turns not in range(4):raise ValueError('Bounded teaching sizes')
 d={};roles={}
 def put(x,y,z,s,role):
  p=(x,y,z);s='minecraft:'+s
  if p in d and d[p]!=s:raise ValueError(('unresolved shared cell',p,d[p],s,roles[p],role))
  d[p]=s;roles.setdefault(p,set()).add(role)
 def box(a,b,s,role):
  for x in range(a[0],b[0]+1):
   for y in range(a[1],b[1]+1):
    for z in range(a[2],b[2]+1):put(x,y,z,s,role)
 def arm(cx,y,cz,r,axis,role):
  for q in range(-r,r+1):
   s='spruce_planks'
   if abs(q)==r:s='spruce_slab[type=top,waterlogged=false]'
   elif abs(q)==r-1:
    f=('west' if q>0 else 'east') if axis=='x' else ('north' if q>0 else 'south')
    s='spruce_stairs[facing='+f+',half=top,shape=straight,waterlogged=false]'
   put(cx+(q if axis=='x' else 0),y,cz+(q if axis=='z' else 0),s,role)
 def dou(x,y,z,role):put(x,y,z,'oak_planks',role)
 def hua(x,y,end,role):
  for z in range(0,end+1):
   s='spruce_slab[type=top,waterlogged=false]' if z==end else 'spruce_stairs[facing=north,half=top,shape=straight,waterlogged=false]' if z==end-1 else 'spruce_planks'
   put(x,y,z,s,role)
 box((-13,1,-span-6),(13,1,10),'stone_bricks','host/platform')
 for cx in (-8,8):
  for cz,kind in [(0,'eave'),(-span,'inner')]:
   tag=kind+'/'+str(cx)
   box((cx-1,2,cz-1),(cx+1,2,cz+1),'polished_andesite',tag+'/base')
   box((cx-1,3,cz-1),(cx+1,10,cz+1),'stripped_spruce_log[axis=y]',tag+'/post')
   put(cx,12,cz,'spruce_planks',tag+'/lu-dou')
   put(cx,13,cz,'spruce_planks',tag+'/lu-dou')
   for dx,dz,f in [(-1,0,'east'),(1,0,'west'),(0,-1,'south'),(0,1,'north')]:put(cx+dx,13,cz+dz,'spruce_stairs[facing='+f+',half=top,shape=straight,waterlogged=false]',tag+'/lu-dou')
   for dx in (-1,1):
    for dz in (-1,1):put(cx+dx,13,cz+dz,'spruce_slab[type=top,waterlogged=false]',tag+'/lu-dou')
   arm(cx,14,cz,3,'x',tag+'/ni-dao-gong')
   for dx in (-2,0,2):dou(cx+dx,15,cz,tag+'/axis-dou')
  tag='eave/'+str(cx)
  hua(cx,14,3,tag+'/hua-1')
  dou(cx,15,3,tag+'/jump-1-center')
  hua(cx,16,6,tag+'/hua-2')
  arm(cx,16,3,3,'x',tag+'/gua-gong')
  for dx in (-2,2):dou(cx+dx,17,3,tag+'/san-dou-1')
  dou(cx,17,3,tag+'/shua-tail-seat');dou(cx,17,6,tag+'/terminal-seat')
  box((cx,18,3),(cx,18,6),'spruce_planks',tag+'/shua-tou')
  put(cx,18,7,'spruce_slab[type=top,waterlogged=false]',tag+'/shua-tip')
  arm(cx,18,6,3,'x',tag+'/ling-gong')
  for dx in (-2,2):dou(cx+dx,19,6,tag+'/terminal-san-dou')
  arm(cx,20,6,4,'x',tag+'/ti-mu')
  # Full-depth beam reaches BOTH column axes; carve only lower midspan corners.
  # The two layer beam has no fake lower slab gap at its bearing ends.
  for z in range(-span,1):
   low='spruce_planks'
   if -span+2<=z<=-2:low='spruce_slab[type=top,waterlogged=false]'
   if z==-span+1:low='spruce_stairs[facing=north,half=top,shape=straight,waterlogged=false]'
   if z==-1:low='spruce_stairs[facing=south,half=top,shape=straight,waterlogged=false]'
   put(cx,16,z,low,'ru-fu/'+str(cx))
   put(cx,17,z,'spruce_planks','ru-fu/'+str(cx))
  # A finite transverse section above the pressure beam. Its two cut ends
  # are deliberately exposed, not claimed to be the ends of a complete beam.
  box((cx,20,-span-3),(cx,21,-span+3),'stripped_spruce_log[axis=z]','cut-upper-fu/'+str(cx))
 # These ties are single shared physical members across each column row.
 for cz,kind in [(0,'eave'),(-span,'inner')]:
  box((-6,9,cz),(6,10,cz),'spruce_planks',kind+'/lan-e')
  box((-10,11,cz-1),(10,11,cz+1),'spruce_planks',kind+'/pu-bai-fang')
  for x in range(-10,11):
   if x not in (-8,8):put(x,16,cz,'spruce_planks',kind+'/column-head-fang')
   else:put(x,16,cz,'spruce_planks',kind+'/column-head-fang')
 box((-10,18,-span),(10,18,-span),'spruce_planks','inner/die-fang')
 box((-10,19,-span),(10,19,-span),'spruce_planks','inner/ya-cao-fang')
 box((-10,18,3),(10,18,3),'spruce_planks','shared/luo-han-fang')
 box((-12,21,6),(12,21,6),'stripped_spruce_log[axis=x]','shared/eave-purlin')
 dirs=['north','east','south','west'];out=[]
 for (x,y,z),s in sorted(d.items()):
  rr=sorted(roles[x,y,z])
  for _ in range(turns):x,z=-z,x
  for face in dirs:
   if 'facing='+face in s:
    s=s.replace('facing='+face,'facing='+dirs[(dirs.index(face)+turns)%4]);break
  if turns%2:
   s=s.replace('axis=x','axis=TEMP').replace('axis=z','axis=x').replace('axis=TEMP','axis=z')
  out.append({'xyz':[x+origin[0],y+origin[1],z+origin[2]],'state':s,'role':rr[0] if len(rr)==1 else 'joint/'+'+'.join(rr),'participants':rr})
 return out

def column_contacts(span=12,turns=0,origin=(0,0,0)):
 def tf(p):
  x,y,z=p
  for _ in range(turns):x,z=-z,x
  return [x+origin[0],y+origin[1],z+origin[2]]
 rows=[]
 for x in (-8,8):
  for z in (0,-span):
   for y in (10,11,12,13,14,15):rows.append(((x,y,z),'column-axis'))
  for z in (0,-span):rows.append(((x,16,z),'ru-fu-end-full-depth'))
  for y in (17,18,19):rows.append(((x,y,-span),'pressure-to-upper-fu'))
  for p in [(x,14,3),(x,15,3),(x,16,6),(x,17,6),(x-2,18,6),(x+2,18,6),(x-2,19,6),(x+2,19,6),(x,20,6)]:rows.append((p,'outward-chain'))
 return [{'lower':tf(p),'upper':tf((p[0],p[1]+1,p[2])),'role':r} for p,r in rows]


def verified_column_connections(span=12,turns=0,origin=(0,0,0)):
 """Studied joints only; excludes host and cut upper-beam demonstration."""
 if type(span)!=int or type(turns)!=int or (span,turns) not in {(12,0),(18,1)}:
  raise ValueError('Column span/direction not editor-practiced')
 if len(origin)!=3 or any(type(v)!=int for v in origin) or not 0<=origin[1]<=203:
  raise ValueError('Integer origin and supported creation height required')
 rows=column_frame_cells(span,turns,origin)
 return [r for r in rows if r['xyz'][1]>=origin[1]+12 and not any(x.startswith('cut-upper-fu/') for x in r['participants'])]
