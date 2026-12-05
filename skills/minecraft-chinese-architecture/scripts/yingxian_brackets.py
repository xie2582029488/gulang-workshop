"""Original, bounded Yingxian-inspired bracket candidates; vanilla Java 1.20.1.

No source schematics, editor/game access, or third-party modules are used here.
origin is the root cell immediately ABOVE a host beam/column. +Z is outward
for normal=(0,1). All emitted coordinates are unique and integer. Canonical
cardinal and diagonal arrangements are authored separately; only quarter-turn
rotations are applied. This is a scale translation, not historical dougong CAD.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, deque


DEFAULT_PALETTE = {
    'core': 'minecraft:stripped_spruce_wood',
    'body': 'minecraft:spruce_planks',
    'stairs': 'minecraft:spruce_stairs',
    'slab': 'minecraft:spruce_slab',
    'seat': 'minecraft:oak_slab',
    'thin': 'minecraft:spruce_trapdoor',
}
NORMALS = ((0,1),(-1,0),(0,-1),(1,0),(1,1),(-1,1),(-1,-1),(1,-1))
KINDS = ('column','intercolumn','corner')
_FACING = {'north':(0,-1),'east':(1,0),'south':(0,1),'west':(-1,0)}


def _rotate(x, z, turns):
    for _ in range(turns):
        x,z=-z,x
    return x,z


def _orientation(normal):
    if not isinstance(normal,(list,tuple)) or tuple(normal) not in NORMALS:
        raise ValueError('normal must be one of the eight integer compass directions')
    if any(type(v) is not int for v in normal):
        raise ValueError('normal must contain integers, not float approximations')
    diagonal=bool(normal[0] and normal[1])
    base=(1,1) if diagonal else (0,1)
    return diagonal,next(k for k in range(4) if _rotate(*base,k)==tuple(normal))


def _state(block, **properties):
    return block+('['+','.join(k+'='+str(v) for k,v in sorted(properties.items()))+']' if properties else '')


def _rotate_state(state, turns):
    block,sep,tail=state.partition('[')
    if not sep:return state
    props=dict(v.split('=') for v in tail[:-1].split(','))
    if 'facing' in props:
        vec=_rotate(*_FACING[props['facing']],turns)
        props['facing']=next(k for k,v in _FACING.items() if v==vec)
    if turns%2 and props.get('axis') in ('x','z'):
        props['axis']='z' if props['axis']=='x' else 'x'
    return _state(block,**props)


def _canonical(kind, diagonal, palette):
    """Separate authored 0/45-degree plans, shared role/shape vocabulary only."""
    cells={}
    def add(x,y,z,shape,role,facing='north'):
        if shape=='core': st=_state(palette['core'],axis='y')
        elif shape=='full':st=palette['body']
        elif shape=='stair':st=_state(palette['stairs'],facing=facing,half='top',shape='straight',waterlogged='false')
        elif shape in ('slab','seat'):st=_state(palette[shape],type='top',waterlogged='false')
        elif shape=='thin':st=_state(palette['thin'],facing=facing,half='top',open='false',powered='false',waterlogged='false')
        else:raise ValueError(shape)
        p=(x,y,z)
        if p in cells:
            old=cells[p]
            old['participants'].append(role)
            if old['state']!=st:
                # Shared crossings deliberately retain a single full wood core.
                # Never let thin trim overwrite a load-interface cell.
                old['state']=palette['body']
                old['role']='shared_core'
                old['participants'].append('same_cell_roles_merged_into_one_full_core')
            return
        cells[p]={'xyz':[x,y,z],'state':st,'role':role,'participants':[role]}

    def beam(points,y,role,end='slab',seat=False):
        """Manually supplied face-connected path; no raster rotation."""
        for i,(x,z) in enumerate(points):
            terminal=i in (0,len(points)-1)
            shape=('seat' if seat else end) if terminal else 'full'
            if terminal and end=='stair' and not seat:
                nx,nz=points[1 if i==0 else -2]
                facing=next(k for k,v in _FACING.items() if v==(nx-x,nz-z))
            else:facing='north'
            add(x,y,z,shape,role+'_end' if terminal else role+'_core',facing)

    add(0,0,0,'core','root')
    if not diagonal:
        if kind!='intercolumn':
            add(0,0,-1,'full','rear_tenon')
            add(-1,0,0,'stair','root_shoulder','east')
            add(1,0,0,'stair','root_shoulder','west')
        add(0,1,0,'core','central_dou')
        add(0,1,1,'full' if kind!='intercolumn' else 'slab','first_radial_arm')
        if kind=='column':
            beam([(-2,0),(-1,0),(0,0),(1,0),(2,0)],1,'lower_crossarm',end='thin')
            add(0,2,0,'core','inner_beam_seat')
            add(0,2,1,'full','first_jump_dou')
            add(0,2,2,'stair','second_radial_arm','north')
            beam([(-2,1),(-1,1),(0,1),(1,1),(2,1)],2,'middle_crossarm',end='slab')
            add(0,3,1,'full','inner_return')
            add(0,3,2,'full','second_jump_dou')
            add(0,3,3,'stair','outer_radial_arm','north')
            beam([(-2,2),(-1,2),(0,2),(1,2),(2,2)],3,'upper_crossarm',end='thin')
            add(0,4,2,'full','upper_link')
            add(0,4,3,'full','eave_seat_core')
            beam([(-2,3),(-1,3),(0,3),(1,3),(2,3)],4,'eave_bearing',end='seat',seat=True)
        elif kind=='intercolumn':
            add(0,2,0,'full','slender_backbone')
            add(0,2,1,'full','first_jump_dou')
            add(0,2,2,'stair','second_radial_arm','north')
            beam([(-1,1),(0,1),(1,1)],2,'short_middle_crossarm',end='slab')
            add(0,3,1,'full','longitudinal_link')
            add(0,3,2,'full','second_jump_dou')
            add(0,3,3,'slab','fine_outer_arm')
            beam([(-2,2),(-1,2),(0,2),(1,2),(2,2)],3,'light_upper_crossarm',end='thin')
            add(0,4,2,'full','upper_link')
            add(0,4,3,'full','eave_seat_core')
            beam([(-1,3),(0,3),(1,3)],4,'narrow_eave_bearing',end='seat',seat=True)
        else:
            # The two lateral and central outlets have ONE physical root.
            beam([(-2,1),(-1,1),(0,1),(1,1),(2,1)],2,'fan_first_level',end='slab')
            add(0,2,2,'stair','central_fan_arm','north')
            beam([(-2,2),(-1,2),(0,2),(1,2),(2,2)],3,'fan_shared_crossmember',end='stair')
            add(0,3,3,'stair','central_fan_tip','north')
            for side in (-2,2):
                add(side,3,1,'thin','fan_thin_return')
                add(side,4,2,'full','lateral_bearing_core')
                add(side,4,3,'stair','lateral_bearing_tip','north')
            add(0,4,3,'full','corner_bearing_core')
            add(0,4,4,'stair','corner_bearing_tip','north')
            add(-1,4,2,'seat','left_platform_cross_tie')
            add(1,4,2,'seat','right_platform_cross_tie')
    else:
        # Authored 45-degree centreline includes real cardinal bridge cells.
        # (i,i) alone would only touch an edge and is explicitly not used.
        if kind!='intercolumn':
            add(-1,0,0,'full','rear_tenon_bridge')
            add(-1,0,-1,'full','rear_tenon')
            add(0,0,-1,'stair','root_shoulder','south')
            add(1,0,0,'stair','root_shoulder','west')
        add(0,1,0,'core','central_dou')
        add(1,1,0,'full','first_radial_bridge')
        add(1,1,1,'full' if kind!='intercolumn' else 'slab','first_radial_arm')
        if kind=='column':
            beam([(-1,1),(0,1),(0,0),(1,0),(1,-1)],1,'diagonal_lower_crossarm',end='thin')
            add(0,2,0,'core','inner_beam_seat')
            add(1,2,0,'full','inner_crossing_bridge')
            add(1,2,1,'full','first_jump_dou')
            add(2,2,1,'stair','second_radial_bridge','west')
            add(2,2,2,'stair','second_radial_arm','north')
            beam([(0,2),(0,1),(1,1),(1,0),(2,0)],2,'diagonal_middle_crossarm',end='slab')
            add(1,3,1,'full','inner_return')
            add(2,3,1,'full','upper_radial_bridge')
            add(2,3,2,'full','second_jump_dou')
            beam([(1,3),(1,2),(2,2),(2,1),(3,1)],3,'diagonal_upper_crossarm',end='thin')
            add(2,4,2,'full','eave_seat_core')
            beam([(1,3),(2,3),(2,2),(3,2),(3,1)],4,'diagonal_eave_bearing',end='seat',seat=True)
        elif kind=='intercolumn':
            add(1,2,1,'full','first_jump_dou')
            add(2,2,1,'stair','second_radial_bridge','west')
            add(2,2,2,'stair','second_radial_arm','north')
            beam([(0,1),(1,1),(1,0)],2,'short_diagonal_middle_crossarm',end='slab')
            add(2,3,1,'full','upper_radial_bridge')
            add(2,3,2,'full','second_jump_dou')
            beam([(1,3),(1,2),(2,2),(2,1),(3,1)],3,'light_diagonal_crossarm',end='thin')
            add(2,4,2,'full','eave_seat_core')
            beam([(1,2),(2,2),(2,1)],4,'narrow_diagonal_eave_bearing',end='seat',seat=True)
        else:
            # Separate lower fan channels and upper polygon seats.
            beam([(0,2),(0,1),(1,1),(1,0),(2,0)],2,'diagonal_first_fan',end='slab')
            add(2,2,1,'stair','central_fan_bridge','west')
            add(2,2,2,'stair','central_fan_arm','north')
            beam([(1,3),(1,2),(2,2),(2,1),(3,1)],3,'diagonal_fan_shared_crossmember',end='stair')
            add(3,3,2,'stair','central_fan_tip_bridge','west')
            add(3,3,3,'stair','central_fan_tip','north')
            add(0,3,2,'thin','left_thin_return')
            add(2,3,0,'thin','right_thin_return')
            for x,z in ((1,3),(3,1),(3,3)):
                add(x,4,z,'full','three_way_bearing_core')
            add(2,4,3,'seat','left_platform_cross_tie')
            add(3,4,2,'seat','right_platform_cross_tie')
    return list(cells.values())


def bracket_cells(origin, normal=(0,1), kind='column', palette=None):
    """Return unique {xyz,state,role,participants}; no host geometry emitted.

    kind: column / intercolumn / corner. The corner is an octagonal-facet
    connection CANDIDATE: its three seats must be attached to actual two facet
    members and a corner/hip member. normal identifies this bracket's outward
    lattice direction, not an assertion of exact historical 22.5-degree axes.
    """
    if not isinstance(origin,(list,tuple)) or len(origin)!=3 or any(type(n) is not int for n in origin):
        raise ValueError('origin must contain three integer XYZ values')
    if kind not in KINDS:raise ValueError('kind must be column, intercolumn, or corner')
    diagonal,turns=_orientation(normal)
    materials=dict(DEFAULT_PALETTE)
    if palette:
        unknown=set(palette)-set(materials)
        if unknown:raise ValueError('Unknown palette roles: '+str(sorted(unknown)))
        materials.update(palette)
    for key,value in materials.items():
        if not isinstance(value,str) or not value.startswith('minecraft:') or '[' in value:
            raise ValueError('Palette values must be bare vanilla IDs; states are generated per role')
        suffix={'core':('_wood','_log'),'body':('_planks',),'stairs':('_stairs',),'slab':('_slab',),'seat':('_slab',),'thin':('_trapdoor',)}[key]
        if not value.endswith(suffix):
            raise ValueError('Palette role '+key+' requires one of these shapes: '+str(suffix))
    out=[]
    for c in _canonical(kind,diagonal,materials):
        x,y,z=c['xyz'];x,z=_rotate(x,z,turns)
        out.append(dict(c,xyz=[x+origin[0],y+origin[1],z+origin[2]],state=_rotate_state(c['state'],turns)))
    return sorted(out,key=lambda c:tuple(c['xyz']))


def host_requirements(origin, normal=(0,1), kind='column'):
    """Explicit external support surfaces, not construction output.

    Root host top must be origin.y. Upper host bottom must be origin.y+5.
    Further shared longitudinal beams and inner framing are the tower's owner.
    """
    diagonal,turns=_orientation(normal)
    if kind not in KINDS:raise ValueError(kind)
    if kind=='corner':points=[(1,3),(3,1),(3,3)] if diagonal else [(-2,3),(2,3),(0,4)]
    else:points=[(2,2)] if diagonal else [(0,3)]
    def xyz(x,y,z):
        x,z=_rotate(x,z,turns)
        return [origin[0]+x,origin[1]+y,origin[2]+z]
    return {
        'lower':[{'xyz':xyz(0,-1,0),'contact_face':'up','required':'full solid upper face','role':'host_column_or_pubaifang'}],
        'upper':[{'xyz':xyz(x,5,z),'contact_face':'down','required':'solid lower face; bottom/full slab or full member, not top slab','role':'facet_or_corner_bearing' if kind=='corner' else 'eave_or_platform_member'} for x,z in points],
        'root_surface_y':origin[1], 'upper_surface_y':origin[1]+5,
        'shared_beam_rule':'Build along-facet linking beams once in host; never let neighboring node outputs overwrite one another.',
        'clearance_rule':'Reserve the complete node envelope and visible gaps; opaque source-temple backing boards are not supplied.',
    }


def _boxes(state):
    """Exact 1/16 render-volume boxes for THIS emitter's supported shapes.

    Not Minecraft collision boxes (trapdoor thickness is rendered 3/16).
    Does not invent geometry for unknown/custom palette block families.
    """
    name,sep,tail=state.partition('[')
    p=dict(v.split('=') for v in tail[:-1].split(',')) if sep else {}
    if name.endswith('_stairs'):
        if p.get('half')!='top' or p.get('shape')!='straight':raise ValueError('Unsupported stair state')
        low={'north':(0,0,0,16,8,8),'south':(0,0,8,16,8,16),'east':(8,0,0,16,8,16),'west':(0,0,0,8,8,16)}[p['facing']]
        return [(0,8,0,16,16,16),low]
    if name.endswith('_slab'):
        if p.get('type')!='top':raise ValueError('Unsupported slab')
        return [(0,8,0,16,16,16)]
    if name.endswith('_trapdoor'):
        if p.get('half')!='top' or p.get('open')!='false':raise ValueError('Unsupported trapdoor')
        return [(0,13,0,16,16,16)]
    if name.endswith(('_planks','_wood','_log')):return [(0,0,0,16,16,16)]
    raise ValueError('Geometry unverified for palette state: '+state)


def _world_boxes(c):
    x,y,z=(16*v for v in c['xyz'])
    return [(x+a,y+b,z+d,x+e,y+f,z+g) for a,b,d,e,f,g in _boxes(c['state'])]


def _touch(a,b):
    """Positive area face contact, not mere edge/corner adjacency."""
    for axis in range(3):
        if a[axis+3]!=b[axis] and b[axis+3]!=a[axis]:continue
        other=[i for i in range(3) if i!=axis]
        if all(min(a[i+3],b[i+3])>max(a[i],b[i]) for i in other):return True
    return False


def verify_node(origin=(0,0,0),normal=(0,1),kind='column',palette=None):
    """Model-volume contact graph with synthetic host interfaces, no force claim."""
    cells=bracket_cells(origin,normal,kind,palette)
    coords=[tuple(c['xyz']) for c in cells]
    assert len(coords)==len(set(coords))
    req=host_requirements(origin,normal,kind)
    hosts=[{'xyz':r['xyz'],'state':'minecraft:spruce_planks','role':'synthetic_host'} for r in req['lower']+req['upper']]
    allcells=cells+hosts;lookup={tuple(c['xyz']):i for i,c in enumerate(allcells)}
    boxes=[_world_boxes(c) for c in allcells];graph=[set() for _ in allcells]
    for i,c in enumerate(allcells):
        p=c['xyz']
        for axis in range(3):
            q=list(p);q[axis]+=1;j=lookup.get(tuple(q))
            if j is not None and any(_touch(a,b) for a in boxes[i] for b in boxes[j]):
                graph[i].add(j);graph[j].add(i)
    root_index=lookup[tuple(origin)];seen={root_index};todo=deque([root_index])
    while todo:
        for j in graph[todo.popleft()]:
            if j not in seen:seen.add(j);todo.append(j)
    floating=[allcells[i] for i in range(len(cells)) if i not in seen]
    host_contacts=[{'xyz':c['xyz'],'touching_emitted_cells':sum(j<len(cells) for j in graph[len(cells)+i]),'root_connected':len(cells)+i in seen} for i,c in enumerate(hosts)]
    root_state=cells[coords.index(tuple(origin))]['state']
    lo=[min(p[i] for p in coords) for i in range(3)];hi=[max(p[i] for p in coords) for i in range(3)]
    passed=not floating and all(c['touching_emitted_cells']>0 and c['root_connected'] for c in host_contacts) and _boxes(root_state)==[(0,0,0,16,16,16)]
    return {'kind':kind,'normal':list(normal),'passed':passed,'cells':len(cells),'bounds':[lo,hi],
            'floating_count':len(floating),'floating_cells':floating,'root_full_core':True,
            'host_contacts':host_contacts,'shape_counts':dict(Counter(c['state'].split('[')[0] for c in cells)),
            'limits':'offline exact-box connectivity only; no editor, client-neighbor, structural engineering, or aesthetic approval'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--kind',choices=KINDS,default='column')
    parser.add_argument('--normal',nargs=2,type=int,default=(0,1))
    parser.add_argument('--origin',nargs=3,type=int,default=(0,0,0))
    args=parser.parse_args()
    result=[verify_node(kind=k,normal=n) for k in KINDS for n in NORMALS] if args.verify else {'cells':bracket_cells(args.origin,args.normal,args.kind),'host_requirements':host_requirements(args.origin,args.normal,args.kind)}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.verify and not all(r['passed'] for r in result):raise SystemExit(1)
