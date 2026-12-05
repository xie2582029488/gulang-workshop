"""Chapter 13 source-informed, individually authored xieshan candidate.

No generic roof kernel is called. Dimensions, courses and the support frame
are a bounded original interpretation, not an extracted source schematic.
q is an absolute half-block boundary; intervals are [lo, hi).
"""
from collections import defaultdict
from pathlib import Path
import json

PROFILE = [64,62,60,58,56,54,52,50,49,48,47,46,45,44,43,42,41,40,39,38,37,36,35,34]
STONE='stone_brick_slab'
JADE='prismarine_brick_slab'
ROLES={
 'roof':['field-tile','clip-border','eave-tile','main-ridge','descending-ridge','diagonal-ridge','bo-ridge','ridge-cap','tile-cap','drip'],
 'frame':['column','column-foot','tie-beam','raised-beam','strut','purlin','purlin-seat','eave-arm','angle-beam','rafter','fascia','white-rafter-end','bracket-seat'],
 'gable':['gable-plank','gable-frame','gable-seal'],
 'ornament':['ridge-tail','gable-nail','corner-bell'],
 'platform':['platform']}

def state(block,**props):
 return 'minecraft:'+block+('['+','.join(k+'='+str(v).lower() for k,v in sorted(props.items()))+']' if props else '')

def lift321(t):
 """Last flat bottom course is t=21; 6+4+2 raised courses follow."""
 return 0 if t<=21 else 1 if t<=27 else 2 if t<=31 else 3

class Assembly:
 def __init__(self,origin):
  self.origin=tuple(map(int,origin));self.half={};self.fixed={};self.domains=[];self.merges=[];self.supports=[];self.contacts=[];self.rails=[];self.chains=[]
 def add(self,x,z,lo,hi,mat,role,rank=30,layer='detail',domain=False):
  if domain:self.domains.append({'layer':layer,'x':self.origin[0]+x,'z':self.origin[2]+z,'lo':2*self.origin[1]+lo,'hi':2*self.origin[1]+hi,'role':role,'envelope':role not in ['tile-cap','drip','gable-seal']})
  for q in range(lo,hi):
   p=(x,q,z);old=self.half.get(p)
   if old is None:self.half[p]=(mat,role,rank,{role})
   else:
    roles=old[3]|{role};winner=(mat,role,rank,roles) if rank>old[2] else (old[0],old[1],old[2],roles)
    self.half[p]=winner
 def full(self,x,y,z,st,role,rank=10):
  p=(x,y,z);old=self.fixed.get(p)
  if old is None or rank>old[2]:self.fixed[p]=(st,role,rank)
 def log(self,x,y,z,axis='x',role='raised-beam'):
  self.full(x,y,z,state('stripped_spruce_log',axis=axis),role,26 if role=='purlin' else 15)
 def final(self,design,open_section=False):
  grouped=defaultdict(dict)
  for (x,q,z),v in self.half.items():grouped[x,q//2,z][q%2]=v
  cells={};ps={}
  for p,hs in grouped.items():
   winner=max(hs.values(),key=lambda v:v[2]);typ='double' if len(hs)==2 else 'top' if 1 in hs else 'bottom'
   cells[p]=(state(winner[0],type=typ,waterlogged=False),winner[1],winner[2]);ps[p]=sorted(set().union(*(v[3] for v in hs.values())))
   mats={v[0] for v in hs.values()}
   if len(mats)>1:self.merges.append({'xyz':self.xyz(p),'materials':sorted(mats),'winner':winner[0],'policy':'one legal Minecraft state; stronger boundary owns occupied voxel'})
  for p,v in self.fixed.items():
   if p not in cells or v[2]>cells[p][2]:cells[p]=v;ps[p]=[v[1]]
  output=[{'xyz':self.xyz(p),'state':v[0],'role':v[1],'participants':ps[p]} for p,v in sorted(cells.items())]
  index={tuple(c['xyz']):c for c in output}
  for wood,roof in self.contacts:
   w=self.xyz(wood);r=self.xyz(roof)
   if tuple(w) in index and tuple(r) in index and index[tuple(w)]['role'] in ['purlin','purlin-seat']:
    self.supports.append({'wood':w,'roof':r,'wood_state':index[tuple(w)]['state'],'roof_state':index[tuple(r)]['state'],'purpose':'purlin upper face touches sealed roof underside; validate final states'})
  return {'schema':'taixue-ch13-roof-candidate/1','cells':output,'domains':self.domains,'supports':self.supports,'role_groups':ROLES,
   'design':design,'evidence':{'source':'Chapter 13 PDF, pages 11-19 actually viewed 2026-11-15','geometry_status':'source-informed original interpretation; no source schematic','materials_status':'stone bricks and prismarine bricks are high-confidence visual inferences; screenshot cannot prove IDs','editor_verified':False,'client_verified':False},
   'limits':['not a pixel- or block-exact reconstruction','hidden rear structure and exact dimensions are authored inferences','roof-to-frame simplification is explicit; not a full historical bracket taxonomy','one MC voxel cannot hold differently colored half slabs; merges recorded','no interiors','no physical drainage or automatic neighbor updates tested'],
   'material_merges':self.merges,'open_section':open_section,'purlin_rails':self.rails,'support_chains':self.chains}
 def xyz(self,p):return [p[i]+self.origin[i] for i in range(3)]

def _skin(a,layers):
 """Emit each separate surface with side continuity; do not bridge gable void."""
 low={};top={}
 for lname,surf in layers:
  for (x,z),d in surf.items():
   neighbors=[surf[p]['q'] for p in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)] if p in surf]
   lo=min([d['q']-2]+[v-1 for v in neighbors])
   a.add(x,z,lo,d['q'],d['mat'],d['role'],50,lname,True)
   key=(lname,x,z);low[key]=lo;top[key]=d['q']
 return low,top

