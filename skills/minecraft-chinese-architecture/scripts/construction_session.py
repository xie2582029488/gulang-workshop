"""Bounded, reversible construction records. No editor or game mutation.

Actual editor delivery/readback is a separate operation. A valid record is not
proof of historical structure, pixel geometry, visual quality or human review.
"""
from __future__ import annotations
import argparse,copy,hashlib,importlib.util,json,os,re,sys,tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REGISTRY=ROOT/'references/art-study-20261112/l01/registry-1.20.1.json'
AIR='minecraft:air'
def read(path):return json.loads(Path(path).read_text('utf-8-sig'))
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def filehash(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def atomic(path,value,replace=True):
 p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
 fd,name=tempfile.mkstemp(prefix=p.name+'.',suffix='.tmp',dir=p.parent);t=Path(name)
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:
   json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
  if replace:os.replace(t,p)
  else:os.link(t,p)  # Atomic create-if-absent; do not overwrite a concurrent init.
 finally:
  if t.exists():t.unlink()
def xyz(v):
 if not isinstance(v,list) or len(v)!=3 or any(type(x) is not int for x in v):raise ValueError('XYZ must contain three integers')
 return v
def key(v):return ','.join(map(str,xyz(v)))
def coord(k):return xyz([int(v) for v in k.split(',')])
def bounds(v):
 if not isinstance(v,list) or len(v)!=2:raise ValueError('Expected inclusive [minXYZ,maxXYZ]')
 a,b=map(xyz,v)
 if any(a[i]>b[i] for i in range(3)):raise ValueError('Reversed bounds')
 return a,b
def inside(v,box):
 a,b=bounds(box);return all(a[i]<=v[i]<=b[i] for i in range(3))
def canonical(s):
 if not hasattr(canonical,'registry'):canonical.registry=read(REGISTRY)
 if not isinstance(s,str) or not re.fullmatch(r'minecraft:[a-z0-9_]+(?:\[[^\[\]]+\])?',s):raise ValueError('Invalid namespaced state')
 name,_,tail=s.partition('[');short=name.split(':')[1]
 if short not in canonical.registry:raise ValueError('Unregistered Java 1.20.1 block: '+name)
 allowed,defaults=canonical.registry[short];props=dict(defaults);seen=set()
 if tail:
  for part in tail[:-1].split(','):
   pair=part.split('=')
   if len(pair)!=2:raise ValueError('Malformed property')
   k,v=pair
   if k in seen or k not in allowed or v not in allowed[k]:raise ValueError('Invalid/duplicate property: '+part)
   seen.add(k);props[k]=v
 return name+('['+','.join(k+'='+v for k,v in sorted(props.items()))+']' if props else '')
def scene_hash(s):return digest({'coverage':s['coverage'],'cells':s['cells']})
def current(s,k):return s['cells'].get(k,{'state':AIR,'owner':None})
def descendants(s,changed):
 changed=set(changed)
 while True:
  more={r['child'] for r in s['relations'] if r['parent'] in changed}
  if more<=changed:return sorted(changed)
  changed|=more
def validate_design(d):
 for k in ('brief','building_type','primary_family','use','visual_intent'):
  if not d.get(k):raise ValueError('Missing design decision: '+k)
 families={row['id'] for row in read(ROOT/'assets/architecture-index.json')['families']}
 if d['primary_family'] not in families:raise ValueError('Unknown primary family; see architecture_memory.py types')
 if d.get('interiors',False):raise ValueError('Current scope excludes interior decoration')
def validate_components(s):
 for cid,c in s['components'].items():
  if not cid or not c.get('role'):raise ValueError('Component needs identity and role')
  bounds(c['allowed_bounds'])
  if not all(inside(v,s['coverage']) for v in c['allowed_bounds']):raise ValueError('Component outside captured coverage: '+cid)
 for r in s['relations']:
  if r['child'] not in s['components'] or r['parent'] not in s['components']:raise ValueError('Relation refers to unknown component')
  if r['child']==r['parent']:raise ValueError('Self dependency')
 # Design dependencies may be jointly solved; update dependencies must remain
 # explicit. Cycles are allowed: invalidation reaches a fixed point.
def inspect(s):
 errors=[];unverified=[]
 try:validate_design(s['design']);validate_components(s)
 except (KeyError,ValueError) as e:errors.append(str(e))
 for k,v in s['cells'].items():
  try:
   p=coord(k);st=canonical(v['state'])
   if st==AIR:raise ValueError('Air must not have an owner')
   if v['owner'] not in s['components']:raise ValueError('Unknown owner')
   if not inside(p,s['coverage']) or not inside(p,s['components'][v['owner']]['allowed_bounds']):raise ValueError('Cell outside owned bounds')
  except (KeyError,ValueError) as e:errors.append(k+': '+str(e))
 for c in s['constraints']:
  if c['kind']!='protected_air':errors.append('Unsupported constraint kind: '+c['kind']);continue
  bounds(c['bounds'])
  if not all(inside(v,s['coverage']) for v in c['bounds']):errors.append('Constraint outside captured coverage: '+c['id'])
  collisions=[k for k in s['cells'] if inside(coord(k),c['bounds'])]
  if collisions:errors.append('Protected air '+c['id']+' blocked at '+', '.join(collisions[:8]))
 for r in s['relations']:
  check=r.get('anchor_check')
  if not check:
   unverified.append(r.get('id',r['child']+'->'+r['parent'])+': semantic/physical relationship not automatically checked');continue
  try:
   ca=s['components'][r['child']]['anchors'][check['child_anchor']]
   pa=s['components'][r['parent']]['anchors'][check['parent_anchor']]
   off=check.get('offset',[0,0,0]);tol=check.get('tolerance',0)
   if len(ca)!=3 or len(pa)!=3 or len(off)!=3 or tol<0:raise ValueError('Malformed anchors')
   if any(abs(ca[i]-pa[i]-off[i])>tol for i in range(3)):errors.append('Anchor mismatch: '+r['id'])
   unverified.append(r['id']+': declared anchors checked; actual model contact/historical bearing still requires evidence')
  except (KeyError,TypeError,ValueError) as e:errors.append('Invalid anchor relation '+r.get('id','?')+': '+str(e))
 valid_reviews=[r for r in s['reviews'] if r['revision']==s['revision'] and r['scene_hash']==scene_hash(s)]
 valid_delivery=s.get('delivery')
 if valid_delivery and valid_delivery['scene_hash']!=scene_hash(s):valid_delivery=None
 return {'passed':not errors,'errors':errors,'unverified':unverified,'revision':s['revision'],'scene_hash':scene_hash(s),
  'pending_review':s['pending_review'],'current_review_count':len(valid_reviews),'editor_readback_verified':bool(valid_delivery),
  'aesthetic_pass':None,'limits':'Checks declared cells, ownership, state registry, air boxes and anchor equations. No automatic geometric contact, structural mechanics, human vision or aesthetic proof.'}
def create(design,snapshot):
 validate_design(design)
 if snapshot.get('version')!='1.20.1' or snapshot.get('complete') is not True:raise ValueError('Need a complete bounded 1.20.1 snapshot; unknown cells are not air')
 bounds(snapshot['coverage'])
 s={'schema':'architecture-construction/1','revision':0,'design':copy.deepcopy(design),'coverage':snapshot['coverage'],
  'components':copy.deepcopy(snapshot.get('components',{})),'relations':copy.deepcopy(snapshot.get('relations',[])),
  'constraints':copy.deepcopy(snapshot.get('constraints',[])),'cells':{},'decisions':{},'pending_review':[],
  'reviews':[],'delivery':None,'history':[],'source_receipt':snapshot.get('source_receipt',{}),'editor_mutated':False}
 seen=set()
 for c in snapshot['cells']:
  k=key(c['xyz']);st=canonical(c['state'])
  if k in seen:raise ValueError('Duplicate snapshot cell')
  seen.add(k)
  if not inside(c['xyz'],s['coverage']):raise ValueError('Snapshot cell outside coverage')
  if st==AIR and c.get('owner') is not None:raise ValueError('Air cannot be owned')
  if st!=AIR:s['cells'][k]={'state':st,'owner':c['owner']}
 s['pending_review']=sorted(s['components'])
 # Existing failed specimens may be imported for diagnosis; do not certify.
 validate_components(s)
 return s
def preview(s,p):
 if p['base_revision']!=s['revision'] or p['base_scene_hash']!=scene_hash(s):raise ValueError('Stale patch: re-read the current scene')
 if not p.get('reason'):raise ValueError('A patch needs its design/repair reason')
 out=copy.deepcopy(s);changed=set();design_changed=False
 if 'design' in p:
  validate_design(p['design']);out['design']=copy.deepcopy(p['design']);design_changed=True
 for cid,c in p.get('components',{}).items():out['components'][cid]=copy.deepcopy(c);changed.add(cid)
 if 'relations' in p:out['relations']=copy.deepcopy(p['relations']);changed|=set(out['components'])
 if 'constraints' in p:
  if not p.get('constraint_change_reason'):raise ValueError('Changing protected space needs an explicit design reason')
  out['constraints']=copy.deepcopy(p['constraints']);changed|=set(out['components'])
 out['decisions'].update(copy.deepcopy(p.get('decisions',{})))
 validate_components(out)
 seen=set();changes=[];handoffs={(key(h['xyz']),h['from'],h['to']) for h in p.get('ownership_transfers',[])}
 for c in p.get('edits',[]):
  k=key(c['xyz'])
  if not inside(c['xyz'],s['coverage']):raise ValueError('Patch coordinate outside captured coverage')
  if k in seen:raise ValueError('Duplicate patch coordinate; resolve component intersection first')
  seen.add(k);before=current(s,k)
  expected={'state':canonical(c['before']['state']),'owner':c['before']['owner']}
  if before!=expected:raise ValueError('Before-state/owner mismatch at '+k)
  after={'state':canonical(c['after']['state']),'owner':c['after']['owner']}
  if after['state']==AIR:
   if after['owner'] is not None:raise ValueError('Air cannot be owned')
  elif after['owner'] not in out['components']:raise ValueError('Unknown new owner')
  if before['owner'] and after['owner'] and before['owner']!=after['owner'] and (k,before['owner'],after['owner']) not in handoffs:
   raise ValueError('Undeclared cross-component overwrite at '+k)
  if before['owner'] and after['state']==AIR and before['owner'] not in p.get('edit_components',[]):raise ValueError('Deletion outside declared component scope')
  if after['owner'] and after['owner'] not in p.get('edit_components',[]):raise ValueError('Write outside declared component scope')
  if before==after:continue
  if after['state']==AIR:out['cells'].pop(k,None)
  else:out['cells'][k]=after
  changed|={v for v in (before['owner'],after['owner']) if v}
  changes.append({'xyz':c['xyz'],'before':before,'after':after})
 if design_changed:changed|=set(out['components'])
 for cid in p.get('remove_components',[]):
  if any(v['owner']==cid for v in out['cells'].values()):raise ValueError('Cannot remove component while owned blocks remain')
  if any(cid in (r['parent'],r['child']) for r in out['relations']):raise ValueError('Remove/rebind affected relationships explicitly')
  out['components'].pop(cid,None);changed.add(cid)
 # A real emitter receipt must match actual applied cells, not a claimed name.
 for use in p.get('method_receipts',[]):
  rec=read(use['file']);verify_method_receipt(rec)
  decision = out['decisions'].get(rec['recipe'])
  if decision is None:
   aliases = read(ROOT / 'knowledge/block-recipes.json').get('legacy_ids', {})
   canonical_id = aliases.get(rec['recipe'], rec['recipe'])
   decision = next((d for key, d in out['decisions'].items()
                    if aliases.get(key, key) == canonical_id), None)
  if not decision or not decision.get('adopt_reason') or not decision.get('alternatives'):raise ValueError('Missing method selection/alternatives')
  component = use['component']
  if component not in p.get('edit_components',[]) or component not in out['components']:
   raise ValueError('Method component outside declared patch scope')
  allowed = out['components'][component]['allowed_bounds']
  if not rec['cells']:
   raise ValueError('Empty method receipt')
  # A grille includes intentional air. A roof overlay includes retained host
  # cells. Check the final bounded scene, including cells left in place.
  for cell in rec['cells']:
   state = canonical(cell['state'])
   position = key(cell['xyz'])
   actual = current(out, position)
   retained_host = actual == current(s, position)
   if (not inside(cell['xyz'],allowed) or actual['state'] != state
       or (state != AIR and actual['owner'] != component and not retained_host)):
    raise ValueError('Method receipt not present in this patch')
 out['revision']+=1
 affected=set(descendants(out,changed))|set(descendants(s,changed))
 out['pending_review']=sorted((set(s['pending_review'])|affected)&set(out['components']))
 out['delivery']=None
 check=inspect(out)
 if not check['passed']:raise ValueError('; '.join(check['errors']))
 out['history'].append({'revision':out['revision'],'reason':p['reason'],'before_scene_hash':scene_hash(s),'after_scene_hash':scene_hash(out),
  'affected':sorted(affected),'changes':changes,'method_receipts':copy.deepcopy(p.get('method_receipts',[])),
  'restore':{k:copy.deepcopy(s[k]) for k in ('design','components','relations','constraints','decisions')}})
 return out,{'changes':len(changes),'affected':sorted(affected),'revision':out['revision'],'scene_hash':scene_hash(out),'editor_mutated':False}
def undo_last(s):
 if not s['history']:raise ValueError('No local patch to undo')
 h=s['history'][-1]
 if h['after_scene_hash']!=scene_hash(s):raise ValueError('State changed after patch; do not overwrite it')
 out=copy.deepcopy(s)
 for c in h['changes']:
  k=key(c['xyz'])
  if c['before']['state']==AIR:out['cells'].pop(k,None)
  else:out['cells'][k]=copy.deepcopy(c['before'])
 for k,v in h['restore'].items():out[k]=copy.deepcopy(v)
 out['history'].pop();out['revision']+=1;out['delivery']=None;out['pending_review']=sorted(out['components'])
 return out
def recipe_definition(recipe_id):
 catalog = read(ROOT / 'knowledge/block-recipes.json')
 current = catalog.get('legacy_ids', {}).get(recipe_id, recipe_id)
 row = next((entry for entry in catalog['recipes'] if entry['id'] == current), None)
 if row is None:
  raise ValueError('Unknown recipe; write a bounded experiment instead of silently falling back')
 return row, catalog

def emitter_parameters(row, catalog, params):
 # The receipt retains the original call, including IDs and argument spellings.
 kwargs = dict(params)
 for public, internal in catalog.get('argument_names', {}).get(row['id'], {}).items():
  if public in kwargs:
   if internal in kwargs:
    raise ValueError(f'Duplicate recipe argument: {public} and {internal}')
   kwargs[internal] = kwargs.pop(public)
 for name, values in catalog.get('argument_values', {}).get(row['id'], {}).items():
  value = kwargs.get(name)
  if isinstance(value, str) and value in values:
   kwargs[name] = values[value]
 return kwargs

def method_call(recipe_id,params):
 row, catalog = recipe_definition(recipe_id)
 path=(ROOT/row['implementation']).resolve()
 if not path.is_relative_to(ROOT/'scripts'):raise ValueError('Only installed local recipe implementations can execute')
 spec=importlib.util.spec_from_file_location('_architecture_recipe',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 result=getattr(m,row['function'])(**emitter_parameters(row,catalog,params));cells=result.get('cells') if isinstance(result,dict) else result
 if not isinstance(cells,list):raise ValueError('Recipe did not emit cells')
 merged={}
 for c in cells:merged[key(c['xyz'])]={'xyz':xyz(c['xyz']),'state':canonical(c['state'])}
 normalized=sorted(merged.values(),key=lambda c:c['xyz'])
 return {'schema':'architecture-method-call/1','recipe':recipe_id,'implementation':row['implementation'],'implementation_sha256':filehash(path),
  'parameters':params,'cells':normalized,'cells_sha256':digest(normalized),'tested_scope':row['scope'],
  'claim':'Emitter executed; not installed, visually reviewed or aesthetically accepted.'}
def verify_method_receipt(r):
 row, _ = recipe_definition(r['recipe'])
 if row['implementation']!=r['implementation']:raise ValueError('Recipe identity mismatch')
 if filehash(ROOT/row['implementation'])!=r['implementation_sha256'] or digest(r['cells'])!=r['cells_sha256']:raise ValueError('Stale or modified method receipt')
 # Re-execution verifies the receipt instead of trusting a typed method label.
 expected=method_call(r['recipe'],r['parameters'])
 if expected['cells_sha256']!=r['cells_sha256']:raise ValueError('Receipt differs from actual emitter')
def record_delivery(s,receipt):
 if receipt['revision']!=s['revision'] or receipt['scene_hash']!=scene_hash(s):raise ValueError('Stale delivery')
 if receipt.get('kind')!='editor_query_readback':raise ValueError('Need actual editor readback; an export is not delivery')
 p=Path(receipt['snapshot_path'])
 if filehash(p)!=receipt['snapshot_sha256']:raise ValueError('Readback file changed')
 raw=read(p)
 if raw.get('target')!=receipt['target'] or raw.get('coverage')!=s['coverage'] or raw.get('complete') is not True:raise ValueError('Readback target/coverage mismatch')
 cells={};seen=set()
 for c in raw['cells']:
  k=key(c['xyz'])
  if k in seen or not inside(c['xyz'],s['coverage']):raise ValueError('Duplicate/outside readback coordinate')
  seen.add(k);st=canonical(c['state'])
  if st!=AIR:cells[k]=st
 if cells!={k:v['state'] for k,v in s['cells'].items()}:raise ValueError('Actual editor blocks differ from planned blocks')
 out=copy.deepcopy(s);out['delivery']=copy.deepcopy(receipt);return out
def record_review(s,r):
 if r['revision']!=s['revision'] or r['scene_hash']!=scene_hash(s):raise ValueError('Stale review')
 if not s.get('delivery') or r.get('editor_target')!=s['delivery']['target']:raise ValueError('Review needs matching editor delivery/readback')
 if not r.get('views'):raise ValueError('No actual views recorded')
 for v in r['views']:
  if filehash(v['path'])!=v['sha256'] or v.get('actually_viewed') is not True or not v.get('purpose'):raise ValueError('Missing/changed/unreviewed visual evidence')
 if not r.get('assessment') or 'findings' not in r:raise ValueError('Missing actual review')
 if r.get('user_aesthetic') is not None and not r.get('user_feedback_source'):raise ValueError('User aesthetic approval needs actual feedback provenance')
 covered=set(r['components'])
 if not covered<=set(s['components']):raise ValueError('Unknown reviewed component')
 out=copy.deepcopy(s);out['reviews'].append(copy.deepcopy(r))
 if not any(f.get('severity')=='blocker' and f.get('status','open')=='open' for f in r['findings']):out['pending_review']=sorted(set(s['pending_review'])-covered)
 return out
def mutate_file(path,fn):
 p=Path(path);lock=p.with_name(p.name+'.lock');fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
 try:
  old=read(p);new=fn(old);atomic(p,new);return new
 finally:os.close(fd);lock.unlink()
def main():
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
 a=sub.add_parser('init');a.add_argument('--design',required=True);a.add_argument('--snapshot',required=True);a.add_argument('--out',required=True)
 for n in ('inspect','preview','apply','undo','delivery','review','export-patch'):
  a=sub.add_parser(n);a.add_argument('--session',required=True)
  if n in ('preview','apply'):a.add_argument('--patch',required=True)
  if n in ('delivery','review'):a.add_argument('--receipt',required=True)
  if n=='export-patch':a.add_argument('--out',required=True)
 a=sub.add_parser('emit', help='Run a bounded recipe and write its exact block states')
 a.add_argument('--recipe',required=True,help='Recipe ID from architecture_memory.py recipes')
 a.add_argument('--params',required=True,help='Path to a JSON object containing the emitter arguments')
 a.add_argument('--out',required=True,help='Destination JSON receipt, including XYZ and complete block states')
 a=p.parse_args()
 if a.command=='init':
  if Path(a.out).exists():raise ValueError('Do not overwrite an existing session')
  s=create(read(a.design),read(a.snapshot));atomic(a.out,s,replace=False);result=inspect(s)
 elif a.command=='emit':atomic(a.out,method_call(a.recipe,read(a.params)));result={'written':a.out,'editor_mutated':False}
 elif a.command=='inspect':result=inspect(read(a.session))
 elif a.command=='preview':_,result=preview(read(a.session),read(a.patch))
 elif a.command=='apply':s=mutate_file(a.session,lambda s:preview(s,read(a.patch))[0]);result=inspect(s)
 elif a.command=='undo':s=mutate_file(a.session,undo_last);result=inspect(s)
 elif a.command in ('delivery','review'):
  fn=record_delivery if a.command=='delivery' else record_review;s=mutate_file(a.session,lambda s:fn(s,read(a.receipt)));result=inspect(s)
 else:
  s=read(a.session)
  if not s['history']:raise ValueError('No local patch')
  packet={'schema':'architecture-editor-patch/1','revision':s['revision'],'coverage':s['coverage'],'changes':s['history'][-1]['changes'],
   'before_scene_hash':s['history'][-1]['before_scene_hash'],'after_scene_hash':scene_hash(s),
   'requires':'Read current editor target and before cells; apply exact changes via authorized adapter; query entire bounded snapshot; no live adapter is implemented here.'}
  atomic(a.out,packet);result={'written':a.out,'editor_mutated':False}
 print(json.dumps(result,ensure_ascii=False,indent=2))
 if a.command=='inspect' and not result['passed']:raise SystemExit(1)
if __name__=='__main__':
 sys.stdout.reconfigure(encoding='utf-8')
 main()
