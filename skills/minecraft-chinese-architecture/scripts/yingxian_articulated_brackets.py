"""Visually articulated Yingxian candidates, separate from accepted r5 emitters.

Two visual methods: eave rear shoulders/thin outer wings; platform stepped
noses. Corners use one shared root and three separately joined thin routes.
Same root and required upper seats as the previous bounded 2/3/5-row modules.
No host/roof/backing generation, no editor/game access, no historical-54 claim.
"""
from __future__ import annotations
from copy import deepcopy
from yingxian_brackets import (_orientation,_rotate,_rotate_state,_state,NORMALS,KINDS,host_requirements)
from yingxian_low_brackets import low_host_requirements

PALETTE = {
    'core':'minecraft:stripped_spruce_wood',
    'body':'minecraft:spruce_planks',
    'stairs':'minecraft:spruce_stairs',
    'slab':'minecraft:spruce_slab',
    'thin':'minecraft:spruce_trapdoor',
    'tab':'minecraft:spruce_button',
}
COMBINATIONS=(('eave',5,'lower'),('eave',3,'lower'),('eave',3,'upper'),('eave',2,'upper'),('platform',3,'lower'),('platform',3,'upper'))
_FACINGS={'north':(0,-1),'east':(1,0),'south':(0,1),'west':(-1,0)}


def _args(origin,normal,kind,height,role,tier,palette):
    if not isinstance(origin,(tuple,list)) or len(origin)!=3 or any(type(v) is not int for v in origin):raise ValueError('origin must be integer XYZ')
    if kind not in KINDS:raise ValueError('kind must be column/intercolumn/corner')
    if tier is None:tier='upper' if height==2 else 'lower'
    if (role,height,tier) not in COMBINATIONS:raise ValueError('Unsupported role/height/tier; use COMBINATIONS')
    diagonal,turns=_orientation(normal);p=dict(PALETTE)
    if palette:
        if set(palette)-set(p):raise ValueError('Unknown palette role')
        p.update(palette)
    endings={'core':('_wood','_log'),'body':('_planks',),'stairs':('_stairs',),'slab':('_slab',),'thin':('_trapdoor',),'tab':('_button',)}
    for key,value in p.items():
        if not isinstance(value,str) or not value.startswith('minecraft:') or '[' in value or not value.endswith(endings[key]):raise ValueError('Palette shape mismatch: '+key)
    return diagonal,turns,tier,p


def _canonical(kind,height,role,tier,palette,wooden_tabs):
    cells={}
    def put(x,y,z,shape,meaning,facing='north'):
        if shape=='core':st=_state(palette['core'],axis='y')
        elif shape=='full':st=palette['body']
        elif shape=='stair':st=_state(palette['stairs'],facing=facing,half='top',shape='straight',waterlogged='false')
        elif shape=='slab':st=_state(palette['slab'],type='top',waterlogged='false')
        elif shape=='thin':st=_state(palette['thin'],facing=facing,half='top',open='false',powered='false',waterlogged='false')
        elif shape=='tab':st=_state(palette['tab'],face='wall',facing=facing,powered='false')
        else:raise ValueError(shape)
        p=(x,y,z);label=role+'_'+kind+'_'+meaning
        if p not in cells:
            cells[p]={'xyz':[x,y,z],'state':st,'role':label,'participants':[label],'_shape':shape}
            return
        old=cells[p];old['participants'].append(label)
        if st==old['state']:return
        rank={'tab':0,'thin':1,'slab':2,'stair':3,'full':4,'core':5}
        if shape=='stair' and old['_shape']=='stair':
            old['state']=palette['body'];old['_shape']='full';old['role']='explicit_shared_crossing'
        elif rank[shape]>rank[old['_shape']]:old['state']=st;old['_shape']=shape;old['role']=label
    return cells,put


