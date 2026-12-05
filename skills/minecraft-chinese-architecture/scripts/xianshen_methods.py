"""Source-derived window and crest methods, not a full Xianshenlou generator.

No source array, profile archive, or unlearned residual table is read here.
Host dimensions and supported axes are in the recipe catalogue.
"""
from voxel_model import rotate_state

def window_cells(origin, spans=(4,4,4,4), inward='east', retain_source_gap=False):
    """17-high one-cell-deep enclosure; origin is endpoint post bottom.
    Floor at y-1 and receiving head at y+17 belong to the actual host.
    Adjacent end mullions are preserved rather than treated as ordinary lattice.
    """
    if inward not in ('north','east','south','west'):raise ValueError('inward direction')
    if len(spans) not in (3,4) or any(v not in (4,5,6) for v in spans):raise ValueError('unverified span family')
    if sum(spans)!=16:raise ValueError('This method is bound to the measured 16-grid host span')
    if retain_source_gap and (tuple(spans)!=(4,4,4,4) or inward!='east'):raise ValueError('Source gap is a single-source exception')
    ox,oy,oz=origin;along_z=inward in ('east','west');span=sum(spans)
    mullions={1,span-1};at=0
    for width in spans[:-1]:at+=width;mullions.add(at)
    fence=('minecraft:spruce_fence[east=false,north=true,south=true,waterlogged=false,west=false]' if along_z
           else 'minecraft:spruce_fence[east=true,north=false,south=false,waterlogged=false,west=true]')
    out={}
    for u in range(span+1):
        x,z=(ox,oz+u) if along_z else (ox+u,oz)
        for dy in range(17):
            if u in (0,span):s='minecraft:oak_log[axis=y]';role='endpoint-post'
            elif u in mullions:s='minecraft:spruce_planks';role='full-height-mullion'
            elif dy<=3:
                s=f'minecraft:spruce_stairs[facing={inward},half={"bottom" if dy<2 else "top"},shape=straight,waterlogged=false]';role='sill-profile'
            elif dy<=8:s=fence;role='lattice'
            elif 10<=dy<=14:s='minecraft:stripped_spruce_log[axis=y]';role='upper-panel'
            else:s='minecraft:spruce_planks';role='horizontal-tie'
            out[(x,oy+dy,z)]=(s,'window/'+role)
    if retain_source_gap:
        out[(ox,oy+6,oz+2)]=('minecraft:spruce_fence[east=false,north=true,south=false,waterlogged=false,west=false]','window/source-exception')
        out[(ox,oy+6,oz+3)]=('minecraft:air','window/source-exception')
    return out

def ridge_cells(origin,length,axis='x',phase=0,base_shape='full',infill_cycle=None):
    """Three-wide regular crest, 3.5 high; excludes ends and junction shoulders.
    A new host must provide full support at origin.y across the three-wide base.
    Chamfered base is an explicit longitudinal-host adaptation.
    """
    if length not in (7,15,21,23):raise ValueError('Unverified crest length')
    if axis not in ('x','z') or phase not in (0,1):raise ValueError('axis/phase')
    if base_shape not in ('full','chamfered'):raise ValueError('base shape')
    cycle=infill_cycle or ('bookshelf','dried_kelp_block','oak_planks','acacia_planks')
    allowed={'bookshelf','dried_kelp_block','oak_planks','acacia_planks','spruce_planks'}
    if not cycle or any(s not in allowed for s in cycle):raise ValueError('Only measured full-cube infill roles supported')
    ox,oy,oz=origin;out={}
    def add(u,y,v,s,role):
        x,z=(ox+u,oz+v) if axis=='x' else (ox-v,oz+u)
        s='minecraft:'+s
        if axis=='z':s=rotate_state(s,1)
        out[(x,oy+y,z)]=(s,'ridge/'+role)
    for u in range(length):
        k=u+phase
        for y in (0,1):add(u,y,0,'green_wool','core')
        add(u,2,0,'green_wool' if k%2==0 else 'spruce_planks','core-top-rhythm')
        add(u,3,0,'dark_prismarine_slab[type=bottom,waterlogged=false]','cap')
        for v,face in ((-1,'south'),(1,'north')):
            s='warped_planks' if base_shape=='full' else f'warped_stairs[facing={face},half=bottom,shape=straight,waterlogged=false]'
            add(u,0,v,s,'host-base')
            s=cycle[(k//2)%len(cycle)] if k%2==0 else f'jungle_fence_gate[facing={face},in_wall=false,open=false,powered=false]'
            add(u,1,v,s,'solid-open-rhythm')
            add(u,2,v,f'dark_prismarine_stairs[facing={face},half=top,shape=straight,waterlogged=false]','inverted-cap-side')
    return out

def emit_window_recipe(**parameters):
    """Construction-session adapter; keep direct geometry API independent."""
    return [{'xyz':list(q),'state':s} for q,(s,role) in sorted(window_cells(**parameters).items())]

def emit_ridge_recipe(**parameters):
    return [{'xyz':list(q),'state':s} for q,(s,role) in sorted(ridge_cells(**parameters).items())]
