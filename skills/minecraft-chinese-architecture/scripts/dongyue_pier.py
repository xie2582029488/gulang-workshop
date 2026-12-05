"""Bounded source-derived sandstone pillar and open fence sleeve.

Not an independent original design: eight measured NW node layers from the
Dongyue source are encoded here, with measured quarter-turn placement of the
other columns. Runtime does not read any source model. Covers only Y3..10 and
the 3x3 envelope around each axis; beam and upper core belong to the host.
"""

CARDINALS=('north','east','south','west')
RING={'NW':(-1,-1),'N':(0,-1),'NE':(1,-1),'E':(1,0),
      'SE':(1,1),'S':(0,1),'SW':(-1,1),'W':(-1,0)}
# Each entry: ring position, species/function, exact connected directions or
# gate facing. There is deliberately no inferred four-layer repetition: the
# bottom Y3 and the gate substitutions at Y5/6/7/10 are source exceptions.
LAYERS=(
 (('NW','spruce','ES'),('N','spruce','SW'),('W','birch','EN'),('E','birch','W'),('S','birch','N')),
 (('N','spruce','ES'),('NE','spruce','SW'),('W','birch','E'),('E','birch','NW'),('S','birch','N')),
 (('N','birch','S'),('W','gate','N'),('E','spruce','SW'),('S','birch','EN'),('SE','spruce','NW')),
 (('N','gate','E'),('W','birch','ES'),('E','birch','W'),('SW','spruce','EN'),('S','spruce','NW')),
 (('NW','spruce','ES'),('N','birch','SW'),('W','spruce','EN'),('E','birch','W'),('S','gate','E')),
 (('N','spruce','ES'),('NE','spruce','SW'),('W','birch','E'),('E','birch','NW'),('S','birch','N')),
 (('N','birch','S'),('W','birch','E'),('E','spruce','SW'),('S','birch','EN'),('SE','spruce','NW')),
 (('N','birch','S'),('W','birch','ES'),('E','gate','S'),('SW','spruce','EN'),('S','spruce','NW')),
)

def rotate_name(name,turns):
 return CARDINALS[(CARDINALS.index(name)+turns)%4]

def exterior_state(kind,letters,turns):
 names={'N':'north','E':'east','S':'south','W':'west'}
 if kind=='gate':
  direction=rotate_name(names[letters],turns)
  return f'minecraft:birch_fence_gate[facing={direction},in_wall=false,open=false,powered=false]'
 connected={rotate_name(names[s],turns) for s in letters}
 props={d:str(d in connected).lower() for d in CARDINALS};props['waterlogged']='false'
 return 'minecraft:'+kind+'_fence['+','.join(f'{k}={v}' for k,v in sorted(props.items()))+']'

def emit_single_pillar(put,cx,cz,turns=0,role_prefix='pillar'):
 """Emit exact 3x3x8 bounded node. Rotation is clockwise about its core axis."""
 if type(turns) is not int:raise ValueError('turns must be integer')
 turns%=4
 for dy,layer in enumerate(LAYERS):
  y=3+dy
  put(cx,y,cz,'minecraft:cut_sandstone',role_prefix+'/solid-core')
  for position,kind,letters in layer:
   x,z=RING[position]
   for _ in range(turns):x,z=-z,x
   put(cx+x,y,cz+z,exterior_state(kind,letters,turns),role_prefix+'/open-sleeve')

def emit_pillars(put,variant=0,revision=1):
 """variant 1 widens the east column axis 22->26 without scaling detail."""
 if variant not in (0,1):raise ValueError('variant must be 0 or 1')
 if revision not in (1,2):raise ValueError('revision must be 1 or 2')
 # Both revisions intentionally share the proven node if first audit passes.
 east=22+4*variant
 for name,cx,cz,turns in [('nw',8,7,0),('ne',east,7,1),('sw',8,21,3),('se',east,21,2)]:
  emit_single_pillar(put,cx,cz,turns,'pillar/'+name)
