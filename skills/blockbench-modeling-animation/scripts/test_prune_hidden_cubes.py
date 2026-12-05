"""Adversarial geometry/transparency regressions; no production model writes."""
import base64,copy,io,json,tempfile,unittest,subprocess,sys
from pathlib import Path
import numpy as np
from PIL import Image
from prune_hidden_cubes import plan,certify
from cube_math import obb

def cube(uid,c,size,rotation=None):
    c=np.array(c);h=np.array(size)/2
    return {'uuid':uid,'name':uid,'type':'cube','from':(c-h).tolist(),'to':(c+h).tolist(),'origin':c.tolist(),'rotation':rotation or [0,0,0],'faces':{s:{'texture':0,'uv':[0,0,2,2]} for s in ['north','south','east','west','up','down']}}
def model(es):
    b=io.BytesIO();Image.new('RGBA',(2,2),(120,90,60,255)).save(b,format='PNG')
    return {'elements':es,'outliner':[e['uuid'] for e in es],'resolution':{'width':2,'height':2},'textures':[{'uuid':'texture','source':'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode(),'uv_width':2,'uv_height':2}]}

class Tests(unittest.TestCase):
    def test_rotated_hidden_tooth(self):
        m=model([cube('jaw',[0,0,0],[10,10,10],[0,0,23]),cube('tooth',[0,0,0],[1,2,1],[20,30,40])]);old=copy.deepcopy(m)
        out,r=plan(m);self.assertEqual([x['uuid'] for x in out['elements']],['jaw']);self.assertEqual(m,old);self.assertEqual(out['textures'],m['textures']);self.assertEqual(out['outliner'],['jaw'])
    def test_union_overlap_without_single_host(self):
        m=model([cube('left',[-1.4,0,0],[3.2,5,5]),cube('right',[1.4,0,0],[3.2,5,5]),cube('core',[0,0,0],[4,1,1])]);out,r=plan(m)
        self.assertEqual(r['removed_count'],1);self.assertEqual(set(r['removed'][0]['opaque_retained_hosts']),{'left','right'})
    def test_corners_covered_but_center_hole(self):
        g=obb(cube('target',[0,0,0],[4,4,4]));hosts=[(str(i),obb(cube(str(i),p,[1,1,1]))) for i,p in enumerate([[x,y,z] for x in [-2,2] for y in [-2,2] for z in [-2,2]])]
        yes,_,_=certify(g,hosts,max_depth=9);self.assertFalse(yes)
    def test_tip_protruding_preserved(self):
        _,r=plan(model([cube('jaw',[0,0,0],[10,10,10]),cube('tip',[4.8,0,0],[2,1,1])]))
        self.assertEqual(r['removed_count'],0)
    def test_transparent_host_preserved(self):
        m=model([cube('crystal',[0,0,0],[10,10,10]),cube('inner',[0,0,0],[1,1,1])]);b=io.BytesIO();Image.new('RGBA',(2,2),(130,50,220,118)).save(b,format='PNG');m['textures'][0]['source']='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
        self.assertEqual(plan(m)[1]['removed_count'],0)
    def test_alpha_hole_host_preserved(self):
        m=model([cube('shell',[0,0,0],[10,10,10]),cube('inner',[0,0,0],[1,1,1])]);im=Image.new('RGBA',(2,2),(90,90,90,255));im.putpixel((1,1),(90,90,90,0));b=io.BytesIO();im.save(b,format='PNG');m['textures'][0]['source']='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
        self.assertEqual(plan(m)[1]['removed_count'],0)
    def test_open_face_host_preserved(self):
        m=model([cube('shell',[0,0,0],[10,10,10]),cube('inner',[0,0,0],[1,1,1])]);m['elements'][0]['faces']['north']['texture']=None
        self.assertEqual(plan(m)[1]['removed_count'],0)
    def test_zero_thickness_not_deleted(self):
        _,r=plan(model([cube('jaw',[0,0,0],[10,10,10]),cube('card',[0,0,0],[1,1,0])]))
        self.assertEqual(r['removed_count'],0)
    def test_protected_anchor_preserved(self):
        _,r=plan(model([cube('jaw',[0,0,0],[10,10,10]),cube('anchor',[0,0,0],[1,1,1])]),protect=['anchor']);self.assertEqual(r['removed_count'],0)
    def test_no_circular_deletions(self):
        out,r=plan(model([cube('outer',[0,0,0],[10,10,10]),cube('middle',[0,0,0],[5,5,5]),cube('small',[0,0,0],[1,1,1])]))
        remaining={e['uuid'] for e in out['elements']}
        for proof in r['removed']:self.assertTrue(set(proof['opaque_retained_hosts'])<=remaining)
    def test_groups_and_animation(self):
        m=model([cube('body',[0,0,0],[10,10,10]),cube('finger',[0,0,0],[1,1,1])]);m['outliner']=[{'uuid':'a','children':['body']},{'uuid':'b','children':['finger']}]
        self.assertEqual(plan(m)[1]['removed_count'],0);self.assertEqual(plan(m,cross_groups=True)[1]['removed_count'],1)
        m['animations']=[{'name':'idle'}]
        with self.assertRaises(ValueError):plan(m,cross_groups=True)
        m.pop('animations');m['outliner'][0]['rotation']=[0,20,0]
        with self.assertRaises(ValueError):plan(m)
    def test_cli_no_source_overwrite(self):
        with tempfile.TemporaryDirectory(prefix='creature-prune-test-',dir=Path.cwd()) as d:
            assert Path(d).resolve().parent==Path.cwd().resolve()
            p=Path(d);src=p/'source.bbmodel';src.write_text(json.dumps(model([cube('body',[0,0,0],[10,10,10]),cube('tooth',[0,0,0],[1,1,1])])));before=src.read_bytes()
            script=str(Path(__file__).with_name('prune_hidden_cubes.py'))
            run=subprocess.run([sys.executable,'-B',script,str(src),'--report',str(p/'report.json'),'--output',str(p/'candidate.bbmodel')],capture_output=True)
            self.assertEqual(run.returncode,0,run.stderr);self.assertEqual(src.read_bytes(),before);self.assertEqual(len(json.loads((p/'candidate.bbmodel').read_text())['elements']),1)
            again=subprocess.run([sys.executable,'-B',script,str(src),'--report',str(p/'new-report.json'),'--output',str(src)],capture_output=True)
            self.assertNotEqual(again.returncode,0);self.assertEqual(src.read_bytes(),before)

if __name__=='__main__':unittest.main(verbosity=2)
