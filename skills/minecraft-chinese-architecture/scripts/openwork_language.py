"""Bounded topic2.2 source relations, negative-space variants and a new wall grille.

The study emitters read no source model. Air is explicit and must be treated as
an authorized replacement volume, not pasted over an unknown host.
"""
from __future__ import annotations
import openwork_archive_methods as archive
import openwork_mcblock_methods as mcblock
from thin_edge_language import transform

def describe(kind,variant=False):
 if kind in ['fg','dy']:
  d=archive.describe(kind,variant);lo,hi=d['bounds_xyz']
  return {'bounds':[lo,hi],'size':[hi[i]-lo[i]+1 for i in range(3)],'outward':'south' if kind=='fg' else 'north'}
 if kind not in mcblock.SPECS:raise ValueError('Unknown openwork source family')
 s=mcblock.SPECS[kind];size=s['variant_size_xyz' if variant else 'source_size_xyz']
 return {'bounds':[[0,0,0],[n-1 for n in size]],'size':size,'outward':'west' if kind=='garden' else 'north'}

def emit_openwork(kind,variant=False,origin=(0,0,0),turns=0,mirror=False):
 module=archive if kind in ['fg','dy'] else mcblock
 data=(module.variant_cells if variant else module.source_cells)(kind)
 info=describe(kind,variant);lo=info['bounds'][0];w,h,d=info['size']
 cells={tuple(c['xyz'][i]-lo[i] for i in range(3)):c['state'] for c in data}
 assert len(cells)==w*h*d
 return transform(cells,origin,turns,mirror,extent=(w,d))

def grille_cells(width=7,height=5,origin=(0,0,0),turns=0,mirror=False,backing='none',include_frame=True):
 """Reference-inspired frame + slender verticals + one middle grille band.

 The closed gates have paired thin horizontal rails and short end stiles.
 This abstracts frame/line/void hierarchy, not the photographed fan motif.
 Width/height fixed for this trial; background is explicitly an experiment.
 """
 if (width,height)!=(7,5) or backing not in ['none','dark','light']:
  raise ValueError('Only 7x5 grille and explicit background conditions tested')
 if not include_frame and backing!='none':raise ValueError('Host-owned frame mode does not supply a back wall')
 depth=3 if backing!='none' else 1
 cells={(x,y,z):'minecraft:air' for x in range(width) for y in range(height) for z in range(depth)}
 for y in range(height):
  for x in range(width):
   if x in [0,width-1] or y in [0,height-1]:st='minecraft:white_concrete'
   elif x in [1,3,5]:
    east=(y==2 and x<5);west=(y==2 and x>1)
    st=f'minecraft:spruce_fence[east={str(east).lower()},north=false,south=false,waterlogged=false,west={str(west).lower()}]'
   elif y==2:st='minecraft:spruce_fence_gate[facing=north,in_wall=false,open=false,powered=false]'
   else:st='minecraft:air'
   cells[x,y,0]=st
   if backing!='none':cells[x,y,2]='minecraft:'+('black_concrete' if backing=='dark' else 'white_concrete')
 if not include_frame:
  cells={p:s for p,s in cells.items() if 0<p[0]<width-1 and 0<p[1]<height-1}
 return transform(cells,origin,turns,mirror,extent=(width,depth))
