"""Retrieve bounded roof experience and exact teaching states, with explicit host checks.

No editor/game access, no scaling, no fallback to a generic roof.
"""
from pathlib import Path
import argparse,gzip,json,hashlib
if __package__:
 from .block_state import transform_state as _transform_state
else:
 from block_state import transform_state as _transform_state
ROOT=Path(__file__).resolve().parents[1]
INDEX=ROOT/'assets/roof-library/index.json'
DIRS=['north','east','south','west']
def load(path):return json.loads(Path(path).read_text('utf-8-sig'))
def catalog(query=''):
 rows=load(INDEX)['forms'];q=query.strip().lower()
 if not q:return rows
 matched=[]
 for row in rows:
  hits=[s for s in [row['id'],row['title']]+row.get('aliases',[]) if s.lower() in q]
  if hits:matched.append((max(map(len,hits)),row))
 return [v for _,v in sorted(matched,key=lambda p:-p[0])]
def example(form,finish='unglazed'):
 rows=[v for v in catalog() if v['id']==form]
 if len(rows)!=1:raise ValueError('Unknown roof form; select from catalog, do not silently substitute')
 row=rows[0]
 if finish not in row['samples']:raise ValueError('Unknown finish; sample options: '+str(list(row['samples'])))
 entry=row['samples'][finish];p=ROOT/entry['asset']
 if hashlib.sha256(p.read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('Frozen roof evidence changed')
 doc=json.loads(gzip.decompress(p.read_bytes()).decode('utf8'))
 remap=doc.get('finish_states',{}).get(finish,{})
 doc['cells']=[dict(c,state=remap.get(c['state'],c['state'])) for c in doc['cells']]
 return row,doc
def transform_state(text,turns=0,mirror_x=False):
 return _transform_state(text,turns,mirror_x)
def transform_cells(cells,origin=(0,0,0),turns=0,mirror_x=False):
 if len(origin)!=3 or any(type(n)!=int for n in origin):raise ValueError('Integer XYZ origin required')
 out=[]
 for c in cells:
  x,y,z=c['xyz'];x=-x if mirror_x else x
  for _ in range(turns%4):x,z=-z,x
  out.append(dict(c,xyz=[x+origin[0],y+origin[1],z+origin[2]],state=transform_state(c['state'],turns,mirror_x)))
 return out
def example_cells(form,finish='unglazed',origin=(0,0,0),turns=0,mirror_x=False):
 """Complete reference host + cover; not a fit-to-arbitrary-building function."""
 _,doc=example(form,finish)
 return transform_cells(doc['cells'],origin,turns,mirror_x)
def fitted_roof_cells(form,finish,host_cells,origin=(0,0,0),turns=0,mirror_x=False):
 """Reuse cover only on the exact recorded local host, rejecting mismatch/overlap.

Supply actual host in source-local coordinates. Adapted dimensions/supports require
a new design and validation; no nearest sample or deformation fallback exists.
"""
 _,doc=example(form,finish);host={tuple(c['xyz']):transform_state(c['state']) for c in host_cells}
 expected=[c for c in doc['cells'] if c['layer']=='host'];roof=[c for c in doc['cells'] if c['layer']=='roof']
 mismatch=[c['xyz'] for c in expected if host.get(tuple(c['xyz']))!=transform_state(c['state'])]
 overlap=[c['xyz'] for c in roof if host.get(tuple(c['xyz']),'minecraft:air')!='minecraft:air']
 if mismatch or overlap:raise ValueError({'host_mismatch':mismatch[:8],'roof_collision':overlap[:8],'action':'Redesign at actual axes/purlins or explicitly prepare matching host; never force-fit.'})
 return transform_cells(roof,origin,turns,mirror_x)
def main():
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
 s=sub.add_parser('select');s.add_argument('query',nargs='?',default='')
 s=sub.add_parser('example');s.add_argument('form');s.add_argument('--finish',choices=['glazed','unglazed'],default='unglazed');s.add_argument('--out',required=True)
 a=p.parse_args()
 if a.action=='select':print(json.dumps(catalog(a.query),ensure_ascii=False,indent=2))
 else:
  path=Path(a.out)
  if path.exists():raise ValueError('Preserve existing output; select a new file')
  row,doc=example(a.form,a.finish);path.parent.mkdir(parents=True,exist_ok=True)
  path.write_text(json.dumps({'form':a.form,'finish':a.finish,'evidence_level':row['status'],'cells':example_cells(a.form,a.finish),'limits':row['limits']},ensure_ascii=False),'utf8')
  print(json.dumps({'out':str(path),'cells':len(doc['cells']),'editor_written':False}))
if __name__=='__main__':main()
