"""Create a verified ZIP or install this skill into a NEW directory."""
import argparse,hashlib,json,shutil,sys,zipfile
from pathlib import Path

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(root):
    return sorted(p for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc' and p.name!='MANIFEST.json')
def verify(root,manifest):
    expected=[f['path'] for f in manifest['files']]
    if len(set(expected))!=len(expected):raise ValueError('Duplicate manifest path')
    actual={p.relative_to(root).as_posix() for p in files(root)}
    if actual!=set(expected):raise ValueError('Manifest file set differs: missing='+str(sorted(set(expected)-actual))+' extra='+str(sorted(actual-set(expected))))
    for f in manifest['files']:
        path=(root/f['path']).resolve()
        if not path.is_relative_to(root.resolve()) or digest(path)!=f['sha256']:raise ValueError('Invalid manifest entry: '+f['path'])
def main():
    root=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='op',required=True)
    q=s.add_parser('archive');q.add_argument('output');q=s.add_parser('install');q.add_argument('destination');q=s.add_parser('verify');q.add_argument('directory',nargs='?')
    a=p.parse_args()
    if a.op=='archive':
        dest=Path(a.output).resolve()
        if dest.exists() or dest.is_relative_to(root):raise ValueError('Archive must be a new file outside the skill directory')
        manifest={'skill':root.name,'files':[{'path':f.relative_to(root).as_posix(),'bytes':f.stat().st_size,'sha256':digest(f)} for f in files(root)]}
        (root/'MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8');verify(root,manifest)
        dest.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for f in manifest['files']:z.write(root/f['path'],root.name+'/'+f['path'])
            z.write(root/'MANIFEST.json',root.name+'/MANIFEST.json')
        with zipfile.ZipFile(dest) as z:
            assert z.testzip() is None
            for f in manifest['files']:assert hashlib.sha256(z.read(root.name+'/'+f['path'])).hexdigest()==f['sha256']
        print(json.dumps({'archive':str(dest),'sha256':digest(dest),'files':len(manifest['files']),'bytes':dest.stat().st_size},ensure_ascii=False))
    elif a.op=='install':
        dest=Path(a.destination).resolve()
        if dest.exists():raise FileExistsError('Destination exists; compare/backup it explicitly before updating')
        manifest=json.loads((root/'MANIFEST.json').read_text(encoding='utf8'));verify(root,manifest)
        dest.mkdir(parents=True)
        for f in manifest['files']:
            target=dest/f['path'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/f['path'],target)
        shutil.copy2(root/'MANIFEST.json',dest/'MANIFEST.json');verify(dest,manifest)
        print(json.dumps({'installed':str(dest),'verified_files':len(manifest['files'])},ensure_ascii=False))
    else:
        directory=Path(a.directory).resolve() if a.directory else root;manifest=json.loads((directory/'MANIFEST.json').read_text(encoding='utf8'));verify(directory,manifest);print('Verified',len(manifest['files']),'files:',directory)
if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8')
    main()
