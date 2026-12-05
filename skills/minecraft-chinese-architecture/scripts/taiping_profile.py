"""Bounded measured Taiping profile; caller owns and validates the host.
See the recipe catalogue for its section and support requirements.
"""

def shaped_taiping_cells(origin,span=39,width=3,profile='source',wood='spruce'):
    """Four-high Z beam with end retreats [0,0,3,4]; optional half-grid underside.

    Origin is min X/min Y/min Z of this component, not its support.
    Caller supplies two Dingfu nodes under longitudinal offsets 1..3 / n-4..n-2.
    'source' denotes this measured profile, not source-file access.
    Only 39x3, spruce and the listed host have editor proof in this exercise.
    """
    if len(origin)!=3 or any(type(v) is not int for v in origin):raise ValueError('Integer XYZ origin required')
    if type(span) is not int or span<13:raise ValueError('At least 13 integer cells for separated support/transition zones')
    if type(width) is not int or width<1 or width%2==0:raise ValueError('Positive odd integer width required')
    if profile not in ('source','softened'):raise ValueError('Unknown measured Taiping profile')
    if wood not in ('oak','spruce','dark_oak'):raise ValueError('Reviewed wood families only; material art still needs checking')
    ox,oy,oz=origin;cells=[]
    for y,trim in enumerate((0,0,3,4)):
        for z in range(trim,span-trim):
            block=f'minecraft:{wood}_planks'
            if profile=='softened' and y==0:
                if 5<=z<=span-6:block=f'minecraft:{wood}_slab[type=top,waterlogged=false]'
                elif z in (4,span-5):
                    facing='north' if z==4 else 'south'
                    block=f'minecraft:{wood}_stairs[facing={facing},half=top,shape=straight,waterlogged=false]'
            for x in range(width):cells.append({'pos':[ox+x,oy+y,oz+z],'block':block})
    return cells

def taiping_recipe_cells(origin,span=39,width=3,profile='source',wood='spruce'):
    """Construction-session protocol, preserving the same pure component implementation."""
    return [{'xyz':c['pos'],'state':c['block']} for c in shaped_taiping_cells(origin,span,width,profile,wood)]
