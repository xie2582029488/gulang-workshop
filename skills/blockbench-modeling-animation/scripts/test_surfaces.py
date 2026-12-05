"""Geometric regression cases for single-layer and mixed-model helpers."""
import base64,copy,io,json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from model_audit import audit
from surface_tools import single_layer,consolidate
from cube_math import rotation
from package_skill import verify,digest

def fixture():
    b=io.BytesIO();Image.new('RGBA',(8,8),(93,88,77,255)).save(b,format='PNG')
    t={'uuid':'tex','source':'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode(),'width':8,'height':8,'uv_width':8,'uv_height':8}
    def card(uid,x):return {'uuid':uid,'name':uid,'type':'cube','from':[x,0,-.01],'to':[x+2,3,.01],'origin':[0,0,0],'rotation':[0,90,0],'faces':{'north':{'texture':0,'uv':[8,0,0,8]},'south':{'texture':0,'uv':[0,0,8,8]}}}
    keep={'uuid':'face','name':'protected','type':'mesh','origin':[0,0,0],'vertices':{'a':[0,0,0],'b':[1,0,0],'c':[0,1,0]},'faces':{'f':{'vertices':['a','b','c'],'uv':{'a':[0,0],'b':[1,0],'c':[0,1]},'texture':'tex'}}}
    return {'meta':{'model_format':'free'},'elements':[card('c1',0),card('c2',3),keep],'outliner':['c1','c2','face'],'textures':[t]}

class Regression(unittest.TestCase):
    def test_real_single_layer_then_merge_preserves_non_target(self):
        m=fixture();protected=copy.deepcopy(m['elements'][2]);textures=copy.deepcopy(m['textures'])
        self.assertEqual(audit(m,.03,'double')['thin_opposite_faces'][0]['thickness'],.02)
        single_layer(m,['c1','c2'],.03)
        self.assertEqual(audit(m)['total_triangles'],5)
        self.assertEqual(audit(m)['zero_thickness_cards'],2)
        consolidate(m,['c1','c2'],'seams');self.assertEqual(audit(m)['total_triangles'],5)
        self.assertEqual(m['elements'][0],protected);self.assertEqual(m['textures'],textures)
        mesh=m['elements'][1];self.assertEqual(len(mesh['faces']),2)
        # 90-degree Y rotation maps the first card's x interval [0,2] to world z [-2,0].
        v=np.array(list(mesh['vertices'].values())[:4]);self.assertTrue(np.allclose(v[:,0],0,atol=1e-10));self.assertEqual(round(v[:,2].min(),8),-2)
        f=next(iter(mesh['faces'].values()));p=np.array([mesh['vertices'][k] for k in f['vertices']]);normal=np.cross(p[1]-p[0],p[2]-p[0]);self.assertGreater(normal[0],0)
        self.assertEqual(set(tuple(x) for x in f['uv'].values()),{(0,0),(8,0),(8,8),(0,8)})
    def test_hidden_selection_and_user_deletion_refused(self):
        m=fixture()
        with self.assertRaises(ValueError):consolidate(m,['c1','deleted'],'x')
        m['elements'][0]['visibility']=False
        with self.assertRaises(ValueError):consolidate(m,['c1','c2'],'x')
    def test_solid_is_not_flattened(self):
        m=fixture();m['elements'][0]['to'][2]=1
        with self.assertRaises(ValueError):single_layer(m,['c1'],.03)
    def test_rotation_and_group_transform_refused(self):
        m=fixture();m['elements'][0]['faces']['south']['rotation']=90
        with self.assertRaises(ValueError):consolidate(m,['c1','c2'],'x')
        m=fixture();m['groups']=[{'uuid':'g','rotation':[0,30,0]}]
        with self.assertRaises(ValueError):consolidate(m,['c1','c2'],'x')
    def test_malformed_mesh_and_duplicate_refs(self):
        m=fixture();m['elements'][2]['faces']['f']['vertices'][0]='missing';self.assertFalse(audit(m)['valid'])
        m=fixture();m['outliner'].append('c1');self.assertFalse(audit(m)['valid'])
    def test_manifest_catches_stale_extra_files(self):
        with tempfile.TemporaryDirectory(prefix='surface-regression-',dir=Path.cwd()) as d:
            root=Path(d);f=root/'SKILL.md';f.write_text('x');manifest={'files':[{'path':'SKILL.md','sha256':digest(f)}]};verify(root,manifest)
            (root/'stale.py').write_text('x')
            with self.assertRaises(ValueError):verify(root,manifest)
if __name__=='__main__':unittest.main()
