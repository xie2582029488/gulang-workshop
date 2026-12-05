"""Inspect or compact static free-format Cube bbmodels. Never overwrites input."""
import argparse,base64,copy,hashlib,io,json,math,sys
from pathlib import Path
import numpy as np
from PIL import Image
from cube_math import obb,face_frame,contains

def load(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def textures(m):
    out=[]
    for t in m.get('textures',[]):
        s=t.get('source','')
        if not s.startswith('data:image/png;base64,'):raise ValueError('Embedded PNG required; embed textures in Blockbench first')
        out.append(Image.open(io.BytesIO(base64.b64decode(s.split(',',1)[1]))).convert('RGBA'))
    return out
def refs(nodes):
    for n in nodes:
        if isinstance(n,str):yield n
        else:yield from refs(n.get('children',[]))
def groups(nodes):
    for n in nodes:
        if isinstance(n,dict):yield n;yield from groups(n.get('children',[]))
def region(m,ims,f):
    idx=f['texture']
    if not isinstance(idx,int) or not 0<=idx<len(ims):raise ValueError('Numeric texture indices required')
    im=ims[idx];t=m['textures'][idx];res=m.get('resolution',{})
    uw=t.get('uv_width') or res.get('width') or im.width;uh=t.get('uv_height') or res.get('height') or im.height
    uv=f['uv'];xs=[float(uv[0])*im.width/uw,float(uv[2])*im.width/uw];ys=[float(uv[1])*im.height/uh,float(uv[3])*im.height/uh]
    box=(min(xs),min(ys),max(xs),max(ys))
    if not(0<=box[0]<box[2]<=im.width and 0<=box[1]<box[3]<=im.height):raise ValueError('UV outside image or degenerate UV')
    tile=im.transform((max(1,round(box[2]-box[0])),max(1,round(box[3]-box[1]))),Image.Transform.EXTENT,box,resample=Image.Resampling.BILINEAR)
    if xs[1]<xs[0]:tile=tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if ys[1]<ys[0]:tile=tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return tile
def audit(m):
    ims=textures(m);ids=[e['uuid'] for e in m['elements']]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate element UUID')
    gids=[g['uuid'] for g in groups(m.get('outliner',[]))]
    if len(gids)!=len(set(gids)) or set(gids)&set(ids):raise ValueError('Duplicate group or shared element/group UUID')
    if sorted(refs(m.get('outliner',[])))!=sorted(ids):raise ValueError('Outliner refs do not match elements')
    cards=[];faces=0
    for e in m['elements']:
        if e.get('type','cube')!='cube':raise ValueError('Cube-only workflow; mesh elements are not accepted')
        size=np.array(e['to'])-e['from']
        if not np.isfinite(size).all() or (size<0).any() or (size==0).sum()>1:raise ValueError('Negative/nonfinite or degenerate solid dimensions')
        if (size==0).any():cards.append(e['name'])
        for f in e.get('faces',{}).values():
            if f.get('texture') is not None:region(m,ims,f);faces+=1
    return {'cubes':len(ids),'zero_thickness_cards':cards,'textured_faces':faces,'textures':[list(im.size) for im in ims]}

def compact(a):
    source=Path(a.input).resolve();dest=Path(a.output).resolve()
    if source==dest or dest.exists() or dest.with_suffix('.png').exists() or dest.with_suffix('.report.json').exists():raise FileExistsError('Choose new output paths; existing results are never overwritten')
    original=load(source);audit(original);m=copy.deepcopy(original);ims=textures(m)
    if m.get('meta',{}).get('model_format')!='free':raise ValueError('Only free format is supported; other formats need native roundtrip verification')
    if any(t.get('layers') for t in m['textures']):raise ValueError('Flatten texture layers to a new snapshot first')
    if any(e.get('box_uv',m.get('meta',{}).get('box_uv',False)) for e in m['elements']):raise ValueError('Convert box UV to per-face UV first')
    if a.cull_internal:
        if m.get('animations') or m.get('animation_controllers'):raise ValueError('Culling only supports static models')
        if any(any(abs(v)>1e-7 for v in g.get('rotation',[0,0,0])) for g in groups(m['outliner'])):raise ValueError('Rotated parent groups need full hierarchy transforms; culling refused')
        if any(g.get('scale',[1,1,1])!=[1,1,1] for g in groups(m['outliner'])):raise ValueError('Scaled groups not supported by culling')
        if any(not g.get('visibility',True) or not g.get('export',True) for g in groups(m['outliner'])):raise ValueError('Hidden/non-exported groups need hierarchy-aware visibility; culling refused')
    geos={e['uuid']:obb(e) for e in m['elements']} if a.cull_internal else {}
    occluders=[]
    if a.cull_internal:
        for e in m['elements']:
            if (geos[e['uuid']][1]<=0).any() or not e.get('visibility',True) or not e.get('export',True):continue
            if len(e.get('faces',{}))==6 and all(f.get('texture') is not None and np.array(region(m,ims,f))[:,:,3].min()==255 for f in e['faces'].values()):occluders.append(e)
    rules=load(a.cards) if a.cards else {};unknown=set(rules)-{e['name'] for e in m['elements']}
    if unknown:raise ValueError('Card rules have unknown element names: '+str(sorted(unknown)))
    tiles=[];hidden=[]
    for e in m['elements']:
        size=np.array(e['to'])-e['from'];card=(size==0).any()
        if e['name'] in rules and not card:raise ValueError('Pixel card rule applied to solid')
        for side,f in e['faces'].items():
            if f.get('texture') is None:continue
            start,u,v=face_frame(side,size/2)
            if a.cull_internal and not card:
                c,h,R=geos[e['uuid']];pts=np.array([start,start+u,start+v,start+u+v])@R.T+c
                if any(o['uuid']!=e['uuid'] and contains(pts,geos[o['uuid']]) for o in occluders):
                    f.update(texture=None,uv=[0,0,0,0]);hidden.append([e['name'],side]);continue
            tile=region(m,ims,f);w=max(1,math.ceil(np.linalg.norm(u)*a.density));h=max(1,math.ceil(np.linalg.norm(v)*a.density))
            if f.get('rotation',0)%180:w,h=h,w
            rule=rules.get(e['name'])
            if rule:
                rows=rule['pixels'];w=len(rows[0]);h=len(rows)
                if not w or any(len(r)!=w for r in rows):raise ValueError('Card rows must have equal nonzero widths')
                palette=rule['palette'];data=np.array([[palette[ch] for ch in row] for row in rows],dtype='uint8');tile=Image.fromarray(data,'RGBA')
                if side in rule.get('flip_faces',[]):tile=tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            else:
                # Resample unflipped pixels first so mirrored UVs stay exactly
                # mirrored despite asymmetric rounding at box-filter boundaries.
                flipx=f['uv'][2]<f['uv'][0];flipy=f['uv'][3]<f['uv'][1]
                if flipx:tile=tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if flipy:tile=tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                tile=tile.resize((w,h),Image.Resampling.BOX)
                if flipx:tile=tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if flipy:tile=tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            if a.binary_alpha:
                data=np.array(tile);data[:,:,3]=np.where(data[:,:,3]>=128,255,0);tile=Image.fromarray(data)
            tiles.append((e,side,tile))
    unique={}
    for e,side,tile in tiles:unique.setdefault((tile.size,tile.tobytes()),{'tile':tile})
    x=y=1;rh=0;W=a.width
    for key,t in sorted(unique.items(),key=lambda kv:(-kv[1]['tile'].height,-kv[1]['tile'].width)):
        w,h=t['tile'].size
        if w+2>W:raise ValueError('Face wider than atlas; lower density or increase width')
        if x+w+1>W:x=1;y+=rh+2;rh=0
        t['box']=[x,y,x+w,y+h];x+=w+2;rh=max(rh,h)
    H=2**math.ceil(math.log2(max(2,y+rh+1)))
    if H>a.max_height:raise ValueError(f'Atlas height {H} exceeds limit; adjust density/width')
    atlas=Image.new('RGBA',(W,H),(110,100,81,0))
    for t in unique.values():
        x1,y1,x2,y2=t['box'];atlas.paste(Image.fromarray(np.pad(np.array(t['tile']),((1,1),(1,1),(0,0)),mode='edge')),(x1-1,y1-1))
    for e,side,tile in tiles:e['faces'][side].update(uv=unique[(tile.size,tile.tobytes())]['box'],texture=0)
    if a.colors:
        al=np.array(atlas)[:,:,3]
        if not set(np.unique(al))<={0,255}:raise ValueError('Palette compression requires binary alpha; use --binary-alpha only when suitable')
        pal=atlas.convert('RGB').quantize(colors=a.colors-1,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE);idx=np.array(pal).astype('uint8')+1;idx[al==0]=0
        atlas=Image.fromarray(idx,'P');palette=[110,100,81]+pal.getpalette()[:(a.colors-1)*3];atlas.putpalette(palette+[0]*(768-len(palette)));atlas.info['transparency']=0
    buf=io.BytesIO();atlas.save(buf,format='PNG',optimize=True);png=buf.getvalue()
    t=copy.deepcopy(m['textures'][0]);t.update(source='data:image/png;base64,'+base64.b64encode(png).decode(),name=dest.with_suffix('.png').name,path='',relative_path='',width=W,height=H,uv_width=W,uv_height=H,saved=True,id='0')
    m['textures']=[t];m['resolution']={'width':W,'height':H};m['name']=dest.stem
    audit(m);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(m,ensure_ascii=False,separators=(',',':')),encoding='utf8');dest.with_suffix('.png').write_bytes(png)
    report={'before':audit(original),'after':audit(m),'hidden_internal_faces':hidden,'input_bytes':source.stat().st_size,'output_bytes':dest.stat().st_size,'png_bytes':len(png),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'output_sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'visual_verification':'Required in actual Blockbench; not proven by this script'}
    dest.with_suffix('.report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');return report

def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest='op',required=True)
    s=sp.add_parser('inspect');s.add_argument('input')
    s=sp.add_parser('compact');s.add_argument('input');s.add_argument('output');s.add_argument('--density',type=float,default=2);s.add_argument('--width',type=int,default=512);s.add_argument('--max-height',type=int,default=2048);s.add_argument('--colors',type=int,default=0);s.add_argument('--cards');s.add_argument('--binary-alpha',action='store_true');s.add_argument('--cull-internal',action='store_true')
    a=p.parse_args()
    if a.op=='compact' and (a.density<=0 or a.width<4 or a.max_height<2 or a.colors not in [0,*range(2,257)]):p.error('Invalid density, dimensions, or palette size')
    print(json.dumps(audit(load(a.input)) if a.op=='inspect' else compact(a),ensure_ascii=False,indent=2))
if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8')
    main()
