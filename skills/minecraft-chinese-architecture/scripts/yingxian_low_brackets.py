"""Independent 2/3-row timber corbels for the compressed upper pagoda stages.

Original separately authored lattice patterns, NOT scaled/deleted old output.
Shared palette/quarter-turn/geometry helpers only come from yingxian_brackets.
No editor/game/source model access. All top seats have surface origin.y+height.
"""
from __future__ import annotations
import argparse,json
from collections import deque,Counter
from yingxian_brackets import (DEFAULT_PALETTE,NORMALS,KINDS,_orientation,
    _rotate,_state,_rotate_state,_world_boxes,_touch)


def _pattern(kind,diagonal,height,palette):
    cells={}
    def put(x,y,z,shape,role,facing='north'):
        if shape=='core':s=_state(palette['core'],axis='y')
        elif shape=='full':s=palette['body']
        elif shape=='stair':s=_state(palette['stairs'],facing=facing,half='top',shape='straight',waterlogged='false')
        elif shape in ('slab','seat'):s=_state(palette[shape],type='top',waterlogged='false')
        elif shape=='thin':s=_state(palette['thin'],facing=facing,half='top',open='false',powered='false',waterlogged='false')
        else:raise ValueError(shape)
        key=x,y,z
        if key in cells:
            # Every shared crossing is declared, not silently overwritten.
            old=cells[key];old['participants'].append(role)
            if old['state']!=s:
                old['state']=palette['body'];old['role']='shared_core'
                old['participants'].append('single_full_shared_crossing')
        else:cells[key]={'xyz':[x,y,z],'state':s,'role':role,'participants':[role]}
    put(0,0,0,'core','root')
    if height==3 and not diagonal:
        if kind!='intercolumn':
            put(0,0,-1,'full','rear_tenon')
            put(-1,0,0,'stair','root_shoulder','east');put(1,0,0,'stair','root_shoulder','west')
        put(0,1,0,'full','backbone');put(0,1,1,'full','first_arm');put(0,1,2,'stair','outer_arm','north')
        if kind=='column':
            for x in [-1,1]:put(x,1,1,'slab','middle_crossarm')
            for x in [-2,2]:put(x,1,1,'thin','middle_thin_tip')
            put(0,2,2,'full','upper_core');put(0,2,3,'stair','outward_bearing','north')
            for x in [-1,1]:put(x,2,2,'seat','upper_crossarm')
            for x in [-2,2]:put(x,2,2,'thin','upper_thin_tip')
        elif kind=='intercolumn':
            for x in [-1,1]:put(x,1,1,'thin','light_middle_tip')
            put(0,2,2,'full','upper_core');put(0,2,3,'slab','narrow_bearing')
            for x in [-1,1]:put(x,2,2,'seat','short_crossarm')
        else:
            for x in [-1,1]:put(x,1,1,'full','fan_side_root')
            for x in [-2,2]:put(x,1,1,'slab','fan_side_tip')
            for x in [-1,0,1]:put(x,2,2,'full','fan_shared_crossmember')
            put(-2,2,2,'stair','left_bearing','east');put(2,2,2,'stair','right_bearing','west')
            put(0,2,3,'stair','central_bearing','north')
    elif height==3 and diagonal:
        if kind!='intercolumn':
            put(-1,0,0,'full','rear_tenon_bridge');put(-1,0,-1,'full','rear_tenon')
        put(0,1,0,'full','backbone');put(1,1,0,'full','radial_bridge');put(1,1,1,'full','first_arm')
        put(2,1,1,'stair','outer_bridge','west');put(2,1,2,'stair','outer_arm','north')
        if kind=='column':
            put(0,1,1,'slab','left_crossarm');put(1,1,-1,'thin','right_thin_tip')
            put(0,1,2,'thin','left_thin_tip');put(2,1,0,'slab','right_crossarm')
            put(2,2,2,'full','upper_core');put(1,2,2,'seat','left_upper_seat');put(2,2,1,'seat','right_upper_seat')
            put(1,2,3,'thin','left_upper_tip');put(3,2,1,'thin','right_upper_tip')
        elif kind=='intercolumn':
            put(0,1,1,'thin','left_light_tip');put(1,1,0,'slab','right_light_tip')
            put(2,2,2,'full','upper_core');put(1,2,2,'seat','left_short_seat');put(2,2,1,'seat','right_short_seat')
        else:
            put(0,1,1,'full','left_fan_bridge');put(0,1,2,'slab','left_fan_root')
            put(2,1,0,'slab','right_fan_root')
            put(0,2,2,'full','left_bearing_core');put(0,2,3,'stair','left_bearing','north')
            put(2,2,0,'full','right_bearing_core');put(3,2,0,'stair','right_bearing','west')
            put(1,2,2,'seat','left_shared_link');put(2,2,1,'seat','right_shared_link');put(2,2,2,'full','central_bearing')
    elif height==2 and not diagonal:
        # New two-row topology: rooted shoulder below, compact transverse cap above.
        put(0,0,1,'stair' if kind!='corner' else 'full','rooted_outward_shoulder','north')
        if kind!='intercolumn':
            put(-1,0,0,'stair','left_root_shoulder','east');put(1,0,0,'stair','right_root_shoulder','west')
        put(0,1,1,'full','upper_core')
        if kind=='column':
            put(0,1,2,'stair','outward_bearing','north')
            for x in [-1,1]:put(x,1,1,'seat','upper_crossarm')
            for x in [-2,2]:put(x,1,1,'thin','upper_thin_tip')
        elif kind=='intercolumn':
            put(0,1,2,'slab','narrow_outward_bearing')
            for x in [-1,1]:put(x,1,1,'slab','short_crossarm')
        else:
            for x in [-1,1]:put(x,1,1,'seat','lateral_cross_tie');put(x,1,2,'stair','lateral_bearing','north')
            put(0,1,2,'full','shared_forward_core');put(0,1,3,'stair','central_bearing','north')
    else:
        # New two-row diagonal plan: explicit cardinal bridge cells, no float rotation.
        put(1,0,0,'stair' if kind!='corner' else 'full','root_bridge','west')
        put(1,0,1,'slab','root_outward_arm')
        if kind!='intercolumn':put(0,0,1,'stair','left_root_shoulder','north')
        put(1,1,1,'full','upper_core')
        if kind=='column':
            put(2,1,1,'stair','outward_bearing_bridge','west');put(2,1,2,'slab','outward_bearing')
            put(0,1,1,'seat','left_crossarm');put(1,1,0,'seat','right_crossarm')
        elif kind=='intercolumn':
            put(2,1,1,'slab','right_narrow_seat');put(1,1,2,'slab','left_narrow_seat')
        else:
            put(1,1,2,'full','left_fan_bridge');put(2,1,1,'full','right_fan_bridge')
            put(0,1,2,'seat','left_bearing');put(2,1,0,'seat','right_bearing');put(2,1,2,'full','central_bearing')
    return list(cells.values())


