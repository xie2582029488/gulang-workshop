"""Original, bounded MC roof studies, not source schematics or a roof-style solver.

q is a half-block elevation. Profiles/topology are deliberately distinct.
Only the voxel emitter is shared. Complete support frames belong to practice.
"""
from collections import defaultdict

PALETTES={
 'grey':('smooth_stone_slab','polished_andesite_slab','polished_andesite_stairs'),
 'ochre':('smooth_sandstone_slab','smooth_sandstone_slab','smooth_sandstone_stairs'),
 'green-gold':('waxed_oxidized_cut_copper_slab','smooth_sandstone_slab','smooth_sandstone_stairs'),
}
PROFILES={
 'xuanshan':[54,52,50,48,46,44,42,41,40,39,38,38,37,37],
 'wudian':[60,58,56,54,52,50,48,47,46,45,44,43,42,42,41,41],
 'xieshan':[64,62,60,58,56,54,52,50,49,48,47,46,45,44,43,42,42,42],
}

def roof_study(kind='xuanshan',origin=(0,0,0),revision=1,extension=0):
 if kind not in PROFILES or revision not in (1,2,3) or extension not in (0,2):
  raise ValueError('Only three studied families and +2 longitudinal extension')
 ox,oy,oz=map(int,origin)
 if kind=='xuanshan':hx,hz,k,br,pal=22+extension,13,22+extension,None,'grey'
 elif kind=='wudian':hx,hz,k,br,pal=25+extension,15,10+extension,None,'ochre'
 else:hx,hz,k,br,pal=27+extension,17,17+extension,7,'green-gold'
 field,edge,stair=PALETTES[pal];profile=PROFILES[kind]
 # A layer maps (x,z) to the top of the continuous tile skin, its local
 # ridge/eave role and its material. Xieshan needs two overlapping levels.
 layers=[]
 def layer(name,pts):
  data={}
  for x,z in pts:
   a,b=abs(x),abs(z)
   if kind=='xuanshan':r=b;front=True
   elif kind=='wudian':r=max(b,a-k);front=b>=a-k
   elif name=='upper':r=b;front=True
   elif name=='lower-front':r=b;front=True
   else:r=a-k+br;front=False
   base=profile[r];phase=abs(x) if front else abs(z);tile=phase%2
   if revision>=2 and kind=='wudian':tile=0
   if revision>=2 and kind=='xieshan':tile=int(phase%3==2)
   # Corner rise is restrained, concentrated at the four outer arrises.
   corner=0 if kind=='xuanshan' else max(0,2-(hx-a)-(hz-b))
   if revision>=2 and kind!='xuanshan':corner=max(0,(4-(hx-a)-(hz-b)+1)//2)
   role='tile-field';mat=field;q=base+tile+corner
   if kind=='xuanshan' and a==hx:role='gable-edge';mat=edge;q=base+1
   if b==hz or (kind!='xuanshan' and a==hx):role='eave';mat=edge;q=base+tile+corner
   if revision==3 and kind=='xieshan' and role=='eave':q=base+1+corner
   if kind=='wudian' and a>=k and a-k==b:role='hip-ridge';mat=edge;q=base+2+corner
   if kind=='xieshan':
    if name=='upper' and a==k:role='descending-ridge';mat=edge;q=base+2
    if name!='upper' and a-k==b-br and b>=br:role='diagonal-ridge';mat=edge;q=base+2+corner
    if name=='lower-end' and a==k:role='gable-foot';mat=edge;q=base+1
   if b==0 and a<=k and name!='lower-end':
     role='main-ridge';mat=edge;q=base+(3 if revision==1 else (1 if kind=='wudian' or revision==3 else 2))
   data[x,z]={'q':q,'base':base,'role':role,'material':mat,'front':front}
  layers.append((name,data))
 if kind!='xieshan':layer('shell',((x,z) for x in range(-hx,hx+1) for z in range(-hz,hz+1)))
 else:
  layer('upper',((x,z) for x in range(-k,k+1) for z in range(-br,br+1)))
  layer('lower-front',((x,z) for x in range(-hx,hx+1) for z in range(-hz,hz+1) if abs(z)>=br and abs(x)<=k+abs(z)-br))
  layer('lower-end',((x,z) for x in range(-hx,hx+1) for z in range(-hz,hz+1) if abs(x)>=k and abs(z)<=br+abs(x)-k))
 # Half voxels have explicit ownership. Shared diagonal/ridge nodes union
 # occupancy instead of replacing a lower slab with an upper one.
 half={};domains=[];merges=[]
 priority={'tile-field':0,'eave':1,'gable-edge':2,'gable-foot':2,'diagonal-ridge':3,'hip-ridge':3,'descending-ridge':4,'main-ridge':5}
 for name,data in layers:
  for (x,z),d in data.items():
   nearby=[data[p]['q'] for p in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)] if p in data]
   lo=min([d['q']-2]+[q-1 for q in nearby])
   # Sealed one-cell arrises bridge both perpendicular sides at a diagonal.
   # No comparison is made across the upper-gable/lower-roof vertical gap.
   domains.append({'layer':name,'x':ox+x,'z':oz+z,'lo':2*oy+lo,'hi':2*oy+d['q'],'role':d['role']})
   for q in range(lo,d['q']):
    p=(x,q,z);old=half.get(p)
    if old is None or priority[d['role']]>priority[old[1]]:half[p]=(d['material'],d['role'],name)
 # Group two halves into legal block states. If colors meet inside one
 # voxel, ridge/edge wins its whole occupied cell, an explicit MC compromise.
 grouped=defaultdict(dict)
 for (x,q,z),v in half.items():grouped[x,q//2,z][q%2]=v
 cells={};roles={};participants={}
 for p,hs in grouped.items():
  winner=max(hs.values(),key=lambda v:priority[v[1]])
  typ='double' if len(hs)==2 else ('top' if 1 in hs else 'bottom')
  cells[p]='minecraft:'+winner[0]+'[type='+typ+',waterlogged=false]';roles[p]=winner[1]
  participants[p]=sorted(set(v[1] for v in hs.values()))
  if len(set(v[0] for v in hs.values()))>1:merges.append({'xyz':[ox+p[0],oy+p[1],oz+p[2]],'winner':winner[0],'reason':'single state per voxel'})
 # Small upward-turning ridge-end silhouettes. They identify endpoints;
 # they do not claim a literal chiwei sculpture or historical animal rank.
 for sign in ([-1,1] if revision==1 or kind!='wudian' else []):
  x=sign*k;q=profile[0]+(3 if revision==1 else (1 if revision==3 else 2));y=(q+1)//2
  if q%2: # existing top is at a half level; close the lower half first.
   p=(x,q//2,0);cells[p]='minecraft:'+edge+'[type=double,waterlogged=false]';roles[p]='ridge-end-seat'
  face=('west' if sign>0 else 'east') if revision==1 else ('east' if sign>0 else 'west')
  p=(x,y,0);cells[p]='minecraft:'+stair+'[facing='+face+',half=bottom,shape=straight,waterlogged=false]';roles[p]='ridge-end-tip'
  if revision==1:
   cells[x,y+1,0]='minecraft:'+edge+'[type=bottom,waterlogged=false]';roles[x,y+1,0]='ridge-end-tip'
 # End gables close only the triangular upper zone, not the lower hip skin.
 if kind=='xieshan':
  for sign in [-1,1]:
   for z in range(-br+1,br):
    top=min(p[1] for p in cells if p[0]==sign*k and p[2]==z and roles[p] in ['descending-ridge','main-ridge','ridge-end-seat'])
    low=(profile[br]+1)//2
    if revision>=2:
     # Boundary halves have tile and infill roles in one MC cell. Extend
     # the tile state there; do not place a second block in the same cell.
     for p in [(sign*k,low,z),(sign*k,top,z)]:
      if p in cells and ('type=bottom' in cells[p] or 'type=top' in cells[p]):
       cells[p]=cells[p].replace('type=bottom','type=double').replace('type=top','type=double')
       participants[p]=sorted(set(participants.get(p,[roles[p]])+['gable-seal']))
    for y in range(low,top):
     p=(sign*k,y,z)
     if p in cells:continue
     wood=z==0 or y==low or abs(z)==max(1,(top-y)*2-1)
     cells[p]='minecraft:stripped_dark_oak_log[axis='+('z' if y==low else 'y')+']' if wood else 'minecraft:white_terracotta'
     roles[p]='upper-gable-frame' if wood else 'upper-gable-infill'
 out=[{'xyz':[ox+x,oy+y,oz+z],'state':s,'role':roles[x,y,z],
       'participants':participants.get((x,y,z),[roles[x,y,z]])} for (x,y,z),s in sorted(cells.items())]
 return {'cells':out,'domains':domains,'merges':merges,'kind':kind,'revision':revision,'origin':list(origin),
         'half_extents':[hx,hz],'ridge_half_length':k,'gable_break':br,'profile_q':profile,
         'material_policy':pal,'limits':['roof studies only; no real curved tile section','no simulated drainage or client neighbor updates','not a full traditional timber frame','no automatic proportion/style design']}

def roof_tiles_cells(kind='xuanshan',origin=(0,0,0),revision=3,extension=0,bearing_points=()):
 """Emit skin/gable only. Optional local XZ seats close hidden half gaps.

 Caller must independently build a frame to the returned underside. A seat
 is not permission to attach the roof to arbitrary nearby geometry.
 """
 doc=roof_study(kind,origin,revision,extension);cells=doc['cells']
 for x,z in bearing_points:
  candidates=[c for c in cells if c['xyz'][0]==origin[0]+x and c['xyz'][2]==origin[2]+z]
  if not candidates:raise ValueError('Seat outside roof')
  c=min(candidates,key=lambda c:c['xyz'][1])
  if 'type=top,' in c['state']:
   c['state']=c['state'].replace('type=top,','type=double,');c['participants']=sorted(set(c['participants']+['support-seat']))
 return cells


def verified_roof_tiles(kind, origin=(0,0,0), bearing_points=()):
 """Bounded skin, no automatic building type or generic fallback."""
 if kind not in ('xuanshan','wudian','xieshan'):raise ValueError('Explicit tested roof family required')
 if len(origin)!=3 or any(type(v) is not int for v in origin):raise ValueError('Integer XYZ translation required')
 hx,hz={'xuanshan':(22,13),'wudian':(25,15),'xieshan':(27,17)}[kind]
 allowed={(x,z) for x in [-hx+6,0,hx-6] for z in [-hz+4,0,hz-4]}
 if any(tuple(p) not in allowed for p in bearing_points):raise ValueError('New bearing position requires a new local check')
 return roof_tiles_cells(kind,origin,revision=3,extension=0,bearing_points=bearing_points)
