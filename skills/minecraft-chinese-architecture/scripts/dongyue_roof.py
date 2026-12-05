"""Dongyue four-direction pavilion: measured, bounded roof relations.

Coordinates are SOURCE-local, not editor coordinates.  This module does not
read a source volume, palette, or model.  It builds profiles, strips, joints,
and a finite eave-corner detail.  The latter is ONLY the 7..13 corner boundary;
it is not an octant/sector of the whole roof.

variant=1 widens X by four: two added near-ridge courses on each side,
rephased tiles, lengthened east/west arms, and one central finial.
"""
from __future__ import annotations


def state(name, **props):
    return 'minecraft:' + name + ('[' + ','.join(f'{k}={v}' for k,v in sorted(props.items())) + ']' if props else '')


def slab(name, half):
    return state(name + '_slab', type=half, waterlogged='false')


M = {
    'S': state('spruce_planks'), 'A': state('acacia_planks'),
    'G': state('dark_prismarine'), 'L': state('green_wool'),
    'B': state('birch_planks'),
    'st': slab('spruce','top'), 'sb': slab('spruce','bottom'), 'sd': slab('spruce','double'),
    'bt': slab('birch','top'), 'bb': slab('birch','bottom'), 'bd': slab('birch','double'),
    'ot': slab('oak','top'), 'ob': slab('oak','bottom'), 'od': slab('oak','double'),
    'tt': slab('stone_brick','top'), 'tb': slab('stone_brick','bottom'), 'td': slab('stone_brick','double'),
    'ct': slab('cobblestone','top'), 'cb': slab('cobblestone','bottom'), 'cd': slab('cobblestone','double'),
    'at': slab('acacia','top'),
    'moss': state('mossy_cobblestone_wall',east='none',north='none',south='none',west='none',up='true',waterlogged='false'),
    'wall': state('cobblestone_wall',east='none',north='none',south='none',west='none',up='true',waterlogged='false'),
}


def stair(name, facing, half='bottom'):
    return state(name+'_stairs',facing=facing,half=half,shape='straight',waterlogged='false')


def trap(facing):
    return state('oak_trapdoor',facing=facing,half='bottom',open='false',powered='false',waterlogged='false')


def gate(facing):
    return state('oak_fence_gate',facing=facing,in_wall='false',open='false',powered='false')


OPPOSITE={'north':'south','south':'north','east':'west','west':'east'}

# Radial sections of the LOWER, shallow skirt, indexed by distance from centre.
# Every tuple is a vertical column; even/odd describes tile phase along eave.
# Stone-brick raised rows use birch substrate; cobble grooves are thinner.
LOWER = {
    13: ('16:td', '16:cb'),
    12: ('15:st 16:td 17:tb', '15:st 16:cb'),
    11: ('15:bt 16:bb 17:td', '16:cd'),
    10: ('16:bd 17:tt 18:tb', '16:ct 17:cb'),
    9:  ('15:A 16:bt 17:bb 18:td', '15:A 16:A 17:cd'),
    8:  ('17:bd 18:tt 19:tb', '17:ct 18:cb'),
    7:  ('15:A 16:A 18:bd 19:td', '15:A 16:A 18:ct 19:cb'),
}

# UPPER cross-gable tile sections.  t is distance from the nearer ridge axis;
# parity lies ALONG that ridge, unlike the lower skirt's tangential parity.
# Two crossing surfaces own their common diagonal once (see valley details).
UPPER = {
    1: ('22:bt 23:bb 24:td', '23:cd'),
    2: ('21:bt 22:bb 23:td', '22:cd'),
    3: ('21:bd 22:tt 23:tb', '21:ct 22:cb'),
    4: ('20:bd 21:tt 22:tb', '20:ct 21:cb'),
    5: ('19:bt 20:bb 21:td', '20:cd'),
    6: ('18:bt 19:bb 20:td', ''),
}

# Local eight-way eave corner seam, r,t >= 7.  28 plan positions, 79 scalar
# placements before reflection.  Roles: diagonal hip core, raised corner lip,
# tile phase reconciliation and underside closure.  Each key is (r,t), not an
# arbitrary exported coordinate; no central roof field is stored here.
CORNER = {
 (7,7): '15:A 16:A 18:S 19:G 20:corner_stair 21:sb',
 (8,7): '17:ct 18:cd 19:sb', (8,8): '15:S 16:S 18:S 19:G 20:G',
 (9,7): '15:A 16:A 17:cd 18:cb', (9,8): '15:A 16:A 18:tt 19:tb',
 (9,9): '15:S 16:S 17:S 18:L 19:G 20:moss',
 (10,7): '16:ct 17:cd', (10,8): '16:bt 18:td',
 (10,9): '15:A 16:A 17:cd', (10,10): '16:od 17:S 18:G 19:G',
 (11,7): '16:cd 17:cb', (11,8): '16:bd 17:tt 18:tb',
 (11,9): '16:ct 17:cb', (11,10): '16:bt 17:tt 18:tb',
 (11,11): '16:od 17:G 18:L 19:S',
 (12,7): '16:sb 17:cb', (12,8): '16:S 17:td',
 (12,9): '16:S 17:cb', (12,10): '16:S 17:td',
 (12,11): '16:st 17:cb', (12,12): '16:od 17:G 18:G 19:moss',
 (13,7): '16:ct', (13,8): '16:tt 17:tb',
 (13,9): '16:ct', (13,10): '16:tt 17:tb',
 (13,11): '17:cb', (13,12): '17:td',
 (13,13): '16:ot 17:ob 18:G 19:sb',
}

