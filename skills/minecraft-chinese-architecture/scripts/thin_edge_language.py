"""Hand-authored, source-measured edge grammars. No source files read at emission.

These are bounded straight fragments, not complete roofs or building designs.
Coordinates are local XYZ; static 1.20.1 states only.
"""
from __future__ import annotations

if __package__:
    from .block_state import transform_state
else:
    from block_state import transform_state

def slab(mat,half='top'):return f'minecraft:{mat}_slab[type={half},waterlogged=false]'
def stair(mat,face='south',half='top',shape='straight'):return f'minecraft:{mat}_stairs[facing={face},half={half},shape={shape},waterlogged=false]'
def trap(face='north',half='top'):return f'minecraft:oak_trapdoor[facing={face},half={half},open=false,powered=false,waterlogged=false]'
def full(mat):return 'minecraft:'+mat
def hopper(face):return f'minecraft:hopper[enabled=true,facing={face}]'
AIR='minecraft:air'

def transform(cells,origin=(0,0,0),turns=0,mirror=False,extent=None):
    if turns not in range(4) or len(origin)!=3 or any(type(v)!=int for v in origin):raise ValueError('Integer origin and turns0..3 required')
    out=[]
    if not cells:return []
    frame_w,frame_d=extent or (max(p[0] for p in cells)+1,max(p[2] for p in cells)+1)
    for (x,y,z),st in cells.items():
        w,d=frame_w,frame_d
        if mirror:x=w-1-x
        for _ in range(turns):x,z=d-1-z,x;w,d=d,w
        text=transform_state(st,turns,mirror)
        out.append({'xyz':[x+origin[0],y+origin[1],z+origin[2]],'state':text})
    return sorted(out,key=lambda c:c['xyz'])

def edge_cells(kind,width=None,phase=0,origin=(0,0,0),turns=0,mirror=False):
    """Periodic straight source fragment; source-local exception is explicit.

    Width expansion is experimental until an editor receipt records that width.
    """
    defaults={'fg':5,'sq':7,'dy':5,'xsl':7,'tang':13}
    if kind not in defaults:raise ValueError('Unknown measured edge family')
    if width is None:width=defaults[kind]
    if type(width)!=int or width<5 or width>19:raise ValueError('Width5..19 only')
    if phase not in [0,1]:raise ValueError('Phase0/1 only')
    d={}
    def put(x,y,z,st):
        if st!=AIR:d[(x,y,z)]=st
    def row(y,z,a,b=None):
        for x in range(width):put(x,y,z,a if (x+phase)%2==0 or b is None else b)
    if kind=='fg':
        row(0,0,slab('spruce'))
        row(0,2,AIR,slab('acacia'));row(0,3,AIR,slab('oak'))
        for z in [0,1]:row(1,z,slab('jungle'),slab('oak','bottom'))
        row(1,2,slab('acacia','bottom'),slab('acacia','double'))
        for z in [3,4]:row(1,z,slab('stone_brick'),slab('stone'))
        for z in [0,1,2]:row(2,z,slab('stone_brick'),slab('stone','bottom'))
        for z in [3,4]:row(2,z,slab('stone_brick','bottom'),AIR)
    elif kind=='sq':
        row(0,2,AIR,stair('dark_oak'))
        row(1,0,slab('dark_oak'),stair('dark_oak'))
        row(1,1,slab('dark_oak'),full('dark_oak_planks'))
        row(1,2,stair('dark_oak'),full('dark_oak_planks'))
        row(2,0,slab('acacia','bottom'))
        row(2,1,stair('jungle',half='bottom'))
        row(2,2,full('jungle_planks'))
    elif kind=='dy':
        # Root/edge junction at x0 differs from the straight members.
        row(0,2,slab('oak'));put(0,0,2,full('cut_sandstone'))
        put(0,0,1,'minecraft:cobblestone_wall[east=none,north=none,south=low,up=true,waterlogged=false,west=none]')
        put(0,0,3,slab('oak'))
        row(1,2,stair('spruce'));put(0,1,2,full('cut_sandstone'))
        put(0,1,1,stair('spruce'));put(0,1,3,stair('spruce','east'))
        row(2,2,trap('east'));put(0,2,2,hopper('down'));put(width-1,2,2,trap('north'));put(0,2,3,trap('south'))
        row(3,0,trap());put(0,3,0,hopper('south'));put(width-1,3,0,trap('west'))
        put(0,3,1,full('cauldron'));row(3,2,trap('west','bottom'));put(0,3,2,full('spruce_planks'));put(1,3,2,hopper('west'));put(0,3,3,hopper('north'))
        for y in [4,5]:
            row(y,0,full('acacia_planks') if y==4 else full('acacia_planks'),None if y==4 else slab('birch'))
            row(y,2,full('acacia_planks'));put(0,y,3,full('acacia_planks'));put(1,y,3,full('spruce_planks'))
    elif kind=='xsl':
        row(0,1,AIR,slab('warped'))
        row(1,0,slab('jungle'),slab('warped','double'))
        row(1,1,slab('oak','double'),slab('warped','double'))
        row(1,2,AIR,slab('oak'));row(1,3,slab('oak'),slab('jungle','double'));row(1,4,AIR,slab('dark_prismarine'))
        row(2,0,slab('stone_brick','double'),slab('oak','bottom'))
        row(2,1,slab('oak','bottom'),slab('cobblestone','double'))
        row(2,2,slab('jungle','bottom'),full('warped_planks'))
        for z in [3,4]:row(2,z,full('warped_planks'),slab('dark_prismarine','bottom'))
        row(3,0,slab('stone_brick','double'),slab('cobblestone','bottom'))
        row(3,1,slab('stone_brick','bottom'),AIR)
        # This first tall cap is a recorded source shoulder exception.
        put(0,3,1,slab('stone_brick','double'))
        row(3,2,slab('dark_prismarine','bottom'),AIR)
    elif kind=='tang':
        # source crop includes one outer air column z0 and thick rear closure.
        for y in range(3):
            for z in range(1,5):
                for x in range(width):
                    if y==1 and z==1 and x not in [0,width-1] and (x+phase)%3!=0:continue
                    # The original side return also has a two-cell recess.
                    if y==1 and x==0 and z in [2,3]:continue
                    put(x,y,z,full('stone_bricks'))
    return transform(d,origin,turns,mirror,extent=(width,{'fg':5,'sq':3,'dy':4,'xsl':6,'tang':5}[kind]))

def platform_cells(width=13,depth=11,mode='thin',origin=(0,0,0)):
    """Two-block-high low platform: reference-inspired, not measured real section.

    Flat floor at y2 for both modes; unlike bottom slab + next full block,
    top stairs keep the surface continuous with inboard core.
    """
    if width<7 or depth<7 or width>45 or depth>31 or mode not in ['thick','thin']:raise ValueError('Bounded low rectangular platform required')
    d={}
    for z in range(depth):
        for x in range(width):
            d[(x,0,z)]=full('polished_andesite')
            st=full('stone_bricks')
            if mode=='thin':
                if z==0:
                    shape='outer_left' if x==0 else 'outer_right' if x==width-1 else 'straight';st=stair('stone_brick','south',shape=shape)
                elif z==depth-1:
                    shape='outer_right' if x==0 else 'outer_left' if x==width-1 else 'straight';st=stair('stone_brick','north',shape=shape)
                elif x==0:st=stair('stone_brick','east')
                elif x==width-1:st=stair('stone_brick','west')
            d[(x,1,z)]=st
    return transform(d,origin)
