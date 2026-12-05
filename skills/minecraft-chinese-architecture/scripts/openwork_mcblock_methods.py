"""Three authored compact openwork rules. No source file or model is read.

All returned coordinates are local XYZ. Air is explicit. Source bounds below
are provenance for an external verifier, never executable replay instructions.
"""
from __future__ import annotations

AIR='minecraft:air'
SPECS={
 'garden':dict(source_min_xyz=[0,7,5],source_max_xyz=[1,8,7],source_size_xyz=[2,2,3],variant_size_xyz=[2,2,5],axis='front is -X; width increases +Z; wall is local X1',source_node='MCG06-window',variant='Central slab band grows from 1 to 3 blocks; aperture grows 2x1 to 4x1; end stairs retained.'),
 'tang':dict(source_min_xyz=[27,4,40],source_max_xyz=[33,10,41],source_size_xyz=[7,7,2],variant_size_xyz=[7,7,2],axis='front is -Z; width increases +X; core is local Z1',source_node='MCT06-mullions',variant='Replace the two 1/4-width isolated spruce fence rods with 1/2-width isolated stone-brick wall posts; retain rails and side frame.'),
 'dongyun':dict(source_min_xyz=[5,8,5],source_max_xyz=[11,10,6],source_size_xyz=[7,3,2],variant_size_xyz=[7,3,3],axis='front is -Z; width increases +X; apron is Z0; source backing Z1',source_node='MCD03-apron',variant='Back layer moves from Z1 to Z2, with intervening air; fence south connections removed because no immediate backing remains. New design, not repair.'),
}
def block(name,**properties):
 return 'minecraft:'+name+('['+','.join(f'{k}={str(v).lower()}' for k,v in sorted(properties.items()))+']' if properties else '')
def slab(name,half):return block(name+'_slab',type=half,waterlogged=False)
def stairs(name,facing,half):return block(name+'_stairs',facing=facing,half=half,shape='straight',waterlogged=False)
def fence(name,south=False):return block(name+'_fence',east=False,north=False,south=south,west=False,waterlogged=False)
def wall(name,east='none',west='none'):return block(name+'_wall',east=east,north='none',south='none',west=west,up=True,waterlogged=False)
def trap(name,facing,half='bottom',opened=False):return block(name+'_trapdoor',facing=facing,half=half,open=opened,powered=False,waterlogged=False)
def grid(size):return {(x,y,z):AIR for y in range(size[1]) for z in range(size[2]) for x in range(size[0])}
def rows(cells):return [dict(xyz=list(p),state=s) for p,s in sorted(cells.items(),key=lambda t:(t[0][1],t[0][2],t[0][0]))]

def garden_window(width=3):
 """One-block wall, 1/2-block rim, two-block total height, explicit outside air."""
 if not isinstance(width,int) or width<3:raise ValueError('At least one central slab column is required.')
 cells=grid((2,2,width))
 for y,half in enumerate(('bottom','top')):
  for z in range(width):
   cells[1,y,z]=stairs('polished_diorite','north' if z==0 else 'south',half) if z in (0,width-1) else slab('polished_diorite',half)
 return rows(cells)

def tang_window(thicker_rods=False):
 """Repeated five-high inner field, two horizontal rails, two side-edge strips."""
 cells=grid((7,7,2))
 for x in range(7):
  cells[x,0,1]=slab('spruce','double' if x==3 else 'top')
  cells[x,6,1]=stairs('spruce','east' if x==1 else 'west','bottom') if x in (1,5) else slab('spruce','bottom')
 for y in range(1,6):
  for x in range(7):
   if x in (0,6):
    s=block('spruce_planks') if y==3 else trap('spruce','west' if x==0 else 'east','top' if y==5 else 'bottom',True)
   elif x in (2,4):
    s=wall('stone_brick') if thicker_rods else fence('spruce')
   else:
    s=wall('mossy_cobblestone',east='tall' if x in (1,3) else 'none',west='tall' if x in (3,5) else 'none')
   cells[x,y,1]=s
 return rows(cells)

def dongyun_apron(back_offset=1):
 """Two four-block phases truncated at authored boundaries; bottom band included."""
 if back_offset not in (1,2):raise ValueError('Only source and one-block backing setback are defined.')
 cells=grid((7,3,back_offset+1))
 for x in range(7):
  phase=x%4
  # Front base and low/high rhythm. The bookshelf is the source block, no replacement.
  cells[x,0,0]=block('chiseled_bookshelf',facing='west',**{f'slot_{i}_occupied':False for i in range(6)}) if phase==2 else block('stripped_oak_log',axis='x')
  if phase in (1,3):cells[x,1,0]=fence('oak',south=back_offset==1)
  elif phase==2:cells[x,1,0]=slab('oak','bottom')
  if phase!=2:cells[x,2,0]=trap('oak','north')
  # Back wall: vertical members at the low nodes; left cut edge is a half-width ledge.
  cells[x,0,back_offset]=block('oak_planks')
  cells[x,1,back_offset]=slab('oak','bottom') if x==0 else (block('stripped_oak_log',axis='y') if phase==2 else block('beehive',facing='south',honey_level=0))
  if x==0:upper=slab('oak','bottom')
  elif phase==2:upper=block('stripped_oak_log',axis='y')
  elif phase==0:upper=stairs('oak','south','top')
  else:upper=block('oak_planks')
  cells[x,2,back_offset]=upper
 return rows(cells)

def source_cells(kind):
 if kind=='garden':return garden_window()
 if kind=='tang':return tang_window()
 if kind=='dongyun':return dongyun_apron()
 raise ValueError('Unknown kind: '+kind)
def variant_cells(kind):
 if kind=='garden':return garden_window(5)
 if kind=='tang':return tang_window(True)
 if kind=='dongyun':return dongyun_apron(2)
 raise ValueError('Unknown kind: '+kind)

if __name__=='__main__':
 import argparse,json
 parser=argparse.ArgumentParser();parser.add_argument('kind',choices=SPECS);parser.add_argument('--variant',action='store_true');args=parser.parse_args()
 print(json.dumps(variant_cells(args.kind) if args.variant else source_cells(args.kind),ensure_ascii=False))