# One-dimensional gable edging.  Radial placement r=7; t measures distance
# from gable apex.  Wood/acacia underside, green profile, and colored accents
# remain different layers; this isn't a solid triangular wall.
GABLE = {
 0:'23:A 24:G 25:G 26:L 27:ridge_end',
 1:'22:A 23:G 24:inward_oak 25:G',
 2:'21:A 22:G 23:L 24:G',
 3:'20:at 21:A 22:G 23:G 24:sb',
 4:'19:at 20:A 21:G 22:L 23:sb',
 5:'19:A 20:G 21:inward_oak 22:G',
 6:'19:G 20:L 21:G',
}
GABLE_CAP={0:'24:sd',1:'23:sd',2:'22:sd',3:'21:st 22:sb',4:'20:st 21:sb',5:'20:sd',6:'19:sd'}

# Hidden diagonal timber and its visible valley/roof closures.
DIAGONAL_SUPPORT={
 1:'22:S',2:'21:S',3:'15:S 16:S 17:S 20:S',
 4:'16:S 17:sd 19:S',5:'15:st 16:S 17:sb 18:S 19:S',6:'15:S 16:S 17:S',
}
VALLEY_CAP={1:'24:sd',2:'24:sd',3:'23:sd',4:'22:sb',5:'21:sd',6:'21:sb'}