def _plan(kind,height,role,tier,diagonal,palette,wooden_tabs):
    cells,put=_canonical(kind,height,role,tier,palette,wooden_tabs)
    light=tier=='upper';platform=role=='platform'
    put(0,0,0,'core','root')
    # Both canonical plans are explicitly authored; only later quarter turns
    # rotate them. Diagonal runs include actual cardinal bridge cells.
    if not diagonal:
        if height==5:
            layers={1:[(0,0),(0,1)],2:[(0,1),(0,2)],3:[(0,2),(0,3)],4:[(0,3)]}
        elif height==3 and platform:
            layers={1:[(0,0),(0,1),(0,2)],2:[(0,2),(0,3)]}
        elif height==3:
            layers={1:[(0,0),(0,1),(0,2)],2:[(0,2),(0,3)]}
        else:layers={0:[(0,0),(0,1)],1:[(0,1),(0,2)]}
    else:
        if height==5:
            layers={1:[(0,0),(1,0),(1,1)],2:[(1,1),(2,1),(2,2)],3:[(2,1),(2,2)],4:[(2,2)]}
        elif height==3 and platform:
            layers={1:[(0,0),(1,0),(1,1),(2,1)],2:[(2,1),(2,2)]}
        elif height==3:
            layers={1:[(0,0),(1,0),(1,1),(2,1)],2:[(2,1),(2,2)]}
        elif kind=='intercolumn':layers={0:[(0,0),(1,0)],1:[(1,0),(1,1)]}
        else:layers={0:[(0,0),(1,0),(1,1)],1:[(1,1),(2,1),(2,2)]}
    for y,points in layers.items():
        if kind=='corner' and y==height-1:continue
        for i,(x,z) in enumerate(points):
            if (x,y,z)==(0,0,0):continue
            terminal=i==len(points)-1
            shape='stair' if terminal and len(points)>1 else 'full'
            if terminal and y==height-1:
                shape='slab' if (light or kind=='intercolumn') else 'stair'
                if platform and kind=='intercolumn':shape='thin'
            if i:
                px,pz=points[i-1];facing=next(k for k,v in _FACINGS.items() if v==(px-x,pz-z))
            else:facing='north'
            put(x,y,z,shape,'longitudinal_chain',facing)
    if kind=='intercolumn' and height==5:
        # A top half-slab cannot sit directly on a lower whole-cell top without
        # a half-cell vertical gap. The rear heel gives it a real side joint.
        x,z=(2,1) if diagonal else (0,2)
        put(x,4,z,'full','rear_cap_heel')
    # Strong branch junctions remain solid. Everything beyond the junctions
    # uses shaped/half/thin wood; the outermost span is never a five-cube bar.
    def arm(points,y,meaning,end='slab'):
        for i,(x,z) in enumerate(points):
            shape=end if i in (0,len(points)-1) else 'slab'
            put(x,y,z,shape,meaning)
    if kind=='column':
        if not diagonal:
            if height==5:
                put(-1,1,0,'stair','rear_shoulder','east');put(1,1,0,'stair','rear_shoulder','west')
                put(-2,1,0,'thin','rear_thin_tip');put(2,1,0,'thin','rear_thin_tip')
                arm([(-1,1),(0,1),(1,1)],2,'middle_arm','slab')
                put(-1,3,2,'stair','upper_rear_shoulder','east');put(1,3,2,'stair','upper_rear_shoulder','west')
            else:
                y=height-2 if platform else height-1
                depth=1
                for x in (-1,1):put(x,y,depth,'slab' if light else 'stair','rear_shoulder','east' if x<0 else 'west')
                if height==3:
                    for x in (-1,1):put(x,2,2,'thin' if light else 'slab','upper_rear_arm')
            if not platform:
                depth=3 if height>2 else 2
                for x in (-1,1):put(x,height-1,depth,'thin','thin_outer_wing')
        else:
            if height==5:
                arm([(-1,1),(0,1),(0,0),(1,0),(1,-1)],1,'rear_diagonal_shoulder','thin')
                put(0,2,1,'slab','middle_left');put(1,2,0,'slab','middle_right')
                put(1,3,2,'slab','upper_rear_left');put(2,3,1,'slab','upper_rear_right')
            else:
                y=height-2 if platform else height-1
                if not platform:put(1,y,1,'full','rear_diagonal_crossing')
                put(0,y,1,'thin' if light else 'slab','rear_diagonal_left')
                put(1,y,0,'thin' if light else 'slab','rear_diagonal_right')
            if not platform:
                put(1,height-1,2,'thin','thin_outer_left');put(2,height-1,1,'thin','thin_outer_right')
            elif not light:
                put(1,2,2,'slab','upper_rear_left');put(2,2,1,'slab','upper_rear_right')
    elif kind=='intercolumn':
        # One narrow projecting head; small attached tabs are visual joint
        # details only. They never replace the load-bearing solid root.
        if wooden_tabs and not diagonal:
            # A button cannot sit on a diagonal tangent face; forcing one onto
            # an outward cardinal face collides with the r6 raised roof lip.
            # Omit this optional detail on diagonal nodes instead of moving
            # their physical roots or erasing roof cells for a decoration.
            candidates=[(-1,0,'west'),(1,0,'east')]
            for x,z,facing in candidates:
                if (x,0,z) not in cells:put(x,0,z,'tab','small_root_tab',facing)
        if role=='eave' and height>=3 and not light:
            if not diagonal:
                y=height-2;depth=2 if height==5 else 1
                for x in (-1,1):put(x,y,depth,'thin','small_rear_arm')
            else:
                y=height-2
                put(1 if height==5 else 0,y,2 if height==5 else 1,'thin','small_diagonal_rear_arm')
    else:
        # Separate fan routes share a single physical upper junction. Their
        # terminal positions exactly match the prior module's host interface.
        if not diagonal:
            if height==5:
                junction=(0,2);routes=[[(0,2),(-1,2),(-2,2),(-2,3)],[(0,2),(1,2),(2,2),(2,3)],[(0,2),(0,3),(0,4)]]
            elif height==3:
                junction=(0,1);routes=[[(0,1),(-1,1),(-2,1),(-2,2)],[(0,1),(1,1),(2,1),(2,2)],[(0,1),(0,2),(0,3)]]
            else:
                junction=(0,1);routes=[[(0,1),(-1,1),(-1,2)],[(0,1),(1,1),(1,2)],[(0,1),(0,2),(0,3)]]
        elif height==5:
            junction=(2,2);routes=[[(2,2),(1,2),(1,3)],[(2,2),(2,1),(3,1)],[(2,2),(3,2),(3,3)]]
        else:
            junction=(1,1)
            side=3 if height==3 else 2
            routes=[[(1,1),(0,1)]+[(0,z) for z in range(2,side+1)],[(1,1),(1,0)]+[(x,0) for x in range(2,side+1)],[(1,1),(2,1),(2,2)]]
        put(junction[0],height-1,junction[1],'full','shared_upper_fan_core')
        for num,route in enumerate(routes):
            for i,(x,z) in enumerate(route[1:],1):
                terminal=i==len(route)-1;px,pz=route[i-1]
                facing=next(k for k,v in _FACINGS.items() if v==(px-x,pz-z))
                shape=('slab' if light else 'stair') if terminal else ('thin' if light and platform else 'slab')
                put(x,height-1,z,shape,'fan_branch_'+str(num),facing)
    for v in cells.values():v.pop('_shape')
    return list(cells.values())