def low_bracket_cells(origin,normal=(0,1),kind='column',palette=None,height=3):
    if not isinstance(origin,(list,tuple)) or len(origin)!=3 or any(type(v) is not int for v in origin):raise ValueError('origin requires integer XYZ')
    if kind not in KINDS:raise ValueError('Unknown kind')
    if type(height) is not int or height not in (2,3):raise ValueError('Only separately designed heights 2 and 3 exist')
    diagonal,turns=_orientation(normal);p=dict(DEFAULT_PALETTE)
    if palette:
        if set(palette)-set(p):raise ValueError('Unknown palette role')
        p.update(palette)
    for key,value in p.items():
        suffix={'core':('_wood','_log'),'body':('_planks',),'stairs':('_stairs',),'slab':('_slab',),'seat':('_slab',),'thin':('_trapdoor',)}[key]
        if not isinstance(value,str) or not value.startswith('minecraft:') or '[' in value or not value.endswith(suffix):raise ValueError('Palette shape mismatch: '+key)
    out=[]
    for c in _pattern(kind,diagonal,height,p):
        x,y,z=c['xyz'];x,z=_rotate(x,z,turns)
        out.append(dict(c,xyz=[origin[0]+x,origin[1]+y,origin[2]+z],state=_rotate_state(c['state'],turns)))
    return sorted(out,key=lambda c:tuple(c['xyz']))


