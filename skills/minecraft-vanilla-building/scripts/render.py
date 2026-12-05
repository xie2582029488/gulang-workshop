import bpy,sys,math
from pathlib import Path
from mathutils import Vector
import numpy as np
import argparse
cli=argparse.ArgumentParser()
cli.add_argument('cache',type=Path);cli.add_argument('output',type=Path)
cli.add_argument('--sun',nargs=2,type=float,default=[45,45],metavar=('AZ','EL'))
cli.add_argument('--view',nargs=2,type=float,default=[10,12],metavar=('AZ','EL'))
cli.add_argument('--size',nargs=2,type=int,default=[1280,900])
args=cli.parse_args(sys.argv[sys.argv.index('--')+1:])
if args.output.exists():raise FileExistsError(args.output)
tmp=args.cache;out=args.output.parent
data=np.load(tmp/'mesh.npz');v=data['v'];uv=data['uv'];mi=data['m'];names=data['names']
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh=bpy.data.meshes.new('原版可见表面'); n=len(v);mesh.vertices.add(4*n);mesh.vertices.foreach_set('co',v.ravel());mesh.loops.add(4*n);mesh.loops.foreach_set('vertex_index',np.arange(4*n,dtype='i'));mesh.polygons.add(n);mesh.polygons.foreach_set('loop_start',np.arange(0,4*n,4,dtype='i'))
mesh.update(calc_edges=True);uvlayer=mesh.uv_layers.new();uvlayer.data.foreach_set('uv',uv.ravel())
ob=bpy.data.objects.new('丹枫',mesh);bpy.context.collection.objects.link(ob)
for nm in names:
    name=str(nm); mat=bpy.data.materials.new(name);mat.use_nodes=True; nodes=mat.node_tree.nodes;shader=nodes.get('Principled BSDF');shader.inputs['Roughness'].default_value=.9;shader.inputs['Specular IOR Level'].default_value=.17
    tex=nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(tmp/(name+'.png')));tex.interpolation='Closest';mat.node_tree.links.new(tex.outputs['Color'],shader.inputs['Base Color'])
    if tex.image.channels==4:mat.node_tree.links.new(tex.outputs['Alpha'],shader.inputs['Alpha'])
    ob.data.materials.append(mat)
mesh.polygons.foreach_set('material_index',mi)
bpy.ops.mesh.primitive_plane_add(size=4000,location=(0,0,-.03));ground=bpy.context.object;mat=bpy.data.materials.new('中性展台');mat.diffuse_color=(.29,.31,.27,1);ground.data.materials.append(mat)
sc=bpy.context.scene;sc.world=bpy.data.worlds.new('天光');sc.world.use_nodes=True;bg=sc.world.node_tree.nodes.get('Background');bg.inputs[0].default_value=(.71,.80,.94,1);bg.inputs[1].default_value=.39
sun=bpy.data.lights.new('右上前方日光','SUN');sun.energy=4.0;sun.color=(1.,.87,.72);sun.angle=math.radians(7);o=bpy.data.objects.new('日光',sun);sc.collection.objects.link(o);a,e=map(math.radians,args.sun)
o.rotation_euler=Vector((-math.sin(a)*math.cos(e), math.cos(a)*math.cos(e),-math.sin(e))).to_track_quat('-Z','Y').to_euler()
sc.render.engine='CYCLES';sc.cycles.samples=12;sc.cycles.max_bounces=4;sc.cycles.transparent_max_bounces=12;sc.cycles.use_denoising=True
sc.view_settings.view_transform='AgX';sc.view_settings.exposure=.08
cam=bpy.data.cameras.new('展览相机');co=bpy.data.objects.new('展览相机',cam);sc.collection.objects.link(co);sc.camera=co;cam.type='ORTHO';cam.clip_end=2000
def shot(name,az,el,width,size,target):
    a=math.radians(az);e=math.radians(el);direction=Vector((math.sin(a)*math.cos(e),-math.cos(a)*math.cos(e),math.sin(e)))
    target=Vector(target);co.location=target+direction*max(250,width*2);co.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler();cam.ortho_scale=width;cam.clip_end=max(2000,width*5)
    sc.render.resolution_x,sc.render.resolution_y=size;sc.render.resolution_percentage=100;sc.render.filepath=str(args.output.resolve());bpy.ops.render.render(write_still=True)

points=v.reshape(-1,3); az,el=map(math.radians,args.view)
right=np.array([math.cos(az),math.sin(az),0]);up=np.array([-math.sin(az)*math.sin(el),math.cos(az)*math.sin(el),math.cos(el)])
fwd=np.cross(right,up);basis=np.stack([right,up,fwd],axis=1)
proj=points@basis;lo,hi=proj.min(0),proj.max(0)
target=basis@((lo+hi)/2);aspect=args.size[0]/args.size[1]
width=max((hi-lo)[0],(hi-lo)[1]*aspect)*1.12
shot('preview',*args.view,width,args.size,target)
