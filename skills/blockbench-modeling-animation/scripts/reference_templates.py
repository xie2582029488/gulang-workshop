"""Verify anonymous templates or generate a no-save-path teaching preview script."""
import argparse,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'assets/只读参考模板'
def verify(root=ROOT):
 manifest=json.loads((root/'目录.json').read_text('utf8'))
 for e in manifest['templates']:
  p=(root/e['file']).resolve()
  if not p.is_relative_to(root.resolve()) or hashlib.sha256(p.read_bytes()).hexdigest()!=e['sha256']:raise ValueError('Template modified: '+e['id'])
  m=json.loads(p.read_text('utf8'))
  if any(k in m for k in ['author','save_path','export_path','history']):raise ValueError('Source metadata not allowed')
 return manifest
def preview(id):
 manifest=verify();e=next((x for x in manifest['templates'] if x['id']==id),None)
 if e is None:raise ValueError('Unknown reference ID')
 path=(ROOT/e['file']).resolve().as_posix()
 # Original assets are never given to codec as file paths. Save/export stays
 # available for a separate user-created study copy; filesystem reference is untouched.
 return '(()=>{const previous=Project?Project.uuid:null;const model=JSON.parse(require("fs").readFileSync('+json.dumps(path,ensure_ascii=False)+',"utf8"));Codecs.project.load(model,{path:""});Project.save_path="";Project.export_path="";Project.saved=true;Project.name="只读教学预览_'+id+'";return {preview_uuid:Project.uuid,previous_uuid:previous,reference_file_modified:false,note:"仅内存教学副本，禁止回写模板"};})()'
def main():
 p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('list');s.add_parser('verify');q=s.add_parser('preview');q.add_argument('id');q.add_argument('--output',required=True,type=Path);a=p.parse_args()
 if a.cmd=='preview':
  with a.output.open('x',encoding='utf8') as f:f.write(preview(a.id))
  print(a.output)
 else:print(json.dumps(verify(),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