def low_host_requirements(origin,normal=(0,1),kind='column',height=3):
    diagonal,turns=_orientation(normal)
    if kind not in KINDS or height not in (2,3):raise ValueError('Unsupported kind/height')
    if kind=='corner':
        if height==3:seats=[(0,3),(3,0),(2,2)] if diagonal else [(-2,2),(2,2),(0,3)]
        else:seats=[(0,2),(2,0),(2,2)] if diagonal else [(-1,2),(1,2),(0,3)]
    elif diagonal:seats=[(1,1)] if height==2 and kind=='intercolumn' else [(2,2)]
    else:seats=[(0,3)] if height==3 else [(0,2)]
    def at(x,y,z):
        x,z=_rotate(x,z,turns);return [origin[0]+x,origin[1]+y,origin[2]+z]
    return {'height':height,'lower':[{'xyz':at(0,-1,0),'contact_face':'up','required':'complete upper bearing face; a bottom slab here does not reach root'}],
            'upper':[{'xyz':at(x,height,z),'contact_face':'down','required':'solid lower face starting at this cell Y; no top-slab gap'} for x,z in seats],
            'root_surface_y':origin[1],'upper_surface_y':origin[1]+height,
            'integration':'Keep all emitted members; build roof underside and floor from these actual upper seats. Same root Y for intercolumn; do not add a top-slab spacer and raise it by one.'}


def verify_low_node(origin=(0,0,0),normal=(0,1),kind='column',height=3):
    cells=low_bracket_cells(origin,normal,kind,height=height);req=low_host_requirements(origin,normal,kind,height)
    hosts=[{'xyz':r['xyz'],'state':'minecraft:spruce_planks','role':'synthetic_host'} for r in req['lower']+req['upper']]
    allcells=cells+hosts;lookup={tuple(c['xyz']):i for i,c in enumerate(allcells)}
    assert len(lookup)==len(allcells)
    boxes=[_world_boxes(c) for c in allcells];graph=[set() for c in allcells]
    for i,c in enumerate(allcells):
        for ax in range(3):
            q=list(c['xyz']);q[ax]+=1;j=lookup.get(tuple(q))
            if j is not None and any(_touch(a,b) for a in boxes[i] for b in boxes[j]):graph[i].add(j);graph[j].add(i)
    root=lookup[tuple(origin)];seen={root};todo=deque([root])
    while todo:
        for j in graph[todo.popleft()]:
            if j not in seen:seen.add(j);todo.append(j)
    floating=[c for i,c in enumerate(cells) if i not in seen]
    contacts=[{'xyz':c['xyz'],'contact':any(j<len(cells) for j in graph[i]),'root_connected':i in seen} for i,c in enumerate(allcells) if i>=len(cells)]
    return {'kind':kind,'normal':list(normal),'height':height,'cells':len(cells),'passed':not floating and all(c['contact'] and c['root_connected'] for c in contacts),
            'floating':floating,'contacts':contacts,'bounds':[[min(c['xyz'][i] for c in cells) for i in range(3)],[max(c['xyz'][i] for c in cells) for i in range(3)]],
            'shape_counts':dict(Counter(c['state'].split('[')[0] for c in cells)),
            'scope':'offline model-face connectivity; new host/editor/roof integration must be checked on final output'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--verify',action='store_true');p.add_argument('--height',type=int,choices=[2,3],default=3);p.add_argument('--kind',choices=KINDS,default='column');p.add_argument('--normal',nargs=2,type=int,default=[0,1]);p.add_argument('--origin',nargs=3,type=int,default=[0,0,0]);a=p.parse_args()
    result=[verify_low_node(normal=n,kind=k,height=h) for h in (2,3) for k in KINDS for n in NORMALS] if a.verify else {'cells':low_bracket_cells(a.origin,a.normal,a.kind,height=a.height),'host_requirements':low_host_requirements(a.origin,a.normal,a.kind,a.height)}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if a.verify and not all(r['passed'] for r in result):raise SystemExit(1)
