"""Minecraft 1.20.1, face/state-aware local material catalogue.

Independent implementation. Imports perform no file reads. Texture statistics
describe raw pixels, NOT rendered color, physical roughness or aesthetic quality.
Runtime queries use the self-contained SQLite catalogue, not the asset folder.
"""
from __future__ import annotations
import argparse,hashlib,io,json,math,os,re,sqlite3,tempfile
from functools import lru_cache
from contextlib import contextmanager
from pathlib import Path
import numpy as np
from PIL import Image

SCHEMA='block-palette/1'; QUERY_SCHEMA='block-palette-query/1'; ALGORITHM='alpha-oklab-distribution-v1'
SKILL_ROOT = Path(__file__).resolve().parents[1]
PALETTE_DIR = SKILL_ROOT / 'assets' / 'block-palette'
DEFAULT_DB = str(PALETTE_DIR / 'vanilla-1.20.1.sqlite3')
DEFAULT_REGISTRY = str(SKILL_ROOT / 'references' / 'art-study-20261112' / 'l01' / 'registry-1.20.1.json')
NORMALS={'east':(1,0,0),'west':(-1,0,0),'up':(0,1,0),'down':(0,-1,0),'south':(0,0,1),'north':(0,0,-1)}
WOOD=('oak','spruce','birch','jungle','acacia','dark_oak','mangrove','cherry','bamboo','crimson','warped')
def _json(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def _digest(v):return hashlib.sha256(_json(v).encode()).hexdigest()
def _path(db_path=None):return Path(db_path or os.environ.get('MC_BLOCK_PALETTE_DB',DEFAULT_DB)).resolve()
def _resource(s):
 s=s if ':' in s else 'minecraft:'+s
 if not re.fullmatch(r'minecraft:[a-z0-9_./-]+',s) or any(x in ('','..','.') for x in s.split(':',1)[1].split('/')):raise ValueError('Unsafe or unsupported resource: '+s)
 return s
def _state(block_id,allowed,defaults,overrides=None):
 result=dict(defaults)
 for k,v in (overrides or {}).items():
  v=str(v).lower() if isinstance(v,bool) else str(v)
  if k not in allowed or v not in allowed[k]:raise ValueError(f'Illegal 1.20.1 state: {block_id}[{k}={v}]')
  result[k]=v
 if set(result)!=set(allowed) or any(result[k] not in allowed[k] for k in result):raise ValueError('Registry default is not complete/legal: '+block_id)
 return dict(sorted(result.items()))
def _state_text(block_id,properties):return block_id+('['+','.join(f'{k}={v}' for k,v in sorted(properties.items()))+']' if properties else '')
def _parse_id(text):
 if not isinstance(text,str) or len(text)>2000:raise ValueError('Expected bounded block ID/state text')
 m=re.fullmatch(r'((?:minecraft:)?[a-z0-9_]+)(?:\[([^\]]*)\])?',text.strip())
 if not m:raise ValueError('Invalid block ID/state syntax')
 props={}
 for item in (m.group(2) or '').split(','):
  if not item:continue
  kv=item.split('=')
  if len(kv)!=2 or kv[0] in props:raise ValueError('Malformed or duplicate property')
  props[kv[0]]=kv[1]
 return 'minecraft:'+m.group(1).removeprefix('minecraft:'),props
def _family_shape(short,allowed):
 if short=='bamboo':return 'bamboo_plant','other'
 shape='full';base=short
 for suffix,tag in [('_fence_gate','fence_gate'),('_trapdoor','trapdoor'),('_stairs','stairs'),('_slab','slab'),('_wall','wall'),('_fence','fence'),('_door','door'),('_pane','pane'),('_button','button'),('_pressure_plate','pressure_plate'),('_carpet','carpet')]:
  if short.endswith(suffix):base=short[:-len(suffix)];shape=tag;break
 if short.endswith(('_log','_wood','_stem','_hyphae')):shape='log'
 elif 'axis' in allowed:shape='pillar'
 if any(t in short for t in ('wall_sign','hanging_sign','wall_banner')) or short.endswith(('_sign','_banner')):shape='special'
 if short in ('air','cave_air','void_air','water','lava','light','barrier','structure_void'):shape='special'
 wood_shapes={'planks','log','wood','stem','hyphae','block','stairs','slab','fence','fence_gate','trapdoor','door','button','pressure_plate','sign','wall_sign','hanging_sign','wall_hanging_sign'}
 # A species is not a material: leaves/roots/saplings do not join its wood set.
 # Bamboo mosaic keeps its own full/stair/slab family and texture identity.
 for wood in sorted(WOOD,key=len,reverse=True):
  plain=short.removeprefix('stripped_')
  if plain.startswith(wood+'_') and plain[len(wood)+1:] in wood_shapes:return wood,shape
 # These aliases map existing IDs; members are never invented from the family.
 aliases={'brick':'bricks','stone_brick':'stone_bricks','mossy_stone_brick':'mossy_stone_bricks','nether_brick':'nether_bricks','red_nether_brick':'red_nether_bricks','end_stone_brick':'end_stone_bricks','prismarine_brick':'prismarine_bricks','deepslate_brick':'deepslate_bricks','deepslate_tile':'deepslate_tiles','polished_blackstone_brick':'polished_blackstone_bricks','mud_brick':'mud_bricks','quartz':'quartz_block','smooth_quartz':'smooth_quartz'}
 base=aliases.get(base,base)
 return base,shape
def _oklab(rgb):
 c=np.asarray(rgb,dtype=float)/255;c=np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
 lms=c@np.array([[.4122214708,.5363325363,.0514459929],[.2119034982,.6806995451,.1073969566],[.0883024619,.2817188376,.6299787005]]).T
 return np.cbrt(lms)@np.array([[.2104542553,.793617785,-.0040720468],[1.9779984951,-2.428592205,.4505937099],[.0259040371,.7827717662,-.808675766]]).T
def _hex(rgb):return '#'+''.join(f'{int(v):02x}' for v in rgb)
def _color(text):
 if not isinstance(text,str) or not re.fullmatch(r'#?[0-9a-fA-F]{6}',text):raise ValueError('Color must be six-digit sRGB HEX')
 s=text.lstrip('#');return np.array([int(s[i:i+2],16) for i in (0,2,4)],float)
def _distribution(rgb,weights):
 if not len(rgb) or float(np.sum(weights))<=0:return dict(clusters=[],dominant_color=None,texture_variation_oklab=None)
 unique,inverse=np.unique(rgb.astype(np.uint8),axis=0,return_inverse=True);w=np.bincount(inverse,weights=weights,minlength=len(unique));labs=_oklab(unique);w=w/w.sum()
 # Deterministic weighted farthest-point seeds, then bounded weighted Lloyd steps.
 k=min(4,len(unique));centers=[labs[int(np.argmax(w))]]
 for _ in range(1,k):
  distances=np.min(np.sum((labs[:,None,:]-np.array(centers)[None,:,:])**2,axis=2),axis=1)
  centers.append(labs[int(np.argmax(distances*w))])
 centers=np.array(centers)
 for _ in range(10):
  labels=np.argmin(np.sum((labs[:,None,:]-centers[None,:,:])**2,axis=2),axis=1);new=centers.copy()
  for j in range(k):
   mask=labels==j
   if mask.any():new[j]=np.average(labs[mask],axis=0,weights=w[mask])
  if np.max(np.abs(new-centers))<1e-7:break
  centers=new
 clusters=[]
 for j in range(k):
  mask=labels==j;mass=float(w[mask].sum())
  if not mass:continue
  inds=np.flatnonzero(mask);rep=inds[int(np.argmin(np.sum((labs[inds]-centers[j])**2,axis=1)))]
  clusters.append(dict(weight=mass,oklab=centers[j].tolist(),representative_rgb=unique[rep].tolist(),representative_hex=_hex(unique[rep])))
 clusters.sort(key=lambda c:(-c['weight'],c['representative_hex']))
 mean=np.average(labs,axis=0,weights=w);spread=float(np.sqrt(np.sum(w*np.sum((labs-mean)**2,axis=1))))
 return dict(clusters=clusters,dominant_color=clusters[0]['representative_hex'],dominant_rgb=clusters[0]['representative_rgb'],texture_variation_oklab=spread,oklab_centroid_diagnostic=mean.tolist(),color_interpretation='Alpha-weighted raw texture distribution; representative is an actual sampled pixel, not rendered or mean block color.')
def _texture_stats(png,mcmeta,uv=(0,0,16,16)):
 rgba=np.array(Image.open(io.BytesIO(png)).convert('RGBA'));height,width=rgba.shape[:2];animation=(mcmeta or {}).get('animation');animated=animation is not None;frames=[];flags=[]
 if animated:
  fw=int(animation.get('width',min(width,height)));fh=int(animation.get('height',min(width,height)));fw=max(1,fw);fh=max(1,fh);nx=width//fw;ny=height//fh
  listing=animation.get('frames',list(range(nx*ny)));default_time=max(1,int(animation.get('frametime',1)))
  for item in listing:
   index=int(item['index'] if isinstance(item,dict) else item);duration=max(1,int(item.get('time',default_time))) if isinstance(item,dict) else default_time
   if 0<=index<nx*ny:frames.append((rgba[(index//nx)*fh:(index//nx+1)*fh,(index%nx)*fw:(index%nx+1)*fw],duration))
  flags.append('animated_texture')
 else:frames=[(rgba,1)];fw=width;fh=height
 if not frames:frames=[(rgba,1)];flags.append('invalid_animation_fallback_whole_image')
 u0,v0,u1,v1=map(float,uv);u0,u1=sorted((u0,u1));v0,v1=sorted((v0,v1))
 if min(u0,v0)<0 or max(u1,v1)>16:flags.append('uv_outside_unit_tile_clamped')
 u0,u1=np.clip([u0,u1],0,16);v0,v1=np.clip([v0,v1],0,16);pixels=[];weights=[];coverage=[];rough_num=rough_den=0.;alpha_num=partial=transparent=total=0.
 for frame,duration in frames:
  h,w=frame.shape[:2];xs=np.arange(w);ys=np.arange(h);wx=np.maximum(0,np.minimum(xs+1,u1*w/16)-np.maximum(xs,u0*w/16));wy=np.maximum(0,np.minimum(ys+1,v1*h/16)-np.maximum(ys,v0*h/16));area=wy[:,None]*wx[None,:]*duration;alpha=frame[:,:,3]/255;weight=area*alpha
  mask=weight>0;pixels.append(frame[:,:,:3][mask]);weights.append(weight[mask]);alpha_num+=float(weight.sum());total+=float(area.sum());transparent+=float(area[alpha<1].sum());partial+=float(area[(alpha>0)&(alpha<1)].sum())
  rgb=frame[:,:,:3]/255;linear=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4);lum=linear@np.array([.2126,.7152,.0722])
  for axis in (0,1):
   if frame.shape[axis]<2:continue
   delta=np.abs(np.diff(lum,axis=axis));wgt=np.minimum(np.take(weight,range(weight.shape[axis]-1),axis=axis),np.take(weight,range(1,weight.shape[axis]),axis=axis));rough_num+=float((delta*wgt).sum());rough_den+=float(wgt.sum())
 result=_distribution(np.concatenate(pixels) if pixels else np.zeros((0,3)),np.concatenate(weights) if weights else np.zeros(0))
 result.update(width=width,height=height,animation_frame_size=[fw,fh],animated=animated,animation_frame_samples=len(frames),interpolated_animation=bool((animation or {}).get('interpolate',False)),sampled_uv=list(uv),mean_alpha=alpha_num/total if total else 0,has_transparent_pixels=transparent>0,transparent_pixel_fraction=transparent/total if total else 0,partial_alpha_fraction=partial/total if total else 0,roughness_luminance=rough_num/rough_den if rough_den else 0,roughness_interpretation='Adjacent-pixel linear luminance variation, not physical surface roughness.',flags=flags)
 return result
def _matches(condition,props):
 if not condition:return True
 if 'OR' in condition:return any(_matches(x,props) for x in condition['OR'])
 if 'AND' in condition:return all(_matches(x,props) for x in condition['AND'])
 return all(props.get(k) in str(v).split('|') for k,v in condition.items())
def _selected(blockstate,props):
 selected=[]
 if 'variants' in blockstate:
  for key,value in blockstate['variants'].items():
   condition=dict(x.split('=',1) for x in key.split(',') if x)
   if _matches(condition,props):selected.append((condition,value))
 elif 'multipart' in blockstate:
  for part in blockstate['multipart']:
   condition=part.get('when',{})
   if _matches(condition,props):selected.append((condition,part['apply']))
 result=[]
 for condition,value in selected:
  options=value if isinstance(value,list) else [value];total=sum(v.get('weight',1) for v in options)
  for option in options:result.append((condition,option,float(option.get('weight',1)/total)))
 return result
def _rotation(axis,angle):
 t=math.radians(angle);c,s=math.cos(t),math.sin(t)
 return np.array({'x':[[1,0,0],[0,c,-s],[0,s,c]],'y':[[c,0,s],[0,1,0],[-s,0,c]],'z':[[c,-s,0],[s,c,0],[0,0,1]]}[axis])
def _default_uv(face,lo,hi):
 x,y,z=lo;X,Y,Z=hi
 return {'down':[x,16-Z,X,16-z],'up':[x,z,X,Z],'north':[16-X,16-Y,16-x,16-y],'south':[x,16-Y,X,16-y],'west':[z,16-Y,Z,16-y],'east':[16-Z,16-Y,16-z,16-y]}[face]
def _resolve_texture(ref,textures):
 seen=[]
 while ref.startswith('#'):
  key=ref[1:]
  if key in seen or key not in textures:return None,seen+[key]
  seen.append(key);ref=textures[key]
 return _resource(ref),seen

class _Catalog:
 def __init__(self,connection):
  self.connection=connection;self.models={};self.textures={};self.stats={}
 def model(self,model_id):
  model_id=_resource(model_id)
  if model_id not in self.models:
   row=self.connection.execute('SELECT data FROM models WHERE model_id=?',(model_id,)).fetchone();self.models[model_id]=json.loads(row[0]) if row else {'flags':['missing_model'],'elements':[],'textures':{}}
  return self.models[model_id]
 def texture(self,texture_id,uv):
  key=(texture_id,tuple(round(float(x),6) for x in uv))
  if key in self.stats:return self.stats[key]
  if texture_id not in self.textures:
   row=self.connection.execute('SELECT png,animation FROM textures WHERE texture_id=?',(texture_id,)).fetchone()
   self.textures[texture_id]=(row[0],json.loads(row[1])) if row else None
  data=self.textures[texture_id]
  result=_texture_stats(data[0],data[1],uv) if data else {'clusters':[],'dominant_color':None,'flags':['missing_texture']}
  self.stats[key]=result;return result
 def views(self,blockstate,props):
  views=[];flags=set()
  for condition,option,weight in _selected(blockstate,props):
   model_id=_resource(option['model']);model=self.model(model_id);flags.update(model.get('flags',[]));rotation=_rotation('y',-option.get('y',0))@_rotation('x',-option.get('x',0))
   if not model.get('elements'):flags.add('special_or_empty_model')
   for element_index,element in enumerate(model.get('elements',[])):
    er=element.get('rotation');local_rotation=_rotation(er['axis'],er['angle']) if er else np.eye(3)
    if er:flags.add('rotated_model_element')
    dims=np.array(element['to'])-np.array(element['from'])
    for face,face_data in element.get('faces',{}).items():
     normal=rotation@local_rotation@np.array(NORMALS[face]);world=next((name for name,n in NORMALS.items() if np.allclose(normal,n,atol=1e-6)),'angled');texture,aliases=_resolve_texture(face_data['texture'],model.get('textures',{}));uv=face_data.get('uv',_default_uv(face,element['from'],element['to']));axis=int(np.argmax(np.abs(NORMALS[face])));area=float(np.prod(np.delete(dims,axis))/256)
     stats=self.texture(texture,uv) if texture else {'clusters':[],'dominant_color':None,'flags':['unresolved_texture_alias']};tint=face_data.get('tintindex')
     if tint is not None:flags.add('tinted_model_face')
     if stats.get('has_transparent_pixels'):flags.add('transparent_texture_pixels')
     if stats.get('animated'):flags.add('animated_texture')
     views.append(dict(world_face=world,world_normal=normal.tolist(),model_face=face,texture_ref=face_data['texture'],texture_id=texture,texture_alias_chain=aliases,texture_path='assets/minecraft/textures/'+texture.split(':',1)[1]+'.png' if texture else None,model_id=model_id,model_inheritance=model.get('inheritance',[]),model_condition=condition,model_rotation={'x':option.get('x',0),'y':option.get('y',0),'uvlock':option.get('uvlock',False)},model_weight=weight,element_index=element_index,element_from=element['from'],element_to=element['to'],element_rotation=er,face_uv=uv,face_uv_rotation=face_data.get('rotation',0),face_area=area,tintindex=tint,cullface=face_data.get('cullface'),statistics=stats))
  # Coplanar overlay faces cannot be treated as a precomposited opaque material.
  geometry_keys=[(v['model_id'],v['world_face'],tuple(v['element_from']),tuple(v['element_to'])) for v in views]
  if len(set(geometry_keys))<len(geometry_keys):flags.add('overlapping_or_weighted_model_faces')
  return views,sorted(flags)

def _full_cube_evidence(blockstate,props,catalog):
 """Conservative exact box union, not face area or ID spelling.

 Every weighted alternative must itself fill the cube. Composite multipart
 shapes which are not individually full are conservatively 'other'; this
 avoids falsely unioning mutually exclusive weighted alternatives.
 """
 alternatives=_selected(blockstate,props)
 if not alternatives:return False,'empty_or_special_model'
 for _,option,_ in alternatives:
  model=catalog.model(option['model']);occupied=np.zeros((16,16,16),bool)
  if not model.get('elements'):return False,'empty_or_special_model'
  if option.get('x',0)%90 or option.get('y',0)%90:return False,'unsupported_model_rotation'
  rotation=_rotation('y',-option.get('y',0))@_rotation('x',-option.get('x',0))
  for element in model['elements']:
   if element.get('rotation'):return False,'rotated_element_not_certified_full'
   import itertools
   vertices=np.array(list(itertools.product(*zip(element['from'],element['to']))),float)
   vertices=(vertices-8)@rotation.T+8;low=vertices.min(0);high=vertices.max(0)
   if not(np.allclose(low,np.rint(low)) and np.allclose(high,np.rint(high))):return False,'non_integer_model_bounds_not_certified_full'
   low=np.rint(low).astype(int);high=np.rint(high).astype(int)
   if np.any(low<0) or np.any(high>16):return False,'outside_unit_cube'
   occupied[low[0]:high[0],low[1]:high[1],low[2]:high[2]]=True
  if not occupied.all():return False,'model_box_union_not_full'
 return True,'all_weighted_model_alternatives_fill_unit_cube'

def build(*,assets_root=None,registry_path=None,db_path=None):
 source = assets_root or os.environ.get('MC_BLOCK_PALETTE_ASSETS')
 if not source:
  raise ValueError('To build a catalogue, supply extracted Minecraft 1.20.1 assets with --assets-root or MC_BLOCK_PALETTE_ASSETS.')
 assets = Path(source).resolve()
 for folder, pattern in [('blockstates', '*.json'), ('models', '*.json'), ('textures', '*.png')]:
  if next((assets / folder).rglob(pattern), None) is None:
   raise ValueError(f'No {pattern} files under {assets / folder}')
 registry_file = Path(registry_path or os.environ.get('MC_BLOCK_PALETTE_REGISTRY', DEFAULT_REGISTRY)).resolve()
 registry = json.loads(registry_file.read_text('utf-8-sig'))
 destination = _path(db_path)
 destination.parent.mkdir(parents=True, exist_ok=True)
 if len(registry)!=1003 or 'smooth_stone_stairs' in registry or 'pale_oak_planks' in registry:raise ValueError('Registry is not the expected vanilla 1.20.1 catalogue')
 source_files=sorted([p for folder in ('blockstates','models','textures') for p in (assets/folder).rglob('*') if p.is_file() and p.suffix in ('.json','.png','.mcmeta')],key=lambda p:p.relative_to(assets).as_posix())
 fingerprints=[(p.relative_to(assets).as_posix(),hashlib.sha256(p.read_bytes()).hexdigest()) for p in source_files];asset_hash=_digest(fingerprints);registry_hash=hashlib.sha256(registry_file.read_bytes()).hexdigest();raw_models={}
 for p in (assets/'models').rglob('*.json'):raw_models['minecraft:'+p.relative_to(assets/'models').with_suffix('').as_posix()]=json.loads(p.read_text('utf8'))
 resolved={}
 def resolve(model_id,stack=()):
  model_id=_resource(model_id)
  if model_id in resolved:return resolved[model_id]
  if model_id in stack:return {'flags':['model_parent_cycle'],'elements':[],'textures':{},'inheritance':list(stack)}
  raw=raw_models.get(model_id)
  if raw is None:return {'flags':['builtin_or_missing_parent'],'elements':[],'textures':{},'inheritance':[model_id]}
  parent=resolve(raw['parent'],stack+(model_id,)) if 'parent' in raw else dict(elements=[],textures={},flags=[],inheritance=[])
  out=dict(textures={**parent.get('textures',{}),**raw.get('textures',{})},elements=raw.get('elements',parent.get('elements',[])),flags=parent.get('flags',[]),inheritance=[model_id]+parent.get('inheritance',[]))
  resolved[model_id]=out;return out
 for model_id in raw_models:resolve(model_id)
 fd,tmp=tempfile.mkstemp(prefix='palette-',suffix='.sqlite3',dir=destination.parent);os.close(fd);conn=sqlite3.connect(tmp)
 try:
  conn.executescript('CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE models(model_id TEXT PRIMARY KEY,data TEXT); CREATE TABLE textures(texture_id TEXT PRIMARY KEY,png BLOB,animation TEXT,statistics TEXT); CREATE TABLE blocks(block_id TEXT PRIMARY KEY,name TEXT,family TEXT,shape TEXT,allowed TEXT,defaults TEXT,blockstate TEXT,views TEXT,flags TEXT,conditions TEXT); CREATE INDEX family_idx ON blocks(family); CREATE INDEX shape_idx ON blocks(shape);')
  conn.executemany('INSERT INTO models VALUES (?,?)',[(k,_json(v)) for k,v in resolved.items()])
  texture_count=0
  for p in sorted((assets/'textures').rglob('*.png')):
   texture_id='minecraft:'+p.relative_to(assets/'textures').with_suffix('').as_posix();blob=p.read_bytes();meta_path=Path(str(p)+'.mcmeta');animation=json.loads(meta_path.read_text('utf8')) if meta_path.exists() else {};stats=_texture_stats(blob,animation)
   conn.execute('INSERT INTO textures VALUES (?,?,?,?)',(texture_id,blob,_json(animation),_json(stats)));texture_count+=1
  catalog=_Catalog(conn);records=[];special=[];missing=[];names={}
  langfile=assets/'lang/en_us.json'
  if langfile.exists():names=json.loads(langfile.read_text('utf8'))
  for short,(allowed,defaults) in sorted(registry.items()):
   block_id='minecraft:'+short;props=_state(block_id,allowed,defaults);path=assets/'blockstates'/f'{short}.json';bs=json.loads(path.read_text('utf8')) if path.exists() else {};fam,shape=_family_shape(short,allowed);views,flags=catalog.views(bs,props)
   if not path.exists():flags.append('missing_blockstate');missing.append(block_id)
   if not views:special.append(block_id)
   if shape=='full':
    full,reason=_full_cube_evidence(bs,props,catalog)
    if not full:shape='other';flags.append(reason)
   name=names.get('block.minecraft.'+short,short.replace('_',' '));conditions={'variants':list(bs.get('variants',{})),'multipart':[part.get('when',{}) for part in bs.get('multipart',[])],'state_coverage':'all allowed properties and raw model conditions retained; default faces materialized; requested legal states resolved on demand'}
   row=(block_id,name,fam,shape,_json(allowed),_json(props),_json(bs),_json(views),_json(sorted(set(flags))),_json(conditions));conn.execute('INSERT INTO blocks VALUES (?,?,?,?,?,?,?,?,?,?)',row);records.append(row)
  content_hash=_digest(records);algorithm_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest();meta=dict(schema=SCHEMA,query_schema_version=QUERY_SCHEMA,minecraft_version='1.20.1',data_version=3465,algorithm=ALGORITHM,asset_fingerprint=asset_hash,registry_fingerprint=registry_hash,catalog_content_fingerprint=content_hash,implementation_fingerprint=algorithm_hash,asset_file_count=len(fingerprints),block_count=len(records),model_count=len(resolved),texture_count=texture_count,missing_blockstates=missing,special_or_empty_default_models=special,local_language_files=['en_us'] if names else [],english_name_source='local en_us where present; otherwise spaced registry ID, not official localization',color_scope='Raw alpha-weighted texture distributions and model face areas; no light, biome tint, texture composition, ambient occlusion or renderer.',roughness_scope='Image-space variation only; not physical PBR roughness.',source_paths={'assets_root':str(assets),'registry_path':str(registry_file)})
  meta['database_fingerprint']=_digest({k:meta[k] for k in ('schema','query_schema_version','algorithm','asset_fingerprint','registry_fingerprint','catalog_content_fingerprint','implementation_fingerprint')})
  conn.executemany('INSERT INTO meta VALUES (?,?)',[(k,_json(v)) for k,v in meta.items()]);conn.commit();conn.execute('VACUUM');conn.close();os.replace(tmp,destination);destination.with_suffix('.manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8');return {**meta,'database_path':str(destination),'database_bytes':destination.stat().st_size}
 except BaseException:
  conn.close();Path(tmp).unlink(missing_ok=True);raise
@contextmanager
def _connect(db_path=None):
 path=_path(db_path)
 if not path.is_file():raise FileNotFoundError('Build the block palette first: '+str(path))
 conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);conn.row_factory=sqlite3.Row
 try:yield conn
 finally:conn.close()
def metadata(db_path=None):
 with _connect(db_path) as conn:return {row['key']:json.loads(row['value']) for row in conn.execute('SELECT key,value FROM meta')}
def _record(row):
 return {k:(json.loads(row[k]) if k in ('allowed','defaults','blockstate','views','flags','conditions') else row[k]) for k in row.keys()}
def _requested_shape(rec,props,catalog):
 """Geometry-dependent full classification belongs to the requested state."""
 if props==rec['defaults']:return rec['shape'],[]
 _,shape=_family_shape(rec['block_id'].removeprefix('minecraft:'),rec['allowed'])
 if shape=='full':
  full,reason=_full_cube_evidence(rec['blockstate'],props,catalog)
  if not full:return 'other',[reason]
 return shape,[]
def _faces(views,face,props):
 aliases={'top':'up','bottom':'down'};face=aliases.get(face,face);valid=set(NORMALS)|{'all','side','end'}
 if face not in valid:raise ValueError('Unsupported face selector: '+str(face))
 axis=props.get('axis');axis_faces={'x':{'east','west'},'y':{'up','down'},'z':{'north','south'}}.get(axis,set())
 if face=='all':return views
 if face=='end':return [v for v in views if v['world_face'] in axis_faces] if axis_faces else [v for v in views if v['texture_ref']=='#end']
 if face=='side':return [v for v in views if v['world_face'] in (set(NORMALS)-axis_faces if axis_faces else {'north','south','east','west'})]
 return [v for v in views if v['world_face']==face]
def _summary(views,target=None):
 entries=[];total=sum(max(v['face_area'],0)*v['model_weight']*v['statistics'].get('mean_alpha',0) for v in views)
 for v in views:
  for c in v['statistics'].get('clusters',[]):entries.append((c,max(v['face_area'],0)*v['model_weight']*v['statistics'].get('mean_alpha',0)*c['weight']))
 weight=sum(w for _,w in entries)
 if not weight:return None
 colors={};labs=[];weights=[]
 for c,w in entries:
  colors[c['representative_hex']]=colors.get(c['representative_hex'],0)+w;labs.append(c['oklab']);weights.append(w/weight)
 weights=np.array(weights);labs=np.array(labs);mean=(labs*weights[:,None]).sum(0);dominant=sorted(colors,key=lambda c:(-colors[c],c))[0]
 distance=float(np.sum(weights*np.linalg.norm(labs-_oklab(target),axis=1))) if target is not None else None
 return dict(dominant_color=dominant,oklab_distance=distance,color_distribution=[dict(color=c,weight=w/weight) for c,w in sorted(colors.items(),key=lambda cw:(-cw[1],cw[0]))],texture_variation_oklab=float(np.sqrt(np.sum(weights*np.sum((labs-mean)**2,axis=1)))),roughness_luminance=sum(v['statistics'].get('roughness_luminance',0)*max(v['face_area'],0)*v['model_weight']*v['statistics'].get('mean_alpha',0) for v in views)/total if total else 0,color_scope='Area-and-alpha-coverage-weighted raw model-face pixel distributions; overlays/occlusion/tint are not rendered.')
def inspect(block_id,*,state_overrides=None,face='all',db_path=None):
 ident,inline=_parse_id(block_id);overrides={**inline,**(state_overrides or {})}
 with _connect(db_path) as conn:
  row=conn.execute('SELECT * FROM blocks WHERE block_id=?',(ident,)).fetchone()
  if row is None:raise ValueError('Unknown 1.20.1 block: '+ident)
  rec=_record(row);props=_state(ident,rec['allowed'],rec['defaults'],overrides);catalog=_Catalog(conn);views,flags=(catalog.views(rec['blockstate'],props) if props!=rec['defaults'] else (rec['views'],rec['flags']));selected=_faces(views,face,props)
  rec['shape'],shape_flags=_requested_shape(rec,props,catalog);flags=sorted(set(flags+shape_flags))
  return dict(block_id=ident,name=rec['name'],family=rec['family'],shape=rec['shape'],shape_tags=[rec['shape']]+(['axis'] if 'axis' in rec['allowed'] else []),allowed_states=rec['allowed'],default_properties=rec['defaults'],default_state=_state_text(ident,rec['defaults']),properties=props,state=_state_text(ident,props),face=face,faces=selected,flags=flags,model_conditions=rec['conditions'],color_summary=_summary(selected))
def family(block_or_family,*,db_path=None):
 if not isinstance(block_or_family,str) or len(block_or_family)>300:raise ValueError('Invalid family name')
 value=block_or_family.removeprefix('minecraft:').split('[',1)[0]
 if not re.fullmatch('[a-z0-9_]+',value):raise ValueError('Invalid family name')
 with _connect(db_path) as conn:
  row=conn.execute('SELECT family FROM blocks WHERE block_id=?',('minecraft:'+value,)).fetchone();fam=row['family'] if row else value;members=[]
  for row in conn.execute('SELECT block_id,name,shape,allowed,defaults FROM blocks WHERE family=? ORDER BY shape,block_id',(fam,)):
   props=json.loads(row['defaults']);members.append(dict(block_id=row['block_id'],name=row['name'],shape=row['shape'],shape_tags=[row['shape']]+(['axis'] if 'axis' in json.loads(row['allowed']) else []),state=_state_text(row['block_id'],props),properties=props))
  digest=json.loads(conn.execute('SELECT value FROM meta WHERE key=?',('database_fingerprint',)).fetchone()[0])
  return dict(family=fam,members=members,available_shapes=sorted({m['shape'] for m in members}),metadata_fingerprint=digest)
def query(target=None,*,color=None,name=None,shape=None,face='all',required_family_shapes=(),state_overrides=None,limit=12,all_matches=False,include_tinted=False,include_transparent=False,db_path=None):
 if target is not None:
  if not isinstance(target,str) or len(target)>2000:raise ValueError('Invalid query target')
  if re.fullmatch(r'#?[0-9a-fA-F]{6}',target):
   if color is not None:raise ValueError('Specify color only once')
   color=target
  else:
   if name is not None:raise ValueError('Specify name only once')
   name=target
 target_rgb=_color(color) if color is not None else None
 if not isinstance(limit,int) or not 1<=limit<=1003:raise ValueError('limit must be 1..1003; all_matches is explicit')
 if shape=='cube':shape='full'
 if shape is not None and (not isinstance(shape,str) or not re.fullmatch('[a-z_]+',shape)):raise ValueError('Invalid shape')
 if isinstance(required_family_shapes,str):required_family_shapes=[x.strip() for x in required_family_shapes.split(',') if x.strip()]
 required=set(required_family_shapes)
 if any(not isinstance(x,str) or not re.fullmatch('[a-z_]+',x) for x in required):raise ValueError('Invalid family shape list')
 # Validate face before a possibly empty SQL result, never evaluate user expressions.
 _faces([],face,{})
 exact_id=None;inline={}
 if name is not None:
  if not isinstance(name,str) or len(name)>2000:raise ValueError('Invalid name')
  if '[' in name or name.startswith('minecraft:'):exact_id,inline=_parse_id(name)
  elif re.fullmatch('[a-z0-9_]+',name):exact_id='minecraft:'+name
 overrides={**inline,**(state_overrides or {})};results=[]
 with _connect(db_path) as conn:
  family_shapes={}
  for row in conn.execute('SELECT family,shape FROM blocks'):family_shapes.setdefault(row['family'],set()).add(row['shape'])
  clauses=[];params=[]
  if shape and not overrides:clauses.append('shape=?');params.append(shape)
  if name:
   if exact_id and conn.execute('SELECT 1 FROM blocks WHERE block_id=?',(exact_id,)).fetchone():clauses.append('block_id=?');params.append(exact_id)
   elif '[' in name or name.startswith('minecraft:'):raise ValueError('Unknown 1.20.1 block: '+str(exact_id))
   else:
    exact_id=None;escaped=name.lower().replace('\\','\\\\').replace('%','\\%').replace('_','\\_');clauses.append("(lower(name) LIKE ? ESCAPE '\\' OR block_id LIKE ? ESCAPE '\\')");params.extend(['%'+escaped+'%']*2)
  sql='SELECT * FROM blocks'+(' WHERE '+' AND '.join(clauses) if clauses else '')
  catalog=_Catalog(conn);fingerprint=json.loads(conn.execute('SELECT value FROM meta WHERE key=?',('database_fingerprint',)).fetchone()[0])
  for row in conn.execute(sql,params):
   rec=_record(row)
   if not required<=family_shapes[rec['family']]:continue
   try:props=_state(rec['block_id'],rec['allowed'],rec['defaults'],overrides)
   except ValueError:
    if exact_id:raise
    continue
   rec['shape'],shape_flags=_requested_shape(rec,props,catalog)
   if shape and rec['shape']!=shape:continue
   views,flags=(catalog.views(rec['blockstate'],props) if props!=rec['defaults'] else (rec['views'],rec['flags']));selected=_faces(views,face,props)
   flags=sorted(set(flags+shape_flags))
   if not selected:continue
   tinted=any(v['tintindex'] is not None for v in selected);transparent=any(v['statistics'].get('has_transparent_pixels') for v in selected)
   if target_rgb is not None and ((tinted and not include_tinted) or (transparent and not include_transparent)):continue
   summary=_summary(selected,target_rgb)
   if summary is None:continue
   results.append(dict(block_id=rec['block_id'],name=rec['name'],family=rec['family'],shape=rec['shape'],shape_tags=[rec['shape']]+(['axis'] if 'axis' in rec['allowed'] else []),properties=props,state=_state_text(rec['block_id'],props),face=face,world_faces=sorted({v['world_face'] for v in selected}),textures=selected,flags=flags,available_family_shapes=sorted(family_shapes[rec['family']]),metadata_fingerprint=fingerprint,**summary))
 results.sort(key=lambda r:(r['oklab_distance'] if r['oklab_distance'] is not None else 0,r['block_id']))
 return results if all_matches else results[:limit]
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--db',dest='db_path');sub=parser.add_subparsers(dest='command',required=True)
 b=sub.add_parser('build');b.add_argument('--assets-root');b.add_argument('--registry-path')
 q=sub.add_parser('query');q.add_argument('target',nargs='?');q.add_argument('--color');q.add_argument('--name');q.add_argument('--shape');q.add_argument('--face',default='all');q.add_argument('--required-family-shapes',default='');q.add_argument('--state',default='{}',help='JSON object of legal property overrides');q.add_argument('--limit',type=int,default=12);q.add_argument('--all-matches',action='store_true');q.add_argument('--include-tinted',action='store_true');q.add_argument('--include-transparent',action='store_true')
 i=sub.add_parser('inspect');i.add_argument('block_id');i.add_argument('--state',default='{}');i.add_argument('--face',default='all');f=sub.add_parser('family');f.add_argument('block_or_family');sub.add_parser('metadata')
 args=vars(parser.parse_args());command=args.pop('command')
 if 'state' in args:
  value=json.loads(args.pop('state'))
  if not isinstance(value,dict):parser.error('--state must be a JSON object')
  args['state_overrides']=value
 function={'build':build,'query':query,'inspect':inspect,'family':family,'metadata':metadata}[command]
 print(json.dumps(function(**args),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
