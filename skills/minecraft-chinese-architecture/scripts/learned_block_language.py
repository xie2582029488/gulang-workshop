"""Small original, bounded recipes distilled from native editor experiments.

Pure Python emits coordinates and complete 1.20.1 BlockStates. The caller must
place a real supporting host and review the combined building. No source model
or third-party asset is embedded.
"""
import argparse,json

def frieze_cells(span=10,origin=(0,0,0),axis='x',method='gate-wall'):
 if span<5 or span>12 or axis not in ['x','z']:raise ValueError('Unsupported frieze parameters')
 x,y,z=origin;out=[]
 for t in range(1,span):
  pos=[x+t,y,z] if axis=='x' else [x,y,z+t]
  if method=='gate-wall':
   if t in [1,span-1]:
    props='east=low,north=none,south=none,west=low' if axis=='x' else 'east=none,north=low,south=low,west=none'
    st='minecraft:andesite_wall['+props+',up=false,waterlogged=false]'
   else:st='minecraft:oak_fence_gate[facing='+('north' if axis=='x' else 'east')+',in_wall='+('true' if t in [2,span-2] else 'false')+',open=false,powered=false]'
  elif method=='trapdoor':
   pos[1]+=1
   if t in [1,span-1]:
    # Final corner post-head arms overwrite these two end cells in the host.
    face=('west' if t==1 else 'east') if axis=='x' else ('north' if t==1 else 'south')
    st='minecraft:oak_stairs[facing='+face+',half=top,shape=straight,waterlogged=false]'
   else:st='minecraft:oak_trapdoor[facing='+('north' if axis=='x' else 'east')+',half=top,open=false,powered=false,waterlogged=false]'
  else:raise ValueError('Choose a tested method')
  out.append({'xyz':pos,'state':st})
 return out

def arm_cells(origin=(0,0,0),method='paired-slabs'):
 """Positive-Z exposed arm. Interior elevation origin is the first log bottom.

 Proven limited source/host use, not a structural strength solver. Keep a real
 wall/column at the root and an outer support. Source uses both halves in two
 neighboring Y cells: omitting the lower top slab loses finite end contact.
 """
 if method not in ['paired-slabs','stair-corbel','missing-half-negative']:raise ValueError(method)
 x,y,z=origin;out=[]
 def add(dx,dy,dz,st):out.append({'xyz':[x+dx,y+dy,z+dz],'state':st})
 for d in range(7):
  if d<=2:add(0,0,d,'minecraft:stripped_mangrove_log[axis=z]')
  elif d<=4:
   if method!='missing-half-negative':add(0,-1,d,'minecraft:mangrove_slab[type=top,waterlogged=false]')
   add(0,0,d,'minecraft:mangrove_slab[type=bottom,waterlogged=false]')
  else:add(0,-1,d,'minecraft:stripped_mangrove_log[axis=z]')
 add(0,1,0,'minecraft:mangrove_slab[type=bottom,waterlogged=false]')
 add(0,1,1,'minecraft:mangrove_trapdoor[facing=south,half=bottom,open=false,powered=false,waterlogged=false]')
 add(0,0,6,'minecraft:mangrove_trapdoor[facing=east,half=bottom,open=false,powered=false,waterlogged=false]')
 if method=='stair-corbel':
  for d in [1,2,4]:add(0,-1,d,'minecraft:mangrove_stairs[facing=north,half=top,shape=straight,waterlogged=false]')
 return out

def balustrade_cells(a=(0,0),b=(12,0),floor_y=0,method=0):
 """S05 straight framed rail. Side posts carry bars across intentional void.

 Gate model bottom is 5/16 above this cell; this is not full-cube support.
 Tested X/Z lines in three original tiers, length12 node and 90deg whole host.
 Client neighbor updates/collision are not certified by this editor recipe.
 """
 x,z=a;xx,zz=b
 if (x!=xx and z!=zz) or a==b or method not in [0,1,2]:raise ValueError('Straight nonzero rail only')
 axis='x' if x!=xx else 'z';length=abs(xx-x)+abs(zz-z);dx=(1 if xx>x else -1) if x!=xx else 0;dz=(1 if zz>z else -1) if z!=zz else 0;out=[]
 for i in range(length+1):
  xyz=[x+dx*i,floor_y,z+dz*i]
  if i%4==0 or i==length:
   st='minecraft:stripped_dark_oak_log[axis=y]'
   out.append({'xyz':[xyz[0],floor_y+1,xyz[2]],'state':'minecraft:dark_oak_slab[type=bottom,waterlogged=false]'})
  elif method==0:st='minecraft:spruce_fence_gate[facing='+('south' if axis=='x' else 'east')+',in_wall=false,open=false,powered=false]'
  elif method==1:st='minecraft:spruce_fence[east='+str(axis=='x').lower()+',north='+str(axis=='z').lower()+',south='+str(axis=='z').lower()+',waterlogged=false,west='+str(axis=='x').lower()+']'
  else:st='minecraft:dark_oak_planks'
  out.append({'xyz':xyz,'state':st})
 return out

