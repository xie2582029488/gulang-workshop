"""Check local documentation links, Python syntax and migrated tool provenance."""
import argparse,ast,hashlib,json,re,subprocess,sys
from pathlib import Path

def inspect(root):
 errors=[];warnings=[];links=0;parsed=0
 for p in sorted((root/'scripts').rglob('*.py')):
  try:ast.parse(p.read_text('utf-8-sig'),filename=str(p));parsed+=1
  except SyntaxError as e:errors.append({'path':str(p),'error':str(e)})
 for p in [root/'SKILL.md',*sorted((root/'references').rglob('*.md'))]:
  for target in re.findall(r'\]\(([^)]+)\)',p.read_text('utf-8')):
   if target.startswith(('http:','https:','#')):continue
   dest=(p.parent/target.split('#')[0]).resolve();links+=1
   if not dest.is_relative_to(root.resolve()) or not dest.is_file():errors.append({'path':str(p.relative_to(root)),'broken_link':target})
 records=json.loads((root/'references/script-migration.json').read_text('utf-8'))
 migrated=0
 for r in records:
  dest=root/r['target']
  if not dest.is_file() or hashlib.sha256(dest.read_bytes()).hexdigest()!=r['sha256']:
   errors.append({'target':r['target'],'error':'Migrated script differs from source hash'})
  else:migrated+=1
 # Historical case sources must remain inert text; do not import or run them.
 cases=json.loads((root/'references/cases/sources.json').read_text('utf-8'))
 for r in cases:
  if not r['bundled']:warnings.append({'external_case_source':r['source']});continue
  p=root/r['target']
  if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:errors.append({'bad_case_source':r['target']})
 commands=['options','mcp','diff','manual-guard','materials','surface','hidden','pixel','compact','atlas','protect','audit','weapon-audit','creature-audit','style-audit','palette','ysm','lighting','reference','color-helper','package']
 for name in commands:
  r=subprocess.run([sys.executable,'-X','utf8','-B',str(root/'scripts/bbtool.py'),'run',name,'--help'],capture_output=True,text=True,encoding='utf-8',timeout=20)
  if r.returncode:errors.append({'cli_help':name,'returncode':r.returncode,'output':r.stderr[-1500:]})
 return {'valid':not errors,'python_files_parsed':parsed,'local_links_checked':links,'migrated_source_entries':migrated,
 'distinct_migrated_scripts':len({r['target'] for r in records}),'cli_help_commands':len(commands),'errors':errors,'warnings':warnings}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path);a=p.parse_args()
 r=inspect(Path(__file__).resolve().parents[1])
 if a.report:
  with a.report.open('x',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,indent=2)
 print(json.dumps(r,ensure_ascii=False));raise SystemExit(0 if r['valid'] else 2)
if __name__=='__main__':main()
