"""Versioned project options. No model or installed skill is modified."""
import argparse, copy, datetime, json, math
from pathlib import Path

LEGACY_HARD = {
    'minimal_equal_pixels': True,
    'no_pixel_stretch': True,
    'eye_cards_require_permission_except_confirmed_statue': True,
    'no_cylinder_substitution_for_bevels': True,
    'firearms_mc_game_props_only': True,
}
HARD = {**LEGACY_HARD, 'all_pixel_styles_equal_density': True,
        'no_wholesale_overwrite_of_manual_edits': True}

def defaults():
    return {'version':2, 'model_id':'', 'scope':[], 'protected_uuids':[],
        'style':'minimal_pixel', 'pixel_size':None,
        'object':{'kind':'unknown','confirmed':False,'evidence':''},
        'geometry':{'mode':'cube','detail_mode':'undecided','priority':'silhouette_and_seams','preserve_sharp_bends':True},
        'appearance':{'contrast':1.0,'saturation':1.0,'gradient_steps':None},
        'animation':{'enabled':False,'fps':30},
        'semantics':{}, 'eye_review':{'complete':False,'evidence':''},
        'eye_card_permissions':[], 'card_elements':[], 'construction':{},
        'logical_pixel_scale':{}, 'hard_rules':copy.deepcopy(HARD), 'history':[]}

def validate(c):
    # Upgrade a known complete v1 schema in memory, never rewrite the input file.
    if c.get('version') == 1 and c.get('hard_rules') == LEGACY_HARD:
        c=copy.deepcopy(c);c['version']=2;c['hard_rules']=copy.deepcopy(HARD)
        c.setdefault('geometry',{}).setdefault('detail_mode','undecided')
    if c.get('version') != 2: raise ValueError('Unsupported project options version')
    if c.get('hard_rules') != HARD: raise ValueError('Hard rules cannot be disabled by options')
    if c.get('geometry',{}).get('detail_mode') not in {'undecided','high_detail','low_detail'}:
        raise ValueError('Choose undecided, high_detail or low_detail for geometry.detail_mode')
    if c.get('style') not in {'minimal_pixel','aged_pixel','anime_pixel','source_pixel'}:
        raise ValueError('Unknown style')
    if c.get('pixel_size') is not None and (not isinstance(c['pixel_size'],(int,float)) or isinstance(c['pixel_size'],bool) or not math.isfinite(c['pixel_size']) or c['pixel_size']<=0):
        raise ValueError('pixel_size must be finite and positive, or null pending measurement')
    obj=c.get('object',{})
    if obj.get('kind') not in {'unknown','character','creature','statue','prop'}: raise ValueError('Unknown object kind')
    if obj.get('confirmed') and (obj.get('kind')=='unknown' or not obj.get('evidence','').strip()): raise ValueError('Confirmed object requires evidence')
    if c.get('eye_review',{}).get('complete') and not c['eye_review'].get('evidence','').strip(): raise ValueError('Eye review requires evidence')
    if any(s not in {'eye','eyelid','eyelash','hair','other','unknown'} for s in c.get('semantics',{}).values()): raise ValueError('Invalid element semantics')
    for p in c.get('eye_card_permissions',[]):
        if not all(p.get(k) for k in ('uuid','model_id','evidence')): raise ValueError('Eye-card permission needs UUID, model ID and user evidence')
        if p['model_id']!=c.get('model_id'): raise ValueError('Permission belongs to another model')
    for n in c.get('logical_pixel_scale',{}).values():
        if not isinstance(n,int) or isinstance(n,bool) or n<1: raise ValueError('Logical scale is a positive integer')
    if c.get('animation',{}).get('fps',0)<=0: raise ValueError('FPS must be positive')
    return c

def merge(a,b):
    result=copy.deepcopy(a)
    for k,v in b.items():
        if k not in result: raise ValueError('Unknown option: '+k)
        if isinstance(result[k],dict) and isinstance(v,dict) and k not in {'semantics','logical_pixel_scale','construction'}:
            result[k]=merge(result[k],v)
        else: result[k]=copy.deepcopy(v)
    return result

def update(c,patch,reason):
    c=validate(c)
    if any(k in patch for k in ('version','hard_rules','history')): raise ValueError('Reserved fields cannot be patched')
    if not reason.strip(): raise ValueError('State the user request or adjustment reason')
    result=merge(c,patch);validate(result)
    result['history'].append({'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reason':reason,'patch':patch})
    return result

def read(p): return json.loads(Path(p).read_text('utf-8-sig'))
def write_new(p,c):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f: json.dump(c,f,ensure_ascii=False,indent=2,allow_nan=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest='op',required=True)
    q=sp.add_parser('init');q.add_argument('output')
    q=sp.add_parser('show');q.add_argument('input')
    q=sp.add_parser('set');q.add_argument('input');q.add_argument('--patch',required=True);q.add_argument('--output',required=True);q.add_argument('--reason',required=True)
    a=p.parse_args()
    try:
        if a.op=='init':write_new(a.output,defaults());print(a.output)
        elif a.op=='show':print(json.dumps(validate(read(a.input)),ensure_ascii=False,indent=2))
        else:write_new(a.output,update(read(a.input),read(a.patch),a.reason));print(a.output)
    except (ValueError,OSError,TypeError) as e:p.exit(2,str(e)+'\n')
if __name__=='__main__':main()
