"""Minimal Streamable HTTP MCP client; no Blockbench package dependency."""
import argparse,base64,json,sys,urllib.request
from pathlib import Path

class Client:
    def __init__(self,url):
        self.url=url;self.session=None;self.counter=0
        self.rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'cube-pixel-workflow','version':'1'}})
        self.rpc('notifications/initialized',{},notification=True)
    def rpc(self,method,params=None,notification=False):
        self.counter+=1;payload={'jsonrpc':'2.0','method':method,'params':params or {}}
        if not notification:payload['id']=self.counter
        headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
        if self.session:headers['Mcp-Session-Id']=self.session
        req=urllib.request.Request(self.url,json.dumps(payload).encode('utf8'),headers)
        with urllib.request.urlopen(req,timeout=60) as r:
            self.session=r.headers.get('mcp-session-id',self.session)
            if notification:return None
            if 'text/event-stream' in r.headers.get('content-type',''):
                result=None
                for line in r:
                    if line.startswith(b'data: '):
                        candidate=json.loads(line[6:])
                        if candidate.get('id')==payload['id']:result=candidate;break
                if result is None:raise RuntimeError('MCP stream ended without matching response')
            else:result=json.load(r)
        if result.get('error') or result.get('result',{}).get('isError'):raise RuntimeError(json.dumps(result,ensure_ascii=False))
        return result.get('result',{})
    def tool(self,name,args=None):return self.rpc('tools/call',{'name':name,'arguments':args or {}})

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url',required=True,help='Observed local MCP endpoint, e.g. http://127.0.0.1:3000/bb-mcp')
    sp=p.add_subparsers(dest='op',required=True)
    sp.add_parser('tools');sp.add_parser('inspect')
    s=sp.add_parser('snapshot');s.add_argument('output');g=s.add_mutually_exclusive_group(required=True);g.add_argument('--expect-project');g.add_argument('--expect-uuid')
    s=sp.add_parser('select');s.add_argument('--uuid',required=True)
    s=sp.add_parser('open');s.add_argument('input')
    s=sp.add_parser('call');s.add_argument('tool');s.add_argument('--args-file',help='JSON arguments; inspect tools schema first')
    s=sp.add_parser('capture');s.add_argument('output');s.add_argument('--view',default='active');s.add_argument('--expect-uuid')
    a=p.parse_args();c=Client(a.url)
    if a.op=='tools':r=c.rpc('tools/list')
    elif a.op=='inspect':
        r=c.tool('risky_eval',{'code':'({active:Project?{uuid:Project.uuid,name:Project.name,path:Project.save_path,saved:Project.saved,format:Format.id,euler_order:Format.euler_order,elements:Outliner.elements.length,cubes:Cube.all.length,meshes:Mesh.all.length,material_sides:[...new Set(Outliner.elements.flatMap(e=>e.mesh?(Array.isArray(e.mesh.material)?e.mesh.material:[e.mesh.material]).filter(Boolean).map(m=>m.side):[]))]}:null,projects:ModelProject.all.map(p=>({name:p.name,path:p.save_path,saved:p.saved,uuid:p.uuid}))})'})
    elif a.op=='snapshot':
        path=Path(a.output).resolve()
        if path.exists():raise FileExistsError(path)
        path.parent.mkdir(parents=True,exist_ok=True)
        key='uuid' if a.expect_uuid else 'name';expected=a.expect_uuid or a.expect_project
        code="(()=>{if(!Project||Project[KEY]!==EXPECTED)throw new Error('Unexpected active project');const m=Codecs.project.compile({raw:true});require('fs').writeFileSync(PATH,JSON.stringify(m),'utf8');return {uuid:Project.uuid,name:Project.name,elements:m.elements.length};})()"
        r=c.tool('risky_eval',{'code':code.replace('KEY',json.dumps(key)).replace('EXPECTED',json.dumps(expected)).replace('PATH',json.dumps(path.as_posix()))})
        if not path.exists():raise RuntimeError('Snapshot not found on local filesystem')
    elif a.op=='select':
        code="(()=>{const p=ModelProject.all.find(p=>p.uuid===UUID);if(!p)throw Error('Project UUID not found');p.select();return {uuid:Project.uuid,name:Project.name,cubes:Cube.all.length,meshes:Mesh.all.length};})()"
        r=c.tool('risky_eval',{'code':code.replace('UUID',json.dumps(a.uuid))})
    elif a.op=='open':
        path=Path(a.input).resolve();json.loads(path.read_text(encoding='utf-8-sig'))
        code="(()=>{const p=PATH;Codecs.project.load(JSON.parse(require('fs').readFileSync(p,'utf8')),{path:p});return {uuid:Project.uuid,name:Project.name,elements:Outliner.elements.length};})()"
        r=c.tool('risky_eval',{'code':code.replace('PATH',json.dumps(path.as_posix()))})
    elif a.op=='capture':
        path=Path(a.output)
        if path.exists():raise FileExistsError(path)
        if a.expect_uuid:c.tool('risky_eval',{'code':"(()=>{if(!Project||Project.uuid!=="+json.dumps(a.expect_uuid)+")throw Error('Project changed before capture');return true;})()"})
        r=c.tool('capture_screenshot',{'view':a.view});images=[b for b in r.get('content',[]) if b.get('type')=='image']
        if not images:raise RuntimeError('No image returned')
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(base64.b64decode(images[0]['data']));r={'saved':str(path)}
    else:r=c.tool(a.tool,json.loads(Path(a.args_file).read_text(encoding='utf-8-sig')) if a.args_file else {})
    print(json.dumps(r,ensure_ascii=False,indent=2))

if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8')
    main()
