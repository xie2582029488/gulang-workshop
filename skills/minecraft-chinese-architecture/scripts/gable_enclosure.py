"""Bounded gable infill candidate. Origin is the centre of the local platform.
The fixed host frame plane is z=7; published heights refer to this host only.
No source model is loaded. Full, windboard and stepped infill are distinct roles.
"""
import math
PROFILE=(25,24.5,24,23.5,23,22,21,20,19,18,17,16.5,16.5,16.5,17)

def gable_enclosure_cells(style='stepped',setback=1,returns=True,origin=(0,0,0)):
 if style not in ('windboard','full','stepped'):raise ValueError('Unknown infill strategy')
 if setback not in (1,2):raise ValueError('Only fixed-host setbacks 1/2 are candidates')
 if len(origin)!=3 or any(type(i) is not int for i in origin):raise ValueError('Integer XYZ origin')
 d={}
 def timber(x,y,z):
  if -10<=z<=10 and (x,y) in [(-10,16),(10,16),(-7,19),(7,19),(-4,22),(4,22),(0,24)]:return True
  if z not in (-7,7):return False
  return ((abs(x)==10 and 2<=y<=13) or (-10<=x<=10 and y in (14,15))
   or (abs(x)==7 and y in (16,17)) or (-7<=x<=7 and y==18)
   or (abs(x)==4 and y in (19,20)) or (-4<=x<=4 and y==21)
   or (x==0 and y in (22,23)))
 def fill(x,z,lo,hi,role):
  for y in range(int(lo),math.ceil(hi)):
   if timber(x,y,z):continue
   top=min(hi,y+1)
   # Minecraft cannot place a plaster lower slab and a wood upper slab in one
   # cell. At the HALF-height roof underside, retain the roof material and
   # complete its local backing cell; never silently discard the wall half.
   contact=top!=y+1
   st='minecraft:spruce_planks' if contact else 'minecraft:smooth_sandstone'
   p=(x,y,z)
   if p not in d:d[p]={'xyz':[x+origin[0],y+origin[1],z+origin[2]],'state':st,'role':'roof-contact' if contact else role}
 for x in range(-10,11):
  ceiling=PROFILE[abs(x)]
  if style=='full':fill(x,8,2,ceiling,'wall-full');continue
  step=14 if style=='windboard' else (21 if abs(x)<=3 else 18 if abs(x)<=6 else 14)
  # A stepped masonry silhouette must occlude lower timber runs in FRONT of
  # them. Co-planar infill that skips every beam reads as a windboard facade.
  front=7 if style=='windboard' else 8
  fill(x,front,2,step,'wall-front')
  fill(x,7-setback,2,ceiling,'wall-backing')
  if returns and abs(x)==10:
   for z in range(8-setback,front):fill(x,z,2,ceiling,'wall-returns')
 return [d[k] for k in sorted(d)]

def verified_gable_enclosure_cells(style='stepped',setback=1,origin=(0,0,0)):
 """Published subset: only editor-tested style/depth pairs, with side returns.
 Requires the exact documented host interface; not an arbitrary roof infiller.
 """
 if (style,setback) not in {('windboard',1),('full',1),('stepped',1),('stepped',2)}:
  raise ValueError('This host/style/depth combination has not been practiced')
 return gable_enclosure_cells(style,setback,True,origin)
