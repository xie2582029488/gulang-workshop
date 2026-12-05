"""Bounded 3x3 chamfered teaching timber, no source/world dependencies.

origin: minimum XYZ cell of the complete member bounding box.
axis: longitudinal positive X or Z; length counts cells along that axis.
solid_sections: local longitudinal cell indices replaced with full 3x3 sections.

This emitter does not select supports, solve loads, update neighbouring stairs,
preserve a host, or establish the identity/scale of a Chinese architectural member.
Editor scope: X length27 dark_oak and Z length31 spruce, full support sections; other arguments are not promoted by the API. The reference is a large-scale
teaching-frame joint, not a universal full-size house recipe.
"""

WOODS=frozenset(('oak','spruce','birch','jungle','acacia','dark_oak'))

def chamfered_timber_cells(origin,length,axis='z',wood='dark_oak',solid_sections=()):
    if not isinstance(origin,(list,tuple)) or len(origin)!=3 or any(type(v) is not int for v in origin):
        raise ValueError('origin must contain three integer block coordinates')
    if type(length) is not int or length<3:
        raise ValueError('length must be an integer >= 3')
    if axis not in ('x','z'):
        raise ValueError('axis must be x or z')
    if wood not in WOODS:
        raise ValueError('wood must name one of the six classic planks/stairs families')
    if not isinstance(solid_sections,(list,tuple,set,frozenset)) or any(type(v) is not int or not 0<=v<length for v in solid_sections):
        raise ValueError('solid_sections must contain local longitudinal indices in [0,length)')
    solid=frozenset(solid_sections)
    ox,oy,oz=origin;out=[]
    for longitudinal in range(length):
        for y in range(3):
            for cross in range(3):
                x,z=(cross,longitudinal) if axis=='z' else (longitudinal,cross)
                value=f'minecraft:{wood}_planks'
                if longitudinal not in solid and y in (0,2) and cross in (0,2):
                    facing=(('east' if cross==0 else 'west') if axis=='z' else ('south' if cross==0 else 'north'))
                    half='top' if y==0 else 'bottom'
                    value=f'minecraft:{wood}_stairs[facing={facing},half={half},shape=straight,waterlogged=false]'
                out.append({'xyz':[ox+x,oy+y,oz+z],'state':value})
    return out

