"""Bounded Dongyue source methods. Not a default pavilion/Chinese roof algorithm.
Check the required host in the recipe catalogue before use.
"""
from dongyue_pier import emit_pillars, emit_single_pillar
from dongyue_roof import emit_roof

def slab(wood,half='bottom'):return f'minecraft:{wood}_slab[type={half},waterlogged=false]'

def stair(wood,face,half='bottom'):return f'minecraft:{wood}_stairs[facing={face},half={half},shape=straight,waterlogged=false]'

def trap(face,half='top'):return f'minecraft:oak_trapdoor[facing={face},half={half},open=false,powered=false,waterlogged=false]'

def hopper(face='down'):return f'minecraft:hopper[enabled=true,facing={face}]'

def wall(directions):return 'minecraft:cobblestone_wall['+','.join(f'{d}={"low" if d in directions else "none"}' for d in ('east','north','south'))+',up=true,waterlogged=false,west='+('low' if 'west' in directions else 'none')+']'

def emit_base(put,variant=0,revision=1):
    D=4 if variant else 0;C=15+D//2;R=30+D
    def mx(x):return x+D if x>15 else x
    def span(x0,x1,y,z,s,role):
        for x in range(x0,x1+1):put(x,y,z,s,role)
    def rect(x0,x1,z0,z1,y,s,role):
        for z in range(z0,z1+1):span(x0,x1,y,z,s,role)
    rect(0,R,0,28,0,'andesite','source-site-base')
    for x0,x1 in ((3,6),(24+D,27+D)):rect(x0,x1,23,26,0,'stone_bricks','buried-foundation-patches')
    # Two whole-height platform courses; below-slab state is never confused with a full walking top.
    for y in (1,2):
        rect(2,R-2,1,27,y,'smooth_stone','platform-edge')
        rect(3,R-3,2,26,y,'stone_bricks','platform-core')
    for z in (0,1):span(C-5,C+5,1,z,'stone','north-site-path')
    for z,face in ((0,'south'),(28,'north')):
        span(C-3,C+3,2,z,stair('polished_andesite',face),'axial-step')
        span(C-3,C+3,2,1 if z==0 else 27,'stone_bricks','axial-step-top')
        for x in (C-4,C+4):
            put(x,2,1 if z==0 else 27,slab('smooth_stone','double'),'step-cheek')
            if z==28:put(x,2,z,slab('smooth_stone','double'),'step-cheek')
    span(C-3,C+3,1,28,slab('smooth_stone','double'),'south-site-path')
    put(C-4,1,28,wall(('east','north','south')),'path-terminal')
    put(C+4,1,28,wall(('north','south','west')),'path-terminal')
    # Side steps follow the two-level platform, with distinct top/bottom cheeks.
    for x,face in ((0,'east'),(R,'west')):
        inner=x+1 if x==0 else x-1
        edge=2 if x==0 else R-2
        for z in range(11,18):
            put(x,1,z,stair('polished_andesite',face),'side-lower-step')
            put(inner,1,z,slab('smooth_stone','double'),'side-step-support')
            put(inner,2,z,stair('polished_andesite',face),'side-upper-step')
            put(edge,2,z,'stone_bricks','side-step-arrival')
        for z in (10,18):
            put(x,1,z,slab('smooth_stone','double'),'side-step-end')
            put(x,2,z,slab('smooth_stone'),'side-step-end')
            put(inner,1,z,wall(('east','south','west') if z==10 else ('east','north','west')),'side-step-end')
            put(inner,2,z,slab('smooth_stone','double'),'side-step-end')
            put(edge,2,z,slab('smooth_stone','double'),'side-step-end')
    # Perimeter rail has four entrances. Quartz piers / solid square inserts /
    # white glass thin bars are separate visual roles, not a solid white wall.
    pane_x='minecraft:white_stained_glass_pane[east=true,north=false,south=false,waterlogged=false,west=true]'
    pane_z='minecraft:white_stained_glass_pane[east=false,north=true,south=true,waterlogged=false,west=false]'
    for z in (2,26):
        for lo,hi in ((3,C-4),(C+4,R-3)):
            for x in range(lo,hi+1):
                post=x in (lo,hi) or (x-lo)%4==0
                put(x,3,z,'smooth_quartz' if post else ('polished_diorite' if (x-lo)%2==0 else pane_x),'rail-pier' if post else 'rail-infill')
                put(x,4,z,'smooth_quartz' if post else slab('quartz'),'rail-pier' if post else 'rail-cap')
    for x in (3,R-3):
        for lo,hi in ((2,10),(18,26)):
            for z in range(lo,hi+1):
                post=(z-lo)%4==0
                put(x,3,z,'smooth_quartz' if post else ('polished_diorite' if (z-lo)%2==0 else pane_z),'rail-pier' if post else 'rail-infill')
                put(x,4,z,'smooth_quartz' if post else slab('quartz'),'rail-pier' if post else 'rail-cap')

