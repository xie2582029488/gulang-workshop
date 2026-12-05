"""Selected static free-format Cube surfaces: single-layer cards or exact Mesh consolidation.
Explicit UUID list required. Creates new files; never operates on a live editor or source file.
"""
import argparse,copy,json,uuid,hashlib
from pathlib import Path
import numpy as np
from cube_math import obb,face_frame
from model_audit import audit,load

def validate_selection(m,ids):
    if m.get('meta',{}).get('model_format')!='free' or m.get('animations'):raise ValueError('Static free models only')
    if not isinstance(ids,list) or not ids or any(not isinstance(k,str) for k in ids) or len(set(ids))!=len(ids):raise ValueError('Selection must be a nonempty list of distinct UUID strings')
    result=audit(m)
    if not result['valid']:raise ValueError(result['errors'])
    def scan(nodes):
        for g in nodes:
            if isinstance(g,dict):
                if any(g.get('rotation',[0,0,0])) or g.get('visibility',True) is False or g.get('export',True) is False:raise ValueError('Transformed/hidden/non-export groups unsupported')
                scan(g.get('children',[]))
    scan(m.get('outliner',[]));scan(m.get('groups',[]))
    by={e['uuid']:e for e in m['elements']}
    if any(k not in by for k in ids):raise ValueError('Selection UUID absent from snapshot; resolve user edits first')
    selected=[by[k] for k in ids]
    for e in selected:
        if e.get('type','cube')!='cube':raise ValueError('Select Cube objects only')
        if e.get('inflate',0) or e.get('rescale') or e.get('visibility',True) is False or e.get('export',True) is False:raise ValueError('Inflated/rescaled/hidden/non-export Cube unsupported')
        if any(f.get('rotation',0) for f in e.get('faces',{}).values()):raise ValueError('UV rotation unsupported; preserve model and adapt explicitly')
    return selected

def single_layer(m,ids,max_thickness,keep_face=None):
    if max_thickness<0:raise ValueError('Thickness limit must be nonnegative')
    selected=validate_selection(m,ids);before=copy.deepcopy(m);pairs=[('west','east'),('down','up'),('north','south')]
    for e in selected:
        size=np.array(e['to'])-np.array(e['from']);axis=int(size.argmin());pair=pairs[axis]
        if size[axis]>max_thickness or sum(size<=max_thickness)>1:raise ValueError('Not a single thin sheet: '+e.get('name',''))
        enabled={k for k,f in e['faces'].items() if f.get('texture') is not None}
        chosen=keep_face or pair[1]
        if chosen not in pair or chosen not in enabled or not enabled<=set(pair):raise ValueError('Unexpected enabled faces or keep-face: '+e.get('name',''))
        c=(e['from'][axis]+e['to'][axis])/2;e['from'][axis]=e['to'][axis]=c
        for k in pair:
            if k!=chosen:e['faces'][k]['texture']=None
    _preserved(before,m,set(ids));return {'changed_cubes':len(selected),'material_side_requirement':'double','thickness':0}

def consolidate(m,ids,name):
    selected=validate_selection(m,ids)
    if len(selected)<2:raise ValueError('Consolidation needs at least two Cube objects')
    if any(e.get('shade',True) is False for e in selected):raise ValueError('Unshaded Cube rendering cannot be preserved by this helper')
    before=copy.deepcopy(m);mesh={'name':name,'uuid':str(uuid.uuid4()),'type':'mesh','origin':[0,0,0],'rotation':[0,0,0],'vertices':{},'faces':{}}
    for e in selected:
        c,h,R=obb(e)
        for side,f in e['faces'].items():
            if f.get('texture') is None:continue
            a,u,v=face_frame(side,h);points=np.array([a,a+u,a+u+v,a+v])@R.T+c
            keys=[str(len(mesh['vertices'])+i) for i in range(4)]
            for k,p in zip(keys,points):mesh['vertices'][k]=p.tolist()
            x0,y0,x1,y1=f['uv'];uv={k:p for k,p in zip(keys,[[x0,y0],[x1,y0],[x1,y1],[x0,y1]])}
            mesh['faces'][str(len(mesh['faces']))]={'vertices':[keys[i] for i in [0,3,2,1]],'uv':uv,'texture':f['texture']}
    if not mesh['faces']:raise ValueError('No enabled surfaces to consolidate')
    removed=set(ids)
    def prune(nodes):
        out=[]
        for node in nodes:
            if isinstance(node,str):
                if node not in removed:out.append(node)
            else:node['children']=prune(node.get('children',[]));out.append(node)
        return out
    m['outliner']=prune(m['outliner']);m['outliner'].append(mesh['uuid']);m['elements']=[e for e in m['elements'] if e['uuid'] not in removed]+[mesh]
    _preserved(before,m,removed);return {'consolidated_cubes':len(selected),'new_mesh_uuid':mesh['uuid'],'surface_positions_and_uv_preserved':True,'triangle_reduction':0}

def _preserved(before,after,target):
    old={e['uuid']:e for e in before['elements'] if e['uuid'] not in target};new={e['uuid']:e for e in after['elements']}
    assert all(new.get(k)==e for k,e in old.items()),'Untargeted element changed'
    assert before.get('textures')==after.get('textures'),'Textures changed'

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    for op in ['single-layer','consolidate']:
        q=s.add_parser(op);q.add_argument('input');q.add_argument('output');q.add_argument('--elements',required=True,help='JSON list of snapshot Cube UUIDs')
        if op=='single-layer':q.add_argument('--material-side',choices=['double'],required=True,help='Use only after verifying native/export renderer side');q.add_argument('--max-thickness',type=float,required=True);q.add_argument('--keep-face',choices=['north','south','east','west','up','down'])
        else:q.add_argument('--name',required=True)
    a=p.parse_args();src=Path(a.input).resolve();out=Path(a.output).resolve();report=out.with_suffix('.report.json')
    if src==out or out.exists() or report.exists():raise FileExistsError('Choose a new output and report path')
    m=load(src);ids=load(a.elements);before=audit(m)
    change=single_layer(m,ids,a.max_thickness,a.keep_face) if a.command=='single-layer' else consolidate(m,ids,a.name)
    after=audit(m)
    if not after['valid']:raise ValueError(after['errors'])
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(m,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    report.write_text(json.dumps({'input_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'selection':ids,'change':change,'before':before,'after':after,'visual_review_required':True},ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'output':str(out),'change':change,'cubes':after['cubes'],'meshes':after['meshes'],'triangles':after['total_triangles']},ensure_ascii=False))
if __name__=='__main__':main()
