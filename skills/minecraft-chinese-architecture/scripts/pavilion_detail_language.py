"""Bounded thin pavilion details. Pure emitters; status lives in block-recipes.

Coordinate frame: local +X along the bay, +Z into the shelter, Y up.
These are bounded visual techniques, not a universal Chinese roof generator.
Source-specific reconstruction stays in the Studio research run.
"""
from voxel_model import rotate_state


def orient(cells, origin=(0,0,0), turns=0):
    if type(turns) is not int or len(origin)!=3: raise ValueError('integer quarter-turn and XYZ required')
    ox,oy,oz=origin;out=[]
    for c in cells:
        x,y,z=c['xyz']
        for _ in range(turns%4):x,z=-z,x
        out.append({'xyz':[x+ox,y+oy,z+oz],'state':rotate_state(c['state'],turns)})
    return out


def bay_layers_cells(span=8,origin=(0,0,0),turns=0,wood='oak',thin_wood='spruce',wall='andesite'):
    """Three-role bay: low pierced band, upper tapered head, thin soffit.

    Origin is the LEFT POST at lower pierced-band Y, not post foot.
    Host supplies both posts through origin.Y+2 and the full top beam.
    No scaling the stair heads; change the central gap length instead.
    Static explicit wall/gate connections may update in a Minecraft client.
    """
    if span not in (8,10,12):raise ValueError('Only spans 8,10,12 studied')
    out=[]
    def add(x,y,z,s):out.append({'xyz':[x,y,z],'state':'minecraft:'+s})
    for t in range(1,span):
        if t in (1,span-1):
            s=wall+'_wall[east=low,north=none,south=none,up=false,waterlogged=false,west=low]'
        else:
            s=wood+'_fence_gate[facing=north,in_wall='+str(t in (2,span-2)).lower()+',open=false,powered=false]'
        add(t,0,0,s)
        if t in (1,span-1):
            s=wood+'_stairs[facing='+('west' if t==1 else 'east')+',half=top,shape=straight,waterlogged=false]'
        elif t in (2,span-2):s=wood+'_slab[type=top,waterlogged=false]'
        else:s=thin_wood+'_trapdoor[facing=south,half=top,open=false,powered=false,waterlogged=false]'
        add(t,1,0,s)
    # The opened gate turns its two leaves back along the post. Closing it
    # would span a low crossbar outside the post and change the silhouette.
    for x in (0,span):
        add(x,0,-1,wood+'_fence_gate[facing=south,in_wall=false,open=true,powered=false]')
        add(x,1,-1,wood+'_stairs[facing=south,half=top,shape=straight,waterlogged=false]')
    return orient(out,origin,turns)


def serrated_eave_cells(width=12,origin=(0,0,0),turns=0,light='smooth_stone',tile='dark_oak',phase=0):
    """One straight eave plus its two turned-up end contacts.

    width is endpoint distance, even 12/14/16. Local Z+1 is inner tile row.
    Adjacent top/bottom slabs intentionally alternate; no global full backing
    is emitted beneath them. A host must resolve its roof contact separately.
    Phase zero was built and visually reviewed; phase one remains experimental.
    """
    if width not in (12,14,16) or phase not in (0,1):raise ValueError('Unsupported eave')
    out=[]
    def add(x,y,z,s):out.append({'xyz':[x,y,z],'state':'minecraft:'+s})
    for t in range(1,width):
        half='top' if (t+phase)%2 else 'bottom'
        add(t,0,0,light+'_slab[type='+half+',waterlogged=false]')
        if t in (1,width-1):add(t,0,1,light+'_slab[type=double,waterlogged=false]')
        else:add(t,0,1,tile+'_stairs[facing=south,half='+half+',shape=straight,waterlogged=false]')
    for t in (0,width):
        add(t,1,0,light)
        add(t,1,1,light+'_slab[type=bottom,waterlogged=false]')
    for t in (1,width-1):add(t,1,0,light+'_slab[type=bottom,waterlogged=false]')
    return orient(out,origin,turns)