def emit_rings(put,variant=0,revision=1):
    D=4 if variant else 0;C=15+D//2;XL=8;XR=22+D
    xs=(XL,C,XR);zs=(7,14,21)
    # Main stone cores reach the ring. Thin timber band and chamfered upper band.
    for x in (XL,XR):
        for z in (7,21):
            for y in (11,12):put(x,y,z,'cut_sandstone','pier-core')
            for dx,dz,face in ((-1,0,'east'),(1,0,'west'),(0,-1,'south'),(0,1,'north')):
                if (dx==-1 and x==XL) or (dx==1 and x==XR) or (dz==-1 and z==7) or (dz==1 and z==21):
                    put(x+dx,11,z+dz,wall((face,)),'beam-end-wall')
                    put(x+dx,12,z+dz,stair('spruce',face,'top'),'beam-end-chamfer')
    for z,face in ((7,'south'),(21,'north')):
        for x in range(XL+1,XR):
            put(x,11,z,slab('oak','top'),'ring-low-band')
            put(x,12,z,stair('spruce',face,'top'),'ring-upper-chamfer')
    for x,face in ((XL,'east'),(XR,'west')):
        for z in range(8,21):
            put(x,11,z,slab('oak','top'),'ring-low-band')
            put(x,12,z,stair('spruce',face,'top'),'ring-upper-chamfer')
    # Preserve the source's hinge/facing states. In 1.20.1 CLOSED oak trapdoors
    # share the same unrotated model, so these facing differences do not alter
    # the current static geometry/texture; opening changes their meaning.
    for z in (7,21):
        for x in xs:put(x,13,z,hopper(),'neck-node')
        for lo,hi,side in ((XL,C,0),(C,XR,1)):
            for x in range(lo+1,hi):
                k=x-lo
                pivot=4 if side==0 else hi-lo-4
                face=('east' if k<pivot else ('north' if z==7 else 'south') if k==pivot else 'west')
                put(x,13,z,trap(face),'thin-cover-grain')
    for x in (XL,XR):
        put(x,13,14,hopper(),'neck-node')
        for lo,hi in ((7,14),(14,21)):
            for z in range(lo+1,hi):
                k=z-lo
                pivot=3 if revision>=2 and lo==14 else 4
                face='south' if k<pivot else ('west' if x==XL else 'east') if k==pivot else 'north'
                put(x,13,z,trap(face),'thin-side-cover-grain')
    for x,z,face in ((XL-1,6,'west'),(C,6,'west'),(XR+1,6,'north'),(XL-1,14,'north'),
                     (XR+1,14,'south'),(XL-1,22,'south'),(C,22,'west'),(XR+1,22,'east')):
        put(x,13,z,trap(face),'outer-thin-leaf')
    # Eight node caps and side-facing hopper arms; cauldrons form deep open cups outside the ring.
    for z in (7,21):
        for x in xs:
            put(x,14,z,'spruce_planks','node-cap')
            put(x-1,14,z,hopper('east'),'inward-hopper-arm')
            put(x+1,14,z,hopper('west'),'inward-hopper-arm')
            put(x,14,z-1,hopper('south') if z==21 else 'cauldron','outside-cup' if z==7 else 'inward-hopper-arm')
            put(x,14,z+1,hopper('north') if z==7 else 'cauldron','inward-hopper-arm' if z==7 else 'outside-cup')
        for lo,hi,face in ((XL+2,C-2,'west'),(C+2,XR-2,'east')):
            for x in range(lo,hi+1):put(x,14,z,trap(face,'bottom'),'bottom-ring-leaf')
    for x in (XL,XR):
        put(x,14,14,'spruce_planks','node-cap')
        put(x,14,13,hopper('south'),'inward-hopper-arm');put(x,14,15,hopper('north'),'inward-hopper-arm')
        put(x-1 if x==XL else x+1,14,14,'cauldron','outside-cup')
        for lo,hi,face in ((9,12,'north'),(16,19,'south')):
            for z in range(lo,hi+1):put(x,14,z,trap(face,'bottom'),'bottom-ring-leaf')
    # Complete outer hanging skirt, corners and extra external sleeves at each pier.
    for z,face in ((5,'south'),(23,'north')):
        for x in (XL-2,XR+2):put(x,14,z,hopper(),'outer-corner-neck')
        for x in xs:put(x,14,z,hopper(face),'outer-hopper-arm')
        for x in range(XL-1,XR+2):
            if x in xs:continue
            f=('west' if x<C else 'east') if x in (C-3,C-1,C+1,C+3) else ('north' if z==5 else 'south')
            put(x,14,z,trap(f),'outer-top-leaf')
    for x,face in ((XL-2,'east'),(XR+2,'west')):
        for z in (7,14,21):put(x,14,z,hopper(face),'outer-hopper-arm')
        for z in range(6,23):
            if z in (7,14,21):continue
            f=('north' if z in (11,13) else 'south') if z in (11,13,15,17) else ('west' if x< C else 'east')
            put(x,14,z,trap(f),'outer-side-top-leaf')
    for x in (XL-1,XR+1):
        for z in (6,7,21,22):put(x,14,z,'cauldron','pier-outer-cup')
    # Diagonal tie: source Manhattan ring radius6; stretch relation, not all axis nodes.
    points=[]
    vertices=[(C,8),(XR-1,14),(C,20),(XL+1,14),(C,8)]
    for (x0,z0),(x1,z1) in zip(vertices,vertices[1:]):
        n=max(abs(x1-x0),abs(z1-z0))
        for k in range(n+1):points.append((round(x0+(x1-x0)*k/n),round(z0+(z1-z0)*k/n)))
    double_source={(10,13),(10,15),(11,16),(12,17),(13,18),(14,19),(16,19)}
    for x,z in points:
        double=(x,z) in double_source if not variant else (x<C and z>=14)
        put(x,14,z,slab('spruce','double') if double else 'spruce_planks','diagonal-wood-ring')