def stepped_bracket_cells(origin=(0,0,0),face='south',method=0):
 """S07 bounded visual corbel with real column root and upper bearer required.

 Not a historical dougong classification. Half-step and stair constructions
 are alternatives with different silhouettes; method2 is the solid comparison.
 """
 if face not in ['north','south','east','west'] or method not in [0,1,2]:raise ValueError('Unsupported corbel')
 x,y,z=origin;dx,dz={'south':(0,1),'north':(0,-1),'east':(1,0),'west':(-1,0)}[face];cross=(-dz,dx);out=[]
 def add(t,dy,side,st):out.append({'xyz':[x+t*dx+side*cross[0],y+dy,z+t*dz+side*cross[1]],'state':st})
 axis='z' if dz else 'x';inward={'north':'south','south':'north','east':'west','west':'east'}[face]
 for side in [-1,0,1]:add(0,1,side,'minecraft:mangrove_slab[type=top,waterlogged=false]' if method!=2 else 'minecraft:mangrove_planks')
 add(0,0,0,'minecraft:stripped_mangrove_log[axis=y]')
 if method==0:
  add(1,1,0,'minecraft:mangrove_slab[type=top,waterlogged=false]');add(1,2,0,'minecraft:mangrove_slab[type=bottom,waterlogged=false]');add(2,2,0,'minecraft:mangrove_slab[type=bottom,waterlogged=false]')
 elif method==1:
  for t in [1,2]:add(t,1,0,'minecraft:mangrove_stairs[facing='+inward+',half=top,shape=straight,waterlogged=false]')
 else:
  for t in [1,2]:
   for yy in [1,2]:add(t,yy,0,'minecraft:mangrove_planks')
 # The cross-arm top slab alone floats half a block above its column root.
 add(0,1,0,'minecraft:mangrove_planks')
 # The outer bearing is a full-contact seat, not an unsupported thin tip.
 if method!=2:add(2,2,0,'minecraft:mangrove_planks')
 return out

def contour_rail_cells(points,floor_y=0,method=0):
 """S09 one-cell Manhattan contour, including staircase diagonals.

 Each point needs a floor. Static neighbor properties describe this supplied
 contour, not a Minecraft neighbor-update or collision simulation.
 """
 if method not in [0,1,2] or len(points)<4:raise ValueError('Invalid rail')
 pts=list(dict.fromkeys(tuple(p) for p in points));ps=set(pts);out=[]
 for i,(x,z) in enumerate(pts):
  flags={k:(x+dx,z+dz) in ps for k,(dx,dz) in {'east':(1,0),'west':(-1,0),'north':(0,-1),'south':(0,1)}.items()}
  if i%8==0:
   st='minecraft:stripped_dark_oak_log[axis=y]';out.append({'xyz':[x,floor_y+1,z],'state':'minecraft:dark_oak_slab[type=bottom,waterlogged=false]'})
  elif method==2:st='minecraft:dark_oak_planks'
  else:st='minecraft:'+('spruce_fence' if method==0 else 'iron_bars')+'['+','.join(k+'='+str(v).lower() for k,v in flags.items())+',waterlogged=false]'
  out.append({'xyz':[x,floor_y,z],'state':st})
 return out

