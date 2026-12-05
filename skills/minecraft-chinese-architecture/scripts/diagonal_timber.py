"""Source-derived diagonal timber expression, bounded full-block host contacts.

Coordinates are cell labels. span is the delta between endpoint axes, not length.
The 3 lattice-band plank core is face connected; the two outside bands are
either full planks or fences. Host contacts must be explicitly supplied as
full-face solid coordinates. Stairs/slabs/glass are NOT assumed full faces.
This function chooses no structural role or support positions.
"""

def diagonal_timber_cells(origin, span=24, direction='rising', edge='fence',
                          wood='oak', solid_neighbors=()):
    if len(origin)!=3 or any(type(v) is not int for v in origin):
        raise ValueError('origin requires integer XYZ')
    if type(span) is not int or span < 6:
        raise ValueError('span must be an integer >=6; only 24 is editor tested')
    if direction not in ('rising','falling') or edge not in ('fence','solid'):
        raise ValueError('invalid diagonal or contour')
    if wood not in ('oak','spruce','dark_oak'):
        raise ValueError('unsupported wood')
    ox,oy,oz=origin; material={}; neighbors={tuple(v) for v in solid_neighbors}
    for x in range(span+1):
        center=x if direction=='rising' else span-x
        for z in range(max(0,center-2),min(span,center+2)+1):
            kind='planks' if abs(z-center)<=1 or edge=='solid' else 'fence'
            for y in range(4):material[(ox+x,oy+y,oz+z)]=kind
    out=[]
    for xyz,kind in sorted(material.items()):
        st='minecraft:'+wood+'_'+kind
        if kind=='fence':
            x,y,z=xyz;props={}
            for d,dx,dz in [('east',1,0),('north',0,-1),('south',0,1),('west',-1,0)]:
                p=(x+dx,y,z+dz)
                props[d]='true' if p in material or p in neighbors else 'false'
            props['waterlogged']='false'
            st+='['+','.join(k+'='+props[k] for k in sorted(props))+']'
        out.append({'xyz':list(xyz),'state':st})
    return out
