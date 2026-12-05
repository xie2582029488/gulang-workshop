"""Regression checks for shared lighting and anonymous reference integrity."""
import base64,io,json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from lighting_plan import plan,analyze_image
from lighting_field import evaluate
from reference_templates import verify,ROOT

class LightingTests(unittest.TestCase):
 def test_material_and_cue_selection(self):
  cloth=plan({'materials':[{'kind':'cloth'}]});metal=plan({'materials':[{'kind':'metal'}]})
  self.assertEqual(cloth['lights'][0]['type'],'area');self.assertEqual(metal['lights'][0]['type'],'point')
  self.assertGreater(metal['light_count'],cloth['light_count'])
  sunset=plan({'cues':{'source':'sunset'}})['lights'][0]
  self.assertEqual(sunset['type'],'directional');self.assertGreater(sunset['color_srgb'][0],sunset['color_srgb'][2])
  strip=plan({'cues':{'source':'strip','color':[.8,.9,1]}})['lights'][0]
  self.assertGreaterEqual(strip['size'][0]/strip['size'][1],4);self.assertEqual(strip['color_srgb'],[.8,.9,1])

 def test_image_evidence_and_exclusion(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);im=np.full((64,64,3),24,np.uint8);im[4:24,4:40]=[255,225,190];im[34:60,40:60]=[220,40,30]
   Image.fromarray(im).save(root/'reference.png')
   a=analyze_image({'path':'reference.png','highlight_roi':[0,0,.65,.5],'neutral_highlight':True},root)
   self.assertTrue(a['light_color_reliable']);self.assertLess(a['center'][1],.5)
   b=analyze_image({'path':'reference.png','highlight_roi':[0,0,.65,.5]},root)
   self.assertFalse(b['light_color_reliable'])
   c=analyze_image({'path':'reference.png','exclude_rois':[[0,0,.65,.5]]},root)
   self.assertGreater(c['center'][1],.5)
   p=plan({'references':[{'path':'reference.png'}]},root)
   self.assertEqual(p['lights'][0]['color_srgb'],[1.,.98,.95])
   Image.new('RGB',(16,16),'white').save(root/'flat.png')
   self.assertFalse(analyze_image({'path':'flat.png','neutral_highlight':True},root)['light_color_reliable'])

 def test_invalid_inputs(self):
  for data in [{'materials':[]},{'model_height':0},{'pixel_pitch':float('nan')},{'materials':[{'kind':'cloth','roughness':2}]},{'cues':{'color':[1,2,0]}},{'cues':{'source':'unknown'}},{'emitters':[{'position':[0,0,0],'color_srgb':[1,1,1],'influence_uuids':'hand'}]}]:
   with self.assertRaises(ValueError):plan(data)

 def fixture(self,typ='point',role='key'):
  return {'ambient_linear':0,'lights':[{'type':typ,'shape':typ,'role':role,'position':[0,0,10],'target':[0,0,0],'size':[0,0],'range':20,'intensity':1,'color_srgb':[1,1,1]}]}

 def test_distance_and_visibility(self):
  pts=[[0,0,0],[0,0,-20]];normals=[[0,0,1]]*2
  f,status=evaluate(pts,normals,self.fixture());self.assertGreater(f[0,0],f[1,0]);self.assertFalse(status['occlusion_evaluated'])
  f,_=evaluate(pts,normals,self.fixture('directional'));np.testing.assert_allclose(f[0],f[1])
  f,status=evaluate(pts,normals,self.fixture(),visibility=lambda p,t,l:[0,1]);self.assertEqual(f[0,0],0);self.assertTrue(status['occlusion_evaluated'])
  with self.assertRaises(ValueError):evaluate(pts,normals,self.fixture(),visibility=lambda p,t,l:[-1,2])

 def test_local_emission_scope(self):
  p=self.fixture(role='local_emission');p['lights'][0]['influence_uuids']=['hand']
  f,_=evaluate([[0,0,0],[0,0,0],[0,0,-30]],[[0,0,1]]*3,p,element_uuids=['hand','face','hand'])
  self.assertGreater(f[0,0],0);self.assertEqual(f[1,0],0);self.assertEqual(f[2,0],0)
  with self.assertRaises(ValueError):evaluate([[0,0,0]],[[0,0,1]],p)
  with self.assertRaises(ValueError):evaluate([[0,0,0]],[[0,0,1]],p,element_uuids=[])

 def test_area_samples(self):
  for shape in ['rectangle','disk']:
   p=plan({'cues':{'source':'window'}});p['lights']=p['lights'][:1];p['lights'][0]['shape']=shape
   targets=[]
   def visible(points,target,light):targets.append(target.copy());return np.ones(len(points))
   f,info=evaluate([[0,0,0]],[[0,0,-1]],p,visible)
   self.assertEqual(info['samples'],4);self.assertTrue(np.isfinite(f).all());self.assertEqual(len({tuple(t[0]) for t in targets}),4)

class TemplateTests(unittest.TestCase):
 def test_integrity_structure_and_pixel_pitch(self):
  manifest=verify();self.assertEqual(len(manifest['templates']),6)
  for entry in manifest['templates']:
   m=json.loads((ROOT/entry['file']).read_text('utf8'));els=m['elements'];ids=[e['uuid'] for e in els];gids=[g['uuid'] for g in m['groups']]
   self.assertEqual(len(ids+gids),len(set(ids+gids)));self.assertEqual(len(els),entry['cube_count'])
   refs=[]
   def walk(nodes):
    for n in nodes:
     if isinstance(n,str):refs.append(n)
     else:self.assertIn(n['uuid'],gids);walk(n['children'])
   walk(m['outliner']);self.assertCountEqual(refs,ids)
   for t in m['textures']:
    self.assertTrue(t['source'].startswith('data:image/png;base64,'));im=Image.open(io.BytesIO(base64.b64decode(t['source'].split(',',1)[1])));im.load()
    self.assertEqual(im.size,(t['uv_width'],t['uv_height']));self.assertNotIn('path',t)
   for e in els:
    self.assertEqual(e['type'],'cube');size=np.array(e['to'])-e['from'];self.assertTrue((size>0).all());self.assertFalse(e.get('inflate',0))
    for face,axes in [('north',(0,1)),('south',(0,1)),('east',(2,1)),('west',(2,1)),('up',(0,2)),('down',(0,2))]:
     uv=e['faces'][face]['uv'];dims=np.abs(np.array(uv[2:])-uv[:2]);np.testing.assert_allclose(dims*entry['pixel_pitch'],size[list(axes)],atol=1e-7)

if __name__=='__main__':unittest.main(verbosity=2)
