"""Blender-only, explicit-region simplification for static Blockbench meshes.
blender -b --python simplify_mesh_regions.py -- input.bbmodel new.bbmodel --targets budgets.json --protect Face
budgets.json: {"Cloak": 470, "Robe": 144}. Budgets are TRIANGLES, not polygons.
"""
import argparse,copy,json,math,sys
from pathlib import Path
import bpy,bmesh

def triangles(e):
    return sum(len(f['vertices'])-2 for f in e['faces'].values())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input');parser.add_argument('output');parser.add_argument('--targets',required=True)
    parser.add_argument('--protect',action='append',default=[])
    parser.add_argument('--join-angle',type=float,default=12)
    parser.add_argument('--boundary-tolerance',type=float,default=1e-5)
    a=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    src=Path(a.input).resolve();out=Path(a.output).resolve();log=out.with_suffix('.report.json')
    if out.exists() or log.exists() or src==out:raise ValueError('Choose new output and report paths')
    m=json.loads(src.read_text('utf8'));before=copy.deepcopy(m)
    if m.get('animations'):raise ValueError('Static models only')
    targets=json.loads(Path(a.targets).read_text('utf8'))
    if not isinstance(targets,dict) or not targets:raise ValueError('Specify named mesh budgets')
    if set(targets)&set(a.protect):raise ValueError('Protected names cannot be reduction targets')
    for name,budget in targets.items():
        found=[e for e in m['elements'] if e.get('name')==name]
        if len(found)!=1 or found[0].get('type')!='mesh':raise ValueError('Target must identify one Mesh: '+name)
        if not isinstance(budget,int) or budget<4:raise ValueError('Triangle budget must be an integer >=4')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    reports=[]
    for e in m['elements']:
        if e.get('name') not in targets:continue
        oldfaces=list(e['faces'].values());texture_ids={f.get('texture') for f in oldfaces}
        if len(texture_ids)!=1 or None in texture_ids:raise ValueError('Split multi-material/untextured regions first: '+e['name'])
        vertex_keys=list(e['vertices']);lookup={k:i for i,k in enumerate(vertex_keys)}
        mesh=bpy.data.meshes.new(e['name']);mesh.from_pydata([e['vertices'][k] for k in vertex_keys],[],[[lookup[k] for k in f['vertices']] for f in oldfaces]);mesh.update()
        uv=mesh.uv_layers.new(name='SourceUV')
        for face,poly in zip(oldfaces,mesh.polygons):
            for key,li in zip(face['vertices'],poly.loop_indices):uv.data[li].uv=face['uv'][key]
        obj=bpy.data.objects.new(e['name'],mesh);bpy.context.collection.objects.link(obj);bpy.context.view_layer.objects.active=obj;obj.select_set(True)
        bm=bmesh.new();bm.from_mesh(mesh)
        boundary_edges=[(list(edge.verts[0].co),list(edge.verts[1].co)) for edge in bm.edges if edge.is_boundary]
        boundary=sorted({v.index for edge in bm.edges if edge.is_boundary for v in edge.verts})
        boundary_points=[list(mesh.vertices[i].co) for i in boundary];bm.free()
        if boundary:
            group=obj.vertex_groups.new(name='PreserveOpenBoundary');group.add(boundary,1,'REPLACE')
        start=triangles(e)
        if start>targets[e['name']]:
            mod=obj.modifiers.new('RegionBudget','DECIMATE');mod.ratio=targets[e['name']]/start
            if boundary:mod.vertex_group=group.name;mod.vertex_group_factor=1000;mod.invert_vertex_group=True
            bpy.ops.object.modifier_apply(modifier=mod.name)
        mesh=obj.data;bm=bmesh.new();bm.from_mesh(mesh)
        large=[f for f in bm.faces if len(f.verts)>4]
        if large:bmesh.ops.triangulate(bm,faces=large,quad_method='BEAUTY',ngon_method='BEAUTY')
        bmesh.ops.join_triangles(bm,faces=list(bm.faces),angle_face_threshold=math.radians(a.join_angle),angle_shape_threshold=math.radians(45),cmp_uvs=True)
        bm.to_mesh(mesh);bm.free();mesh.update();layer=mesh.uv_layers.active
        remaining=[list(v.co) for v in mesh.vertices]
        error=max((min(sum((x-y)**2 for x,y in zip(p,q)) for q in remaining)**.5 for p in boundary_points),default=0)
        if error>a.boundary_tolerance:raise ValueError(f'Boundary moved in {e["name"]}: {error}')
        def key(p):return tuple(round(float(x),5) for x in p)
        edge_keys={tuple(sorted((key(mesh.vertices[x].co),key(mesh.vertices[y].co)))) for edge in mesh.edges for x,y in [edge.vertices]}
        missing=sum(tuple(sorted((key(x),key(y)))) not in edge_keys for x,y in boundary_edges)
        if missing:raise ValueError(f'Boundary edges changed in {e["name"]}: {missing}')
        e['vertices']={str(i):[round(float(x),6) for x in v.co] for i,v in enumerate(mesh.vertices)};e['faces']={}
        for i,poly in enumerate(mesh.polygons):
            ids=[str(k) for k in poly.vertices]
            e['faces'][str(i)]={'vertices':ids,'uv':{k:[round(float(x),5) for x in layer.data[li].uv] for k,li in zip(ids,poly.loop_indices)},'texture':oldfaces[0]['texture']}
        reports.append({'name':e['name'],'input_triangles':start,'target_triangles':targets[e['name']],'output_triangles':triangles(e),'output_polygons':len(e['faces']),'boundary_max_error':error,'missing_boundary_edges':missing})
        obj.select_set(False)
    for old,new in zip(before['elements'],m['elements']):
        if old.get('name') not in targets:assert old==new,'Untargeted element changed'
    assert before['textures']==m['textures'] and before['outliner']==m['outliner']
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(m,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    log.write_text(json.dumps({'regions':reports,'protected_names':a.protect,'visual_review_required':True},ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(reports,ensure_ascii=False))

if __name__=='__main__':main()
