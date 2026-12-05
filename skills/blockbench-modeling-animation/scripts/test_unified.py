"""Behavioral regression for policy state, texel mapping, eye representation and motion math."""
import base64,copy,io,json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from project_options import defaults,update,write_new,validate,LEGACY_HARD
from style_audit import audit
from motion_math import qm,fk,reduce,evaluate

def fixture():
 b=io.BytesIO();Image.new('RGBA',(16,16),(100,130,170,255)).save(b,format='PNG')
 m={'uuid':'model','resolution':{'width':16,'height':16},'textures':[{'uuid':'t','source':'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()}],
 'elements':[{'uuid':'body','name':'body','type':'cube','from':[0,0,0],'to':[2,2,2],
 'faces':{'south':{'texture':0,'uv':[0,0,2,2]}}}],'outliner':['body']}
 c=defaults();c.update(model_id='model',pixel_size=1,semantics={'body':'other'},eye_review={'complete':True,'evidence':'Reference has no eyes; body only'})
 return m,c

class Tests(unittest.TestCase):
 def test_every_pixel_style_rejects_mixed_density(self):
  for style in ['minimal_pixel','aged_pixel','anime_pixel','source_pixel']:
   with self.subTest(style=style):
    m,c=fixture();c['style']=style
    other=copy.deepcopy(m['elements'][0]);other['uuid']='other';other['faces']['south']['uv']=[0,0,4,4]
    m['elements'].append(other);m['outliner'].append('other');c['semantics']['other']='other'
    self.assertIn('unequal_pixel_size',[e['code'] for e in audit(m,c)['errors']])
 def test_detail_direction_does_not_grant_geometry_permissions(self):
  for mode in ['high_detail','low_detail']:
   c=update(defaults(),{'geometry':{'detail_mode':mode}},'User chose direction')
   self.assertEqual(c['geometry']['mode'],'cube');self.assertEqual(c['eye_card_permissions'],[])
   self.assertTrue(c['hard_rules']['all_pixel_styles_equal_density'])
 def test_legacy_options_upgraded_without_mutation(self):
  c=defaults();c['version']=1;c['hard_rules']=copy.deepcopy(LEGACY_HARD);del c['geometry']['detail_mode'];before=copy.deepcopy(c)
  new=validate(c);self.assertEqual(c,before);self.assertEqual(new['version'],2)
  self.assertEqual(new['geometry']['detail_mode'],'undecided')
  self.assertTrue(new['hard_rules']['no_wholesale_overwrite_of_manual_edits'])
  self.assertEqual(update(c,{'appearance':{'contrast':1.2}},'Requested contrast')['version'],2)
 def test_partial_or_weakened_legacy_rules_rejected(self):
  c=defaults();c['version']=1;c['hard_rules']=copy.deepcopy(LEGACY_HARD);c['hard_rules']['minimal_equal_pixels']=False
  with self.assertRaises(ValueError):validate(c)
 def test_unknown_detail_direction_rejected(self):
  with self.assertRaises(ValueError):update(defaults(),{'geometry':{'detail_mode':'automatic_mesh'}},'invalid')
 def test_square_passes(self):
  m,c=fixture();self.assertEqual(audit(m,c)['status'],'pass_numeric')
 def test_stretch_detected(self):
  m,c=fixture();m['elements'][0]['to'][0]=4
  self.assertIn('pixel_stretch_or_shear',[e['code'] for e in audit(m,c)['errors']])
 def test_uniform_but_wrong_size(self):
  m,c=fixture();m['elements'][0]['faces']['south']['uv']=[0,0,4,4]
  self.assertIn('unequal_pixel_size',[e['code'] for e in audit(m,c)['errors']])
 def test_rotation_and_mirror(self):
  m,c=fixture();e=m['elements'][0];e['to']=[4,2,2];e['rotation']=[20,10,35]
  e['faces']['south'].update(uv=[2,4,0,0],rotation=90)
  self.assertEqual(audit(m,c)['status'],'pass_numeric')
 def test_native_texture_uuid(self):
  m,c=fixture();m['elements'][0]['faces']['south']['texture']='t'
  self.assertEqual(audit(m,c)['status'],'pass_numeric')
 def test_inflate(self):
  m,c=fixture();m['elements'][0]['inflate']=1
  self.assertEqual(audit(m,c)['status'],'fail')
 def test_sheared_mesh(self):
  m,c=fixture();m['elements'][0]={'uuid':'body','type':'mesh','vertices':{'a':[0,0,0],'b':[2,0,0],'c':[3,2,0],'d':[1,2,0]},'faces':{'f':{'texture':0,'vertices':['a','b','c','d'],'uv':{'a':[0,0],'b':[2,0],'c':[2,2],'d':[0,2]}}}}
  self.assertIn('pixel_stretch_or_shear',[e['code'] for e in audit(m,c)['errors']])
 def test_undeclared_eye_requires_review(self):
  m,c=fixture();c['semantics']={};m['elements'][0]['name']='left eye'
  self.assertEqual(audit(m,c)['status'],'needs_review')
 def test_eye_card_forbidden_and_statue_exception(self):
  m,c=fixture();m['elements'][0]['to'][2]=0;c['semantics']={'body':'eye'}
  self.assertIn('unauthorized_eye_card',[e['code'] for e in audit(m,c)['errors']])
  c['object']={'kind':'statue','confirmed':True,'evidence':'User says statue'}
  self.assertEqual(audit(m,c)['status'],'pass_numeric')
 def test_unconfirmed_statue_not_exception(self):
  m,c=fixture();m['elements'][0]['to'][2]=0;c['semantics']={'body':'eye'};c['object']['kind']='statue'
  self.assertEqual(audit(m,c)['status'],'fail')
 def test_permission_bound_to_element(self):
  m,c=fixture();m['elements'][0]['to'][2]=0;c['semantics']={'body':'eye'}
  c['eye_card_permissions']=[{'uuid':'body','model_id':'model','evidence':'User explicitly permits eye card'}]
  self.assertEqual(audit(m,c)['status'],'pass_numeric')
  c['eye_card_permissions'][0]['model_id']='other'
  with self.assertRaises(ValueError):audit(m,c)
 def test_lash_permission_not_eye_permission(self):
  m,c=fixture();m['elements'][0]['to'][2]=0;c['semantics']={'body':'eye'}
  c['eye_card_permissions']=[{'uuid':'lash','model_id':'model','evidence':'User permits lashes'}]
  self.assertEqual(audit(m,c)['status'],'fail')
 def test_animated_not_claimed_static_success(self):
  m,c=fixture();m['animations']=[{'name':'move'}]
  self.assertEqual(audit(m,c)['status'],'needs_review')
 def test_logical_integer_upscale(self):
  m,c=fixture();c['logical_pixel_scale']={'t':2};m['elements'][0]['faces']['south']['uv']=[0,0,4,4]
  self.assertEqual(audit(m,c)['status'],'pass_numeric')
 def test_false_upscale_cannot_hide_finer_detail(self):
  m,c=fixture();c['logical_pixel_scale']={'t':2};m['elements'][0]['faces']['south']['uv']=[0,0,4,4]
  im=Image.new('RGBA',(16,16),(100,130,170,255));im.putpixel((1,1),(200,130,170,0));b=io.BytesIO();im.save(b,format='PNG')
  m['textures'][0]['source']='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
  self.assertIn('unproven_logical_upscale',[e['code'] for e in audit(m,c)['errors']])
 def test_hard_rules_cannot_be_patched(self):
  with self.assertRaises(ValueError):update(defaults(),{'hard_rules':{'no_pixel_stretch':False}},'optimize')
 def test_local_update_keeps_protection(self):
  c=defaults();c['protected_uuids']=['head'];d=update(c,{'appearance':{'contrast':1.2}},'increase contrast')
  self.assertEqual(d['protected_uuids'],['head']);self.assertEqual(c['appearance']['contrast'],1)
 def test_new_version_only(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'options.json';write_new(p,defaults())
   with self.assertRaises(FileExistsError):write_new(p,defaults())
 def test_fk_and_reduction_preserve_turn(self):
  r=np.broadcast_to(np.eye(3),(2,3,3));p=np.array([[0.,0,0],[1.,0,0]])
  w,_=fk(p,r,[-1,0]);self.assertTrue(np.allclose(w,p))
  v=np.array([[0.,0,0],[1.,0,0],[2.,1,0],[3.,0,0]])
  kept,err=reduce(v,np.arange(4),False,.01);self.assertIn(2,kept)
 def test_quaternion_sign_and_evaluate(self):
  q=np.array([0.,0,0,1]);self.assertTrue(np.allclose(qm(q),qm(-q)))
  keys=[{'time':0,'data_points':[{'x':'0','y':'0','z':'0'}]},{'time':1,'data_points':[{'x':'2','y':'0','z':'0'}]}]
  self.assertTrue(np.allclose(evaluate(keys,np.array([0,.5,1]),False)[:,0],[0,1,2]))
if __name__=='__main__':unittest.main()