def build(origin=(190,0,137)):
 a=Assembly(origin);hx,hz,k,br=33,23,21,11
 layers=[]
 def make(name,coords):
  surf={}
  for x,z in coords:
   ax,b=abs(x),abs(z);front=name!='lower-end'
   r=b if front else ax-k+br
   t=ax if front else b+10
   phase=(t+1)%2;rise=lift321(t) if name!='upper' else 0
   q=PROFILE[r]+phase+rise
   role='field-tile';mat=STONE
   if r>=hz-2:role='clip-border';mat=JADE
   if r==hz:role='eave-tile'
   if name=='upper' and ax==k:role='descending-ridge';mat=JADE;q=PROFILE[r]+2
   if name=='lower-end' and ax==k:role='bo-ridge';mat=JADE;q=PROFILE[r]+2
   if name!='upper' and ax-k==b-br and b>=br:role='diagonal-ridge';mat=JADE;q=PROFILE[r]+rise+2
   if name=='upper' and b==0:role='main-ridge';mat=JADE;q=PROFILE[0]+2
   surf[x,z]={'q':q,'mat':mat,'role':role,'t':t,'phase':phase,'rise':rise,'r':r}
  layers.append((name,surf))
 make('upper',((x,z) for x in range(-k,k+1) for z in range(-br,br+1)))
 make('lower-front',((x,z) for x in range(-hx,hx+1) for z in range(-hz,hz+1) if abs(z)>=br and abs(x)<=k+abs(z)-br))
 make('lower-end',((x,z) for x in range(-hx,hx+1) for z in range(-hz,hz+1) if abs(x)>=k and abs(z)<=br+abs(x)-k))
 low,top=_skin(a,layers)
 # A shallow cap finishes the ridge body; it is not a tall wall or pole.
 for x in range(-k+1,k):a.add(x,0,66,67,STONE,'ridge-cap',56,'main-ridge-cap',True)
 # Individually designed compact hooked ends, low and broad relative to roof.
 for sg in [-1,1]:
  x=sg*k
  a.full(x,33,0,state('prismarine_bricks'),'ridge-tail',60)
  a.full(x,34,0,state('prismarine_brick_stairs',facing='east' if sg>0 else 'west',half='bottom',shape='straight',waterlogged=False),'ridge-tail',61)
  # Both stairs face outward. The inverted inner hook's lower half reaches
  # the neighboring upright stair; opposite facing only edge-touches it.
  a.full(x-sg,34,0,state('prismarine_brick_stairs',facing='east' if sg>0 else 'west',half='top',shape='straight',waterlogged=False),'ridge-tail',61)
  a.add(x+sg,0,66,67,JADE,'ridge-tail',62)
 # Gable follows the exact half-block underside. Border owns mixed cells.
 for sg in [-1,1]:
  x=sg*k
  for z in range(-br+1,br):
   upperlo=low['upper',x,z];bottom=top['lower-end',x,z]
   # Seal a partial top/bottom roof cell before filling full gable cells.
   if upperlo%2:a.add(x,z,upperlo-1,upperlo,JADE,'gable-seal',51,'gable-upper-seal',True)
   if bottom%2:a.add(x,z,bottom,bottom+1,JADE,'gable-seal',51,'gable-lower-seal',True)
   for y in range((bottom+1)//2,upperlo//2):
    frame=(z==0 or y==(bottom+1)//2)
    a.full(x,y,z,state('stripped_spruce_log',axis='y' if z==0 else 'z') if frame else state('acacia_planks'),'gable-frame' if frame else 'gable-plank',18)
   # One restrained nail on the central post; not a random surface dot pattern.
   if z==0:
    a.full(x+sg,(bottom+1)//2+2,z,state('stone_button',face='wall',facing='east' if sg>0 else 'west',powered=False),'gable-nail',25)
 # Rafters follow their parent surface; underside sticks are distinct from skin.
 for lname,surf in layers:
  for (x,z),d in surf.items():
   if d['role'] not in ['field-tile','clip-border','eave-tile'] or d['phase']!=0:continue
   lo=low[lname,x,z]
   a.add(x,z,lo-2,lo,'spruce_slab','rafter',22,lname+'-rafter')
 # Three-two-one moves ALL eave layers, not only the green strip.
 def eave_cell(x,z,front,t):
  q=PROFILE[-1]+lift321(t);sg=1 if (z if front else x)>0 else -1
  phase=(t+1)%2
  inx,inz=(x,z-sg) if front else (x-sg,z)
  outx,outz=(x,z+sg) if front else (x+sg,z)
  a.add(inx,inz,q-4,q-2,'spruce_slab','fascia',24)
  if phase==0:a.add(x,z,q-4,q-3,'smooth_quartz_slab','white-rafter-end',25)
  # Cover end is a raised cap; bottom course is a lower hanging drip edge.
  if phase:a.add(outx,outz,q-1,q+1,JADE,'tile-cap',53,'tile-cap',True)
  else:a.add(outx,outz,q-2,q-1,JADE,'drip',53,'drip',True)
 for sg in [-1,1]:
  for x in range(-hx,hx+1):eave_cell(x,sg*hz,True,abs(x))
  for z in range(-hz,hz+1):eave_cell(sg*hx,z,False,abs(z)+10)
 # Unique diagonal corner cap, and an actual wooden corner member below it.
 for sx in [-1,1]:
  for sz in [-1,1]:
   # A full corner terminal closes the half-level gap above the angle beam
   # and supports both adjoining hanging-drip halves. No floating L piece.
   a.add(sx*(hx+1),sz*(hz+1),34,36,JADE,'drip',54,'corner-drip',True)
   for d in range(0,10):
    x=sx*(25+d);z=sz*(15+d);q=31+lift321(25+d)
    a.add(x,z,q-2,q,'spruce_slab','angle-beam',23)
    if d:
     # A diagonal line of full cells only touches at an edge. The two
     # adjoining shoulders form a continuous stepped wooden corner beam.
     a.add(x-sx,z,q-2,q,'spruce_slab','angle-beam',23)
     a.add(x,z-sz,q-2,q,'spruce_slab','angle-beam',23)
   # Last piece has an attached bell; excluded from roof seal verification.
   a.full(sx*34,15,sz*24,state('bell',attachment='ceiling',facing='north' if sz<0 else 'south',powered=False),'corner-bell',28)
 # Shallow platform and five bays / three depths. Pillars are twelve high.
 for x in range(-29,30):
  for z in range(-19,20):a.full(x,0,z,state('stone_bricks'),'platform',1)
 xs=[-25,-15,-5,5,15,25];zs=[-15,-5,5,15]
 for x in xs:
  for z in zs:
   a.full(x,1,z,state('polished_andesite'),'column-foot',5)
   for y in range(2,14):a.full(x,y,z,state('red_terracotta'),'column',12)
   a.log(x,14,z,'y','tie-beam')
 for z in zs:
  for x in range(-25,26):a.log(x,14,z,'x','tie-beam')
 for x in xs:
  for z in range(-15,16):a.log(x,14,z,'z','tie-beam')
 # A whole purlin has ONE height. Short seats / rafters bridge a local offset;
 # it must never follow the high and low phase of individual tile courses.
 rails={}
 def rail(ident,axis,fixed,start,end,stations):
  y=min(v[3] for v in stations)//2-1
  a.rails.append({'id':ident,'axis':axis,'y':origin[1]+y,'span':[origin[0 if axis=='x' else 2]+start,origin[0 if axis=='x' else 2]+end],
   'fixed':{'z' if axis=='x' else 'x':origin[2 if axis=='x' else 0]+fixed}})
  for x,z,lname,lo in stations:
   efflo=lo-lo%2
   if lo%2:a.add(x,z,lo-1,lo,dict(layers)[lname][x,z]['mat'],'gable-seal',49)
   a.log(x,y,z,axis,'purlin')
   a.add(x,z,2*(y+1),efflo,'spruce_slab','purlin-seat',28)
   # Actual neighboring cells from common straight rail via seats to skin.
   points=[a.xyz((x,yy,z)) for yy in range(y,efflo//2+1)]
   a.chains.append({'rail':ident,'path':points,'roles':['purlin']+['purlin-seat']*max(0,len(points)-2)+['roof'],'purpose':'continuous rail -> short seat/rafter -> sealed tile underside'})
   for yy in range(y,efflo//2):a.contacts.append(((x,yy,z),(x,yy+1,z)))
  return y
 for r in [0,4,8,12,16,20]:
  for sz in ([1] if r==0 else [-1,1]):
   # Upper purlins stop one voxel inside the gable plane: the low bo-ridge
   # crosses that plane and must not replace a same-cell timber rail end.
   z=sz*r;span=k-1 if r<=br else k+r-br;stations=[]
   for x in range(-span,span+1):
    lname='upper' if r<=br else 'lower-front';lo=low[lname,x,z]
    stations.append((x,z,lname,lo))
   rails[r]=rail(f'longitudinal-z{z}','x',z,-span,span,stations)
 # Four inner cross-frames carry purlins through successive beams and posts.
 for x in [-15,-5,5,15]:
  previous=14
  for r in [20,16,12,8,4]:
   y=rails[r]-1
   for z in range(-r,r+1):a.log(x,y,z,'z','raised-beam')
   pz=min(15,max(2,r-4))
   for sg in [-1,1]:
    for yy in range(previous+1,y):a.log(x,yy,sg*pz,'y','strut')
   previous=y
  for y in range(previous+1,rails[0]):a.log(x,y,0,'y','strut')
 # Lower end frames and side purlins carry the hipped portions.
 for sx in [-1,1]:
  for xx in [25,29]:
   x=sx*xx;span=br+xx-k;stations=[]
   for z in range(-span,span+1):
    lo=low['lower-end',x,z]
    stations.append((x,z,'lower-end',lo))
   beam_y=rail(f'end-x{x}','z',x,-span,span,stations)-1
   for z in range(-span,span+1):a.log(x,beam_y,z,'z','raised-beam')
   for z in [-15,-5,5,15]:
    for y in range(15,beam_y):a.log(sx*25,y,z,'y','strut')
    for xx2 in range(25,xx+1):a.log(sx*xx2,beam_y,z,'x','eave-arm')
 # Front eave arms transfer the two outer cross-frames to the outermost rail.
 for x in xs:
  for sg in [-1,1]:
   for z in range(15,21):a.log(x,15,sg*z,'z','eave-arm')
   a.add(x,sg*16,30,31,JADE,'bracket-seat',23)
 design={'name':'D 灰瓦青绿剪边歇山','origin':list(origin),'roof_half_extents':[33,23],'main_ridge_half_length':21,'upper_break':11,
  'bays_x':5,'bays_z':3,'column_x':xs,'column_z':zs,'column_visible_height':12,'profile_q':PROFILE,
  '321':{'last_flat_bottom_course':21,'group_means':'adjacent bottom and cover = two courses','segments':[{'courses':[22,27],'groups':3,'raise_halfblocks':1},{'courses':[28,31],'groups':2,'raise_halfblocks':2},{'courses':[32,33],'groups':1,'raise_halfblocks':3}],'end_surface_t':'abs(z)+10','diagonal':'abs(x)-abs(z)=10'},
  'moving_layers':['tile skin','clip edge','cap and drip','fascia','white rafter ends','corner member'],
  'source_roles':{'p11':'thin roof underside / separate rafters and false sheathing','p12':'tile caps, drip, fascia, white rafter ends','p13-17':'321 tiers, phase, diagonal mirror and local repair','p18-19':'one grey-and-jade xieshan / five by three host'},
  'not_claimed':['literal roof beast anatomy','full bracket-order reconstruction','exact source measurements']}
 result=a.final(design)
 result.update(sample='D-ch13-grey-jade-xieshan',kind='ch13-xieshan',origin=list(origin),ridge_half_length=k,gable_break=br)
 return result

def corner_study(groups=(3,2,1),origin=(156,0,65)):
 """Open, mirrored corner demonstrates complete layer lift for 321 or 4321."""
 groups=tuple(groups)
 if groups not in [(3,2,1),(4,3,2,1)]:raise ValueError('Only source-discussed 321 / 4321')
 a=Assembly(origin);n=2*sum(groups);last_flat=2;extent=last_flat+n
 def raiseq(t):
  if t<=last_flat:return 0
  end=last_flat
  for i,g in enumerate(groups,1):
   end+=2*g
   if t<=end:return i
  raise ValueError(t)
 surf={}
 for x in range(0,extent+1):
  for z in range(0,extent+1):
   r=max(x,z);t=min(x,z);base=22+(extent-r)//2;phase=t%2
   mat=JADE if r>=extent-2 else STONE;role='clip-border' if mat==JADE else 'field-tile'
   q=base+phase+raiseq(t)
   if x==z:q=base+raiseq(t)+2;mat=JADE;role='diagonal-ridge'
   surf[x,z]={'q':q,'mat':mat,'role':role}
 low,_=_skin(a,[('open-corner',surf)])
 for t in range(0,extent+1):
  q=22+raiseq(t)
  for x,z,ix,iz,ox,oz in [(t,extent,t,extent-1,t,extent+1),(extent,t,extent-1,t,extent+1,t)]:
   a.add(ix,iz,q-4,q-2,'spruce_slab','fascia',24)
   if t%2==0:a.add(x,z,q-4,q-3,'smooth_quartz_slab','white-rafter-end',25)
   if t%2:a.add(ox,oz,q-1,q+1,JADE,'tile-cap',53,'node-cap',True)
   else:a.add(ox,oz,q-2,q-1,JADE,'drip',53,'node-drip',True)
 # The last two hanging drips meet the diagonal at a lower half level.
 # Close the core downward to that exact interval; an open demonstration
 # cut does not justify floating terminal detail.
 corner_bottom=22+raiseq(extent)-2
 a.add(extent,extent,corner_bottom,low['open-corner',extent,extent],JADE,'diagonal-ridge',54,'node-corner-seat',True)
 # Six square support posts demonstrate a stable, removable test jig.
 for x,z in [(0,0),(extent,0),(0,extent),(extent-1,extent-1)]:
  ytop=max(1,low['open-corner',x,z]//2-2)
  for y in range(0,ytop):a.log(x,y,z,'y','strut')
  a.add(x,z,2*ytop,low['open-corner',x,z], 'spruce_slab','purlin-seat',20)
 design={'name':''.join(map(str,groups))+' complete-layer corner study','origin':list(origin),'groups':list(groups),'course_count':n,'last_flat_bottom_course':last_flat,'extent':extent,
  'tiers':[{'groups':g,'raise_halfblocks':i+1} for i,g in enumerate(groups)],'mirror':'x=z; exactly one final state on diagonal','open_cut_faces':['x=0','z=0'],'no_full_roof_claim':True}
 return a.final(design,True)



def _checked_origin(origin):
 if len(origin)!=3 or any(type(v) is not int for v in origin):raise ValueError('Integer XYZ translation required')
 return tuple(origin)

def verified_grey_jade_roof(origin=(0,0,0)):
 """Only the studied roof assembly, not the teaching columns/platform."""
 doc=build(_checked_origin(origin))
 host={'platform','column','column-foot','tie-beam','raised-beam','strut','eave-arm','bracket-seat'}
 # Bell entity appearance was not confirmed in the editor; do not export it
 # as a verified decorative expression. Its parent corner beam stays intact.
 doc['cells']=[c for c in doc['cells'] if c['role'] not in host|{'corner-bell'}]
 doc['reuse_scope']='Fixed studied roof, rafters and straight purlins. Caller supplies compatible beam support; no automatic scale/rotation/material transfer.'
 return doc

def verified_corner_layers(groups,origin=(0,0,0)):
 """Studied 321/4321 skin and eave layers; remove temporary support jig."""
 if list(groups) not in ([3,2,1],[4,3,2,1]):raise ValueError('Only 321 and 4321 were editor-practiced')
 doc=corner_study(tuple(groups),_checked_origin(origin))
 doc['cells']=[c for c in doc['cells'] if c['role'] not in {'strut','purlin-seat'}]
 doc['reuse_scope']='Open corner with two cut edges; attach to host and recheck before treating as complete roof.'
 return doc