def articulated_bracket_cells(origin,normal=(0,1),kind='column',height=3,role='eave',tier=None,palette=None,wooden_tabs=True):
    """Return unique xyz/state/role/participants with same existing host seats.

    Planned role/height/tier combinations are listed by COMBINATIONS. Buttons
    are decorative attached wood tabs, not structurally necessary dou ears.
    """
    diagonal,turns,tier,p=_args(origin,normal,kind,height,role,tier,palette)
    result=[]
    for cell in _plan(kind,height,role,tier,diagonal,p,wooden_tabs):
        x,y,z=cell['xyz'];x,z=_rotate(x,z,turns)
        result.append(dict(cell,xyz=[origin[0]+x,origin[1]+y,origin[2]+z],state=_rotate_state(cell['state'],turns)))
    return sorted(result,key=lambda c:tuple(c['xyz']))


def articulated_host_requirements(origin,normal=(0,1),kind='column',height=3,role='eave',tier=None):
    diagonal,turns,tier,_=_args(origin,normal,kind,height,role,tier,None)
    req=deepcopy(host_requirements(origin,normal,kind) if height==5 else low_host_requirements(origin,normal,kind,height))
    req.update({'visual_role':role,'height':height,'tier':tier,'backing':'Separate host-owned dark backing about 3 cells inboard, not emitted here; do not enlarge the visible root to hide sky.',
                'claim':'Geometry candidate only; source silhouette relationships, not all historic bracket types.',
                'corner_limit':'Shared-root fan preserves the previous three bearing cells only; it does not independently solve the adjacent octagonal faces or exact 22.5-degree corner bisector. Supply actual facet/hip host targets for that future adaptation.' if kind=='corner' else None})
    emitted={tuple(c['xyz']) for c in articulated_bracket_cells(origin,normal,kind,height,role,tier)}
    # Whole-cell frontage gaps for the host solver to protect. They are an
    # exclusion/request contract, not an instruction to erase existing hosts.
    front=[]
    if kind!='corner':
        if not diagonal:
            depth=3 if height>2 else 2
            for x in (-2,-1,1,2):
                for y in range(height):front.append((x,y,depth))
        else:
            for x,z in ((1,3),(3,1),(0,3),(3,0)):
                for y in range(height):front.append((x,y,z))
    world=[]
    for x,y,z in front:
        x,z=_rotate(x,z,turns);point=(origin[0]+x,origin[1]+y,origin[2]+z)
        if point not in emitted:world.append(list(point))
    req['protected_front_air']=world
    return req


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--role',choices=['eave','platform'],default='eave');p.add_argument('--height',type=int,default=3);p.add_argument('--tier',choices=['lower','upper']);p.add_argument('--kind',choices=KINDS,default='column');p.add_argument('--normal',nargs=2,type=int,default=[0,1]);p.add_argument('--origin',nargs=3,type=int,default=[0,0,0]);a=p.parse_args()
    print(json.dumps({'cells':articulated_bracket_cells(a.origin,a.normal,a.kind,a.height,a.role,a.tier),'host_requirements':articulated_host_requirements(a.origin,a.normal,a.kind,a.height,a.role,a.tier)},ensure_ascii=False,indent=2))
