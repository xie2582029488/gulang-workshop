"""Palette provenance sidecar: query -> family/selection -> emitted -> read back.

Import performs no database, registry or Skill reads. Public functions take an
explicit block_palette-compatible backend and return new JSON-serializable
sessions; they never mutate an editor. File I/O exists only in load/save, an
explicit snapshot-path argument, and the CLI.

Construction integration (no construction_session changes):
    method = construction_session.method_call(recipe, material_parameters)
    session, emission_id = record_emit(
        session, labelled_final_cells, backend=palette_backend,
        method_receipt=method,
        method_verifier=construction_session.verify_method_receipt)
Keep the original method receipt unchanged. Unsupported material parameters
cannot be worked around by replacing its cells after emission. The optional
method link may cover a labelled subset; its coverage is recorded explicitly.

Each non-air emitted cell needs selection_id (or a role resolved by bindings).
Selections carry one exact complete state. Different orientations may share a
role, but need their own inspected state selection. family receipts allow real
family members and legal property overrides without inventing sibling IDs.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, math, os, re, tempfile, types
from datetime import datetime, timezone
from pathlib import Path

SCHEMA='palette-session/1'
AIR='minecraft:air'
FINGERPRINT_KEYS=('database_fingerprint','asset_fingerprint','registry_fingerprint','query_schema_version')
LIMITS=[
 'Candidate ranking and selection do not prove material application.',
 'Readback compares emitted coordinates only; unasserted host cells are not certified.',
 'Snapshot authenticity is supplied by the caller; this adapter never queries an editor.',
 'State equality does not prove geometry equivalence, client updates, compatibility or aesthetics.',
]

def _now():return datetime.now(timezone.utc).isoformat()
def _digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def _text(value,label):
 if not isinstance(value,str) or not value.strip():raise ValueError(label+' must be nonempty text')
 return value.strip()
def _xyz(value):
 if not isinstance(value,(list,tuple)) or len(value)!=3 or any(type(v) is not int for v in value):raise ValueError('XYZ needs three integers')
 return tuple(value)
def _bounds(value):
 if not isinstance(value,(list,tuple)) or len(value)!=2:raise ValueError('Need inclusive [minXYZ,maxXYZ]')
 lo,hi=map(_xyz,value)
 if any(lo[i]>hi[i] for i in range(3)):raise ValueError('Reversed bounds')
 return lo,hi
def _inside(p,bounds):return all(bounds[0][i]<=p[i]<=bounds[1][i] for i in range(3))
def _volume(bounds):return math.prod(bounds[1][i]-bounds[0][i]+1 for i in range(3))
def _parse(st):
 if not isinstance(st,str) or not re.fullmatch(r'minecraft:[a-z0-9_]+(?:\[[a-z0-9_=,]+\])?',st):raise ValueError('Invalid namespaced state')
 name,sep,tail=st.partition('[');props={}
 if sep:
  for item in tail[:-1].split(','):
   pair=item.split('=')
   if len(pair)!=2 or not all(pair) or pair[0] in props:raise ValueError('Malformed or duplicate state property')
   props[pair[0]]=pair[1]
 return name,props
def _canonical(st):
 name,p=_parse(st);return name+('['+','.join(k+'='+p[k] for k in sorted(p))+']' if p else '')
def _seal(s):
 s.pop('integrity',None);s['integrity']=_digest(s);return s
def _check(s):
 raw={k:v for k,v in s.items() if k!='integrity'}
 if s.get('schema')!=SCHEMA or s.get('integrity')!=_digest(raw):raise ValueError('Unknown, stale or edited palette session')
def _copy(s):_check(s);return copy.deepcopy(s)
def _find(s,collection,ident):
 try:return next(v for v in s[collection] if v['id']==ident)
 except StopIteration:raise ValueError('Unknown '+collection+' ID: '+str(ident)) from None
def _metadata(backend,db_path):
 meta=backend.metadata(db_path=db_path)
 if not isinstance(meta,dict) or any(meta.get(k) in (None,'') for k in FINGERPRINT_KEYS):raise ValueError('Backend metadata lacks required database/asset/registry/schema fingerprints')
 return meta
def _fingerprints(meta):return {k:meta[k] for k in FINGERPRINT_KEYS}
def _check_db(s,backend):
 _check(s);meta=_metadata(backend,s['database']['db_path'])
 if _fingerprints(meta)!=s['database']['fingerprints']:raise ValueError('Palette database fingerprint changed; begin a new query session')
 return meta
def _inspect_state(st,backend,db_path,cache=None):
 st=_canonical(st)
 if cache is not None and st in cache:return cache[st]
 name,props=_parse(st);proof=backend.inspect(name,state_overrides=props,db_path=db_path)
 if not isinstance(proof,dict) or proof.get('block_id')!=name:raise ValueError('Registry inspection returned another block ID')
 actual=_canonical(proof['state'])
 if actual!=st:raise ValueError('State must be complete; defaults or altered properties are not silently inserted: '+st)
 result={'state':actual,'block_id':name,'inspection':copy.deepcopy(proof)}
 if cache is not None:cache[st]=result
 return result
def _pool_ids(pool):return sorted({_text(c['block_id'],'block_id') for c in pool})
def _rejections(pool,chosen,reason=None,reasons=None):
 reasons=reasons or {};out=[]
 for ident in _pool_ids(pool):
  if ident not in chosen:out.append({'block_id':ident,'reason':_text(reasons.get(ident,reason),'Rejection reason for '+ident)})
 return out

def begin(request,*,backend,db_path=None):
 """Execute the first query; this creates no application claim."""
 if db_path is not None:
  db_path = str(Path(db_path).resolve())
 meta=_metadata(backend,db_path)
 s=_seal({'schema':SCHEMA,'created_at':_now(),'database':{'db_path':str(db_path) if db_path is not None else None,'metadata':copy.deepcopy(meta),'fingerprints':_fingerprints(meta)},'queries':[],'families':[],'selections':[],'emissions':[],'readbacks':[],'limits':LIMITS.copy()})
 return record_query(s,request,backend=backend)[0]

def record_query(session,request,*,backend):
 _check_db(session,backend)
 if not isinstance(request,dict) or 'db_path' in request:raise ValueError('Query request must be an object; database is fixed by begin')
 result=backend.query(**copy.deepcopy(request),db_path=session['database']['db_path'])
 if not isinstance(result,list):raise ValueError('Backend query must return a candidate list')
 cache={}
 for c in result:
  proof=_inspect_state(c['state'],backend,session['database']['db_path'],cache)
  if c.get('block_id')!=proof['block_id']:raise ValueError('Candidate ID and state differ')
 _check_db(session,backend);out=_copy(session);ident='q'+str(len(out['queries'])+1)
 out['queries'].append({'id':ident,'at':_now(),'request':copy.deepcopy(request),'database_fingerprint':out['database']['fingerprints']['database_fingerprint'],'candidates':copy.deepcopy(result),'candidates_sha256':_digest(result),'status':'queried_only'})
 return _seal(out),ident

def record_family(session,query_id,block_id,*,reason,rejection_reason=None,rejection_reasons=None,backend):
 """Call family() only on an ID actually returned by the parent query."""
 _check_db(session,backend);q=_find(session,'queries',query_id)
 if block_id not in _pool_ids(q['candidates']):raise ValueError('Family parent was not returned by this query')
 rejected=_rejections(q['candidates'],{block_id},rejection_reason,rejection_reasons)
 result=backend.family(block_id,db_path=session['database']['db_path'])
 if not isinstance(result,dict) or not isinstance(result.get('members'),list):raise ValueError('family() needs actual members, not inferred ID strings')
 cache={}
 for member in result['members']:
  v=_inspect_state(member['state'],backend,session['database']['db_path'],cache)
  if member.get('block_id')!=v['block_id']:raise ValueError('Family member ID/state mismatch')
 _check_db(session,backend);out=_copy(session);ident='f'+str(len(out['families'])+1)
 out['families'].append({'id':ident,'query_id':query_id,'parent_block_id':block_id,'reason':_text(reason,'Family selection reason'),'rejected_query_candidates':rejected,'response':copy.deepcopy(result),'response_sha256':_digest(result),'database_fingerprint':out['database']['fingerprints']['database_fingerprint']})
 return _seal(out),ident

def select(session,query_id,state,role,reason,*,backend,family_id=None,rejection_reason=None,rejection_reasons=None,override_reason=None):
 """Select a queried exact state, a real family member, or a reasoned override.

 Family member states can override legal properties via inspect(); the complete
 final state and its difference from the registry default are recorded.
 """
 _check_db(session,backend);q=_find(session,'queries',query_id)
 proof=_inspect_state(state,backend,session['database']['db_path']);st=proof['state'];ident=proof['block_id'];family=None;pool=q['candidates'];base=None
 if family_id:
  family=_find(session,'families',family_id)
  if family['query_id']!=query_id:raise ValueError('Family belongs to another query')
  pool=family['response']['members'];base=next((c for c in pool if c['block_id']==ident),None)
  permitted=base is not None;source_kind='family_member_with_registry_state'
 else:
  base=next((c for c in pool if c['block_id']==ident and _canonical(c['state'])==st),None)
  permitted=base is not None;source_kind='query_exact_state'
 if not permitted:
  _text(override_reason,'Selection outside query/family requires override_reason');source_kind='explicit_override'
 rejected=_rejections(pool,{ident},rejection_reason or override_reason,rejection_reasons)
 _check_db(session,backend);out=_copy(session);sid='s'+str(len(out['selections'])+1)
 default_props=_parse(base['state'])[1] if base else {}
 _,final_props=_parse(st)
 out['selections'].append({'id':sid,'query_id':query_id,'family_id':family_id,'source_kind':source_kind,'state':st,'block_id':ident,'role':_text(role,'Component role'),'reason':_text(reason,'Selection reason'),'rejected_for_this_role':rejected,'override_reason':override_reason,'source_member_state':base['state'] if base else None,'property_overrides':{k:v for k,v in final_props.items() if default_props.get(k)!=v},'registry_inspection':proof['inspection'],'database_fingerprint':out['database']['fingerprints']['database_fingerprint'],'status':'selected_only'})
 return _seal(out),sid

def record_emit(session,cells,*,backend,bindings=None,method_receipt=None,method_verifier=None,note=None):
 """Record final material output, not editor delivery.

 bindings optionally maps role -> selection ID or list of IDs; exact state
 chooses the one match. Explicit per-cell selection_id takes precedence.
 Air is recorded explicitly without pretending it was a material selection.
 """
 _check_db(session,backend);bindings=bindings or {};normalized=[];seen=set();cache={};used=set()
 for c in cells:
  pos=_xyz(c['xyz'])
  if pos in seen:raise ValueError('Duplicate emitted coordinate')
  seen.add(pos);st=_inspect_state(c['state'],backend,session['database']['db_path'],cache)['state'];sid=c.get('selection_id');role=c.get('role')
  if st==AIR:
   if sid is not None:raise ValueError('Air clearing must not claim a material selection')
   normalized.append({'xyz':list(pos),'state':st,'role':role or 'explicit_air','selection_id':None});continue
  if sid is None:
   ids=bindings.get(role,[]);ids=[ids] if isinstance(ids,str) else ids
   matches=[v for v in ids if _find(session,'selections',v)['state']==st]
   if len(matches)!=1:raise ValueError('Non-air output needs one matching selection_id for its role/state')
   sid=matches[0]
  selection=_find(session,'selections',sid);role=role or selection['role']
  if st!=selection['state'] or role!=selection['role']:raise ValueError('Emitted state/role differs from its selected material')
  used.add(sid);normalized.append({'xyz':list(pos),'state':st,'role':role,'selection_id':sid})
 if not normalized or not used:raise ValueError('No selected material was actually emitted')
 normalized.sort(key=lambda c:c['xyz']);lo=[min(c['xyz'][i] for c in normalized) for i in range(3)];hi=[max(c['xyz'][i] for c in normalized) for i in range(3)]
 method=None
 if method_receipt is not None:
  if not callable(method_verifier) or method_receipt.get('schema')!='architecture-method-call/1':raise ValueError('Method receipt requires the construction-session verifier callback')
  method_verifier(copy.deepcopy(method_receipt))
  expected={}
  for c in method_receipt['cells']:
   p=_xyz(c['xyz'])
   if p in expected:raise ValueError('Duplicate coordinate in method receipt')
   expected[p]=_canonical(c['state'])
  if any(expected.get(tuple(c['xyz']))!=c['state'] for c in normalized):raise ValueError('Final materials are not present in the verified emitter receipt')
  method={'receipt':copy.deepcopy(method_receipt),'receipt_sha256':_digest(method_receipt),'verified_by_caller_callback':True,'linked_cells':len(normalized),'method_cells':len(expected),'coverage':'all' if len(normalized)==len(expected) else 'explicit_material_subset'}
 _check_db(session,backend);out=_copy(session);eid='e'+str(len(out['emissions'])+1)
 out['emissions'].append({'id':eid,'at':_now(),'cells':normalized,'cells_sha256':_digest(normalized),'bounds':[lo,hi],'asserted_positions':len(normalized),'unasserted_positions_inside_bounds':_volume((lo,hi))-len(normalized),'selection_ids':sorted(used),'method':method,'note':note,'status':'emitted_only','claim':'Recorded final output; no editor application claimed.'})
 return _seal(out),eid

def apply_evidence(session,snapshot,*,expected_target,provenance,backend,emission_id=None,encoding=None,snapshot_sha256=None):
 """Check a complete editor query against every emitted coordinate, including air.

 encoding must be dense or sparse_nonair. Sparse air inference is allowed only
 with the explicit complete-query contract. Unemitted host coordinates remain
 unasserted even if present in the readback.
 """
 _check_db(session,backend)
 if not session['emissions']:raise ValueError('Cannot apply a selection without final emitted cells')
 emission=_find(session,'emissions',emission_id or session['emissions'][-1]['id'])
 if not isinstance(provenance,dict) or provenance.get('kind')!='editor_query_readback' or not provenance.get('source'):raise ValueError('Need explicit editor_query_readback provenance; an export is not delivery')
 source_path=None
 if isinstance(snapshot,(str,Path)):
  source_path=str(Path(snapshot));raw=Path(snapshot).read_bytes();raw_hash=hashlib.sha256(raw).hexdigest();data=json.loads(raw.decode('utf-8-sig'))
 else:data=copy.deepcopy(snapshot);raw_hash=_digest(data)
 if snapshot_sha256 is not None and snapshot_sha256!=raw_hash:raise ValueError('Readback snapshot fingerprint mismatch')
 if not isinstance(expected_target,dict) or not expected_target or data.get('target')!=expected_target:raise ValueError('Readback target mismatch')
 if data.get('complete') is not True:raise ValueError('Unknown/incomplete coverage cannot certify application')
 mode=encoding or data.get('cells_encoding')
 if mode not in ('dense','sparse_nonair'):raise ValueError('Declare dense or sparse_nonair readback encoding')
 box=_bounds(data['coverage']);actual={};cache={}
 for c in data['cells']:
  p=_xyz(c['xyz'])
  if p in actual or not _inside(p,box):raise ValueError('Duplicate/outside readback coordinate')
  st=_inspect_state(c['state'],backend,session['database']['db_path'],cache)['state']
  if mode=='sparse_nonair' and st==AIR:raise ValueError('sparse_nonair must contain non-air cells only')
  actual[p]=st
 if any(not _inside(tuple(c['xyz']),box) for c in emission['cells']):raise ValueError('Readback coverage misses emitted positions')
 missing=_volume(box)-len(actual) if mode=='dense' else 0
 mismatch=[];matched_by_selection={sid:0 for sid in emission['selection_ids']}
 for c in emission['cells']:
  p=tuple(c['xyz']);got=actual.get(p,AIR if mode=='sparse_nonair' else None)
  if got!=c['state']:mismatch.append({'xyz':list(p),'expected':c['state'],'actual':got,'kind':'unknown_missing_cell' if got is None else 'state_mismatch','selection_id':c['selection_id']})
  elif c['selection_id'] is not None:matched_by_selection[c['selection_id']]+=1
 passed=missing==0 and not mismatch
 _check_db(session,backend);out=_copy(session);rid='r'+str(len(out['readbacks'])+1)
 report={'id':rid,'at':_now(),'emission_id':emission['id'],'emission_cells_sha256':emission['cells_sha256'],'snapshot_path':source_path,'snapshot_sha256':raw_hash,'target':copy.deepcopy(expected_target),'provenance':copy.deepcopy(provenance),'encoding':mode,'coverage':[list(box[0]),list(box[1])],'coverage_positions':_volume(box),'supplied_rows':len(actual),'missing_dense_positions':missing,'compared_emitted_positions':len(emission['cells']),'unasserted_readback_positions':_volume(box)-len(emission['cells']),'mismatch_count':len(mismatch),'mismatches':mismatch,'matched_by_selection':matched_by_selection,'readback_verified':passed,'status':'readback_match' if passed else 'readback_incomplete_or_mismatch','limits':LIMITS.copy()}
 out['readbacks'].append(report);return _seal(out),copy.deepcopy(report)

def summary(session):
 _check(session);last=session['emissions'][-1] if session['emissions'] else None
 records=[r for r in session['readbacks'] if last and r['emission_id']==last['id']];rb=records[-1] if records else None
 usage=[]
 for s in session['selections']:
  count=sum(c['selection_id']==s['id'] for c in last['cells']) if last else 0
  usage.append({'selection_id':s['id'],'role':s['role'],'state':s['state'],'latest_emitted_count':count,'status':'readback_match' if count and rb and rb['readback_verified'] else ('emitted_only' if count else 'selected_not_emitted')})
 return {'schema':SCHEMA,'database_fingerprint':session['database']['fingerprints']['database_fingerprint'],'queries':len(session['queries']),'family_calls':len(session['families']),'selections':usage,'latest_emission_id':last['id'] if last else None,'latest_readback':rb,'editor_mutated_by_adapter':False,'limits':LIMITS.copy()}

def load(path):
 value=json.loads(Path(path).read_text('utf-8-sig'));_check(value);return value
def save(path,session):
 _check(session);p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);fd,name=tempfile.mkstemp(prefix=p.name+'.',suffix='.tmp',dir=p.parent)
 try:
  with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(session,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
  os.replace(name,p)
 finally:
  if Path(name).exists():Path(name).unlink()
def _json(path):return json.loads(Path(path).read_text('utf-8-sig'))
def _backend(path):
 # Explicit CLI loading, no import-time I/O and no adapter-created __pycache__.
 p=Path(path);m=types.ModuleType('_palette_backend');m.__file__=str(p)
 exec(compile(p.read_text('utf8'),str(p),'exec'),m.__dict__);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--backend-script',default=str(Path(__file__).with_name('block_palette.py')));p.add_argument('--db-path');sub=p.add_subparsers(dest='command',required=True)
 a=sub.add_parser('begin');a.add_argument('--request',required=True);a.add_argument('--out',required=True)
 for command in ['query','family','select','emit','evidence','summary']:
  a=sub.add_parser(command);a.add_argument('--session',required=True)
  if command=='query':a.add_argument('--request',required=True)
  elif command in ['family','select']:a.add_argument('--decision',required=True)
  elif command=='emit':a.add_argument('--cells',required=True);a.add_argument('--bindings')
  elif command=='evidence':
   a.add_argument('--snapshot',required=True);a.add_argument('--target',required=True);a.add_argument('--provenance',required=True);a.add_argument('--encoding',choices=['dense','sparse_nonair'],required=True);a.add_argument('--emission')
 args=p.parse_args()
 if args.command=='summary':print(json.dumps(summary(load(args.session)),ensure_ascii=False,indent=2));return
 backend=_backend(args.backend_script)
 if args.command=='begin':
  if Path(args.out).exists():raise ValueError('Refusing to replace an existing session')
  session=begin(_json(args.request),backend=backend,db_path=args.db_path);save(args.out,session);result={'query_id':session['queries'][-1]['id'],'out':args.out}
 else:
  session=load(args.session)
  if args.db_path is not None:
   recorded_path = session['database']['db_path']
   if recorded_path is None or Path(args.db_path).resolve() != Path(recorded_path).resolve():
    raise ValueError('Existing session database is fixed')
  if args.command=='query':session,ident=record_query(session,_json(args.request),backend=backend);result={'query_id':ident}
  elif args.command=='family':session,ident=record_family(session,backend=backend,**_json(args.decision));result={'family_id':ident}
  elif args.command=='select':session,ident=select(session,backend=backend,**_json(args.decision));result={'selection_id':ident}
  elif args.command=='emit':session,ident=record_emit(session,_json(args.cells),backend=backend,bindings=_json(args.bindings) if args.bindings else None);result={'emission_id':ident,'claim':'emitted_only'}
  else:session,result=apply_evidence(session,args.snapshot,backend=backend,expected_target=_json(args.target),provenance=_json(args.provenance),encoding=args.encoding,emission_id=args.emission)
  save(args.session,session)
 print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
