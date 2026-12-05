"""Behavior checks for normal ambiguity, shared-node budgets and protected pixels."""
import base64,copy,io,unittest
import numpy as np
from PIL import Image
from wing_surface_utils import orient_sampling_normal,fit_shared_grid
from check_protected_region import compare

def texture(a):
 b=io.BytesIO();Image.fromarray(a).save(b,format='PNG');return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()

def model():
 a=np.full((4,4,4),255,np.uint8)
 return {'resolution':{'width':4,'height':4},'textures':[{'uuid':'texture','source':texture(a)}],
 'outliner':[{'name':'parent','uuid':'p','rotation':[0,0,0],'children':[{'name':'head','uuid':'h','children':['cube']}]}],
 'elements':[{'uuid':'cube','type':'cube','from':[0,0,0],'to':[1,1,1],'faces':{'south':{'texture':0,'uv':[0,0,2,2]}}}]}

class Tests(unittest.TestCase):
 def test_mirrored_normal(self):
  n=np.array([.3,.5,.8]);self.assertTrue(np.allclose(orient_sampling_normal(n,[0,1,0]),orient_sampling_normal(-n,[0,1,0])))
 def test_ambiguous_normal(self):
  with self.assertRaises(ValueError):orient_sampling_normal([1,0,0],[0,1,0])
 def test_shared_nodes(self):
  xy=[[0,0],[0,1],[1,0],[1,1],[2,0],[2,1]];z=[0,0,1,1.2,2,2.3]
  r=fit_shared_grid(xy,z,[[0,1,2,3],[2,3,4,5]],.2)
  self.assertEqual(r['merged_cells'],[0,1]);self.assertLess(r['max_planarity_residual'],1e-10);self.assertLessEqual(r['max_displacement'],.2)
 def test_budget_rejects_warp(self):
  r=fit_shared_grid([[0,0],[0,1],[1,0],[1,1]],[0,0,0,20],[[0,1,2,3]],.1)
  self.assertEqual(r['merged_cells'],[]);self.assertEqual(r['heights'],[0,0,0,20])
 def test_nonrectangle_rejected(self):
  with self.assertRaises(ValueError):fit_shared_grid([[0,0],[0,1],[1,0],[2,2]],[0]*4,[[0,1,2,3]],1)
 def test_protected_geometry(self):
  a=model();b=copy.deepcopy(a);b['elements'][0]['to'][0]=2;self.assertFalse(compare(a,b,'head')['valid'])
 def test_protected_pixels(self):
  a=model();b=copy.deepcopy(a);im=np.full((4,4,4),255,np.uint8);im[0,0]=[0,0,0,0];b['textures'][0]['source']=texture(im)
  self.assertFalse(compare(a,b,'head')['valid'])
 def test_unrelated_atlas_pixels(self):
  a=model();b=copy.deepcopy(a);im=np.full((4,4,4),255,np.uint8);im[3,3]=[0,0,0,0];b['textures'][0]['source']=texture(im)
  self.assertTrue(compare(a,b,'head')['valid']);self.assertFalse(compare(a,b,'head',True)['valid'])
 def test_ancestor_rotation(self):
  a=model();b=copy.deepcopy(a);b['outliner'][0]['rotation'][0]=10;self.assertFalse(compare(a,b,'head')['valid'])

if __name__=='__main__':unittest.main()
