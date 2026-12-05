"""Build original, anonymous teaching cuboids; never reads source character assets."""
from pathlib import Path
import argparse,base64,hashlib,io,json,math,uuid
import numpy as np
from PIL import Image
from cube_math import rotation,face_frame,obb,segment
from lighting_field import evaluate
from lighting_plan import plan,srgb_linear

ROOT=Path(__file__).resolve().parents[1]
P=.25
COLORS={'skin':[208,193,174],'hair':[107,87,77],'cloth':[107,125,139],
 'lining':[59,76,89],'white':[221,223,218],'eye':[94,132,144],'pupil':[39,49,54],
 'lid':[72,62,59],'mouth':[138,95,88],'hat':[75,89,93],'metal':[129,148,155]}
def srgb(c):return np.clip(np.where(c<=.0031308,c*12.92,1.055*np.maximum(c,0)**(1/2.4)-.055)*255,0,255)

class Model:
 def __init__(self,name,topic):self.name=name;self.topic=topic;self.elements=[];self.groups=[];self.nodes=[]
 def group(self,name,origin=(0,0,0),parent=None):
  id=str(uuid.uuid4());g={'uuid':id,'name':name,'origin':list(origin),'rotation':[0,0,0]};n={'uuid':id,'children':[]}
  self.groups.append(g);(parent['children'] if parent else self.nodes).append(n);return n
 def cube(self,name,c,size,mat,rot=(0,0,0),parent=None):
  c=np.array(c,float);s=np.array(size,float)
  e={'uuid':str(uuid.uuid4()),'name':name,'type':'cube','from':(c-s/2).tolist(),'to':(c+s/2).tolist(),'origin':c.tolist(),'rotation':list(rot),'box_uv':False,'autouv':0,'faces':{}}
  self.elements.append((e,mat));(parent['children'] if parent else self.nodes).append(e['uuid']);return e
 def seg(self,name,a,b,width,depth,mat,parent=None):
  q=segment(a,b,width,depth,.08);return self.cube(name,(np.array(q['from'])+q['to'])/2,np.array(q['to'])-q['from'],mat,q['rotation'],parent)
 def save(self,path):
  jobs=[];x=2;y=2;row=0;aw=512
  for e,mat in self.elements:
   c,h,r=obb(e)
   for f in ['north','south','east','west','up','down']:
    q,u,v=face_frame(f,h);fw=np.linalg.norm(u)/P;fh=np.linalg.norm(v)/P;w=math.ceil(fw);hh=math.ceil(fh)
    if x+w+2>aw:x=2;y+=row+4;row=0
    n=-np.cross(u,v);n=n/np.linalg.norm(n)
    jobs.append((e,mat,f,c+r@q,r@u,r@v,r@n,fw,fh,x,y,w,hh));x+=w+4;row=max(row,hh)
  ah=2**math.ceil(math.log2(y+row+3));atlas=Image.new('RGBA',(aw,ah),(0,0,0,0))
  lp=plan({'model_height':20,'pixel_pitch':P,'materials':[{'kind':'cloth'}],'cues':{'source':'window'}})
  for e,mat,f,q,u,v,n,fw,fh,x,y,w,h in jobs:
   aa,bb=np.meshgrid(np.minimum((np.arange(w)+.5)/fw,.99999),np.minimum((np.arange(h)+.5)/fh,.99999));p=q+aa.ravel()[:,None]*u+bb.ravel()[:,None]*v
   normals=np.broadcast_to(n,p.shape).copy();field,_=evaluate(p,normals,lp)
   color=srgb_linear(np.array(COLORS[mat])/255.)*np.clip(field,.35,1.15)
   if mat=='cloth':
    fold=np.exp(-((p[:,0]-.45*np.sin(p[:,1]*.22))/1.2)**2)*.16
    color*=1-fold[:,None]
   if mat=='hair':
    flow=np.exp(-((p[:,0]-.12*p[:,1])/.6)**2)*.14;color*=1-flow[:,None]
   if mat in ['white','eye','pupil','lid','mouth']:color[:]=srgb_linear(np.array(COLORS[mat])/255.)*.85
   palette=srgb(srgb_linear(np.array(COLORS[mat])/255.)[None]*np.array([.30,.45,.64,.85,1.08])[:,None])
   d=((srgb(color)[:,None]-palette[None])**2).sum(2);rgb=palette[d.argmin(1)].astype(np.uint8)
   a=np.full((len(p),4),255,np.uint8);a[:,:3]=rgb;im=Image.fromarray(a.reshape(h,w,4));atlas.paste(im,(x,y))
   for rect,sz,at in [((0,0,1,h),(2,h),(x-2,y)),((w-1,0,w,h),(2,h),(x+w,y)),((0,0,w,1),(w,2),(x,y-2)),((0,h-1,w,h),(w,2),(x,y+h))]:atlas.paste(im.crop(rect).resize(sz,Image.Resampling.NEAREST),at)
   e['faces'][f]={'uv':[x,y,x+fw,y+fh],'texture':0}
  b=io.BytesIO();atlas.save(b,format='PNG')
  out={'meta':{'format_version':'4.10','model_format':'free','box_uv':False},'name':self.name,'resolution':{'width':aw,'height':ah},'elements':[e for e,mat in self.elements], 'groups':self.groups,'outliner':self.nodes,'textures':[{'uuid':str(uuid.uuid4()),'name':'教学像素.png','uv_width':aw,'uv_height':ah,'source':'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()}],
   'display':{},'animations':[]}
  with path.open('x',encoding='utf8') as f:json.dump(out,f,ensure_ascii=False,separators=(',',':'))
  return {'id':path.stem.split('_')[0],'file':path.name,'topic':self.topic,'cube_count':len(self.elements),'pixel_pitch':P,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'read_only':True,'provenance':'独立重绘教学样件；不包含来源角色资源'}

def face(m,cx,g,width=7,depth=4.5):
 m.cube('主脸面',[cx,9.4,0],[width,5.7,depth],'skin',parent=g)
 m.cube('中央下颌',[cx,6.7,0],[3.4,.85,depth],'skin',parent=g)
 for side in [-1,1]:
  m.cube(('左' if side<0 else '右')+'颌侧转面',[cx+side*2.45,7.03,0],[2.55,1.05,depth],'skin',[0,0,side*12],g)

def eyes(m,cx,y,z,g,heavy=True):
 for side in [-1,1]:
  tag='左' if side<0 else '右';ex=cx+side*1.65;eye=m.group(tag+'眼_中性态',[ex,y,z],g)
  m.cube(tag+'眼白',[ex,y,z+.27],[2.35,1.38,.8],'white',parent=eye)
  m.cube(tag+'虹膜',[ex-side*.06,y-.04,z+.18],[.85,1.16,.8],'eye',parent=eye)
  m.cube(tag+'瞳孔',[ex-side*.06,y,z+.10],[.30,.82,.82],'pupil',parent=eye)
  m.cube(tag+'上眼睑',[ex,y+.67,z+.06],[2.45,.38 if heavy else .25,.92],'lid',[0,0,side*3],eye)
  m.cube(tag+'外眼角',[ex+side*1.08,y+.18,z+.15],[.32,.84,.86],'lid',[0,0,side*12],eye)
  m.cube(tag+'下眼睑',[ex,y-.65,z+.1],[2.2,.14,.9],'skin',parent=eye)
  m.cube(tag+'眉',[ex,y+1.29,z+.22],[1.65,.22,.70],'hair',[0,0,side*5],g)

def build(out):
 out.mkdir(parents=True,exist_ok=True);entries=[]
 m=Model('01_脸型概括','大脸面、颊颌收线与侧面厚度')
 for cx,w,d in [(-5.3,7,4.5),(5.3,6.3,3.8)]:
  g=m.group('比例示意_'+('甲' if cx<0 else '乙'));face(m,cx,g,w,d)
  m.cube('眼线定位左',[cx-1.4,9.2,-d/2-.02],[1.6,.25,.6],'lid',parent=g)
  m.cube('眼线定位右',[cx+1.4,9.2,-d/2-.02],[1.6,.25,.6],'lid',parent=g)
  m.cube('口位示意',[cx,7.85,-d/2+.05],[.85,.14,.7],'mouth',parent=g)
 entries.append(m.save(out/'01_脸型概括.bbmodel'))
 m=Model('02_眼型嘴型与表情','分层实体眼型、厚上眼睑与内藏嘴线；分组非运行时动画')
 g=m.group('头部_中性表情');face(m,0,g);eyes(m,0,9.4,-2.35,g)
 mouth=m.group('闭口_嘴角控制',[0,7.7,-2.2],g)
 m.cube('左嘴线',[-.31,7.7,-2.08],[.68,.14,.80],'mouth',[0,0,-4],mouth)
 m.cube('右嘴线',[.31,7.7,-2.08],[.68,.14,.80],'mouth',[0,0,4],mouth)
 # Alternate expression shown separately, not superposed on the same face.
 alt=m.group('表情对照_半闭眼',[10.5,9.4,0]);face(m,10.5,alt,6.3,3.8);eyes(m,10.5,9.3,-2.0,alt)
 for side in [-1,1]:m.cube('半闭覆盖'+str(side),[10.5+side*1.65,9.70,-1.97],[2.2,.60,.8],'skin',parent=alt)
 m.cube('低对比嘴线',[10.5,7.7,-1.8],[.8,.14,.8],'mouth',parent=alt)
 entries.append(m.save(out/'02_眼型嘴型与表情.bbmodel'))
 m=Model('03_发束帽缘衔接','共同头顶、直束卷束、帽下藏根与出帽恢复')
 g=m.group('头部与发根');face(m,0,g);m.cube('共同头顶',[0,12,0],[7.3,1.5,4.8],'hair',parent=g)
 for side in [-1,1]:
  tag='左' if side<0 else '右';path=([side*.6,12.4,-2.1],[side*1.8,11.7,-2.5],[side*2.8,10.1,-2.65],[side*3.1,8.2,-2.5]);hair=m.group(tag+'刘海整束',path[0],g)
  for i,(a,b) in enumerate(zip(path[:-1],path[1:])):m.seg('刘海段'+str(i),a,b,1.4,.9,'hair',hair)
  path=([side*3.1,11.8,.0],[side*3.65,9.7,.15],[side*3.5,7.6,-.1],[side*3.1,6.6,-.6])
  sg=m.group(tag+'侧发整束',path[0],g)
  for i,(a,b) in enumerate(zip(path[:-1],path[1:])):m.seg('侧束段'+str(i),a,b,1.25,1.35,'hair',sg)
 for x in [-2.5,0,2.5]:m.seg('后发宽束',[x,11.5,2.1],[x*.9,6.2,2.4],2.3,1.0,'hair',g)
 hat=m.group('帽缘遮挡示意',[0,12.4,0],g);m.cube('帽顶',[0,13.0,.15],[7.7,.8,4.8],'hat',parent=hat)
 m.cube('前帽缘',[0,12.5,-2.1],[7.8,.6,.65],'hat',parent=hat)
 curl=m.group('独立卷束_弯峰回钩',[7.5,12,0]);path=[[7.5,12,0],[8.8,10.8,-.3],[9.0,8.8,-.5],[7.9,7.6,-.6],[7.1,8.1,-.5]]
 for i,(a,b) in enumerate(zip(path[:-1],path[1:])):m.seg('卷束连续段'+str(i),a,b,1.2,1.25,'hair',curl)
 entries.append(m.save(out/'03_发束帽缘衔接.bbmodel'))
 m=Model('04_花边衣领与喇叭袖','连续领根、宽瓣藏根、袖口宽深同步外扩')
 root=m.group('衣物控制',[0,7,0]);m.cube('上衣主面',[0,7,0],[7.2,7.5,3.6],'cloth',parent=root)
 m.cube('领座',[0,11,0],[3.6,.8,3.0],'lining',parent=root)
 for side in [-1,1]:
  for i in range(3):m.cube('领瓣'+str(side)+'_'+str(i),[side*(.65+i*.95),10.65-i*.32,-1.8],[1.3,1.15,.5],'white',[18,side*(i*6),side*(15+i*6)],root)
  sleeve=m.group(('左' if side<0 else '右')+'袖接口',[side*4,8,0],root)
  m.cube('袖主面',[side*4.2,7,0],[2.8,5,3.1],'cloth',[0,0,side*10],sleeve)
  for z in [-1,1]:m.cube('袖口前后展开'+str(z),[side*4.8,3.8,z*1.8],[3.5,3,.38],'cloth',[-z*12,0,side*10],sleeve)
  for x in [-1,1]:m.cube('袖口侧展开'+str(x),[side*4.8+x*1.55,3.8,0],[.38,3,3.9],'cloth',[0,0,-x*10+side*10],sleeve)
 entries.append(m.save(out/'04_花边衣领与喇叭袖.bbmodel'))
 m=Model('05_身体曲线与关节','长斜面曲线、肩肘腕髋膝踝分层、内藏接口')
 body=m.group('身体根',[0,9,0]);m.cube('胸腹主形',[0,10,0],[4.8,6,2.8],'cloth',parent=body)
 m.cube('腰胯主形',[0,6.3,.35],[4.4,2.3,3.0],'lining',parent=body)
 for side in [-1,1]:
  tag='左' if side<0 else '右';shoulder=m.group(tag+'肩',[side*3,12,0],body);elbow=m.group(tag+'肘',[side*3.6,7.8,0],shoulder);wrist=m.group(tag+'腕',[side*4.1,4.4,0],elbow)
  m.seg(tag+'上臂',[side*3,12,0],[side*3.6,7.6,0],1.55,1.7,'skin',shoulder)
  m.seg(tag+'前臂',[side*3.6,8.05,0],[side*4.1,4.3,0],1.35,1.4,'skin',elbow)
  m.cube(tag+'掌',[side*4.1,3.7,-.05],[1.4,1.5,.9],'skin',parent=wrist)
  hip=m.group(tag+'髋',[side*1.2,5.8,0],body);knee=m.group(tag+'膝',[side*1.3,1.7,0],hip);ankle=m.group(tag+'踝',[side*1.45,-2.4,0],knee)
  m.seg(tag+'大腿',[side*1.2,5.9,.15],[side*1.3,1.5,0],1.9,2.0,'lining',hip)
  m.seg(tag+'小腿',[side*1.3,1.9,0],[side*1.45,-2.45,0],1.5,1.6,'skin',knee)
  m.cube(tag+'足背',[side*1.45,-2.9,-.65],[1.5,1.0,2.7],'skin',[-12,0,0],ankle)
 entries.append(m.save(out/'05_身体曲线与关节.bbmodel'))
 m=Model('06_衣帽硬折与整体明暗','宽衣片硬折、跨分段连续光影；色块非源贴图烘焙')
 root=m.group('整衣_连续坐标',[0,0,0]);m.cube('内衣主面',[0,5,0],[4.7,16,3],'lining',parent=root)
 for side in [-1,1]:
  m.cube('肩坡'+str(side),[side*2.8,12,0],[5.5,.5,4.0],'cloth',[0,0,-side*14],root)
  for i in range(3):m.cube('长衣片'+str(side)+'_'+str(i),[side*(2.8+i*.14),8.8-i*4.4,-1.8-i*.22],[3.5,4.5,.45],'cloth',[3,side*5,side*2],root)
 hat=m.group('硬折帽示意',[9,11,0]);m.cube('帽冠',[9,11,0],[4,3,3.5],'hat',parent=hat);m.cube('帽檐',[9,9.6,-.25],[5.7,.4,4.6],'hat',parent=hat)
 m.cube('侧翻折',[11.7,10.0,-.25],[1.2,.4,4.6],'hat',[0,0,35],hat)
 entries.append(m.save(out/'06_衣帽硬折与整体明暗.bbmodel'))
 manifest={'version':'1.3.0','usage':'只读教学参考；不自动复用；样件无来源人物身份信息','templates':entries}
 with (out/'目录.json').open('x',encoding='utf8') as f:json.dump(manifest,f,ensure_ascii=False,indent=2)
 for p in out.glob('*.bbmodel'):p.chmod(0o444)
 return manifest

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'assets/只读参考模板');a=p.parse_args();print(json.dumps(build(a.output),ensure_ascii=False))
