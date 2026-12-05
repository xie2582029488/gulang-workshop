"""Add only a pair of recessed 3/16 ears to platform intercolumn candidates.

The r7/r8 module is imported unchanged. All other kinds/roles/heights remain
byte-for-byte identical outputs. No host/roof/editor/world operations.
"""
from __future__ import annotations
from copy import deepcopy
import yingxian_articulated_brackets as v1

PALETTE=dict(v1.PALETTE)
COMBINATIONS=v1.COMBINATIONS
NORMALS=v1.NORMALS
KINDS=v1.KINDS


def _ear_plan(normal):
    diagonal,turns=v1._orientation(normal)
    # Cardinal: same upper level, one full cell behind the front nose at z3.
    # Diagonal: the two ears flank the existing (2,1) heel on cardinal faces;
    # both have x+z=2 versus nose x+z=4. No edge-only diagonal attachment.
    positions=[(-1,2,2),(1,2,2)] if not diagonal else [(1,2,1),(2,2,0)]
    heel=(0,2,2) if not diagonal else (2,2,1)
    def turn(p):
        x,y,z=p;x,z=v1._rotate(x,z,turns);return x,y,z
    return [turn(p) for p in positions],turn(heel),turns


def articulated_bracket_cells(origin,normal=(0,1),kind='column',height=3,role='eave',tier=None,palette=None,wooden_tabs=True):
    cells=v1.articulated_bracket_cells(origin,normal,kind,height,role,tier,palette,wooden_tabs)
    if (role,kind,height)!=('platform','intercolumn',3):return cells
    materials=dict(PALETTE)
    if palette:materials.update(palette)
    positions,heel,turns=_ear_plan(normal)
    state=v1._rotate_state(v1._state(materials['thin'],facing='north',half='top',open='false',powered='false',waterlogged='false'),turns)
    occupied={tuple(c['xyz']) for c in cells}
    support=[origin[i]+heel[i] for i in range(3)]
    for delta in positions:
        pos=[origin[i]+delta[i] for i in range(3)]
        if tuple(pos) in occupied:raise AssertionError('The v2 ear would overwrite a v1 member')
        cells.append({'xyz':pos,'state':state,'role':'platform_intercolumn_recessed_upper_ear_v2',
                      'participants':['platform_intercolumn_recessed_upper_ear_v2','side_contact_to_existing_full_heel'],
                      'side_support_xyz':support})
    return sorted(cells,key=lambda c:tuple(c['xyz']))


def articulated_host_requirements(origin,normal=(0,1),kind='column',height=3,role='eave',tier=None):
    req=deepcopy(v1.articulated_host_requirements(origin,normal,kind,height,role,tier))
    if (role,kind,height)!=('platform','intercolumn',3):return req
    positions,heel,_=_ear_plan(normal)
    additions=[[origin[i]+p[i] for i in range(3)] for p in positions]
    emitted={tuple(c['xyz']) for c in articulated_bracket_cells(origin,normal,kind,height,role,tier)}
    req['protected_front_air']=[p for p in req['protected_front_air'] if tuple(p) not in emitted]
    req['v2_recessed_ears']={'xyz':additions,'side_support_xyz':[origin[i]+heel[i] for i in range(3)],
        'thickness_blocks':3/16,'reason':'One small upper crossarm breaks the straight narrow tooth while retaining one whole frontage gap between groups at spacing4.',
        'root_and_upper_unchanged':True,'no_new_required_external_host':True,
        'diagonal_limit':'Hand-authored cardinal-face attachments, with a sqrt(2)-block setback from the diagonal nose; no exact 45-degree trapdoor rotation is claimed.'}
    return req


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--normal',nargs=2,type=int,default=[0,1]);p.add_argument('--origin',nargs=3,type=int,default=[0,0,0]);p.add_argument('--tier',choices=['lower','upper'],default='lower');a=p.parse_args()
    print(json.dumps({'cells':articulated_bracket_cells(a.origin,a.normal,'intercolumn',3,'platform',a.tier),'host_requirements':articulated_host_requirements(a.origin,a.normal,'intercolumn',3,'platform',a.tier)},ensure_ascii=False,indent=2))
