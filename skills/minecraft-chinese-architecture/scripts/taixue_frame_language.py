"""Bounded component methods from the 2026-11-14 Taixue practice.

Not a building generator. The caller owns columns, brackets and purlins.
Canonical source: TL-02 p10, TL-04 p4-7, TSW-01 small-scale frame.
"""
from construction_session import canonical

def _cell(u,y,origin,axis,block):
    if axis not in ('x','z'):raise ValueError('Only orthogonal horizontal bands')
    if len(origin)!=3 or any(type(v)!=int for v in origin):raise ValueError('Integer XYZ origin required')
    x0,y0,z0=origin
    return {'xyz':[x0+(u if axis=='x' else 0),y0+y,z0+(u if axis=='z' else 0)],'state':canonical('minecraft:'+block)}

def paired_efang_cells(span=10,origin=(0,0,0),axis='x',with_you_e=True,stud_inset=2,wood='spruce'):
    """Between one-block columns at u0/span; origin.y is lower-band voxel.

    Upper surface is origin.y+2. Two top slabs leave a half-block gap;
    full blocks at the two short studs close that gap locally. Columns are
    excluded. This is our tested MC expression, not an exact source-state claim.
    """
    if type(span)!=int or span<6:raise ValueError('Span >=6 with one-block end columns')
    if wood not in ('oak','spruce','dark_oak'):raise ValueError('Untested palette')
    if type(stud_inset)!=int or not 1<=stud_inset<span/2:raise ValueError('Two separate integer short-stud positions required')
    cells=[]
    for u in range(1,span):
        if not with_you_e:
            cells.append(_cell(u,1,origin,axis,wood+'_planks'))
        else:
            cells.append(_cell(u,0,origin,axis,wood+'_slab[type=top]'))
            cells.append(_cell(u,1,origin,axis,wood+('_planks' if u in (stud_inset,span-stud_inset) else '_slab[type=top]')))
    return cells

def staggered_panjian_cells(axes=(0,10,20,30),origin=(0,0,0),axis='z',phase=0,wood='spruce'):
    """One purlin line: alternating low/high bottom-slab links.

    origin.y=lower link voxel, upper=+1. Low sockets start/end two blocks
    from frame axes; high sockets three. Caller supplies the matching
    source-derived five-slice bracket nodes and purlin two blocks above.
    Preserves nodes; changes only the straight middle. Not a universal bracket.
    """
    axes=list(axes)
    if len(axes)<2 or any(type(a)!=int for a in axes):raise ValueError('Integer frame axes required')
    if any(b-a<8 for a,b in zip(axes,axes[1:])):raise ValueError('This node method needs span >=8; do not squeeze endpoints')
    if phase not in (0,1):raise ValueError('Phase must be 0 or 1')
    if wood not in ('oak','spruce','dark_oak'):raise ValueError('Untested palette')
    cells=[]
    for i,(a,b) in enumerate(zip(axes,axes[1:])):
        high=(i+phase)%2;inset=3 if high else 2
        for u in range(a+inset,b-inset+1):
            cells.append(_cell(u,high,origin,axis,wood+'_slab[type=bottom]'))
    return cells
