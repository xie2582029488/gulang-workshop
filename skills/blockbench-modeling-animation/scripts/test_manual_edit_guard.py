"""Behavior tests for user geometry, deletion, paint, alpha, parent and motion preservation."""
import base64,copy,io,unittest
import numpy as np
from PIL import Image
from manual_edit_guard import check

def encode(a,compress=6):
    b=io.BytesIO();Image.fromarray(a).save(b,format='PNG',compress_level=compress)
    return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
def fixture():
    a=np.full((8,8,4),[80,100,120,255],dtype='uint8')
    return {'resolution':{'width':8,'height':8},'textures':[{'uuid':'tex','name':'skin','source':encode(a),'uv_width':8,'uv_height':8}],
      'elements':[{'uuid':'hand','name':'hand','from':[0,0,0],'to':[2,2,2],'faces':{'north':{'uv':[0,0,2,2],'texture':0}}}],
      'outliner':[{'uuid':'arm','name':'arm','children':['hand']}],'animations':[]}
def paint(m,pixels):
    a=np.full((8,8,4),[80,100,120,255],dtype='uint8')
    for y,x,color in pixels:a[y,x]=color
    m['textures'][0]['source']=encode(a)

class Tests(unittest.TestCase):
    def test_manual_position_kept_with_independent_change(self):
        b=fixture();l=copy.deepcopy(b);l['elements'][0]['from'][0]=.5;c=copy.deepcopy(l);c['elements'][0]['name']='new hand'
        self.assertEqual(check(b,l,c)['status'],'pass_preservation')
    def test_wholesale_rebuild_loses_hand_position(self):
        b=fixture();l=copy.deepcopy(b);l['elements'][0]['origin']=[1,2,3]
        self.assertEqual(check(b,l,b)['status'],'fail')
    def test_manual_delete_cannot_resurrect(self):
        b=fixture();l=copy.deepcopy(b);l['elements']=[];l['outliner'][0]['children']=[]
        self.assertEqual(check(b,l,b)['status'],'fail')
    def test_manual_added_element_must_survive(self):
        b=fixture();l=copy.deepcopy(b);q=copy.deepcopy(l['elements'][0]);q['uuid']='accessory';l['elements'].append(q);l['outliner'][0]['children'].append('accessory')
        self.assertEqual(check(b,l,b)['status'],'fail')
    def test_paint_merge_preserves_changed_pixels_not_entire_texture(self):
        b=fixture();l=copy.deepcopy(b);paint(l,[(1,1,[200,210,220,255])]);c=copy.deepcopy(l)
        paint(c,[(1,1,[200,210,220,255]),(4,5,[50,60,70,255])]);r=check(b,l,c)
        self.assertEqual(r['status'],'pass_preservation');self.assertEqual(r['manual_pixels_checked'],1)
        r=check(b,l,b);self.assertEqual(r['status'],'fail');self.assertEqual(r['conflicts'][0]['pixels'],1)
    def test_alpha_edit_preserved(self):
        b=fixture();l=copy.deepcopy(b);paint(l,[(2,2,[80,100,120,0])]);r=check(b,l,b)
        self.assertEqual(r['status'],'fail');self.assertEqual(r['conflicts'][0]['alpha_pixels'],1)
    def test_png_reencoding_is_not_manual_paint(self):
        b=fixture();l=copy.deepcopy(b);a=np.full((8,8,4),[80,100,120,255],dtype='uint8');l['textures'][0]['source']=encode(a,0)
        self.assertNotEqual(b['textures'][0]['source'],l['textures'][0]['source'])
        self.assertEqual(check(b,l,b)['manual_pixels_checked'],0)
    def test_repacked_uv_requires_review(self):
        b=fixture();l=copy.deepcopy(b);paint(l,[(1,1,[1,2,3,255])]);c=copy.deepcopy(l);c['elements'][0]['faces']['north']['uv']=[2,2,4,4]
        self.assertEqual(check(b,l,c)['status'],'needs_review')
    def test_parent_changes_are_protected(self):
        b=fixture();l=copy.deepcopy(b);l['outliner'][0]['children']=[];l['outliner'].append({'uuid':'wrist','name':'wrist','children':['hand']})
        self.assertEqual(check(b,l,b)['status'],'fail')
    def test_native_inline_and_separate_group_forms(self):
        b=fixture();l=copy.deepcopy(b);l['groups']=[{'uuid':'arm','name':'arm','origin':[0,0,0],'rotation':[0,0,0],'visibility':True}];l['outliner']=[{'uuid':'arm','children':['hand']}]
        l['elements'][0]['faces']['north']['rotation']=0
        self.assertEqual(check(b,l,b)['status'],'pass_preservation')
    def test_animation_edit_is_not_discarded(self):
        b=fixture();b['animations']=[{'uuid':'anim','name':'swing','length':1,'animators':{'arm':{'keyframes':[{'time':0,'value':10}]}}}]
        l=copy.deepcopy(b);l['animations'][0]['animators']['arm']['keyframes'][0]['value']=20
        self.assertEqual(check(b,l,b)['status'],'fail')
    def test_missing_identity_is_not_silent_pass(self):
        b=fixture();b['textures'][0].pop('uuid')
        self.assertEqual(check(b,b,b)['status'],'needs_review')
    def test_external_texture_is_not_silent_pass(self):
        b=fixture();b['textures'][0]['source']='external.png'
        self.assertEqual(check(b,b,b)['status'],'needs_review')
    def test_duplicate_uuid_rejected(self):
        b=fixture();b['elements'].append(copy.deepcopy(b['elements'][0]))
        with self.assertRaises(ValueError):check(b,b,b)
if __name__=='__main__':unittest.main()
