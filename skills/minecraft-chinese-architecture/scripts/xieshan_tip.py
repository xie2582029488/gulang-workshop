"""Bounded right-end three-purlin + timu expression from TSW-02 group 5.

Source-free emitter. The host, Xietou, upper frame and all cells at dx<=1
are outside ownership. Only extension 5 (measured source) and 3 (editor-tested bounded variant)
are accepted. This is an exposed teaching-frame method, not a roof generator.
Origin = the Xietou centre axis, its lowest Y, and ridge centre Z.
Source origin (512,43,1258); emitting dx=2..5 only.
"""


def xieshan_tip_cells(origin=(0,0,0), extension=5):
    if len(origin) != 3 or any(type(v) is not int for v in origin):
        raise ValueError('origin must be three integers')
    if type(extension) is not int or extension not in (3,5):
        raise ValueError('Only measured extension 5 and bounded extension 3 are supported')
    ox,oy,oz=origin
    cells={}
    def put(x,y,z,state):
        cells[(ox+x,oy+y,oz+z)]='minecraft:'+state
    def stair(wood,facing,half,shape='straight'):
        return f'{wood}_stairs[facing={facing},half={half},shape={shape},waterlogged=false]'
    def slab(half):return f'spruce_slab[type={half},waterlogged=false]'
    # The 3x3 rounded octagonal approximation is identical at every axial slice.
    for zc,y0 in ((-17,9),(0,23),(17,9)):
        for x in range(2,extension+1):
            for dz in (-1,0,1):
                put(x,y0+1,zc+dz,'dark_oak_planks')
            for dy,half in ((0,'top'),(2,'bottom')):
                put(x,y0+dy,zc,'dark_oak_planks')
                put(x,y0+dy,zc-1,stair('dark_oak','south',half))
                put(x,y0+dy,zc+1,stair('dark_oak','north',half))
    # Preserve two side seats at dx2, including actual source corner stairs.
    for zc in (-17,17):
        shapes=(('west','outer_left'),('west','straight'),('north','outer_left')) if zc<0 else (('south','outer_right'),('west','straight'),('west','outer_right'))
        for dz,(facing,shape) in zip((-1,0,1),shapes):
            put(2,5,zc+dz,stair('spruce',facing,'top',shape))
            put(2,6,zc+dz,'spruce_planks')
        put(2,7,zc,slab('bottom'))
        put(2,8,zc,'spruce_planks')
        if extension==5:
            put(3,6,zc,'spruce_planks');put(3,7,zc,slab('bottom'));put(3,8,zc,'spruce_planks')
            put(4,6,zc,slab('top'));put(4,7,zc,stair('spruce','east','bottom'));put(4,8,zc,'spruce_planks')
            put(5,7,zc,stair('spruce','west','top'));put(5,8,zc,'spruce_planks')
        else:
            put(3,7,zc,stair('spruce','west','top'));put(3,8,zc,'spruce_planks')
    # Ridge timu is one axial step shorter underneath than the side timus.
    put(2,20,0,'spruce_planks');put(2,22,0,'spruce_planks')
    if extension==5:
        put(2,21,0,slab('bottom'))
        put(3,20,0,slab('top'));put(3,21,0,stair('spruce','east','bottom'));put(3,22,0,'spruce_planks')
        put(4,21,0,stair('spruce','west','top'));put(4,22,0,'spruce_planks')
        put(5,22,0,'spruce_planks')
    else:
        put(2,21,0,stair('spruce','west','top'))
        put(3,22,0,'spruce_planks')
    return [{'xyz':list(p),'state':s} for p,s in sorted(cells.items())]


def owned_pockets(origin=(0,0,0)):
    """Only these three boxes may be cleared before rebuilding tips.

    dx2 y5/y6 corner-seat cells are in ownership but must remain identical.
    Red rafter demonstration lies below the side-pocket floor and is excluded.
    """
    ox,oy,oz=origin
    return [
        [[ox+2,oy+5,oz-18],[ox+5,oy+11,oz-16]],
        [[ox+2,oy+19,oz-1],[ox+5,oy+25,oz+1]],
        [[ox+2,oy+5,oz+16],[ox+5,oy+11,oz+18]],
    ]