def octagonal_roof_cells(center=(0,0),radius=12,eave=10,rise=6,hole=0):
 """S09 octagonal half-grid roof with eight green arrises; bounded artwork.

 Returns a skin, not a frame or weather simulation. Center/radius are integer
 block coordinates. Tested with radial posts in the S09 editor hosts.
 """
 import math
 cx,cz=center
 if radius<4 or not 0<=hole<radius:raise ValueError('Invalid roof')
 k=math.sqrt(2)-1;corners=[(radius,k*radius),(k*radius,radius),(-k*radius,radius),(-radius,k*radius),(-radius,-k*radius),(-k*radius,-radius),(k*radius,-radius),(radius,-k*radius)]
 def gauge(x,z):return max(abs(x),abs(z),(abs(x)+abs(z))/math.sqrt(2))
 q={};green={}
 for z in range(-radius,radius+1):
  for x in range(-radius,radius+1):
   r=gauge(x,z)
   if r>radius or r<hole:continue
   boundary=any(gauge(x+dx,z+dz)>radius for dx,dz in [(1,0),(-1,0),(0,1),(0,-1)])
   arris=min(abs(x*b-z*a)/math.hypot(a,b) for a,b in corners)<.6
   lift=max(0,(r/radius-.7)/.3)*(.7 if arris else 0)
   q[x,z]=round(2*(eave+rise*max(0,1-r/radius)**1.45+lift))
   green[x,z]=boundary or arris
 cells=[]
 for (x,z),top in q.items():
  near=[q[u,v] for u,v in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)] if (u,v) in q];lo=min([top-2]+[n-1 for n in near]);stem='warped' if green[x,z] else 'andesite'
  for y in range(lo//2,(top-1)//2+1):
   hs={h%2 for h in range(max(lo,2*y),min(top,2*y+2))};typ='double' if len(hs)==2 else ('bottom' if 0 in hs else 'top')
   cells.append({'xyz':[cx+x,y,cz+z],'state':'minecraft:'+stem+'_slab[type='+typ+',waterlogged=false]'})
 return {'cells':cells,'surface':[[cx+x,cz+z,t] for (x,z),t in q.items()],'hole':hole,'radius':radius,'frame_owned_by_caller':True}

def layered_frieze_cells(origin=(0,0,0),span=8,method=0,face='south'):
 """S08 source-informed white pockets/wood frame; caller owns bearing frame.

 Only a facade ornament, not a complete historical bracket set. Static gates
 and trapdoors keep explicit state; editor tests do not certify client updates.
 """
 if span<4 or face not in ['north','south'] or method not in [0,1,2]:raise ValueError('Unsupported frieze')
 x,y,z=origin;sg=1 if face=='south' else -1;out=[]
 def add(t,dy,dz,st):out.append({'xyz':[x+t,y+dy,z+sg*dz],'state':st})
 for t in range(span+1):
  if t in [0,span]:
   for dy in [0,1,2]:add(t,dy,0,'minecraft:oak_log[axis=y]')
   continue
  add(t,0,0,'minecraft:spruce_slab[type=bottom,waterlogged=false]' if method!=2 else 'minecraft:spruce_planks')
  add(t,2,0,'minecraft:spruce_slab[type=top,waterlogged=false]' if method!=2 else 'minecraft:spruce_planks')
  if t in [0,span]:add(t,1,0,'minecraft:oak_log[axis=y]')
  else:add(t,1,0,'minecraft:smooth_quartz_slab[type=bottom,waterlogged=false]' if method==0 else ('minecraft:smooth_quartz' if method==1 else 'minecraft:spruce_planks'))
 for t,stem in [(span//2-1,'warped'),(span//2,'acacia'),(span//2+1,'warped')]:
  add(t,1,1,'minecraft:'+stem+'_fence_gate[facing='+face+',in_wall=false,open=false,powered=false]')
 return out

def red_white_frieze_cells(origin=(0,0,0),span=8,axis='x',method=0,normal=1):
 """S10 original red bearer/white negative-space motif, not a dougong solver.

 Four rows and an explicit red backing. End posts remain full cells; half
 pieces belong only in the intervening ornament. Without that backing the
 pattern becomes a perforated screen. normal is the outward +/-Z for X,
 +/-X for Z. method1 is a broad white comparison, method2 solid red.
 """
 if span<6 or axis not in ['x','z'] or method not in [0,1,2] or normal not in [-1,1]:raise ValueError('Invalid frieze')
 x,y,z=origin;out=[]
 for t in range(span+1):
  for dy in range(4):
   out.append({'xyz':[x+t if axis=='x' else x-normal,y+dy,z-normal if axis=='x' else z+t],'state':'minecraft:mangrove_planks'})
   st='minecraft:mangrove_planks'
   if t not in [0,span] and dy in [1,2]:
    if method==1:st='minecraft:white_concrete'
    elif method==0:
     if dy==1 and t%6 in [1,2,4,5]:st='minecraft:birch_slab[type=top,waterlogged=false]'
     elif dy==2 and t%6 in [2,3,4]:st='minecraft:birch_slab[type=bottom,waterlogged=false]'
   elif method==0 and t not in [0,span] and dy==3:
    st='minecraft:birch_slab[type=top,waterlogged=false]'
   out.append({'xyz':[x+t if axis=='x' else x,y+dy,z+t if axis=='z' else z],'state':st})
 return out

def polychrome_rail_cells(a=(0,0),b=(10,0),floor_y=0,method=0):
 """S10 framed cyan panels; posts own top caps, panels hang between posts.

 Single closed gate row is not treated as a ground-standing solid cube. Caller
 owns the floor. Rotation and neighbor simulation are separate checks.
 """
 x,z=a;X,Z=b
 if a==b or (x!=X and z!=Z) or method not in [0,1,2]:raise ValueError('Invalid rail')
 axis='x' if x!=X else 'z';n=abs(X-x)+abs(Z-z);dx=(1 if X>x else -1) if x!=X else 0;dz=(1 if Z>z else -1) if z!=Z else 0;out=[]
 for t in range(n+1):
  xx,zz=x+t*dx,z+t*dz
  if t%5==0 or t==n:
   for dy in [0,1]:out.append({'xyz':[xx,floor_y+dy,zz],'state':'minecraft:red_concrete'})
   out.append({'xyz':[xx,floor_y+2,zz],'state':'minecraft:light_weighted_pressure_plate[power=0]'})
  else:
   if method==0:st='minecraft:warped_fence_gate[facing='+('south' if axis=='x' else 'east')+',in_wall=false,open=false,powered=false]'
   elif method==1:st='minecraft:warped_fence[east='+str(axis=='x').lower()+',west='+str(axis=='x').lower()+',north='+str(axis=='z').lower()+',south='+str(axis=='z').lower()+',waterlogged=false]'
   else:st='minecraft:mangrove_planks'
   out.append({'xyz':[xx,floor_y,zz],'state':st})
   out.append({'xyz':[xx,floor_y+1,zz],'state':'minecraft:mangrove_slab[type=bottom,waterlogged=false]'})
 return out

def red_frame_screen_cells(origin=(0,0,0),span=6,height=4,axis='x',method=0,face='south'):
 """S10 unconnected fence POSTS versus connected panel versus solid infill.

 Frame all four edges. Static false connection flags are an editorial visual
 state: Minecraft may recalculate them. Do not promise unchanged client art.
 """
 if span<3 or height<2 or axis not in ['x','z'] or method not in [0,1,2] or face not in ['north','south','east','west']:raise ValueError('Invalid screen')
 x,y,z=origin;out=[]
 for t in range(span+1):
  for dy in range(height+2):
   st='minecraft:mangrove_planks'
   if t not in [0,span] and dy not in [0,height+1]:
    if method==0:st='minecraft:warped_fence[east=false,west=false,north=false,south=false,waterlogged=false]'
    elif method==1:st='minecraft:warped_trapdoor[facing='+face+',half=bottom,open=true,powered=false,waterlogged=false]'
    else:st='minecraft:white_concrete'
   out.append({'xyz':[x+t if axis=='x' else x,y+dy,z+t if axis=='z' else z],'state':st})
 return out

def garden_screen_cells(origin=(0,0,0),method=0):
 """S06 seven-row screen in an X wall, not a traversable doorway.

 Caller owns wall and ground. Corner returns are explicit; connection states
 are static editor states and not certified Minecraft neighbor simulation.
 """
 if method not in [0,1,2]:raise ValueError(method)
 x,y,z=origin;out=[];widths=[1,2,3,3,3,2,1] if method!=2 else [3]*7
 def add(dx,dy,st):out.append({'xyz':[x+dx,y+dy,z],'state':st})
 for dy,half in enumerate(widths):
  for dx in range(-4,5):
   if abs(dx)<=half:st='minecraft:air' if method==1 else 'minecraft:spruce_fence[east=true,west=true,north=false,south=false,waterlogged=false]'
   elif abs(dx)==half+1:st='minecraft:smooth_stone'
   else:continue
   add(dx,dy,st)
  if dy and half!=widths[dy-1]:
   # A half-only replacement at this return breaks the visible frame.
   for sg in [-1,1]:add(sg*max(half,widths[dy-1]),dy if half<widths[dy-1] else dy-1,'minecraft:smooth_stone')
 for dx in range(-widths[0]-1,widths[0]+2):add(dx,-1,'minecraft:smooth_stone')
 for dx in range(-widths[-1]-1,widths[-1]+2):add(dx,7,'minecraft:polished_andesite_slab[type=bottom,waterlogged=false]')
 return out

def eave_band_cells(origin=(0,0,0),span=12,method=0,face='south'):
 """S04 upper eave language, not a real bracket engineering solver.

 Alternating inverted white stairs and closed horizontal wood leaves;
 thin-slab comparison; full-cube negative. Caller supplies upper bearer.
 """
 if span<1 or face not in ['north','south'] or method not in [0,1,2]:raise ValueError('Unsupported band')
 x,y,z=origin;out=[]
 for t in range(span+1):
  if method==0:st='minecraft:smooth_quartz_stairs[facing='+face+',half=top,shape=straight,waterlogged=false]' if t%2==0 else 'minecraft:spruce_trapdoor[facing='+face+',half=top,open=false,powered=false,waterlogged=false]'
  elif method==1:st='minecraft:smooth_quartz_slab[type=top,waterlogged=false]'
  else:st='minecraft:smooth_quartz'
  out.append({'xyz':[x+t,y,z],'state':st})
 return out

def tile_roof_cells(bounds,eave=14,rise=6,mode=0):
 """Bounded original half-grid gable envelope, S03 only.

 mode0: half-step covering rhythm; mode1: plain comparison; mode2: intentionally
 oversized 1.5-block rhythm, a negative control. Frame, purlins and gables are
 caller-owned. Shared ridge closure is solved after all surface columns.
 """
 x0,z0,x1,z1=bounds
 if x1<=x0 or z1<=z0 or mode not in [0,1,2]:raise ValueError('Invalid tile roof')
 mid=(z0+z1)/2;half=(z1-z0)/2;qs={};cells=[]
 def interval(x,z,lo,hi,stem):
  for y in range(lo//2,(hi-1)//2+1):
   hs={q%2 for q in range(max(lo,2*y),min(hi,2*y+2))}
   typ='double' if len(hs)==2 else ('bottom' if 0 in hs else 'top')
   cells.append({'xyz':[x,y,z],'state':'minecraft:'+stem+'_slab[type='+typ+',waterlogged=false]'})
 for z in range(z0,z1+1):
  for x in range(x0,x1+1):
   q=round(2*(eave+rise*(1-abs(z-mid)/half)**1.5))
   if (x-x0)%2:q+=1 if mode==0 else (3 if mode==2 else 0)
   if x in [x0,x1]:q+=1
   qs[x,z]=q
 for (x,z),q in qs.items():
  near=[qs[u,v] for u,v in [(x+1,z),(x-1,z),(x,z+1),(x,z-1)] if (u,v) in qs]
  interval(x,z,min([q-2]+[n-1 for n in near]),q,'smooth_sandstone' if x in [x0,x1] or z in [z0,z1] else 'smooth_stone')
 rz=round(mid);base=min(qs[x,rz] for x in range(x0+1,x1));top=max(qs[x,rz] for x in range(x0+1,x1))+1
 for x in range(x0+1,x1):interval(x,rz,base,top,'smooth_sandstone')
 for x in [x0,x1]:cells.append({'xyz':[x,qs[x,rz]//2,rz],'state':'minecraft:sandstone_stairs[facing='+('east' if x==x0 else 'west')+',half=bottom,shape=straight,waterlogged=false]'})
 return {'cells':cells,'q_surfaces':[[x,z,q] for (x,z),q in qs.items()],'ridge_interval':[base,top],'evidence':'S03 widths30/36/42, body depths12/14/16; not all roof families'}

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('component',choices=['frieze','arm']);ap.add_argument('--origin',type=int,nargs=3,default=[0,0,0]);ap.add_argument('--span',type=int,default=10);ap.add_argument('--axis',default='x');ap.add_argument('--method');ap.add_argument('--out');a=ap.parse_args()
 cells=frieze_cells(a.span,a.origin,a.axis,a.method or 'gate-wall') if a.component=='frieze' else arm_cells(a.origin,a.method or 'paired-slabs')
 data={'component':a.component,'cells':cells,'evidence_scope':'S01 spans10/12 x/z thin frieze; S02 positive-Z arm only; no client neighbor simulation'}
 text=json.dumps(data,ensure_ascii=False,indent=2)
 if a.out:
  from pathlib import Path
  Path(a.out).write_text(text,encoding='utf-8')
 else:print(text)