def pier_cells(origin=(0,0,0),turns=0):
    """Three-by-three envelope, 8 decorated levels plus two plain core levels.
    Origin is the core bottom; the two upper-core surrounding beam pieces
    are owned by the new host, and are deliberately not emitted here.
    """
    out={}
    def put(x,y,z,s,role):out[(x+origin[0],y-3+origin[1],z+origin[2])]=(s,role)
    emit_single_pillar(put,0,0,turns)
    for y in (11,12):put(0,y,0,'minecraft:cut_sandstone','pillar/upper-core')
    return out

def cells(variant=0,balanced_rail=False):
    if variant not in (0,1):raise ValueError('Only original and X+4 span tested')
    if balanced_rail and variant!=1:raise ValueError('Balanced rail applies only to the tested expanded host')
    out={}
    def put(x,y,z,s,role):out[(x,y,z)]=(s if ':' in s else 'minecraft:'+s,role)
    emit_base(put,variant,2);emit_pillars(put,variant,2);emit_rings(put,variant,2)
    emit_roof(put,variant=variant,revision=2)
    if balanced_rail:
        pane='minecraft:white_stained_glass_pane[east=true,north=false,south=false,waterlogged=false,west=true]'
        for z in (2,26):
            for lo,hi in ((3,13),(21,31)):
                posts=(lo,lo+3,lo+7,hi)
                for x in range(lo,hi+1):
                    post=x in posts
                    s='smooth_quartz' if post else ('polished_diorite' if x==lo+5 else pane)
                    put(x,3,z,s,'balanced-rail-pier' if post else 'balanced-rail-infill')
                    put(x,4,z,'smooth_quartz' if post else slab('quartz'),'balanced-rail-pier' if post else 'balanced-rail-cap')
    return out

def emit_pavilion_recipe(**parameters):
    """Construction-session adapter; preserve the direct cells() dictionary API."""
    return [{'xyz':list(q),'state':s,'owner':role} for q,(s,role) in sorted(cells(**parameters).items())]

def emit_pier_recipe(**parameters):
    """Construction-session adapter; preserve the direct pier_cells() API."""
    return [{'xyz':list(q),'state':s,'owner':role} for q,(s,role) in sorted(pier_cells(**parameters).items())]

if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('--variant',type=int,choices=[0,1],default=0)
    p.add_argument('--balanced-rail',action='store_true');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();m=cells(a.variant,a.balanced_rail)
    payload={'schema':'architecture-cells/1','source_method':'DY147 source-derived component relations',
      'parameters':{'variant':a.variant,'balanced_rail':a.balanced_rail},'bounds':[[0,0,0],[30+4*a.variant,32,28]],
      'cells':[{'xyz':list(q),'state':s,'owner':role} for q,(s,role) in sorted(m.items())]}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),'utf-8')
    print(json.dumps({'file':str(a.output),'emitted':len(m)}))