def _emit_native(put, revision=1, extra_x=0):
    assert revision in (1,2)
    assert extra_x in (0,4), 'only measured original and bounded +4 X are supported'
    cx,cz=15+extra_x//2,14
    out={}

    def place(x,y,z,s,role):
        if s=='minecraft:air':out.pop((x,y,z),None)
        else:out[(x,y,z)]=(s,role)

    def dist(a):
        # Repeat the second near-ridge course, not the unique central ridge.
        # End walls/frames and east/west gables shift by two from the new centre.
        if not extra_x:return a
        return a if a<2 else max(2,a-2)

    for dx in range(-13-extra_x//2,14+extra_x//2):
      for dz in range(-13,14):
        ax,az=dist(abs(dx)),abs(dz)
        r,t=max(ax,az),min(ax,az)
        x,z=cx+dx,cz+dz
        # Arm direction and away-from-ridge normal.  At diagonal cells this
        # first version consistently assigns the north/south arm ownership.
        radial=('north' if dz<0 else 'south') if az>=ax else ('west' if dx<0 else 'east')
        tangent=('west' if dx<0 else 'east') if az>=ax else ('north' if dz<0 else 'south')
        lower_phase=(abs(dx) if az>=ax else abs(dz))%2
        upper_phase=(abs(dz) if az>=ax else abs(dx))%2

        def col(spec,role):
            for item in spec.split():
                sy,token=item.split(':');y=int(sy)
                if token=='corner_stair':s=stair('oak',radial)
                elif token=='inward_oak':s=stair('oak',OPPOSITE[tangent],'top')
                elif token=='ridge_end':s=stair('spruce',OPPOSITE[radial])
                else:s=M[token]
                place(x,y,z,s,role)

        if r>=7 and t<=6:
            col(LOWER[r][lower_phase],'lower-paired-tile-section')
            # The middle cap tile is top-half, as found under the gable apex.
            if r==7 and t==0:place(x,19,z,M['tt'],'lower-gable-centre-tile')
        elif r>=7 and t>=7:
            col(CORNER[(r,t)],'bounded-eave-corner-seam')

        if r<=6:
            # A diamond of low timber/slabs, a continuous square bearer and
            # separate diagonal members: these are not inferred roof fills.
            if ax+az==6:col('15:sb','lower-diamond-timber')
            if r==3:col('16:st 17:S','square-inner-bearer')
            if r==t:col(DIAGONAL_SUPPORT.get(t,''),'diagonal-inner-support')
            if t==0 and r in (1,2,3):col(f'{21-r}:S','central-stepped-support')
            if r==6 and t<=5:
                col('18:S','gable-lower-backboard')
                if t<=4:col('19:G','gable-base-green-band')
                if t<=3:col('20:sb','gable-base-cap')
            if 1<=t<=6:
                col(UPPER[t][upper_phase],'upper-cross-gable-paired-tiles')
                if t==1:
                    if upper_phase:place(x,24,z,gate(OPPOSITE[tangent]),'ridge-open-detail')
                    place(x,25,z,trap(tangent),'ridge-thin-wood-skirt')
            if r==t and t in VALLEY_CAP:col(VALLEY_CAP[t],'cross-slope-valley-cap')

        if r==7 and t<=6:col(GABLE[t],'stepped-gable-profile')
        if r==8 and t<=6:col(GABLE_CAP[t],'gable-external-wood-cap')

        # Cross-ridge arms share one central crossing; decorations use real
        # tile phase on widened arms and never reproduce a second finial.
        if t==0 and r<=7:
            if r<=6 and upper_phase==0:col('23:bd','ridge-timber-base')
            col('24:G 25:G','cross-ridge-core')
            if 1<=r<=5:
                place(x,26,z,M['sb'] if upper_phase else stair('spruce',OPPOSITE[radial]),'ridge-rhythm')
            if r==6:
                props={d:'none' for d in OPPOSITE};props[radial]='low'
                place(x,26,z,state('cobblestone_wall',**props,up='true',waterlogged='false'),'ridge-terminal-neck')
                place(x,27,z,stair('oak',radial,'top'),'ridge-terminal-top')
            if r==1:
                place(x,27,z,state('ladder',facing=radial,waterlogged='false'),'finial-ladder-flange')

    # Actual single central finial and its hidden support, independent of arm
    # loops.  Center is translated +2 in the enlarged variant.
    for y,token in ((21,'S'),(22,'sd'),(23,'bd'),(24,'G'),(25,'G'),(26,'L'),(27,'G'),(28,'moss'),(30,'wall')):
        place(cx,y,cz,M[token],'single-central-finial')
    place(cx,20,cz,state('sea_lantern'),'central-light')
    place(cx,29,cz,state('gray_glazed_terracotta',facing='north'),'single-central-finial')

    if revision==2:
        _source_observed_refinements(place,out,cx,cz,extra_x)
    for (x,y,z),(s,role) in sorted(out.items()):
        put(x,y,z,s,role)


def _source_observed_refinements(place,out,cx,cz,extra_x):
    """R1's 22 real differences: interfaces first, source idiosyncrasies second.

    Source-only substitutions below are explicitly NOT transferable geometry.
    Full blocks and double slabs are often geometrically equal but distinct
    BlockStates.  Three source half/full differences also alter hidden thickness.
    """
    for dx in range(-13-extra_x//2,14+extra_x//2):
      for dz in range(-13,14):
        ax=abs(dx) if not extra_x or abs(dx)<2 else max(2,abs(dx)-2)
        az=abs(dz)
        x,z=cx+dx,cz+dz
        if ax==az==2:
            # This timber crosses underneath the tile.  It retains ownership
            # at Y21; the birch half-tile is only the following course at Y22.
            place(x,21,z,M['S'],'diagonal-support-before-tile-underlay')
        if ax==az==7 and dx*dz>0:
            place(x,20,z,stair('oak','west' if dx<0 else 'east'),'alternating-corner-stair-hand')
        if ax==az==1 and dx*dz>0:
            place(x,25,z,trap('north' if dz<0 else 'south'),'alternating-cross-ridge-skirt-hand')

    if extra_x:
        # The enlarged design keeps regular material choices.  It does not
        # propagate one-off author substitutions as a claimed design principle.
        return
    substitutions={
        (-8,15,8):'sd',(-8,16,8):'sd',
        (-4,16,10):'B',(-2,17,8):'B',(-2,18,7):'B',
        (3,18,0):'sd',(-5,18,5):'st',(-5,19,5):'sd',
        (-5,21,-5):'S',(-4,21,3):'B',
    }
    for (dx,y,dz),token in substitutions.items():
        place(cx+dx,y,cz+dz,M[token],'source-local-state-substitution')
    # A small SW upper tile patch uses the stone-brick full block, including
    # two positions whose reflected partners use only top slabs.
    for dx,y,dz in ((-6,21,4),(-6,21,5),(-6,22,3),(-6,23,2)):
        place(cx+dx,y,cz+dz,state('stone_bricks'),'source-sw-hidden-tile-thickness')


def emit_roof(put, variant=0, revision=2):
    """Emit local (x,y,z,state,role), owning Y15..30, no source file access."""
    if variant not in (0,1):raise ValueError('variant must be 0 or 1')
    _emit_native(put,revision,4 if variant else 0)


def roof_cells(variant=0,revision=2):
    result={}
    emit_roof(lambda x,y,z,s,r:result.__setitem__((x,y,z),(s,r)),variant,revision)
    return result
