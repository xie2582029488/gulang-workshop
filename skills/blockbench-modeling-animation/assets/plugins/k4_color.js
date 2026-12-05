/* K4 1.2.0 pixel-lighting extension. Original color tools by DSH; original attribution retained. */
/* Pixel lighting extension, 2026. Original K4 color tools remain credited to DSH.
 * Pure, deterministic CPU shading shared by preview and bake. No model writes. */
(function(root,factory){root.K4PixelCore=factory();})(typeof self!=='undefined'?self:globalThis,function(){
'use strict';
const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
const add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]],sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],mul=(a,s)=>a.map(x=>x*s),dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],length=a=>Math.hypot(...a),unit=a=>mul(a,1/(length(a)||1));
const linear=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4,srgb=v=>v<=.0031308?v*12.92:1.055*Math.max(v,0)**(1/2.4)-.055;
const lum=a=>dot(a,[.2126,.7152,.0722]);
function rgb(hex){if(!/^#[0-9a-f]{6}$/i.test(hex))throw Error('颜色必须为 #RRGGBB');return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255);}
function hex(v){return '#'+v.map(x=>Math.round(clamp(x)*255).toString(16).padStart(2,'0')).join('');}
function rotate(p,e){let [x,y,z]=p;for(let i=0;i<3;i++){let a=e[i]*Math.PI/180,c=Math.cos(a),s=Math.sin(a);if(i===0)[y,z]=[y*c-z*s,y*s+z*c];if(i===1)[x,z]=[x*c+z*s,-x*s+z*c];if(i===2)[x,y]=[x*c-y*s,x*s+y*c];}return [x,y,z];}
function fresnel(cos,etaI,etaT){cos=clamp(Math.abs(cos));const sinT2=(etaI/etaT)**2*(1-cos*cos);if(sinT2>=1)return {reflectance:1,tir:true,cosT:0};const ct=Math.sqrt(1-sinT2),rs=(etaI*cos-etaT*ct)/(etaI*cos+etaT*ct||1),rp=(etaT*cos-etaI*ct)/(etaT*cos+etaI*ct||1);return {reflectance:(rs*rs+rp*rp)/2,tir:false,cosT:ct};}
const palettes={
 gunmetal:{name:'枪铁色',colors:['#121a25','#263342','#3d4c60','#596b80','#7e91a2','#b8c7d0','#e6edf0']},
 wood:{name:'木头色',colors:['#302826','#49352d','#654737','#845941','#a97552','#cf976a','#efc296']},
 army:{name:'军绿色',colors:['#1d2421','#343a2f','#4c5140','#66694c','#83835a','#a0a06c','#c3bf87']},
 desert:{name:'沙漠色',colors:['#352f28','#514333','#705c40','#92794f','#b79b69','#d8bd89','#f1deb1']},
 ice:{name:'冷白色',colors:['#536375','#77899a','#9cacb9','#bbc9d3','#d3dfe5','#e7eef2','#f8fbfd']},
 gold:{name:'金色',colors:['#30271d','#574020','#815d29','#ad8337','#d2aa4d','#e9ce78','#fff0b1']},
 silver:{name:'银色',colors:['#252a32','#3c4652','#596876','#7e8e9a','#a8b7c1','#cedae0','#eef5f8']}
};
const presets={
 metal:{name:'金属',metallic:1,roughness:.3,diffuse:.12,specular:1,mirror:.18,transmission:0,ior:1.5,sheen:0,wrap:0},
 nonmetal:{name:'非金属',metallic:0,roughness:.6,diffuse:1,specular:.35,mirror:.03,transmission:0,ior:1.5,sheen:0,wrap:0},
 cloth:{name:'布料',metallic:0,roughness:.9,diffuse:1,specular:.12,mirror:0,transmission:0,ior:1.45,sheen:.38,wrap:.14},
 plastic:{name:'塑料',metallic:0,roughness:.25,diffuse:.8,specular:.85,mirror:.08,transmission:0,ior:1.46,sheen:0,wrap:0},
 stone:{name:'石质',metallic:0,roughness:.88,diffuse:1,specular:.18,mirror:0,transmission:0,ior:1.5,sheen:0,wrap:0},
 silicon:{name:'硅质硬壳',metallic:.42,roughness:.4,diffuse:.6,specular:.85,mirror:.1,transmission:0,ior:1.65,sheen:0,wrap:0},
 glass:{name:'玻璃',metallic:0,roughness:.08,diffuse:.08,specular:1,mirror:1,transmission:.9,ior:1.5,sheen:0,wrap:0},
 skin:{name:'皮肤',metallic:0,roughness:.7,diffuse:1,specular:.25,mirror:0,transmission:0,ior:1.4,sheen:0,wrap:.25}
};
function material(kind='stone'){return {...presets[kind],kind,palette:'original',baseTolerance:3,pigmentRamp:true,paletteMix:1,relief:.12,normalStrength:.5,normalFlipY:false,shadowTint:'#68788b',lightTint:'#fff0d7',tintStrength:.06};}
function light(i=0){return {id:'light_'+Date.now()+'_'+i,name:'光源 '+(i+1),enabled:true,type:'area',shape:'disk',position:[-32,55,-45],rotation:[-30,0,0],size:[20,20],color:'#fff0dc',intensity:1,range:150,samples:4,points:[[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]],gobo:{enabled:false,mode:'stripes',frequency:5,duty:.55,angle:0,softness:.03,spread:50,mask:Array(256).fill(1)}};}
function config(){const key=light();return {schema:'k4-pixel-lighting/1',lights:[key,{...light(1),name:'冷色补光',position:[40,30,20],color:'#c4d8ff',intensity:.3,size:[40,40]}],materials:{},defaultMaterial:material(),pixel:{block:1,darkSteps:5,lightSteps:6,pivot:.48,black:.025,white:.95,gamma:1,exposure:0,dither:0,ambient:.14,ambientColor:'#b6c5d8',shadows:true,raySamples:1},environment:{top:'#9cabbc',bottom:'#29231e',strength:.25},camera:{position:[55,35,65],target:[0,10,0],dof:false,focus:80,aperture:0,maxBlur:5},quality:{samples:4},customPalettes:{}};}
function validate(c){
 if(!c||c.schema!=='k4-pixel-lighting/1'||!Array.isArray(c.lights))throw Error('不是像素打光方案');
 if(c.lights.length>64)throw Error('单方案最多 64 盏灯；可分方案烘焙');
 const num=(v,min,max,label)=>{if(typeof v!=='number'||!Number.isFinite(v)||v<min||v>max)throw Error(label+' 超出范围');};
 for(const l of c.lights){num(l.intensity,0,100,'光强');num(l.range,.01,1e7,'范围');if(!['point','area','directional'].includes(l.type)||!['disk','rectangle','polygon'].includes(l.shape))throw Error('灯型无效');for(const p of [l.position,l.rotation]){if(!Array.isArray(p)||p.length!==3)throw Error('三维向量无效');p.forEach(v=>num(v,-1e7,1e7,'坐标'));}l.size.forEach(v=>num(v,.001,1e6,'灯尺寸'));rgb(l.color);if(!Array.isArray(l.points)||l.points.length<3||l.points.length>128)throw Error('轮廓需 3–128 点');l.points.forEach(p=>p.forEach(v=>num(v,-100,100,'轮廓')));if(l.gobo.mask.length!==256)throw Error('灯片需 16×16');l.gobo.mask.forEach(v=>num(v,0,1,'灯片'));num(l.gobo.frequency,1,64,'光栅频率');num(l.gobo.duty,.01,.99,'光栅占空');num(l.gobo.spread,1,179,'投射角');}
 for(const [k,a,b] of [['darkSteps',2,32],['lightSteps',2,32],['block',1,32],['pivot',.05,.95],['black',0,.5],['white',.5,1],['gamma',.2,4],['exposure',-5,5],['ambient',0,2],['dither',0,1]])num(c.pixel[k],a,b,k);
 num(c.quality.samples,1,32,'灯采样');num(c.camera.focus,.01,1e7,'焦距');num(c.camera.aperture,0,20,'光圈');num(c.camera.maxBlur,0,20,'模糊');c.camera.position.forEach(v=>num(v,-1e7,1e7,'相机'));rgb(c.pixel.ambientColor);rgb(c.environment.top);rgb(c.environment.bottom);num(c.environment.strength,0,3,'环境反射');
 for(const m of [c.defaultMaterial,...Object.values(c.materials)]){for(const k of ['metallic','roughness','diffuse','specular','mirror','transmission','sheen','wrap','relief','paletteMix','tintStrength'])num(m[k],0,1,k);if(m.pigmentRamp!==undefined && typeof m.pigmentRamp!=='boolean')throw Error('固有色色阶开关无效');num(m.baseTolerance??0,0,12,'底色归并容差');if(!Number.isInteger(m.baseTolerance??0))throw Error('底色容差需为整数');num(m.normalStrength??.5,0,1,'法线强度');num(m.ior,1,3,'IOR');rgb(m.shadowTint);rgb(m.lightTint);}
 for(const p of Object.values(c.customPalettes||{})){if(!p.colors||p.colors.length<2||p.colors.length>32)throw Error('色卡需 2–32 色');p.colors.forEach(rgb);}
 return c;
}
function triangle(a,b,c,uv,tex,owner){let n=unit(cross(sub(b,a),sub(c,a)));return {a,b,c,uv,tex,owner,n,min:[0,1,2].map(i=>Math.min(a[i],b[i],c[i])),max:[0,1,2].map(i=>Math.max(a[i],b[i],c[i]))};}
function bvh(tris,ids=tris.map((_,i)=>i)){
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];for(const id of ids){const t=tris[id];for(let i=0;i<3;i++){min[i]=Math.min(min[i],t.min[i]);max[i]=Math.max(max[i],t.max[i]);}}
 if(ids.length<=8)return {min,max,ids};const axis=[0,1,2].sort((a,b)=>(max[b]-min[b])-(max[a]-min[a]))[0];ids.sort((a,b)=>(tris[a].min[axis]+tris[a].max[axis])-(tris[b].min[axis]+tris[b].max[axis]));const mid=ids.length>>1;return {min,max,left:bvh(tris,ids.slice(0,mid)),right:bvh(tris,ids.slice(mid))};
}
function boxHit(node,o,d,limit){let near=0,far=limit;for(let i=0;i<3;i++){if(Math.abs(d[i])<1e-10){if(o[i]<node.min[i]||o[i]>node.max[i])return false;continue;}let a=(node.min[i]-o[i])/d[i],b=(node.max[i]-o[i])/d[i];near=Math.max(near,Math.min(a,b));far=Math.min(far,Math.max(a,b));if(far<near)return false;}return true;}
function intersect(t,o,d){const e1=sub(t.b,t.a),e2=sub(t.c,t.a),p=cross(d,e2),det=dot(e1,p);if(Math.abs(det)<1e-10)return null;const inv=1/det,s=sub(o,t.a),u=dot(s,p)*inv;if(u<0||u>1)return null;const q=cross(s,e1),v=dot(d,q)*inv;if(v<0||u+v>1)return null;const dist=dot(e2,q)*inv;return dist>1e-5?{dist,u,v}:null;}
function sampleTexture(scene,t,u,v){if(t.tex<0)return [127,127,127,255];const tex=scene.textures[t.tex],a=t.uv;const x=clamp(Math.floor((a[0]*(1-u-v)+a[2]*u+a[4]*v)*tex.width),0,tex.width-1),y=clamp(Math.floor((a[1]*(1-u-v)+a[3]*u+a[5]*v)*tex.height),0,tex.height-1),k=(y*tex.width+x)*4;return Array.from(tex.data.slice(k,k+4));}
function ray(scene,o,d,limit=1e9,skip=-1){let best=null;const stack=[scene.tree];while(stack.length){const node=stack.pop();if(!boxHit(node,o,d,best?best.dist:limit))continue;if(node.ids){for(const id of node.ids){if(id===skip)continue;const t=scene.triangles[id],h=intersect(t,o,d);if(!h||h.dist>=limit||best&&h.dist>=best.dist)continue;const color=sampleTexture(scene,t,h.u,h.v);if(color[3]<8)continue;best={...h,id,color};}}else stack.push(node.left,node.right);}return best;}
function visibility(scene,p,d,dist,skip){let transmission=1,origin=p,remaining=dist;for(let i=0;i<6&&transmission>.02;i++){const h=ray(scene,origin,d,remaining,skip);if(!h)break;transmission*=1-h.color[3]/255;if(transmission<.02)return 0;origin=add(origin,mul(d,h.dist+scene.epsilon));remaining-=h.dist+scene.epsilon;if(remaining<=0)break;}return transmission;}
function halton(i,b){let f=1,r=0;while(i){f/=b;r+=f*(i%b);i=Math.floor(i/b);}return r;}
// Ear clipping handles concave simple lamp outlines; each vertex may carry depth.
function triangulate(poly){let ids=poly.map((_,i)=>i),out=[];let area=0;for(let i=0;i<poly.length;i++){let a=poly[i],b=poly[(i+1)%poly.length];area+=a[0]*b[1]-b[0]*a[1];}if(area<0)ids.reverse();const z=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);let guard=0;while(ids.length>3&&guard++<poly.length**2){let clipped=false;for(let i=0;i<ids.length;i++){const a=ids[(i+ids.length-1)%ids.length],b=ids[i],c=ids[(i+1)%ids.length];if(z(poly[a],poly[b],poly[c])<=1e-9)continue;const inside=ids.some(k=>k!==a&&k!==b&&k!==c&&z(poly[a],poly[b],poly[k])>=0&&z(poly[b],poly[c],poly[k])>=0&&z(poly[c],poly[a],poly[k])>=0);if(inside)continue;out.push([a,b,c]);ids.splice(i,1);clipped=true;break;}if(!clipped)throw Error('灯轮廓有交叉或重合，请调整控制点');}if(ids.length===3)out.push(ids);if(!out.length)throw Error('灯轮廓面积为零');return out;}
function lightSamples(l,count){if(l.type!=='area')return [{p:l.position,weight:1}];const n=Math.max(1,count),out=[];let pieces,weights,total;if(l.shape==='polygon'){pieces=triangulate(l.points);weights=pieces.map(t=>length(cross(sub(l.points[t[1]],l.points[t[0]]),sub(l.points[t[2]],l.points[t[0]])))/2);total=weights.reduce((a,b)=>a+b,0);}
 for(let i=1;i<=n;i++){let x,y,z=0;if(l.shape==='disk'){let r=Math.sqrt(halton(i,2))*.5,a=halton(i,3)*Math.PI*2;x=Math.cos(a)*r;y=Math.sin(a)*r;}else if(l.shape==='polygon'){let q=(i-.5)/n*total,j=0;while(j<weights.length-1&&q>weights[j])q-=weights[j++];let [a,b,c]=pieces[j].map(k=>l.points[k]),u=Math.sqrt(halton(i,2)),v=halton(i,3);[x,y,z]=add(mul(a,1-u),add(mul(b,u*(1-v)),mul(c,u*v)));}else{x=halton(i,2)-.5;y=halton(i,3)-.5;}const p=add(l.position,rotate([x*l.size[0],y*l.size[1],z*Math.max(...l.size)],l.rotation));out.push({p,weight:1/n});}return out;}
function gobo(l,p){if(!l.gobo.enabled)return 1;const g=l.gobo,delta=sub(p,l.position),ux=rotate([1,0,0],l.rotation),uy=rotate([0,1,0],l.rotation),uz=rotate([0,0,1],l.rotation),z=dot(delta,uz);if(z<=1e-6)return 0;const spread=Math.tan(g.spread*Math.PI/360)*z;let x=dot(delta,ux)/(spread||1),y=dot(delta,uy)/(spread||1),a=g.angle*Math.PI/180;[x,y]=[x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a)];if(Math.abs(x)>1||Math.abs(y)>1)return 0;if(g.mode==='mask'){let ix=clamp(Math.floor((x*.5+.5)*16),0,15),iy=clamp(Math.floor((.5-y*.5)*16),0,15);return g.mask[iy*16+ix];}let f=((x*.5+.5)*g.frequency)%1,dist=g.duty-f;return clamp(dist/(g.softness||.001)+.5);}
function environment(d,c){const t=clamp(d[1]*.5+.5),a=rgb(c.environment.bottom).map(linear),b=rgb(c.environment.top).map(linear);return a.map((v,i)=>(v*(1-t)+b[i]*t)*c.environment.strength);}
function reflection(scene,p,d,skip,c){const h=ray(scene,p,d,1e7,skip);if(!h)return environment(d,c);return h.color.slice(0,3).map(v=>linear(v/255)*(.25+c.pixel.ambient));}
const bayer=[0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5];
function quantize(value,c,x=0,y=0){const p=c.pixel,t=clamp((value-p.black)/(p.white-p.black)),a=p.pivot,n=t<a?p.darkSteps-1:p.lightSteps-1,start=t<a?0:a,span=t<a?a:1-a;let q=(t-start)/span*n;const noise=(bayer[(y%4)*4+x%4]/16-.5)*p.dither;q=Math.round(q+noise);return p.black+(start+clamp(q/n)*span)*(p.white-p.black);}
function tone(color,base,c,mat,x,y){const encoded=color.map(v=>srgb(Math.max(0,v)*2**c.pixel.exposure)),y0=lum(encoded),q=quantize(clamp(y0)**(1/c.pixel.gamma),c,x,y);let out=encoded.map(v=>clamp(v*q/(y0||1)));
 // Quantize along the pigment's own shadow/midtone/highlight ramp. Retain
 // the chromatic difference contributed by coloured lights and specular reflection.
 if(mat.pigmentRamp && mat.palette==='original'){
  const mid=base.map(v=>v/255),pivot=lum(mid);
  const at=value=>value<=pivot?mul(mid,value/Math.max(1e-8,pivot)):
   mid.map(v=>v+(1-v)*(value-pivot)/Math.max(1e-8,1-pivot));
  const after=at(q),before=at(clamp(y0));
  out=after.map((v,i)=>clamp(v+encoded[i]-before[i]));
 }
 const ramps={...palettes,...c.customPalettes},r=ramps[mat.palette];if(r){const target=clamp((q-c.pixel.black)/(c.pixel.white-c.pixel.black)),i=Math.round(target*(r.colors.length-1)),mapped=rgb(r.colors[i]);out=out.map((v,j)=>v*(1-mat.paletteMix)+mapped[j]*mat.paletteMix);}
 const tint=rgb(q<c.pixel.pivot?mat.shadowTint:mat.lightTint),tl=lum(tint)||1;out=out.map((v,i)=>clamp(v*(1-mat.tintStrength)+(tint[i]*q/tl)*mat.tintStrength));return out.map(v=>Math.round(v*255));}
function prepare(scene){
 scene.triangles=scene.triangles.map(t=>({...triangle(t.a,t.b,t.c,t.uv,t.tex,t.owner),paint:t.paint!==false}));scene.tree=bvh(scene.triangles);scene.epsilon=Math.max(1e-5,length(sub(scene.tree.max,scene.tree.min))*1e-5);scene.records=[];scene.coverage=scene.textures.map(t=>new Uint32Array(t.width*t.height));scene.protectedUV=scene.textures.map(t=>new Uint8Array(t.width*t.height));
 for(let ti=0;ti<scene.triangles.length;ti++){const t=scene.triangles[ti];if(t.tex<0)continue;const tex=scene.textures[t.tex],uv=t.uv.map((v,i)=>v*(i%2?tex.height:tex.width)),[ax,ay,bx,by,cx,cy]=uv,den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);if(Math.abs(den)<1e-8)continue;
  let x0=clamp(Math.floor(Math.min(ax,bx,cx)),0,tex.width-1),x1=clamp(Math.ceil(Math.max(ax,bx,cx)),0,tex.width),y0=clamp(Math.floor(Math.min(ay,by,cy)),0,tex.height-1),y1=clamp(Math.ceil(Math.max(ay,by,cy)),0,tex.height);
  for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){let a=((by-cy)*(x+.5-cx)+(cx-bx)*(y+.5-cy))/den,b=((cy-ay)*(x+.5-cx)+(ax-cx)*(y+.5-cy))/den,cc=1-a-b;if(a<-.00001||b<-.00001||cc<-.00001)continue;const idx=y*tex.width+x;if(!t.paint){scene.protectedUV[t.tex][idx]=1;continue;}if(tex.data[idx*4+3]===0)continue;const p=add(mul(t.a,a),add(mul(t.b,b),mul(t.c,cc)));scene.records.push({ti,idx,x,y,p,n:t.n,tex:t.tex,owner:t.owner});scene.coverage[t.tex][idx]++;if(scene.records.length>3000000)throw Error('有效采样超过 300 万；请缩小选定部件或纹理分辨率');}
 }
 return scene;
}
function surfaceNormal(scene,r,mat,c){const normalMap=scene.normalMaps?.[r.tex];if(mat.relief===0&&!normalMap)return r.n;const t=scene.triangles[r.ti],tex=scene.textures[r.tex],val=(x,y)=>{let k=(clamp(y,0,tex.height-1)*tex.width+clamp(x,0,tex.width-1))*4;return lum(Array.from(tex.data.slice(k,k+3)).map(v=>v/255));};let block=Math.max(1,Math.round(c.pixel.block)),x=Math.floor(r.x/block)*block,y=Math.floor(r.y/block)*block;const dx=val(x+block,y)-val(x-block,y),dy=val(x,y+block)-val(x,y-block),e1=sub(t.b,t.a),e2=sub(t.c,t.a),du=t.uv[2]-t.uv[0],dv=t.uv[3]-t.uv[1],du2=t.uv[4]-t.uv[0],dv2=t.uv[5]-t.uv[1],det=du*dv2-du2*dv;if(Math.abs(det)<1e-9)return r.n;const tangent=unit(mul(sub(mul(e1,dv2),mul(e2,dv)),1/det)),bitangent=unit(mul(sub(mul(e2,du),mul(e1,du2)),1/det));
 if(normalMap){const k=(clamp(y,0,tex.height-1)*tex.width+clamp(x,0,tex.width-1))*4,nx=(normalMap[k]/127.5-1)*(mat.normalStrength??.5),ny=(normalMap[k+1]/127.5-1)*(mat.normalStrength??.5)*(mat.normalFlipY?1:-1),nz=Math.max(.02,normalMap[k+2]/127.5-1);return unit(add(mul(r.n,nz),add(mul(tangent,nx),mul(bitangent,ny))));}
 return unit(sub(r.n,add(mul(tangent,dx*mat.relief),mul(bitangent,dy*mat.relief))));}
// Histograms belong to a captured baseline. Deduplicate triangle coverage within
// each element/atlas, keeping alpha and hand-protected/shared areas out of training.
function pigmentRegions(scene){
 if(scene.pigmentRegions)return scene.pigmentRegions;
 const regions=new Map();
 for(const r of scene.records){
  const tex=scene.textures[r.tex],offset=r.idx*4;
  if(scene.protectedUV[r.tex][r.idx]||tex.data[offset+3]!==255||tex.skipPigment)continue;
  const id=r.owner+':'+r.tex;
  let region=regions.get(id);
  if(!region){region={owner:r.owner,seen:new Set(),counts:new Map()};regions.set(id,region);}
  if(region.seen.has(r.idx))continue;
  region.seen.add(r.idx);
  const key=(tex.data[offset]<<16)|(tex.data[offset+1]<<8)|tex.data[offset+2];
  region.counts.set(key,(region.counts.get(key)||0)+1);
 }
 for(const region of regions.values())delete region.seen;
 scene.pigmentRegions=regions;
 return regions;
}
function pigmentMap(counts,tolerance){
 const bins=new Map(),map=new Map(),stride=tolerance+1;
 const bin=(r,g,b)=>(r+1)*66049+(g+1)*257+b+1;
 const ordered=[...counts.keys()].sort((a,b)=>counts.get(b)-counts.get(a)||a-b);
 for(const key of ordered){
  const r=key>>16,g=(key>>8)&255,b=key&255;
  const x=Math.floor(r/stride),y=Math.floor(g/stride),z=Math.floor(b/stride);
  let nearest=key,best=Infinity;
  for(let i=x-1;i<=x+1;i++)for(let j=y-1;j<=y+1;j++)for(let k=z-1;k<=z+1;k++){
   for(const anchor of bins.get(bin(i,j,k))||[]){
    const dr=r-(anchor>>16),dg=g-((anchor>>8)&255),db=b-(anchor&255),dist=dr*dr+dg*dg+db*db;
    if(Math.max(Math.abs(dr),Math.abs(dg),Math.abs(db))<=tolerance && dist<best){nearest=anchor;best=dist;}
   }
  }
  if(nearest!==key)map.set(key,nearest);
  else {const cell=bin(x,y,z);if(!bins.has(cell))bins.set(cell,[]);bins.get(cell).push(key);}
 }
 return map;
}
function preparePigments(scene,c){
 const maps=new Map();
 if(![c.defaultMaterial,...Object.values(c.materials)].some(m=>m.baseTolerance>0&&m.kind!=='glass'))return maps;
 for(const [id,region] of pigmentRegions(scene)){
  const mat=c.materials[region.owner]||c.defaultMaterial,tol=mat.baseTolerance||0;
  if(!tol||mat.kind==='glass')continue;
  if(region.tolerance!==tol){region.map=pigmentMap(region.counts,tol);region.tolerance=tol;}
  if(region.map.size)maps.set(id,region.map);
 }
 return maps;
}
function preparedColor(tex,r,maps){
 const offset=r.idx*4,raw=tex.data;
 const key=(raw[offset]<<16)|(raw[offset+1]<<8)|raw[offset+2];
 if(!maps?.size||raw[offset+3]!==255)return key;
 return maps.get(r.owner+':'+r.tex)?.get(key)??key;
}
function shade(scene,r,c,preparedLights,pigment){const mat=c.materials[r.owner]||c.defaultMaterial,tex=scene.textures[r.tex],raw=pigment===undefined?Array.from(tex.data.slice(r.idx*4,r.idx*4+3)):[pigment>>16,(pigment>>8)&255,pigment&255],albedo=raw.map(v=>linear(v/255)),n=surfaceNormal(scene,r,mat,c),p=add(r.p,mul(n,scene.epsilon)),view=unit(sub(c.camera.position,p));let color=albedo.map((v,i)=>v*c.pixel.ambient*linear(rgb(c.pixel.ambientColor)[i])),f0=((mat.ior-1)/(mat.ior+1))**2;
 for(const {l,samples} of preparedLights){const mask=gobo(l,p);if(mask<=0)continue;let lc=rgb(l.color).map(linear);for(const s of samples){const delta=sub(s.p,p),dist=length(delta),ld=l.type==='directional'?unit(rotate([0,0,-1],l.rotation)):unit(delta),nd=Math.max(0,dot(n,ld)),atten=l.type==='directional'?1:1/(1+(dist/l.range)**2),vis=c.pixel.shadows?visibility(scene,p,ld,l.type==='directional'?1e7:dist,r.ti):1,energy=l.intensity*s.weight*mask*vis*atten;if(!energy)continue;const half=unit(add(ld,view)),nh=Math.max(0,dot(n,half)),vh=clamp(dot(view,half)),exponent=2/Math.max(.03,mat.roughness)**2-2,spec=Math.pow(nh,exponent)*(exponent+2)/32*nd,wrap=Math.max(0,(dot(n,ld)+mat.wrap)/(1+mat.wrap)),sheen=Math.pow(1-Math.max(0,dot(n,view)),4)*nd*mat.sheen;
  for(let i=0;i<3;i++){const f=(f0*(1-mat.metallic)+albedo[i]*mat.metallic)+(1-f0)*(1-vh)**5;color[i]+=lc[i]*energy*(albedo[i]*wrap*mat.diffuse*(1-mat.metallic*.85)*(1-mat.transmission)+spec*f*mat.specular+sheen*albedo[i]);}
 }}
 const cos=dot(view,n),inside=cos<0,nn=inside?mul(n,-1):n,fr=fresnel(Math.abs(cos),inside?mat.ior:1,inside?1:mat.ior),reflectDir=sub(mul(nn,2*dot(nn,view)),view);
 if(mat.mirror>0||mat.transmission>0){const reflected=reflection(scene,p,reflectDir,r.ti,c),weight=mat.transmission?fr.reflectance:mat.mirror;for(let i=0;i<3;i++)color[i]+=reflected[i]*weight*(mat.metallic?albedo[i]:1);}
 if(mat.transmission>0&&!fr.tir){const eta=inside?mat.ior:1/mat.ior,refr=unit(add(mul(view,-eta),mul(nn,eta*Math.abs(cos)-fr.cosT))),trans=reflection(scene,add(r.p,mul(refr,scene.epsilon*3)),refr,r.ti,c);for(let i=0;i<3;i++)color[i]+=trans[i]*mat.transmission*(1-fr.reflectance)*Math.sqrt(albedo[i]);}
 return tone(color,raw,c,mat,r.x,r.y);
}
async function render(scene,c,{cancel=()=>false,progress=()=>{},yieldNow=()=>new Promise(r=>setTimeout(r,0))}={}){
 validate(c);const pigments=preparePigments(scene,c);const preparedLights=c.lights.filter(l=>l.enabled).map(l=>({l,samples:lightSamples(l,c.quality.samples)}));const outputs=scene.textures.map(t=>new Uint8ClampedArray(t.data)),sum=scene.textures.map(t=>new Float32Array(t.width*t.height*3)),counts=scene.textures.map(t=>new Uint16Array(t.width*t.height)),min=scene.textures.map(t=>new Uint8Array(t.width*t.height*3).fill(255)),max=scene.textures.map(t=>new Uint8Array(t.width*t.height*3)),cache=new Map();
 let start=Date.now();for(let i=0;i<scene.records.length;i++){if(i%512===0){if(cancel())return null;if(Date.now()-start>14){progress(i/scene.records.length);await yieldNow();start=Date.now();}}const r=scene.records[i],block=Math.max(1,Math.round(c.pixel.block)),pigment=preparedColor(scene.textures[r.tex],r,pigments),key=r.ti+':'+Math.floor(r.x/block)+':'+Math.floor(r.y/block)+(c.baseView||(c.materials[r.owner]||c.defaultMaterial).baseTolerance>0?':'+pigment:'');let color=cache.get(key);if(!color){color=c.baseView?[pigment>>16,(pigment>>8)&255,pigment&255]:shade(scene,r,c,preparedLights,pigment);cache.set(key,color);}const j=r.idx*3;for(let k=0;k<3;k++){sum[r.tex][j+k]+=color[k];min[r.tex][j+k]=Math.min(min[r.tex][j+k],color[k]);max[r.tex][j+k]=Math.max(max[r.tex][j+k],color[k]);}counts[r.tex][r.idx]++;}
 let conflicts=0,touched=0,protectedUV=0;const conflictMasks=scene.textures.map(t=>new Uint8Array(t.width*t.height));for(let ti=0;ti<outputs.length;ti++){for(let i=0;i<counts[ti].length;i++){const count=counts[ti][i];if(!count)continue;if(scene.protectedUV[ti][i]){protectedUV++;continue;}touched++;let err=0;for(let k=0;k<3;k++){outputs[ti][i*4+k]=Math.round(sum[ti][i*3+k]/count);err=Math.max(err,max[ti][i*3+k]-min[ti][i*3+k]);}if(count>1&&err>(c.baseView?0:8)){conflicts++;conflictMasks[ti][i]=1;}}}progress(1);return {outputs,conflictMasks,conflicts,touched,protectedUV,records:scene.records.length,coverage:scene.coverage,protectedMasks:scene.protectedUV};
}
function merge(base,current,result,mask){if(base.length!==current.length||base.length!==result.length)throw Error('贴图尺寸已改变');let out=new Uint8ClampedArray(current),protectedPixels=0,written=0;for(let i=0;i<base.length;i+=4){if(mask&&!mask[i/4])continue;if(current[i+3]===0)continue;let changed=false;for(let k=0;k<4;k++)if(current[i+k]!==base[i+k])changed=true;if(changed){protectedPixels++;continue;}for(let k=0;k<3;k++)out[i+k]=result[i+k];out[i+3]=current[i+3];if(out[i]!==current[i]||out[i+1]!==current[i+1]||out[i+2]!==current[i+2])written++;}return {data:out,protectedPixels,written};}
return {clamp,add,sub,mul,dot,cross,length,unit,linear,srgb,lum,rgb,hex,rotate,fresnel,palettes,presets,material,light,config,validate,triangle,triangulate,lightSamples,gobo,prepare,pigmentMap,render,shade,quantize,ray,merge};
});

window.K4PixelWorkerSource="/* Pixel lighting extension, 2026. Original K4 color tools remain credited to DSH.\n * Pure, deterministic CPU shading shared by preview and bake. No model writes. */\n(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.K4PixelCore=factory();})(typeof self!=='undefined'?self:globalThis,function(){\n'use strict';\nconst clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));\nconst add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]],sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],mul=(a,s)=>a.map(x=>x*s),dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];\nconst cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],length=a=>Math.hypot(...a),unit=a=>mul(a,1/(length(a)||1));\nconst linear=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4,srgb=v=>v<=.0031308?v*12.92:1.055*Math.max(v,0)**(1/2.4)-.055;\nconst lum=a=>dot(a,[.2126,.7152,.0722]);\nfunction rgb(hex){if(!/^#[0-9a-f]{6}$/i.test(hex))throw Error('颜色必须为 #RRGGBB');return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255);}\nfunction hex(v){return '#'+v.map(x=>Math.round(clamp(x)*255).toString(16).padStart(2,'0')).join('');}\nfunction rotate(p,e){let [x,y,z]=p;for(let i=0;i<3;i++){let a=e[i]*Math.PI/180,c=Math.cos(a),s=Math.sin(a);if(i===0)[y,z]=[y*c-z*s,y*s+z*c];if(i===1)[x,z]=[x*c+z*s,-x*s+z*c];if(i===2)[x,y]=[x*c-y*s,x*s+y*c];}return [x,y,z];}\nfunction fresnel(cos,etaI,etaT){cos=clamp(Math.abs(cos));const sinT2=(etaI/etaT)**2*(1-cos*cos);if(sinT2>=1)return {reflectance:1,tir:true,cosT:0};const ct=Math.sqrt(1-sinT2),rs=(etaI*cos-etaT*ct)/(etaI*cos+etaT*ct||1),rp=(etaT*cos-etaI*ct)/(etaT*cos+etaI*ct||1);return {reflectance:(rs*rs+rp*rp)/2,tir:false,cosT:ct};}\nconst palettes={\n gunmetal:{name:'枪铁色',colors:['#121a25','#263342','#3d4c60','#596b80','#7e91a2','#b8c7d0','#e6edf0']},\n wood:{name:'木头色',colors:['#302826','#49352d','#654737','#845941','#a97552','#cf976a','#efc296']},\n army:{name:'军绿色',colors:['#1d2421','#343a2f','#4c5140','#66694c','#83835a','#a0a06c','#c3bf87']},\n desert:{name:'沙漠色',colors:['#352f28','#514333','#705c40','#92794f','#b79b69','#d8bd89','#f1deb1']},\n ice:{name:'冷白色',colors:['#536375','#77899a','#9cacb9','#bbc9d3','#d3dfe5','#e7eef2','#f8fbfd']},\n gold:{name:'金色',colors:['#30271d','#574020','#815d29','#ad8337','#d2aa4d','#e9ce78','#fff0b1']},\n silver:{name:'银色',colors:['#252a32','#3c4652','#596876','#7e8e9a','#a8b7c1','#cedae0','#eef5f8']}\n};\nconst presets={\n metal:{name:'金属',metallic:1,roughness:.3,diffuse:.12,specular:1,mirror:.18,transmission:0,ior:1.5,sheen:0,wrap:0},\n nonmetal:{name:'非金属',metallic:0,roughness:.6,diffuse:1,specular:.35,mirror:.03,transmission:0,ior:1.5,sheen:0,wrap:0},\n cloth:{name:'布料',metallic:0,roughness:.9,diffuse:1,specular:.12,mirror:0,transmission:0,ior:1.45,sheen:.38,wrap:.14},\n plastic:{name:'塑料',metallic:0,roughness:.25,diffuse:.8,specular:.85,mirror:.08,transmission:0,ior:1.46,sheen:0,wrap:0},\n stone:{name:'石质',metallic:0,roughness:.88,diffuse:1,specular:.18,mirror:0,transmission:0,ior:1.5,sheen:0,wrap:0},\n silicon:{name:'硅质硬壳',metallic:.42,roughness:.4,diffuse:.6,specular:.85,mirror:.1,transmission:0,ior:1.65,sheen:0,wrap:0},\n glass:{name:'玻璃',metallic:0,roughness:.08,diffuse:.08,specular:1,mirror:1,transmission:.9,ior:1.5,sheen:0,wrap:0},\n skin:{name:'皮肤',metallic:0,roughness:.7,diffuse:1,specular:.25,mirror:0,transmission:0,ior:1.4,sheen:0,wrap:.25}\n};\nfunction material(kind='stone'){return {...presets[kind],kind,palette:'original',baseTolerance:3,pigmentRamp:true,paletteMix:1,relief:.12,normalStrength:.5,normalFlipY:false,shadowTint:'#68788b',lightTint:'#fff0d7',tintStrength:.06};}\nfunction light(i=0){return {id:'light_'+Date.now()+'_'+i,name:'光源 '+(i+1),enabled:true,type:'area',shape:'disk',position:[-32,55,-45],rotation:[-30,0,0],size:[20,20],color:'#fff0dc',intensity:1,range:150,samples:4,points:[[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]],gobo:{enabled:false,mode:'stripes',frequency:5,duty:.55,angle:0,softness:.03,spread:50,mask:Array(256).fill(1)}};}\nfunction config(){const key=light();return {schema:'k4-pixel-lighting/1',lights:[key,{...light(1),name:'冷色补光',position:[40,30,20],color:'#c4d8ff',intensity:.3,size:[40,40]}],materials:{},defaultMaterial:material(),pixel:{block:1,darkSteps:5,lightSteps:6,pivot:.48,black:.025,white:.95,gamma:1,exposure:0,dither:0,ambient:.14,ambientColor:'#b6c5d8',shadows:true,raySamples:1},environment:{top:'#9cabbc',bottom:'#29231e',strength:.25},camera:{position:[55,35,65],target:[0,10,0],dof:false,focus:80,aperture:0,maxBlur:5},quality:{samples:4},customPalettes:{}};}\nfunction validate(c){\n if(!c||c.schema!=='k4-pixel-lighting/1'||!Array.isArray(c.lights))throw Error('不是像素打光方案');\n if(c.lights.length>64)throw Error('单方案最多 64 盏灯；可分方案烘焙');\n const num=(v,min,max,label)=>{if(typeof v!=='number'||!Number.isFinite(v)||v<min||v>max)throw Error(label+' 超出范围');};\n for(const l of c.lights){num(l.intensity,0,100,'光强');num(l.range,.01,1e7,'范围');if(!['point','area','directional'].includes(l.type)||!['disk','rectangle','polygon'].includes(l.shape))throw Error('灯型无效');for(const p of [l.position,l.rotation]){if(!Array.isArray(p)||p.length!==3)throw Error('三维向量无效');p.forEach(v=>num(v,-1e7,1e7,'坐标'));}l.size.forEach(v=>num(v,.001,1e6,'灯尺寸'));rgb(l.color);if(!Array.isArray(l.points)||l.points.length<3||l.points.length>128)throw Error('轮廓需 3–128 点');l.points.forEach(p=>p.forEach(v=>num(v,-100,100,'轮廓')));if(l.gobo.mask.length!==256)throw Error('灯片需 16×16');l.gobo.mask.forEach(v=>num(v,0,1,'灯片'));num(l.gobo.frequency,1,64,'光栅频率');num(l.gobo.duty,.01,.99,'光栅占空');num(l.gobo.spread,1,179,'投射角');}\n for(const [k,a,b] of [['darkSteps',2,32],['lightSteps',2,32],['block',1,32],['pivot',.05,.95],['black',0,.5],['white',.5,1],['gamma',.2,4],['exposure',-5,5],['ambient',0,2],['dither',0,1]])num(c.pixel[k],a,b,k);\n num(c.quality.samples,1,32,'灯采样');num(c.camera.focus,.01,1e7,'焦距');num(c.camera.aperture,0,20,'光圈');num(c.camera.maxBlur,0,20,'模糊');c.camera.position.forEach(v=>num(v,-1e7,1e7,'相机'));rgb(c.pixel.ambientColor);rgb(c.environment.top);rgb(c.environment.bottom);num(c.environment.strength,0,3,'环境反射');\n for(const m of [c.defaultMaterial,...Object.values(c.materials)]){for(const k of ['metallic','roughness','diffuse','specular','mirror','transmission','sheen','wrap','relief','paletteMix','tintStrength'])num(m[k],0,1,k);if(m.pigmentRamp!==undefined && typeof m.pigmentRamp!=='boolean')throw Error('固有色色阶开关无效');num(m.baseTolerance??0,0,12,'底色归并容差');if(!Number.isInteger(m.baseTolerance??0))throw Error('底色容差需为整数');num(m.normalStrength??.5,0,1,'法线强度');num(m.ior,1,3,'IOR');rgb(m.shadowTint);rgb(m.lightTint);}\n for(const p of Object.values(c.customPalettes||{})){if(!p.colors||p.colors.length<2||p.colors.length>32)throw Error('色卡需 2–32 色');p.colors.forEach(rgb);}\n return c;\n}\nfunction triangle(a,b,c,uv,tex,owner){let n=unit(cross(sub(b,a),sub(c,a)));return {a,b,c,uv,tex,owner,n,min:[0,1,2].map(i=>Math.min(a[i],b[i],c[i])),max:[0,1,2].map(i=>Math.max(a[i],b[i],c[i]))};}\nfunction bvh(tris,ids=tris.map((_,i)=>i)){\n const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];for(const id of ids){const t=tris[id];for(let i=0;i<3;i++){min[i]=Math.min(min[i],t.min[i]);max[i]=Math.max(max[i],t.max[i]);}}\n if(ids.length<=8)return {min,max,ids};const axis=[0,1,2].sort((a,b)=>(max[b]-min[b])-(max[a]-min[a]))[0];ids.sort((a,b)=>(tris[a].min[axis]+tris[a].max[axis])-(tris[b].min[axis]+tris[b].max[axis]));const mid=ids.length>>1;return {min,max,left:bvh(tris,ids.slice(0,mid)),right:bvh(tris,ids.slice(mid))};\n}\nfunction boxHit(node,o,d,limit){let near=0,far=limit;for(let i=0;i<3;i++){if(Math.abs(d[i])<1e-10){if(o[i]<node.min[i]||o[i]>node.max[i])return false;continue;}let a=(node.min[i]-o[i])/d[i],b=(node.max[i]-o[i])/d[i];near=Math.max(near,Math.min(a,b));far=Math.min(far,Math.max(a,b));if(far<near)return false;}return true;}\nfunction intersect(t,o,d){const e1=sub(t.b,t.a),e2=sub(t.c,t.a),p=cross(d,e2),det=dot(e1,p);if(Math.abs(det)<1e-10)return null;const inv=1/det,s=sub(o,t.a),u=dot(s,p)*inv;if(u<0||u>1)return null;const q=cross(s,e1),v=dot(d,q)*inv;if(v<0||u+v>1)return null;const dist=dot(e2,q)*inv;return dist>1e-5?{dist,u,v}:null;}\nfunction sampleTexture(scene,t,u,v){if(t.tex<0)return [127,127,127,255];const tex=scene.textures[t.tex],a=t.uv;const x=clamp(Math.floor((a[0]*(1-u-v)+a[2]*u+a[4]*v)*tex.width),0,tex.width-1),y=clamp(Math.floor((a[1]*(1-u-v)+a[3]*u+a[5]*v)*tex.height),0,tex.height-1),k=(y*tex.width+x)*4;return Array.from(tex.data.slice(k,k+4));}\nfunction ray(scene,o,d,limit=1e9,skip=-1){let best=null;const stack=[scene.tree];while(stack.length){const node=stack.pop();if(!boxHit(node,o,d,best?best.dist:limit))continue;if(node.ids){for(const id of node.ids){if(id===skip)continue;const t=scene.triangles[id],h=intersect(t,o,d);if(!h||h.dist>=limit||best&&h.dist>=best.dist)continue;const color=sampleTexture(scene,t,h.u,h.v);if(color[3]<8)continue;best={...h,id,color};}}else stack.push(node.left,node.right);}return best;}\nfunction visibility(scene,p,d,dist,skip){let transmission=1,origin=p,remaining=dist;for(let i=0;i<6&&transmission>.02;i++){const h=ray(scene,origin,d,remaining,skip);if(!h)break;transmission*=1-h.color[3]/255;if(transmission<.02)return 0;origin=add(origin,mul(d,h.dist+scene.epsilon));remaining-=h.dist+scene.epsilon;if(remaining<=0)break;}return transmission;}\nfunction halton(i,b){let f=1,r=0;while(i){f/=b;r+=f*(i%b);i=Math.floor(i/b);}return r;}\n// Ear clipping handles concave simple lamp outlines; each vertex may carry depth.\nfunction triangulate(poly){let ids=poly.map((_,i)=>i),out=[];let area=0;for(let i=0;i<poly.length;i++){let a=poly[i],b=poly[(i+1)%poly.length];area+=a[0]*b[1]-b[0]*a[1];}if(area<0)ids.reverse();const z=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);let guard=0;while(ids.length>3&&guard++<poly.length**2){let clipped=false;for(let i=0;i<ids.length;i++){const a=ids[(i+ids.length-1)%ids.length],b=ids[i],c=ids[(i+1)%ids.length];if(z(poly[a],poly[b],poly[c])<=1e-9)continue;const inside=ids.some(k=>k!==a&&k!==b&&k!==c&&z(poly[a],poly[b],poly[k])>=0&&z(poly[b],poly[c],poly[k])>=0&&z(poly[c],poly[a],poly[k])>=0);if(inside)continue;out.push([a,b,c]);ids.splice(i,1);clipped=true;break;}if(!clipped)throw Error('灯轮廓有交叉或重合，请调整控制点');}if(ids.length===3)out.push(ids);if(!out.length)throw Error('灯轮廓面积为零');return out;}\nfunction lightSamples(l,count){if(l.type!=='area')return [{p:l.position,weight:1}];const n=Math.max(1,count),out=[];let pieces,weights,total;if(l.shape==='polygon'){pieces=triangulate(l.points);weights=pieces.map(t=>length(cross(sub(l.points[t[1]],l.points[t[0]]),sub(l.points[t[2]],l.points[t[0]])))/2);total=weights.reduce((a,b)=>a+b,0);}\n for(let i=1;i<=n;i++){let x,y,z=0;if(l.shape==='disk'){let r=Math.sqrt(halton(i,2))*.5,a=halton(i,3)*Math.PI*2;x=Math.cos(a)*r;y=Math.sin(a)*r;}else if(l.shape==='polygon'){let q=(i-.5)/n*total,j=0;while(j<weights.length-1&&q>weights[j])q-=weights[j++];let [a,b,c]=pieces[j].map(k=>l.points[k]),u=Math.sqrt(halton(i,2)),v=halton(i,3);[x,y,z]=add(mul(a,1-u),add(mul(b,u*(1-v)),mul(c,u*v)));}else{x=halton(i,2)-.5;y=halton(i,3)-.5;}const p=add(l.position,rotate([x*l.size[0],y*l.size[1],z*Math.max(...l.size)],l.rotation));out.push({p,weight:1/n});}return out;}\nfunction gobo(l,p){if(!l.gobo.enabled)return 1;const g=l.gobo,delta=sub(p,l.position),ux=rotate([1,0,0],l.rotation),uy=rotate([0,1,0],l.rotation),uz=rotate([0,0,1],l.rotation),z=dot(delta,uz);if(z<=1e-6)return 0;const spread=Math.tan(g.spread*Math.PI/360)*z;let x=dot(delta,ux)/(spread||1),y=dot(delta,uy)/(spread||1),a=g.angle*Math.PI/180;[x,y]=[x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a)];if(Math.abs(x)>1||Math.abs(y)>1)return 0;if(g.mode==='mask'){let ix=clamp(Math.floor((x*.5+.5)*16),0,15),iy=clamp(Math.floor((.5-y*.5)*16),0,15);return g.mask[iy*16+ix];}let f=((x*.5+.5)*g.frequency)%1,dist=g.duty-f;return clamp(dist/(g.softness||.001)+.5);}\nfunction environment(d,c){const t=clamp(d[1]*.5+.5),a=rgb(c.environment.bottom).map(linear),b=rgb(c.environment.top).map(linear);return a.map((v,i)=>(v*(1-t)+b[i]*t)*c.environment.strength);}\nfunction reflection(scene,p,d,skip,c){const h=ray(scene,p,d,1e7,skip);if(!h)return environment(d,c);return h.color.slice(0,3).map(v=>linear(v/255)*(.25+c.pixel.ambient));}\nconst bayer=[0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5];\nfunction quantize(value,c,x=0,y=0){const p=c.pixel,t=clamp((value-p.black)/(p.white-p.black)),a=p.pivot,n=t<a?p.darkSteps-1:p.lightSteps-1,start=t<a?0:a,span=t<a?a:1-a;let q=(t-start)/span*n;const noise=(bayer[(y%4)*4+x%4]/16-.5)*p.dither;q=Math.round(q+noise);return p.black+(start+clamp(q/n)*span)*(p.white-p.black);}\nfunction tone(color,base,c,mat,x,y){const encoded=color.map(v=>srgb(Math.max(0,v)*2**c.pixel.exposure)),y0=lum(encoded),q=quantize(clamp(y0)**(1/c.pixel.gamma),c,x,y);let out=encoded.map(v=>clamp(v*q/(y0||1)));\n // Quantize along the pigment's own shadow/midtone/highlight ramp. Retain\n // the chromatic difference contributed by coloured lights and specular reflection.\n if(mat.pigmentRamp && mat.palette==='original'){\n  const mid=base.map(v=>v/255),pivot=lum(mid);\n  const at=value=>value<=pivot?mul(mid,value/Math.max(1e-8,pivot)):\n   mid.map(v=>v+(1-v)*(value-pivot)/Math.max(1e-8,1-pivot));\n  const after=at(q),before=at(clamp(y0));\n  out=after.map((v,i)=>clamp(v+encoded[i]-before[i]));\n }\n const ramps={...palettes,...c.customPalettes},r=ramps[mat.palette];if(r){const target=clamp((q-c.pixel.black)/(c.pixel.white-c.pixel.black)),i=Math.round(target*(r.colors.length-1)),mapped=rgb(r.colors[i]);out=out.map((v,j)=>v*(1-mat.paletteMix)+mapped[j]*mat.paletteMix);}\n const tint=rgb(q<c.pixel.pivot?mat.shadowTint:mat.lightTint),tl=lum(tint)||1;out=out.map((v,i)=>clamp(v*(1-mat.tintStrength)+(tint[i]*q/tl)*mat.tintStrength));return out.map(v=>Math.round(v*255));}\nfunction prepare(scene){\n scene.triangles=scene.triangles.map(t=>({...triangle(t.a,t.b,t.c,t.uv,t.tex,t.owner),paint:t.paint!==false}));scene.tree=bvh(scene.triangles);scene.epsilon=Math.max(1e-5,length(sub(scene.tree.max,scene.tree.min))*1e-5);scene.records=[];scene.coverage=scene.textures.map(t=>new Uint32Array(t.width*t.height));scene.protectedUV=scene.textures.map(t=>new Uint8Array(t.width*t.height));\n for(let ti=0;ti<scene.triangles.length;ti++){const t=scene.triangles[ti];if(t.tex<0)continue;const tex=scene.textures[t.tex],uv=t.uv.map((v,i)=>v*(i%2?tex.height:tex.width)),[ax,ay,bx,by,cx,cy]=uv,den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);if(Math.abs(den)<1e-8)continue;\n  let x0=clamp(Math.floor(Math.min(ax,bx,cx)),0,tex.width-1),x1=clamp(Math.ceil(Math.max(ax,bx,cx)),0,tex.width),y0=clamp(Math.floor(Math.min(ay,by,cy)),0,tex.height-1),y1=clamp(Math.ceil(Math.max(ay,by,cy)),0,tex.height);\n  for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){let a=((by-cy)*(x+.5-cx)+(cx-bx)*(y+.5-cy))/den,b=((cy-ay)*(x+.5-cx)+(ax-cx)*(y+.5-cy))/den,cc=1-a-b;if(a<-.00001||b<-.00001||cc<-.00001)continue;const idx=y*tex.width+x;if(!t.paint){scene.protectedUV[t.tex][idx]=1;continue;}if(tex.data[idx*4+3]===0)continue;const p=add(mul(t.a,a),add(mul(t.b,b),mul(t.c,cc)));scene.records.push({ti,idx,x,y,p,n:t.n,tex:t.tex,owner:t.owner});scene.coverage[t.tex][idx]++;if(scene.records.length>3000000)throw Error('有效采样超过 300 万；请缩小选定部件或纹理分辨率');}\n }\n return scene;\n}\nfunction surfaceNormal(scene,r,mat,c){const normalMap=scene.normalMaps?.[r.tex];if(mat.relief===0&&!normalMap)return r.n;const t=scene.triangles[r.ti],tex=scene.textures[r.tex],val=(x,y)=>{let k=(clamp(y,0,tex.height-1)*tex.width+clamp(x,0,tex.width-1))*4;return lum(Array.from(tex.data.slice(k,k+3)).map(v=>v/255));};let block=Math.max(1,Math.round(c.pixel.block)),x=Math.floor(r.x/block)*block,y=Math.floor(r.y/block)*block;const dx=val(x+block,y)-val(x-block,y),dy=val(x,y+block)-val(x,y-block),e1=sub(t.b,t.a),e2=sub(t.c,t.a),du=t.uv[2]-t.uv[0],dv=t.uv[3]-t.uv[1],du2=t.uv[4]-t.uv[0],dv2=t.uv[5]-t.uv[1],det=du*dv2-du2*dv;if(Math.abs(det)<1e-9)return r.n;const tangent=unit(mul(sub(mul(e1,dv2),mul(e2,dv)),1/det)),bitangent=unit(mul(sub(mul(e2,du),mul(e1,du2)),1/det));\n if(normalMap){const k=(clamp(y,0,tex.height-1)*tex.width+clamp(x,0,tex.width-1))*4,nx=(normalMap[k]/127.5-1)*(mat.normalStrength??.5),ny=(normalMap[k+1]/127.5-1)*(mat.normalStrength??.5)*(mat.normalFlipY?1:-1),nz=Math.max(.02,normalMap[k+2]/127.5-1);return unit(add(mul(r.n,nz),add(mul(tangent,nx),mul(bitangent,ny))));}\n return unit(sub(r.n,add(mul(tangent,dx*mat.relief),mul(bitangent,dy*mat.relief))));}\n// Histograms belong to a captured baseline. Deduplicate triangle coverage within\n// each element/atlas, keeping alpha and hand-protected/shared areas out of training.\nfunction pigmentRegions(scene){\n if(scene.pigmentRegions)return scene.pigmentRegions;\n const regions=new Map();\n for(const r of scene.records){\n  const tex=scene.textures[r.tex],offset=r.idx*4;\n  if(scene.protectedUV[r.tex][r.idx]||tex.data[offset+3]!==255||tex.skipPigment)continue;\n  const id=r.owner+':'+r.tex;\n  let region=regions.get(id);\n  if(!region){region={owner:r.owner,seen:new Set(),counts:new Map()};regions.set(id,region);}\n  if(region.seen.has(r.idx))continue;\n  region.seen.add(r.idx);\n  const key=(tex.data[offset]<<16)|(tex.data[offset+1]<<8)|tex.data[offset+2];\n  region.counts.set(key,(region.counts.get(key)||0)+1);\n }\n for(const region of regions.values())delete region.seen;\n scene.pigmentRegions=regions;\n return regions;\n}\nfunction pigmentMap(counts,tolerance){\n const bins=new Map(),map=new Map(),stride=tolerance+1;\n const bin=(r,g,b)=>(r+1)*66049+(g+1)*257+b+1;\n const ordered=[...counts.keys()].sort((a,b)=>counts.get(b)-counts.get(a)||a-b);\n for(const key of ordered){\n  const r=key>>16,g=(key>>8)&255,b=key&255;\n  const x=Math.floor(r/stride),y=Math.floor(g/stride),z=Math.floor(b/stride);\n  let nearest=key,best=Infinity;\n  for(let i=x-1;i<=x+1;i++)for(let j=y-1;j<=y+1;j++)for(let k=z-1;k<=z+1;k++){\n   for(const anchor of bins.get(bin(i,j,k))||[]){\n    const dr=r-(anchor>>16),dg=g-((anchor>>8)&255),db=b-(anchor&255),dist=dr*dr+dg*dg+db*db;\n    if(Math.max(Math.abs(dr),Math.abs(dg),Math.abs(db))<=tolerance && dist<best){nearest=anchor;best=dist;}\n   }\n  }\n  if(nearest!==key)map.set(key,nearest);\n  else {const cell=bin(x,y,z);if(!bins.has(cell))bins.set(cell,[]);bins.get(cell).push(key);}\n }\n return map;\n}\nfunction preparePigments(scene,c){\n const maps=new Map();\n if(![c.defaultMaterial,...Object.values(c.materials)].some(m=>m.baseTolerance>0&&m.kind!=='glass'))return maps;\n for(const [id,region] of pigmentRegions(scene)){\n  const mat=c.materials[region.owner]||c.defaultMaterial,tol=mat.baseTolerance||0;\n  if(!tol||mat.kind==='glass')continue;\n  if(region.tolerance!==tol){region.map=pigmentMap(region.counts,tol);region.tolerance=tol;}\n  if(region.map.size)maps.set(id,region.map);\n }\n return maps;\n}\nfunction preparedColor(tex,r,maps){\n const offset=r.idx*4,raw=tex.data;\n const key=(raw[offset]<<16)|(raw[offset+1]<<8)|raw[offset+2];\n if(!maps?.size||raw[offset+3]!==255)return key;\n return maps.get(r.owner+':'+r.tex)?.get(key)??key;\n}\nfunction shade(scene,r,c,preparedLights,pigment){const mat=c.materials[r.owner]||c.defaultMaterial,tex=scene.textures[r.tex],raw=pigment===undefined?Array.from(tex.data.slice(r.idx*4,r.idx*4+3)):[pigment>>16,(pigment>>8)&255,pigment&255],albedo=raw.map(v=>linear(v/255)),n=surfaceNormal(scene,r,mat,c),p=add(r.p,mul(n,scene.epsilon)),view=unit(sub(c.camera.position,p));let color=albedo.map((v,i)=>v*c.pixel.ambient*linear(rgb(c.pixel.ambientColor)[i])),f0=((mat.ior-1)/(mat.ior+1))**2;\n for(const {l,samples} of preparedLights){const mask=gobo(l,p);if(mask<=0)continue;let lc=rgb(l.color).map(linear);for(const s of samples){const delta=sub(s.p,p),dist=length(delta),ld=l.type==='directional'?unit(rotate([0,0,-1],l.rotation)):unit(delta),nd=Math.max(0,dot(n,ld)),atten=l.type==='directional'?1:1/(1+(dist/l.range)**2),vis=c.pixel.shadows?visibility(scene,p,ld,l.type==='directional'?1e7:dist,r.ti):1,energy=l.intensity*s.weight*mask*vis*atten;if(!energy)continue;const half=unit(add(ld,view)),nh=Math.max(0,dot(n,half)),vh=clamp(dot(view,half)),exponent=2/Math.max(.03,mat.roughness)**2-2,spec=Math.pow(nh,exponent)*(exponent+2)/32*nd,wrap=Math.max(0,(dot(n,ld)+mat.wrap)/(1+mat.wrap)),sheen=Math.pow(1-Math.max(0,dot(n,view)),4)*nd*mat.sheen;\n  for(let i=0;i<3;i++){const f=(f0*(1-mat.metallic)+albedo[i]*mat.metallic)+(1-f0)*(1-vh)**5;color[i]+=lc[i]*energy*(albedo[i]*wrap*mat.diffuse*(1-mat.metallic*.85)*(1-mat.transmission)+spec*f*mat.specular+sheen*albedo[i]);}\n }}\n const cos=dot(view,n),inside=cos<0,nn=inside?mul(n,-1):n,fr=fresnel(Math.abs(cos),inside?mat.ior:1,inside?1:mat.ior),reflectDir=sub(mul(nn,2*dot(nn,view)),view);\n if(mat.mirror>0||mat.transmission>0){const reflected=reflection(scene,p,reflectDir,r.ti,c),weight=mat.transmission?fr.reflectance:mat.mirror;for(let i=0;i<3;i++)color[i]+=reflected[i]*weight*(mat.metallic?albedo[i]:1);}\n if(mat.transmission>0&&!fr.tir){const eta=inside?mat.ior:1/mat.ior,refr=unit(add(mul(view,-eta),mul(nn,eta*Math.abs(cos)-fr.cosT))),trans=reflection(scene,add(r.p,mul(refr,scene.epsilon*3)),refr,r.ti,c);for(let i=0;i<3;i++)color[i]+=trans[i]*mat.transmission*(1-fr.reflectance)*Math.sqrt(albedo[i]);}\n return tone(color,raw,c,mat,r.x,r.y);\n}\nasync function render(scene,c,{cancel=()=>false,progress=()=>{},yieldNow=()=>new Promise(r=>setTimeout(r,0))}={}){\n validate(c);const pigments=preparePigments(scene,c);const preparedLights=c.lights.filter(l=>l.enabled).map(l=>({l,samples:lightSamples(l,c.quality.samples)}));const outputs=scene.textures.map(t=>new Uint8ClampedArray(t.data)),sum=scene.textures.map(t=>new Float32Array(t.width*t.height*3)),counts=scene.textures.map(t=>new Uint16Array(t.width*t.height)),min=scene.textures.map(t=>new Uint8Array(t.width*t.height*3).fill(255)),max=scene.textures.map(t=>new Uint8Array(t.width*t.height*3)),cache=new Map();\n let start=Date.now();for(let i=0;i<scene.records.length;i++){if(i%512===0){if(cancel())return null;if(Date.now()-start>14){progress(i/scene.records.length);await yieldNow();start=Date.now();}}const r=scene.records[i],block=Math.max(1,Math.round(c.pixel.block)),pigment=preparedColor(scene.textures[r.tex],r,pigments),key=r.ti+':'+Math.floor(r.x/block)+':'+Math.floor(r.y/block)+(c.baseView||(c.materials[r.owner]||c.defaultMaterial).baseTolerance>0?':'+pigment:'');let color=cache.get(key);if(!color){color=c.baseView?[pigment>>16,(pigment>>8)&255,pigment&255]:shade(scene,r,c,preparedLights,pigment);cache.set(key,color);}const j=r.idx*3;for(let k=0;k<3;k++){sum[r.tex][j+k]+=color[k];min[r.tex][j+k]=Math.min(min[r.tex][j+k],color[k]);max[r.tex][j+k]=Math.max(max[r.tex][j+k],color[k]);}counts[r.tex][r.idx]++;}\n let conflicts=0,touched=0,protectedUV=0;const conflictMasks=scene.textures.map(t=>new Uint8Array(t.width*t.height));for(let ti=0;ti<outputs.length;ti++){for(let i=0;i<counts[ti].length;i++){const count=counts[ti][i];if(!count)continue;if(scene.protectedUV[ti][i]){protectedUV++;continue;}touched++;let err=0;for(let k=0;k<3;k++){outputs[ti][i*4+k]=Math.round(sum[ti][i*3+k]/count);err=Math.max(err,max[ti][i*3+k]-min[ti][i*3+k]);}if(count>1&&err>(c.baseView?0:8)){conflicts++;conflictMasks[ti][i]=1;}}}progress(1);return {outputs,conflictMasks,conflicts,touched,protectedUV,records:scene.records.length,coverage:scene.coverage,protectedMasks:scene.protectedUV};\n}\nfunction merge(base,current,result,mask){if(base.length!==current.length||base.length!==result.length)throw Error('贴图尺寸已改变');let out=new Uint8ClampedArray(current),protectedPixels=0,written=0;for(let i=0;i<base.length;i+=4){if(mask&&!mask[i/4])continue;if(current[i+3]===0)continue;let changed=false;for(let k=0;k<4;k++)if(current[i+k]!==base[i+k])changed=true;if(changed){protectedPixels++;continue;}for(let k=0;k<3;k++)out[i+k]=result[i+k];out[i+3]=current[i+3];if(out[i]!==current[i]||out[i+1]!==current[i+1]||out[i+2]!==current[i+2])written++;}return {data:out,protectedPixels,written};}\nreturn {clamp,add,sub,mul,dot,cross,length,unit,linear,srgb,lum,rgb,hex,rotate,fresnel,palettes,presets,material,light,config,validate,triangle,triangulate,lightSamples,gobo,prepare,pigmentMap,render,shade,quantize,ray,merge};\n});\n\nlet scene=null,generation=0;\nself.onmessage=async function(e){const m=e.data;try{if(m.type==='init'){scene=K4PixelCore.prepare(m.scene);self.postMessage({type:'ready',records:scene.records.length});}else if(m.type==='normal'){scene.normalMaps=scene.normalMaps||{};if(m.data)scene.normalMaps[m.tex]=m.data;else delete scene.normalMaps[m.tex];}else if(m.type==='render'){const id=m.id;generation=id;const start=Date.now();const result=await K4PixelCore.render(scene,m.config,{cancel:()=>generation!==id,progress:value=>self.postMessage({type:'progress',id,value})});if(result&&generation===id)self.postMessage({type:'result',id,result,ms:Date.now()-start});}}catch(err){self.postMessage({type:'error',message:err.message,stack:err.stack});}};\n";
window.K4PixelLessons="底色先行\n以捕获的有效 UV 颜色按部件计频，每个近色只向原来的高频锚色归并。先看独立底色，认清刻意的暗纹，再打开多灯。固有色为阶梯中点，接触面压暗、齐平拼接连续、朝光凸棱局部提亮。\n\n整体配光，而非逐块涂色\n先区分固有色、图案、法线结构与照明。胸、腹、肢体共享同一组灯；不要每个 Cube 重启高光。源照片用于辨认，不默认把写实纹理直接缩小当作像素稿。\n\n光形跟着结构走\n点光产生紧凑反光，面光产生宽缓反光，灯条用于确实需要长反光的表面。高光锁在凸棱、折面和曲率变化，不在平面上撒白点。不是所有边都画亮线，背光边也不描一圈黑。\n\n明暗色阶分开调整\n肤布从 4–8 个主体明暗档起步，金属可从 8–18 档起步。这不是固定配额。暗部成一大块时，先在该区间增加一阶，不要整体抬黑位；高光过粗时先缩小灯或调整粗糙度，不要抹掉整块立体感。\n\n预制色卡\n枪铁、木头、军绿、沙漠、冷白、金、银均按暗 → 亮排列。色卡只改变选定材质；需要保留颜料分区时先用“原颜料”，或降低色卡混合。可修改每个色格、增加或减少色阶并保存自定义。让饱和度与明度分别变化，避免反馈极端化。\n\n冷暖与藏色\n光色在线性空间参与材质计算，暗部可藏冷灰，亮部可微暖，但不强行给所有暗面染蓝。先用 0.03–0.08 的藏色强度，灰度观察之后再看彩色。藏色不能把皮肤、骨质、金属的固有色换掉。\n\n材质区别\n金属：较低漫反射，反射带颜料色；粗糙度控制反光宽度。布料：宽柔明暗、弱高光、少量绒面；塑料：有色漫反射加中性镜面反光；石质：压低镜面、依靠凹凸与遮挡。硅质硬壳介于矿物与半金属之间。透明材质的 IOR 决定菲涅耳反射与临界角；不能用纯白高光代替透射。\n\n法线与细节\n几何法线决定大转面。当前“原纹理浅浮雕”是已有像素梯度的人工概括，不是自动读懂了源法线。源法线必须先核对通道、UV 与切线方向；不能把法线紫绿色直接贴上去。小甲片、裂纹用贴图表达，别为每个纹路堆细条 Cube。\n\n遮挡与反射\n鼻子、下颌、甲片、发束会投影；深缝需要闭塞。调整三维灯位后看遮挡是否随之移动。工作台使用实际模型三角面与 alpha 遮挡，镜面与透射为一次场景采样，不包含多次反弹或焦散。镜面贴图固定了所选观察方向，动态模型须检查其他方向。\n\n像素密度与接缝\n1 图像像素不一定等于 1 模型单位。UV 和逻辑色块决定实际密度。工作台不自动改 UV 密度；不借提高 PNG 分辨率掩盖混素。角处应先做好几何衔接，再统一颜色；同一 UV 被不同朝向使用时不能同时保存两套光影，先拆 UV 或跳过冲突区。\n\n避免大色块与噪声\n色簇沿曲面连续。缺少过渡先重分色阶边界；不要随机撒点，不要无限增色。有序网点默认关闭；只有需要旧式网点表现时再启用。小于一个逻辑像素的噪点不是细节。\n\n手调保护与烘焙\n捕获建立原贴图基线，实时预览不写工程。烘焙只更新有效 UV 的 RGB，保留 alpha；捕获后手绘过的像素跳过。几何或 UV 变更时必须重新捕获。共享 UV 冲突默认阻止烘焙，范围外共用 UV 自动保护。一次烘焙对应一次撤销；重新调灯始终从捕获的原颜料出发，避免反复叠黑。\n\n景深边界\n景深依赖镜头、深度与遮挡，只用于预览和画面导出；不能成为各视角通用的 UV 颜色。灯光、材质响应、色阶、光栅可写进贴图；此后是静态像素，不会在游戏中继续计算这些光源。\n\n来源\n统一建模工具包 v1.3：默认配光与像素绘制、像素色阶与冷暖约定、打光阴影与法线绘制、学习笔记与失败复盘。仅总结方法，不嵌入第三方角色名称、模型或教程原图。\n";
/* K4 extension UI and transactional Blockbench adapter. No external network. */
(function(){'use strict';
const C=window.K4PixelCore;
const clone=v=>JSON.parse(JSON.stringify(v)),escape=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let action,style,dialog,session=null;
const css=`
#k4pl{display:grid;grid-template-columns:minmax(380px,1fr) 360px;gap:10px;height:min(78vh,800px);font-size:13px;color:var(--color-text)}
#k4pl .pl-left{display:flex;flex-direction:column;min-width:0}#k4pl .pl-view{flex:1;min-height:250px;position:relative;background:#242a33;border-radius:4px;overflow:hidden}#k4pl .pl-view>canvas{width:100%;height:100%;display:block}#k4pl .pl-caption{position:absolute;bottom:6px;left:8px;color:#c6d0db;pointer-events:none;font-size:11px;background:#171b22b8;padding:3px 6px}
#k4pl .pl-bar{display:flex;flex-wrap:wrap;gap:5px;padding:5px 0}#k4pl button{padding:5px 8px;min-height:28px;border:1px solid #545c66;background:var(--color-button);color:inherit;border-radius:4px;cursor:pointer}#k4pl button:hover{background:var(--color-accent)}#k4pl button.primary{background:#326fbd;color:white}#k4pl button:disabled{opacity:.45;cursor:default}#k4pl .pl-controls{overflow:auto;padding-right:7px}#k4pl details{border-bottom:1px solid #4d525c;margin-bottom:8px;padding-bottom:8px}#k4pl summary{font-weight:bold;cursor:pointer;padding:7px 0}
#k4pl label{display:flex;align-items:center;justify-content:space-between;gap:6px;margin:6px 0}#k4pl input[type=number]{width:84px;padding:3px}#k4pl input[type=color]{width:55px;height:27px;border:none;padding:0}#k4pl input[type=range]{width:135px}#k4pl select{max-width:220px;padding:4px}#k4pl .xyz{display:grid;grid-template-columns:20px repeat(3,1fr);gap:4px;align-items:center;margin:6px 0}#k4pl .xyz input{width:100%;min-width:0}#k4pl .pl-note{font-size:11px;opacity:.8;line-height:1.5;margin:6px 0}#k4pl .pl-status{padding:6px;background:#1e242e;color:#d7e0ec;min-height:46px;white-space:pre-wrap;font-size:12px}#k4pl .pl-palette-grid{display:grid;grid-template-columns:1fr 1fr;gap:4px}#k4pl .pl-palette{display:flex;align-items:center;gap:6px;justify-content:space-between;padding:6px}#k4pl .pl-palette.active{outline:2px solid #428fec}#k4pl .pl-swatches{display:flex;border-radius:3px;overflow:hidden}#k4pl .pl-swatches i{display:block;width:10px;height:15px}#k4pl .pl-editor{display:flex;gap:3px;flex-wrap:wrap;margin:6px 0}#k4pl .pl-editor input[type=color]{width:26px;height:26px}#k4pl .pl-gridcan{background:#1b232e;border:1px solid #637083;touch-action:none;cursor:crosshair}#k4pl progress{width:100%;height:5px}#k4pl .pl-help{line-height:1.65;white-space:pre-wrap;max-height:400px;overflow:auto;font-size:12px}#k4pl .pl-row{display:flex;gap:5px;align-items:center;flex-wrap:wrap}
`;
function num(label,key,value,min,max,step=.1){return `<label>${escape(label)}<input data-key="${key}" type="number" value="${value}" min="${min}" max="${max}" step="${step}"></label>`;}
function color(label,key,value){return `<label>${escape(label)}<input data-key="${key}" type="color" value="${value}"></label>`;}
function check(label,key,value){return `<label>${escape(label)}<input data-key="${key}" type="checkbox" ${value?'checked':''}></label>`;}
function select(label,key,value,options){return `<label>${escape(label)}<select data-key="${key}">${Object.entries(options).map(([v,n])=>`<option value="${escape(v)}" ${v===value?'selected':''}>${escape(n)}</option>`).join('')}</select></label>`;}
function xyz(label,key,value){return `<div class="xyz"><span>${label}</span>${value.map((v,i)=>`<input aria-label="${label}${'XYZ'[i]}" title="${'XYZ'[i]}" data-key="${key}.${i}" type="number" step="0.5" value="${v}">`).join('')}</div>`;}
function setPath(root,path,value){const keys=path.split('.');let obj=root;for(const k of keys.slice(0,-1))obj=obj[k];obj[keys.at(-1)]=value;}
function captureScene(scope){
 if(!window.Project)throw Error('请先打开模型');if(Timeline?.playing)throw Error('请暂停动画，固定要绘制的姿势');
 scene.updateMatrixWorld(true);const elements=Outliner.elements.filter(e=>e.mesh&&e.mesh.geometry&&e.visibility!==false&&e.export!==false),selected=new Set(Outliner.selected.map(e=>e.uuid));
 if(scope==='selected'&&!selected.size)throw Error('请先在 BB 选中要绘制的部件');
 const textures=Texture.all.map(t=>{if(t.layers_enabled)throw Error('请先在副本中合并纹理图层：'+t.name);if(t.frameCount>1)throw Error('动画贴图请先拆出当前帧：'+t.name);const canvas=document.createElement('canvas');canvas.width=t.width;canvas.height=t.height;canvas.getContext('2d').drawImage(t.canvas||t.img,0,0);const data=canvas.getContext('2d').getImageData(0,0,t.width,t.height).data;return {uuid:t.uuid,name:t.name,width:t.width,height:t.height,skipPigment:(t.pbr_channel && t.pbr_channel!=='color')||['emissive','additive'].includes(t.render_mode),data:new Uint8ClampedArray(data)};});
 const maps=Texture.all.map(t=>({uuid:t.uuid,mat:t.getMaterial(),map:t.getMaterial().map||t.getMaterial().uniforms?.map?.value}));const triangles=[],objects=[];
 for(const e of elements){const geom=e.mesh.geometry,pos=geom.attributes.position,uv=geom.attributes.uv;if(!uv)continue;const index=geom.index,indexCount=index?index.count:pos.count,mats=Array.isArray(e.mesh.material)?e.mesh.material:[e.mesh.material],groups=geom.groups.length?geom.groups:[{start:0,count:indexCount,materialIndex:0}],paint=scope!=='selected'||selected.has(e.uuid);objects.push({uuid:e.uuid,name:e.name,paint});
  for(let offset=0;offset<indexCount;offset+=3){const g=groups.find(g=>offset>=g.start&&offset<g.start+g.count),mat=mats[g?.materialIndex||0];if(!mat||mat.visible===false)continue;const map=mat.map||mat.uniforms?.map?.value;let ti=maps.findIndex(t=>t.mat===mat||t.map===map);if(ti<0)continue;const points=[],coords=[];
   for(let j=0;j<3;j++){const i=index?index.getX(offset+j):offset+j,p=new THREE.Vector3().fromBufferAttribute(pos,i).applyMatrix4(e.mesh.matrixWorld);points.push(p.toArray());coords.push(uv.getX(i),1-uv.getY(i));}
   if(C.length(C.cross(C.sub(points[1],points[0]),C.sub(points[2],points[0])))<1e-10)continue;
   triangles.push({a:points[0],b:points[1],c:points[2],uv:coords,tex:ti,owner:e.uuid,paint});
  }
 }
 if(!triangles.length||!textures.length)throw Error('没有可绘制的贴图三角面');
 const signature=geometrySignature();return {projectUUID:Project.uuid,triangles,textures,objects,signature};
}
function geometrySignature(){scene.updateMatrixWorld(true);return JSON.stringify({project:Project.uuid,elements:Outliner.elements.filter(e=>e.mesh?.geometry).map(e=>({id:e.uuid,visible:e.visibility,export:e.export,vertices:Array.from(e.mesh.geometry.attributes.position.array),uv:Array.from(e.mesh.geometry.attributes.uv?.array||[]),matrix:e.mesh.matrixWorld.elements,faces:Object.entries(e.faces||{}).map(([k,f])=>[k,f.texture,f.uv,f.rotation])}))});}
function workerSource(){return window.K4PixelWorkerSource;}
function makeCanvas(tex,data){const canvas=document.createElement('canvas');canvas.width=tex.width;canvas.height=tex.height;canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(data),tex.width,tex.height),0,0);return canvas;}
function textureMap(tex,data){const map=new THREE.CanvasTexture(makeCanvas(tex,data));map.magFilter=THREE.NearestFilter;map.minFilter=THREE.NearestFilter;map.generateMipmaps=false;map.flipY=true;return map;}
class Studio{
 constructor(){this.config=C.config();this.lightIndex=0;this.matTarget='default';this.paletteTarget='material';this.shapePoint=0;this.root=null;this.snapshot=null;this.worker=null;this.job=0;this.result=null;this.original=false;this.skipConflict=false;this.drag=null;this.disposed=false;this.statusText='先捕获当前模型。预览不会修改工程。';this.cleanups=[];this.maps=[];this.originalMaps=[];this.lines=[];this.lastError=null;this.applied=[];this.normalTexture=0;this.normalNames={};this.geometryDirty=false;}
 mount(){this.root=document.getElementById('k4pl');this.root.innerHTML=`<div class="pl-left"><div class="pl-bar"><select id="pl-scope"><option value="all">全模型</option><option value="selected">BB 已选部件</option></select><button data-command="capture">捕获当前模型 / 更新基线</button><button data-command="original">原图对比</button><button data-command="frame">居中</button><button data-command="refresh">重算</button></div><div class="pl-view"><div class="pl-caption">左拖旋转 · 右拖平移 · 滚轮缩放 · 拖动灯球移动光源（Shift 锁水平面）</div></div><progress id="pl-progress" max="1" value="0"></progress><div class="pl-status"></div><div class="pl-bar"><button class="primary" data-command="bake">烘焙至当前贴图（可撤销）</button><button data-command="exportImages">导出预览 PNG</button><button data-command="exportPlan">导出打光方案</button><button data-command="importPlan">导入方案</button></div></div><div class="pl-controls"></div>`;
 this.root.addEventListener('click',this.click=e=>{const b=e.target.closest('[data-command]');if(b)this.command(b.dataset.command,b).catch(err=>this.error(err));});this.root.addEventListener('input',this.input=e=>this.inputEvent(e));this.root.addEventListener('change',this.change=e=>{if(e.target.matches('select[data-key]'))this.inputEvent(e);});
 this.setupRenderer();this.controls();this.message(this.statusText);this.updateBakeButton();
 const onProject=()=>{if(this.snapshot&&Project?.uuid!==this.snapshot.projectUUID){this.message('已切换工程：返回原工程后才可烘焙，或重新捕获模型。');this.updateBakeButton();}};
 Blockbench.on('select_project',onProject);this.cleanups.push(()=>Blockbench.removeListener('select_project',onProject));
 const onGeometry=event=>{if(this.snapshot&&Project?.uuid===this.snapshot.projectUUID&&event?.aspects&&(event.aspects.elements||event.aspects.outliner))this.geometryDirty=true;};
 Blockbench.on('finish_edit',onGeometry);this.cleanups.push(()=>Blockbench.removeListener('finish_edit',onGeometry));
 this.timer=setInterval(()=>this.updateBakeButton(),600);this.loop();
 }
 currentMaterial(){return this.matTarget==='default'?this.config.defaultMaterial:(this.config.materials[this.matTarget]||(this.config.materials[this.matTarget]=clone(this.config.defaultMaterial)));}
 message(s){this.statusText=s;const node=this.root?.querySelector('.pl-status');if(node)node.textContent=s;}
 error(err){this.lastError=err.message||String(err);this.message('未应用：'+this.lastError);console.error('[K4 pixel lighting]',err);}
 controls(){const l=this.config.lights[this.lightIndex],p=this.config.pixel,m=this.currentMaterial(),cam=this.config.camera;const materialOptions={default:'全局默认',...(this.snapshot?Object.fromEntries(this.snapshot.objects.filter(o=>o.paint).map(o=>[o.uuid,o.name])):{})};
 this.root.querySelector('.pl-controls').innerHTML=`
 <details open><summary>光源 · 三维位置与形状</summary><div class="pl-row"><select data-key="ui.lightIndex">${this.config.lights.map((l,i)=>`<option value="${i}" ${i===this.lightIndex?'selected':''}>${escape(l.name)}</option>`).join('')}</select><button data-command="addLight">＋</button><button data-command="cloneLight">复制</button><button data-command="removeLight">删除</button></div>${l?`${check('启用','light.enabled',l.enabled)}${select('灯型','light.type',l.type,{point:'点光源',area:'面光源',directional:'方向光'})}${color('光色','light.color',l.color)}${num('亮度','light.intensity',l.intensity,0,100,.05)}${xyz('位','light.position',l.position)}${xyz('转','light.rotation',l.rotation)}${select('面光轮廓','light.shape',l.shape,{disk:'圆 / 椭圆',rectangle:'矩形 / 灯条',polygon:'可捏轮廓'})}${num('宽度','light.size.0',l.size[0],.01,100000,.5)}${num('高度','light.size.1',l.size[1],.01,100000,.5)}${num('衰减范围','light.range',l.range,.01,1e7,1)}<canvas id="pl-shape" class="pl-gridcan" width="300" height="150"></canvas><div class="pl-note">拖顶点捏轮廓；双击边附近加点；选点后调深度。旋转控制发光面与灯片方向。</div><div class="pl-row"><button data-command="aimLight">指向模型中心</button><button data-command="removePoint">删除选点</button></div>${num('选中顶点深度','ui.pointDepth',l.points[this.shapePoint]?.[2]||0,-10,10,.05)}<details><summary>光栅 / 手绘灯片</summary>${check('投射灯片','light.gobo.enabled',l.gobo.enabled)}${select('灯片模式','light.gobo.mode',l.gobo.mode,{stripes:'条纹光栅',mask:'手绘 16×16'})}${num('条纹频率','light.gobo.frequency',l.gobo.frequency,1,64,1)}${num('透光占空比','light.gobo.duty',l.gobo.duty,.01,.99,.05)}${num('光栅旋转','light.gobo.angle',l.gobo.angle,-360,360,5)}${num('投射角度','light.gobo.spread',l.gobo.spread,1,179,1)}<canvas id="pl-mask" class="pl-gridcan" width="160" height="160"></canvas><div class="pl-note">左拖透光，右拖遮光。灯片同时影响预览和贴图烘焙。</div><button data-command="clearMask">全透</button> <button data-command="fillMask">全遮</button></details>`:'<p>没有光源，保留环境光。</p>'}</details>
 <details open><summary>材质与预制色卡</summary>${select('材质对象','ui.matTarget',this.matTarget,materialOptions)}${select('材质预设','material.kind',m.kind,Object.fromEntries(Object.entries(C.presets).map(([k,v])=>[k,v.name])))}<div class="pl-row"><button data-command="applySelected">当前材质赋给 BB 选中</button><button data-command="resetMaterial">移除部件覆盖</button></div>${select('色卡用途','ui.paletteTarget',this.paletteTarget,{material:'材质明暗色卡',light:'选中光源颜色',shadow:'材质暗部藏色',highlight:'材质亮部藏色'})}<div class="pl-palette-grid">${Object.entries({...C.palettes,...this.config.customPalettes}).map(([id,r])=>`<button class="pl-palette ${m.palette===id?'active':''}" data-command="palette" data-palette="${escape(id)}"><span>${escape(r.name)}</span><span class="pl-swatches">${r.colors.map(c=>`<i style="background:${c}"></i>`).join('')}</span></button>`).join('')}</div><div class="pl-row"><button data-command="originalPalette">原颜料</button><button data-command="savePalette">保存自定义</button><button data-command="addColor">＋色阶</button><button data-command="removeColor">－色阶</button></div><div class="pl-editor">${this.paletteColors().map((c,i)=>`<input type="color" data-swatch="${i}" value="${c}" title="色阶 ${i+1}">`).join('')}</div>${num('色卡混合','material.paletteMix',m.paletteMix,0,1,.05)}<details><summary>材质响应细调</summary>${['metallic','roughness','diffuse','specular','mirror','transmission','sheen','wrap','relief'].map((k,i)=>num(['金属度','粗糙度','漫反射','镜面高光','环境 / 场景反射','透射','布料绒面','柔和包裹光','原纹理浅浮雕'][i],'material.'+k,m[k],0,1,.05)).join('')}${num('折射率 IOR','material.ior',m.ior,1,3,.02)}${select('法线对应贴图','ui.normalTexture',String(this.normalTexture),this.snapshot?Object.fromEntries(this.snapshot.textures.map((t,i)=>[i,t.name])):{0:'先捕获模型'})}<div class="pl-row"><button data-command="importNormal">载入同 UV 法线 PNG</button><button data-command="clearNormal">移除法线</button></div><p class="pl-note">${escape(this.normalNames[this.normalTexture]||'未载入：使用几何 / 原纹理浅浮雕')}</p>${num('法线强度','material.normalStrength',m.normalStrength??.5,0,1,.05)}${check('翻转法线绿通道','material.normalFlipY',!!m.normalFlipY)}${color('暗部藏色','material.shadowTint',m.shadowTint)}${color('亮部藏色','material.lightTint',m.lightTint)}${num('藏色强度','material.tintStrength',m.tintStrength,0,1,.01)}<p class="pl-note">玻璃按介质内外角度计算全内反射；反射 / 折射为一次场景采样。透射不改原 alpha，不做多次焦散。</p></details></details>
 <details open><summary>底色预处理</summary>${num('近色容差 / 当前材质','material.baseTolerance',m.baseTolerance??0,0,12,1)}${check('以固有色为色阶中点','material.pigmentRamp',!!m.pigmentRamp)}${check('只看整理后的底色','baseView',!!this.config.baseView)}<p class="pl-note">按当前部件、图集的有效像素频数归并近色。0 保留全部色差。半透明像素、玻璃与发光贴图保留原底色。关闭底色查看后预览最终打光。</p></details>
 <details open><summary>像素色阶与明暗</summary>${num('暗部色阶','pixel.darkSteps',p.darkSteps,2,32,1)}${num('明部色阶','pixel.lightSteps',p.lightSteps,2,32,1)}${num('明暗分界','pixel.pivot',p.pivot,.05,.95,.01)}${num('暗部端点','pixel.black',p.black,0,.5,.01)}${num('亮部端点','pixel.white',p.white,.5,1,.01)}${num('中间调','pixel.gamma',p.gamma,.2,4,.05)}${num('曝光 EV','pixel.exposure',p.exposure,-5,5,.1)}${num('逻辑色块 / 图像像素','pixel.block',p.block,1,32,1)}${num('有序网点（默认关）','pixel.dither',p.dither,0,1,.05)}${num('环境光','pixel.ambient',p.ambient,0,2,.02)}${color('环境色','pixel.ambientColor',p.ambientColor)}${check('计算真实遮挡','pixel.shadows',p.shadows)}${num('每灯采样','quality.samples',this.config.quality.samples,1,32,1)}${check('遇共享 UV 跳过冲突像素','ui.skipConflict',this.skipConflict)}<p class="pl-note">逻辑色块不改变 UV 或 PNG 尺寸；原透明度不变。不同位置共用 UV 时，冲突区域默认禁止烘焙，不自动拆 UV。</p></details>
 <details><summary>镜头与景深（仅预览）</summary>${check('启用景深','camera.dof',cam.dof)}${num('焦距 / 模型单位','camera.focus',cam.focus,.01,1e6,.5)}${num('光圈模糊量','camera.aperture',cam.aperture,0,20,.1)}${num('最大模糊像素','camera.maxBlur',cam.maxBlur,0,20,1)}<button data-command="focusCenter">对焦模型中心</button><p class="pl-note">景深依赖相机和遮挡，不能写进通用 UV 贴图；可导出带景深的画面。灯光与色阶可烘焙。</p><button data-command="exportView">导出当前画面</button>${color('反射环境：上','environment.top',this.config.environment.top)}${color('反射环境：下','environment.bottom',this.config.environment.bottom)}${num('环境反射强度','environment.strength',this.config.environment.strength,0,3,.05)}</details>
 <details><summary>学习资料 · 像素打光法</summary><div class="pl-help">${escape(window.K4PixelLessons||'整体配光 → 遮挡 → 结构法线 → 有限色阶 → 同机位对比。')}</div></details>`;
 this.bindCanvases();this.updateHandles();
 }
 paletteColors(){const m=this.currentMaterial(),r=({...C.palettes,...this.config.customPalettes})[m.palette];return r?r.colors:C.palettes.silver.colors;}
 inputEvent(e){const input=e.target;if(input.dataset.swatch!==undefined){const colors=this.paletteColors().slice();colors[+input.dataset.swatch]=input.value;this.config.customPalettes.editable={name:'当前编辑色卡',colors};this.currentMaterial().palette='editable';this.schedule();return;}
 const path=input.dataset.key;if(!path||input.tagName==='SELECT'&&e.type==='input')return;let v=input.type==='checkbox'?input.checked:input.type==='number'||input.type==='range'?Number(input.value):input.value;if(typeof v==='number'&&!Number.isFinite(v))return;
 if(path.startsWith('ui.')){let k=path.slice(3);if(k==='lightIndex'){this.lightIndex=+v;this.shapePoint=0;}else if(k==='pointDepth'){const l=this.config.lights[this.lightIndex];if(l?.points[this.shapePoint])l.points[this.shapePoint][2]=v;}else this[k]=v;this.controls();if(['lightIndex','matTarget','paletteTarget','normalTexture'].includes(k))return;}
 else if(path.startsWith('light.')){setPath(this.config.lights[this.lightIndex],path.slice(6),v);if(['light.type','light.shape','light.gobo.mode'].includes(path))this.controls();this.drawShape();this.drawMask();}
 else if(path==='material.kind'){const old=this.currentMaterial(),next={...old,...C.presets[v],kind:v};if(this.matTarget==='default')this.config.defaultMaterial=next;else this.config.materials[this.matTarget]=next;this.controls();}
 else if(path.startsWith('material.'))setPath(this.currentMaterial(),path.slice(9),v);else setPath(this.config,path,v);
 this.updateHandles();this.schedule();
 }
 async command(cmd,button){switch(cmd){
 case 'capture':await this.capture();break;
 case 'refresh':this.schedule(0);break;
 case 'original':this.original=!this.original;button.textContent=this.original?'返回打光预览':'原图对比';this.updateMaps();break;
 case 'frame':this.frame();this.schedule();break;
 case 'addLight':{if(this.config.lights.length>=64)throw Error('最多 64 盏灯');const l=C.light(this.config.lights.length);l.position=this.config.camera.position.slice();this.config.lights.push(l);this.lightIndex=this.config.lights.length-1;this.aimLight();this.controls();this.schedule();break;}
 case 'cloneLight':{if(this.config.lights.length>=64)throw Error('最多 64 盏灯');const l=this.config.lights[this.lightIndex];if(l){const copy=clone(l);copy.id=C.light().id;copy.name+=' 副本';copy.position[0]+=3;this.config.lights.push(copy);this.lightIndex=this.config.lights.length-1;this.controls();this.schedule();}break;}
 case 'removeLight':this.config.lights.splice(this.lightIndex,1);this.lightIndex=Math.max(0,this.lightIndex-1);this.controls();this.schedule();break;
 case 'aimLight':this.aimLight();this.controls();this.schedule();break;
 case 'removePoint':{const l=this.config.lights[this.lightIndex];if(l.points.length>3){l.points.splice(this.shapePoint,1);this.shapePoint=0;this.controls();this.schedule();}break;}
 case 'clearMask':case 'fillMask':this.config.lights[this.lightIndex].gobo.mask.fill(cmd==='clearMask'?1:0);this.drawMask();this.schedule();break;
 case 'palette':{const id=button.dataset.palette,r=({...C.palettes,...this.config.customPalettes})[id];if(this.paletteTarget==='material')this.currentMaterial().palette=id;else if(this.paletteTarget==='light'&&this.config.lights.length)this.config.lights[this.lightIndex].color=r.colors.at(-2);else if(this.paletteTarget==='shadow')this.currentMaterial().shadowTint=r.colors[1];else if(this.paletteTarget==='highlight')this.currentMaterial().lightTint=r.colors.at(-1);this.controls();this.schedule();break;}
 case 'originalPalette':this.currentMaterial().palette='original';this.controls();this.schedule();break;
 case 'addColor':case 'removeColor':{const colors=this.paletteColors().slice();if(cmd==='addColor'&&colors.length<32){let i=Math.floor(colors.length/2);colors.splice(i,0,C.hex(C.rgb(colors[i-1]).map((v,k)=>(v+C.rgb(colors[i])[k])/2)));}else if(cmd==='removeColor'&&colors.length>2)colors.splice(Math.floor(colors.length/2),1);this.config.customPalettes.editable={name:'当前编辑色卡',colors};this.currentMaterial().palette='editable';this.controls();this.schedule();break;}
 case 'savePalette':{Blockbench.textPrompt('色卡名称','自定义色卡',name=>{if(!name?.trim()||this.disposed)return;const id='custom_'+Date.now();this.config.customPalettes[id]={name:name.trim(),colors:this.paletteColors().slice()};this.currentMaterial().palette=id;localStorage.setItem('k4_color.pixel_palettes',JSON.stringify(this.config.customPalettes));this.controls();this.schedule();});break;}
 case 'applySelected':if(!this.snapshot||Project.uuid!==this.snapshot.projectUUID)throw Error('请返回捕获工程');for(const e of Outliner.selected)this.config.materials[e.uuid]=clone(this.currentMaterial());this.controls();this.schedule();break;
 case 'resetMaterial':if(this.matTarget!=='default'){delete this.config.materials[this.matTarget];this.matTarget='default';this.controls();this.schedule();}break;
 case 'focusCenter':this.config.camera.focus=this.camera.position.distanceTo(this.target);this.controls();break;
 case 'importNormal':{
 if(!this.snapshot||!this.worker)throw Error('先捕获模型');const ti=+this.normalTexture,tex=this.snapshot.textures[ti];
 Blockbench.import({extensions:['png'],type:'切线空间法线 PNG',readtype:'image'},files=>{const image=new Image();image.onload=()=>{try{if(image.width!==tex.width||image.height!==tex.height)throw Error('法线必须与对应贴图同尺寸、同 UV；不自动缩放');const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;canvas.getContext('2d').drawImage(image,0,0);const data=canvas.getContext('2d').getImageData(0,0,image.width,image.height).data;this.worker.postMessage({type:'normal',tex:ti,data});this.normalNames[ti]=files[0].name;this.controls();this.schedule(0);}catch(err){this.error(err);}};image.onerror=()=>this.error(Error('法线图片无法读取'));image.src=files[0].content;});break;
 }
 case 'clearNormal':if(this.worker){this.worker.postMessage({type:'normal',tex:+this.normalTexture,data:null});delete this.normalNames[this.normalTexture];this.controls();this.schedule();}break;
 case 'bake':await this.bake();break;
 case 'exportPlan':this.exportFile('像素打光方案','json',JSON.stringify(this.config,null,2),'text');break;
 case 'importPlan':Blockbench.import({extensions:['json'],type:'像素打光方案',readtype:'text'},files=>{try{const c=JSON.parse(files[0].content);C.validate(c);this.config=c;this.lightIndex=0;this.matTarget='default';this.controls();this.syncCamera();this.schedule(0);}catch(err){this.error(err);}});break;
 case 'exportImages':if(!this.result)throw Error('等待预览完成');for(let i=0;i<this.result.outputs.length;i++){const tex=this.snapshot.textures[i];this.exportFile(tex.name.replace(/\.png$/i,'')+'_打光','png',makeCanvas(tex,this.result.outputs[i]).toDataURL(),'image');}break;
 case 'exportView':this.draw();this.exportFile('像素打光_镜头预览','png',this.renderer.domElement.toDataURL(),'image');break;
 }}
 exportFile(name,extension,content,savetype){Blockbench.export({type:extension==='png'?'PNG':'JSON',extensions:[extension],name,content,savetype});}
 aimLight(){const l=this.config.lights[this.lightIndex];if(!l)return;const direction=new THREE.Vector3(...this.config.camera.target).sub(new THREE.Vector3(...l.position)).normalize();const q=new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0,0,1),direction),e=new THREE.Euler().setFromQuaternion(q,'ZYX');l.rotation=[e.x,e.y,e.z].map(v=>v*180/Math.PI);}
 async capture(){const scope=this.root.querySelector('#pl-scope').value;const data=captureScene(scope);const retainedCamera=this.configured&&(!this.snapshot||this.snapshot.projectUUID===data.projectUUID)?clone(this.config.camera):null;this.snapshot=data;this.normalNames={};this.geometryDirty=false;this.applied=data.textures.map(t=>new Uint8ClampedArray(t.data));this.result=null;this.geometryRevision=data.signature;this.job++;this.stopWorker();this.disposeModel();this.createModel(data);this.frame();if(retainedCamera){this.config.camera=retainedCamera;this.syncCamera();}
  if(!this.configured){const b=new THREE.Box3().setFromObject(this.model),size=b.getSize(new THREE.Vector3()).length(),center=b.getCenter(new THREE.Vector3());this.config.lights.forEach((l,i)=>{l.position=center.clone().add(new THREE.Vector3(i?size*.7:-size*.5,size*.65,i?size*.4:-size*.75)).toArray();l.range=size*3;l.size=[size*(i?.6:.2),size*(i?.6:.2)];});this.configured=true;this.lightIndex=0;this.aimLight();}
  this.controls();this.message(`缓存 ${data.triangles.length} 个三角面，保留当前姿势与原贴图…`);this.updateBakeButton();const blob=new Blob([workerSource()],{type:'application/javascript'});this.workerURL=URL.createObjectURL(blob);this.worker=new Worker(this.workerURL);this.worker.onmessage=e=>this.onWorker(e.data);this.worker.onerror=e=>this.error(Error(e.message));this.worker.postMessage({type:'init',scene:data});
 }
 onWorker(m){if(this.disposed)return;if(m.type==='ready'){this.ready=true;this.schedule(0);}if(m.type==='error'){this.error(Error(m.message));this.busy=false;this.updateBakeButton();}if(m.type==='progress'&&m.id===this.job)this.root.querySelector('progress').value=m.value;if(m.type==='result'&&m.id===this.job){this.result=m.result;this.resultConfig=JSON.stringify(this.config);this.busy=false;this.updateMaps();this.message(`预览完成 ${m.ms} ms · ${m.result.touched.toLocaleString()} 有效像素\n共享 UV 冲突 ${m.result.conflicts} · 范围外共用 UV 保护 ${m.result.protectedUV} · 原图保持不变`);this.root.querySelector('progress').value=1;this.updateBakeButton();}}
 schedule(delay=90){this.resultConfig=null;this.job++;clearTimeout(this.debounce);this.updateBakeButton();this.debounce=setTimeout(()=>{if(!this.ready||!this.worker)return;try{C.validate(this.config);this.config.camera.position=this.camera.position.toArray();this.config.camera.target=this.target.toArray();localStorage.setItem('k4_color.pixel_plan.'+this.snapshot.projectUUID,JSON.stringify(this.config));this.busy=true;this.worker.postMessage({type:'render',id:this.job,config:clone(this.config)});this.message('实时计算光影与像素色阶…');this.updateBakeButton();}catch(err){this.error(err);}},delay);}
 updateBakeButton(){const b=this.root?.querySelector('[data-command=bake]');if(b)b.disabled=this.config.baseView||!this.result||this.busy||this.resultConfig!==JSON.stringify(this.config)||this.geometryDirty||!this.snapshot||Project?.uuid!==this.snapshot.projectUUID;}
 async bake(){if(this.config.baseView)throw Error('请关闭只看底色，再检查打光结果');if(!this.snapshot||Project?.uuid!==this.snapshot.projectUUID)throw Error('工程已切换，请返回原工程');if(this.busy||!this.result||this.resultConfig!==JSON.stringify(this.config))throw Error('参数已改变，等待最新预览完成');if(this.geometryDirty||geometrySignature()!==this.snapshot.signature)throw Error('几何、姿势或 UV 已改变，请重新捕获；不覆盖手调');if(this.result.conflicts&&!this.skipConflict)throw Error(`有 ${this.result.conflicts} 个共享 UV 像素需要不同颜色。请拆开 UV，或明确勾选“跳过冲突像素”。`);
  const updates=[];let protectedPixels=0,written=0;for(let i=0;i<this.snapshot.textures.length;i++){const source=this.snapshot.textures[i],t=Texture.all.find(t=>t.uuid===source.uuid);if(!t||t.width!==source.width||t.height!==source.height||t.layers_enabled)throw Error('纹理已增删、缩放或启用图层，请重新捕获');const canvas=t.canvas||t.img,currentCanvas=document.createElement('canvas');currentCanvas.width=t.width;currentCanvas.height=t.height;currentCanvas.getContext('2d').drawImage(canvas,0,0);const current=currentCanvas.getContext('2d').getImageData(0,0,t.width,t.height).data,mask=new Uint8Array(t.width*t.height);for(let j=0;j<mask.length;j++)mask[j]=this.result.coverage[i][j]&&!this.result.protectedMasks[i][j]&&!(this.skipConflict&&this.result.conflictMasks[i][j])?1:0;const expected=this.applied[i],merged=C.merge(expected,current,this.result.outputs[i],mask),nextExpected=new Uint8ClampedArray(expected);for(let j=0;j<expected.length;j+=4){if([0,1,2,3].every(k=>expected[j+k]===current[j+k]))for(let k=0;k<4;k++)nextExpected[j+k]=merged.data[j+k];}protectedPixels+=merged.protectedPixels;written+=merged.written;if(merged.written)updates.push({i,t,data:merged.data,before:new Uint8ClampedArray(current),nextExpected});}
  if(!updates.length){this.message(`没有需写入的像素；保留手绘 ${protectedPixels}。`);return {written:0,protectedPixels};}
  Undo.initEdit({textures:updates.map(u=>u.t),bitmap:true});try{for(const u of updates)u.t.edit(canvas=>canvas.getContext('2d').putImageData(new ImageData(u.data,u.t.width,u.t.height),0,0),{no_undo:true});Undo.finishEdit('像素打光烘焙（保留捕获后手绘）');}catch(err){for(const u of updates)u.t.edit(canvas=>canvas.getContext('2d').putImageData(new ImageData(u.before,u.t.width,u.t.height),0,0),{no_undo:true});Undo.cancelEdit();throw err;}
  for(const u of updates)this.applied[u.i]=u.nextExpected;this.lastBake={written,protectedPixels,conflictsSkipped:this.skipConflict?this.result.conflicts:0};this.message(`烘焙完成：${written} 像素；保留捕获后手绘 ${protectedPixels} 像素。Ctrl+Z 可撤销。调灯仍从原颜料计算；撤销后重捕获再继续。`);return this.lastBake;
 }
 setupRenderer(){const host=this.root.querySelector('.pl-view');this.renderer=new THREE.WebGLRenderer({alpha:false,antialias:false,preserveDrawingBuffer:true});this.renderer.setPixelRatio(1);host.prepend(this.renderer.domElement);this.world=new THREE.Scene();this.world.background=new THREE.Color('#242a33');this.camera=new THREE.PerspectiveCamera(45,1,.01,100000);this.target=new THREE.Vector3();this.syncCamera();this.handles=new THREE.Group();this.world.add(this.handles);
  this.rt=new THREE.WebGLRenderTarget(1,1,{minFilter:THREE.NearestFilter,magFilter:THREE.NearestFilter});this.rt.depthTexture=new THREE.DepthTexture(1,1);this.postScene=new THREE.Scene();this.postCamera=new THREE.OrthographicCamera(-1,1,1,-1,0,1);
  this.postMat=new THREE.ShaderMaterial({uniforms:{colorTex:{value:this.rt.texture},depthTex:{value:this.rt.depthTexture},resolution:{value:new THREE.Vector2(1,1)},near:{value:.01},far:{value:100000},focus:{value:80},aperture:{value:0},maxBlur:{value:5}},vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}',fragmentShader:`precision highp float;varying vec2 vUv;uniform sampler2D colorTex,depthTex;uniform vec2 resolution;uniform float near,far,focus,aperture,maxBlur;float depth(vec2 p){float z=texture2D(depthTex,p).x*2.-1.;return 2.*near*far/(far+near-z*(far-near));}void main(){float z=depth(vUv);float radius=min(maxBlur,abs(z-focus)/max(z,.01)*aperture);vec4 color=texture2D(colorTex,vUv);float weight=1.;for(int i=0;i<12;i++){float a=float(i)*.5235988;vec2 p=vUv+vec2(cos(a),sin(a))*radius/resolution;float dz=depth(p);float w=abs(dz-z)<max(1.,z*.15)?1.:.08;color+=texture2D(colorTex,p)*w;weight+=w;}gl_FragColor=color/weight;}`});this.postMesh=new THREE.Mesh(new THREE.PlaneGeometry(2,2),this.postMat);this.postScene.add(this.postMesh);
  const can=this.renderer.domElement;can.addEventListener('contextmenu',e=>e.preventDefault());can.addEventListener('pointerdown',e=>this.pointerDown(e));can.addEventListener('pointermove',e=>this.pointerMove(e));can.addEventListener('pointerup',e=>this.pointerUp(e));can.addEventListener('wheel',e=>{e.preventDefault();const off=this.camera.position.clone().sub(this.target).multiplyScalar(Math.exp(e.deltaY*.001));this.camera.position.copy(this.target).add(off);this.camera.lookAt(this.target);this.config.camera.position=this.camera.position.toArray();this.schedule(180);},{passive:false});
  this.resizeObserver=new ResizeObserver(()=>this.resize());this.resizeObserver.observe(host);this.resize();
 }
 syncCamera(){if(!this.camera)return;this.camera.position.fromArray(this.config.camera.position);this.target.fromArray(this.config.camera.target);this.camera.lookAt(this.target);}
 resize(){if(this.disposed)return;const host=this.root.querySelector('.pl-view'),w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);this.renderer.setSize(w,h,false);this.rt.setSize(w,h);this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.postMat.uniforms.resolution.value.set(w,h);}
 createModel(data){this.model=new THREE.Group();this.world.add(this.model);this.originalMaps=data.textures.map(t=>textureMap(t,t.data));this.maps=data.textures.map(t=>textureMap(t,t.data));const grouped=new Map();for(const t of data.triangles){const key=t.tex+':'+t.owner;if(!grouped.has(key))grouped.set(key,[]);grouped.get(key).push(t);}for(const list of grouped.values()){const pos=[],uv=[];for(const t of list){pos.push(...t.a,...t.b,...t.c);for(let i=0;i<6;i+=2)uv.push(t.uv[i],1-t.uv[i+1]);}const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));geo.setAttribute('uv',new THREE.Float32BufferAttribute(uv,2));const t=list[0],mat=new THREE.MeshBasicMaterial({map:this.originalMaps[t.tex],side:THREE.DoubleSide,transparent:true,alphaTest:.02,depthWrite:true}),mesh=new THREE.Mesh(geo,mat);mesh.userData={tex:t.tex,paint:t.paint};this.model.add(mesh);}}
 disposeModel(){if(this.model){this.world.remove(this.model);this.model.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});this.model=null;}for(const t of [...this.maps,...this.originalMaps])t.dispose();this.maps=[];this.originalMaps=[];}
 updateMaps(){if(!this.model)return;if(this.result)for(let i=0;i<this.maps.length;i++){const map=this.maps[i],canvas=map.image,tex=this.snapshot.textures[i];canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(this.result.outputs[i]),tex.width,tex.height),0,0);map.needsUpdate=true;}this.model.traverse(o=>{if(o.isMesh){o.material.map=this.original||!o.userData.paint||!this.result?this.originalMaps[o.userData.tex]:this.maps[o.userData.tex];o.material.needsUpdate=true;}});}
 frame(){if(!this.model)return;const box=new THREE.Box3().setFromObject(this.model),center=box.getCenter(new THREE.Vector3()),radius=box.getSize(new THREE.Vector3()).length()*.5;this.target.copy(center);this.camera.position.copy(center).add(new THREE.Vector3(.8,.55,-1).normalize().multiplyScalar(radius*2.8));this.camera.near=Math.max(.01,radius*.002);this.camera.far=Math.max(100,radius*40);this.camera.updateProjectionMatrix();this.camera.lookAt(center);this.config.camera.position=this.camera.position.toArray();this.config.camera.target=center.toArray();this.config.camera.focus=radius*2.8;}
 updateHandles(){if(!this.handles)return;while(this.handles.children.length){const o=this.handles.children[0];this.handles.remove(o);o.geometry?.dispose();o.material?.dispose();}const scale=this.model?new THREE.Box3().setFromObject(this.model).getSize(new THREE.Vector3()).length()*.013:1;this.config.lights.forEach((l,i)=>{if(!l.enabled)return;const mat=new THREE.MeshBasicMaterial({color:l.color,depthTest:false,transparent:true,opacity:.95}),ball=new THREE.Mesh(new THREE.SphereGeometry(Math.max(.12,scale),10,6),mat);ball.position.fromArray(l.position);ball.userData.lightIndex=i;ball.renderOrder=99;this.handles.add(ball);let pts;if(l.type==='area'){pts=l.shape==='polygon'?l.points:l.shape==='rectangle'?[[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]]:Array.from({length:32},(_,j)=>[Math.cos(j/32*Math.PI*2)*.5,Math.sin(j/32*Math.PI*2)*.5,0]);pts=[...pts,pts[0]].map(p=>new THREE.Vector3(...C.add(l.position,C.rotate([p[0]*l.size[0],p[1]*l.size[1],p[2]*Math.max(...l.size)],l.rotation))));}else pts=[new THREE.Vector3(...l.position),new THREE.Vector3(...C.add(l.position,C.rotate([0,0,scale*8],l.rotation)))];const line=new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),new THREE.LineBasicMaterial({color:l.color,depthTest:false}));line.renderOrder=98;this.handles.add(line);});}
 rayFromEvent(e){const r=this.renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),this.camera);return ray;}
 pointerDown(e){const can=this.renderer.domElement;can.setPointerCapture(e.pointerId);const ray=this.rayFromEvent(e),hit=ray.intersectObjects(this.handles.children).find(h=>h.object.userData.lightIndex!==undefined);if(hit&&e.button===0){this.lightIndex=hit.object.userData.lightIndex;const l=this.config.lights[this.lightIndex],normal=e.shiftKey?new THREE.Vector3(0,1,0):this.camera.getWorldDirection(new THREE.Vector3());this.drag={type:'light',plane:new THREE.Plane().setFromNormalAndCoplanarPoint(normal,new THREE.Vector3(...l.position)),offset:new THREE.Vector3(...l.position).sub(hit.point)};this.controls();}else this.drag={type:e.button===2?'pan':'orbit',x:e.clientX,y:e.clientY};}
 pointerMove(e){if(!this.drag)return;const d=this.drag;if(d.type==='light'){const p=this.rayFromEvent(e).ray.intersectPlane(d.plane,new THREE.Vector3());if(p){this.config.lights[this.lightIndex].position=p.add(d.offset).toArray();for(let i=0;i<3;i++){const input=this.root.querySelector(`[data-key="light.position.${i}"]`);if(input)input.value=this.config.lights[this.lightIndex].position[i].toFixed(2);}this.updateHandles();this.schedule(60);}}else{const dx=e.clientX-d.x,dy=e.clientY-d.y;d.x=e.clientX;d.y=e.clientY;const off=this.camera.position.clone().sub(this.target);if(d.type==='orbit'){const s=new THREE.Spherical().setFromVector3(off);s.theta-=dx*.008;s.phi=C.clamp(s.phi+dy*.008,.02,Math.PI-.02);off.setFromSpherical(s);this.camera.position.copy(this.target).add(off);}else{const right=new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld,0),up=new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld,1),delta=right.multiplyScalar(-dx*off.length()*.0015).add(up.multiplyScalar(dy*off.length()*.0015));this.target.add(delta);this.camera.position.add(delta);}this.camera.lookAt(this.target);this.config.camera.position=this.camera.position.toArray();this.config.camera.target=this.target.toArray();this.schedule(120);}}
 pointerUp(e){this.drag=null;try{this.renderer.domElement.releasePointerCapture(e.pointerId);}catch(_){}this.schedule(0);}
 bindCanvases(){const shape=this.root.querySelector('#pl-shape'),mask=this.root.querySelector('#pl-mask');if(shape){let drag=false;const pos=e=>{const r=shape.getBoundingClientRect();return [(e.clientX-r.left)/r.width*1.5-.75,.75-(e.clientY-r.top)/r.height*1.5];};shape.onpointerdown=e=>{const l=this.config.lights[this.lightIndex],p=pos(e);this.shapePoint=l.points.reduce((best,q,i)=>Math.hypot(q[0]-p[0],q[1]-p[1])<Math.hypot(l.points[best][0]-p[0],l.points[best][1]-p[1])?i:best,0);drag=true;shape.setPointerCapture(e.pointerId);this.drawShape();};shape.onpointermove=e=>{if(!drag)return;const l=this.config.lights[this.lightIndex],p=pos(e);l.shape='polygon';l.type='area';l.points[this.shapePoint]=[p[0],p[1],l.points[this.shapePoint][2]];this.drawShape();this.updateHandles();this.schedule(80);};shape.onpointerup=()=>{drag=false;this.controls();this.schedule(0);};shape.ondblclick=e=>{const l=this.config.lights[this.lightIndex],p=pos(e);let best=0,dist=Infinity;for(let i=0;i<l.points.length;i++){const a=l.points[i],b=l.points[(i+1)%l.points.length],ab=[b[0]-a[0],b[1]-a[1]],t=C.clamp(((p[0]-a[0])*ab[0]+(p[1]-a[1])*ab[1])/(ab[0]**2+ab[1]**2||1)),d=Math.hypot(p[0]-a[0]-ab[0]*t,p[1]-a[1]-ab[1]*t);if(d<dist){dist=d;best=i;}}l.points.splice(best+1,0,[...p,0]);l.shape='polygon';l.type='area';this.shapePoint=best+1;this.controls();this.schedule();};}
 if(mask){let drawing=false,value=1;const paint=e=>{const r=mask.getBoundingClientRect(),x=C.clamp(Math.floor((e.clientX-r.left)/r.width*16),0,15),y=C.clamp(Math.floor((e.clientY-r.top)/r.height*16),0,15);this.config.lights[this.lightIndex].gobo.mask[y*16+x]=value;this.drawMask();this.schedule();};mask.oncontextmenu=e=>e.preventDefault();mask.onpointerdown=e=>{drawing=true;value=e.button===2?0:1;mask.setPointerCapture(e.pointerId);paint(e);};mask.onpointermove=e=>{if(drawing)paint(e);};mask.onpointerup=()=>drawing=false;}
 this.drawShape();this.drawMask();}
 drawShape(){const can=this.root?.querySelector('#pl-shape'),l=this.config.lights[this.lightIndex];if(!can||!l)return;const ctx=can.getContext('2d'),w=can.width,h=can.height;ctx.clearRect(0,0,w,h);ctx.strokeStyle='#43505f';ctx.beginPath();ctx.moveTo(w/2,0);ctx.lineTo(w/2,h);ctx.moveTo(0,h/2);ctx.lineTo(w,h/2);ctx.stroke();ctx.beginPath();l.points.forEach((p,i)=>{const x=(p[0]+.75)/1.5*w,y=(.75-p[1])/1.5*h;if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);});ctx.closePath();ctx.fillStyle=l.color+'33';ctx.fill();ctx.strokeStyle=l.color;ctx.stroke();l.points.forEach((p,i)=>{ctx.fillStyle=i===this.shapePoint?'#fff':'#59a7ff';ctx.beginPath();ctx.arc((p[0]+.75)/1.5*w,(.75-p[1])/1.5*h,4,0,Math.PI*2);ctx.fill();});}
 drawMask(){const can=this.root?.querySelector('#pl-mask'),l=this.config.lights[this.lightIndex];if(!can||!l)return;const ctx=can.getContext('2d');for(let y=0;y<16;y++)for(let x=0;x<16;x++){ctx.fillStyle=l.gobo.mask[y*16+x]?'#e7e3c7':'#19212b';ctx.fillRect(x*10,y*10,9,9);}}
 draw(){if(!this.renderer||this.disposed)return;const c=this.config.camera;if(c.dof&&c.aperture>0){const u=this.postMat.uniforms;u.near.value=this.camera.near;u.far.value=this.camera.far;u.focus.value=c.focus;u.aperture.value=c.aperture;u.maxBlur.value=c.maxBlur;this.handles.visible=false;this.renderer.setRenderTarget(this.rt);this.renderer.render(this.world,this.camera);this.renderer.setRenderTarget(null);this.renderer.render(this.postScene,this.postCamera);this.handles.visible=true;}else this.renderer.render(this.world,this.camera);}
 loop(){if(this.disposed)return;this.draw();this.raf=requestAnimationFrame(()=>this.loop());}
 stopWorker(){this.ready=false;this.worker?.terminate();this.worker=null;if(this.workerURL)URL.revokeObjectURL(this.workerURL);}
 dispose(){if(this.disposed)return;this.disposed=true;if(this.snapshot)try{localStorage.setItem('k4_color.pixel_plan.'+this.snapshot.projectUUID,JSON.stringify(this.config));}catch(_){}clearInterval(this.timer);clearTimeout(this.debounce);cancelAnimationFrame(this.raf);this.stopWorker();this.resizeObserver?.disconnect();this.disposeModel();this.handles?.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});this.rt?.dispose();this.rt?.depthTexture?.dispose();this.postMesh?.geometry.dispose();this.postMat?.dispose();this.renderer?.dispose();this.renderer?.forceContextLoss();for(const f of this.cleanups)f();}
}
function open(){if(session&&!session.disposed){dialog?.show();return session;}session=new Studio();try{const saved=localStorage.getItem('k4_color.pixel_plan.'+Project?.uuid);if(saved){const config=JSON.parse(saved);C.validate(config);session.config=config;session.configured=true;}session.config.customPalettes={...session.config.customPalettes,...JSON.parse(localStorage.getItem('k4_color.pixel_palettes')||'{}')};}catch(_){}dialog=new Dialog({id:'k4_pixel_lighting',title:'K4 · 像素打光工作台',width:1180,resizable:true,darken:false,lines:['<div id="k4pl"></div>'],buttons:['关闭工作台'],onOpen(){if(!session.root)session.mount();},onButton(){session?.dispose();session=null;}});dialog.show();window.__k4PixelTest=session;return session;}
function install(){if(action)return;style=Blockbench.addCSS(css);action=new Action('k4_pixel_lighting',{name:'像素打光工作台',description:'三维光源、材质、色阶、色卡、非破坏预览与烘焙',icon:'wb_incandescent',click:open});MenuBar.addAction(action,'tools');}
function cleanup(){session?.dispose();session=null;dialog?.hide();dialog=null;action?.delete();action=null;style?.delete();style=null;delete window.__k4PixelTest;}
window.K4PixelWorkbench={install,cleanup,open,captureScene,geometrySignature,get session(){return session;}};
})();

/*
 * K4的色彩插件 — Blockbench 明度 / 视图 / 调色板扩展
 *
 * 1. 视图显示模式（默认 Z）：类 Blender 的方框选择器 + 灰度（明暗）模式
 * 2. 色相偏移拾色器：X 色相 / Y 明度，支持三种明度算法
 * 3. 调色板++：可开关、可分组、可锁定，兼容原版调色板与 GPL 文件
 */
(function () {
	'use strict';

	// 重要：从文件拖入时，Blockbench 用“文件名（不含扩展名）”作为插件 ID，
	// 这里的 PLUGIN_ID 必须和文件名 k4_color.js 保持一致，否则注册会失败。
	const PLUGIN_ID = 'k4_color';
	const PLUGIN_VERSION = '1.2.0';
	const GRAY_MODE = 'gray';

	// 旧版（bb_luminance）的本地设置迁移到新 ID
	(function migrateStorage() {
		const suffixes = ['meter', 'hue_mode', 'hue_sat', 'hue_active', 'groups', 'palette_plus'];
		suffixes.forEach(suffix => {
			const old_key = 'bb_luminance.' + suffix;
			const new_key = PLUGIN_ID + '.' + suffix;
			try {
				const value = localStorage.getItem(old_key);
				if (value !== null && localStorage.getItem(new_key) === null) {
					localStorage.setItem(new_key, value);
				}
			} catch (error) { }
		});
	})();

	// 按住多久后弹出视图模式菜单（毫秒）
	const MENU_DELAY = 100;

	const MODE_LABELS = {
		textured: '贴图',
		solid: '单色实心',
		colored_solid: '彩色实心',
		wireframe: '线框',
		uv: 'UV 预览',
		normal: '法线',
		vertex_weight: '骨骼权重',
		weighted_bone_colors: '骨骼颜色',
		material: '材质',
		[GRAY_MODE]: '灰度（明暗）'
	};
	const MODE_ICONS = {
		textured: 'image',
		solid: 'fas.fa-square',
		colored_solid: 'fas.fa-square-plus',
		wireframe: 'far.fa-square',
		uv: 'grid_guides',
		normal: 'fa-square-caret-up',
		vertex_weight: 'weight',
		weighted_bone_colors: 'weight',
		material: 'pages'
	};

	const unload_tasks = [];
	function onUnload(task) { unload_tasks.push(task); }
	const disposables = [];
	function keep(disposable) { if (disposable && typeof disposable.delete === 'function') disposables.push(disposable); }

	/* ================================================================== *
	 * 颜色数学
	 * ================================================================== */

	function hexToRgb(hex) {
		let color = String(hex || '').replace('#', '').trim();
		if (color.length === 3) color = color.split('').map(c => c + c).join('');
		if (!/^[0-9a-fA-F]{6}$/.test(color)) {
			if (!window.tinycolor) return null;
			const parsed = window.tinycolor(hex);
			if (!parsed || !parsed.isValid()) return null;
			const rgb = parsed.toRgb();
			return [rgb.r, rgb.g, rgb.b];
		}
		return [
			parseInt(color.substring(0, 2), 16),
			parseInt(color.substring(2, 4), 16),
			parseInt(color.substring(4, 6), 16)
		];
	}

	function srgbToLinear(c) {
		c /= 255;
		return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
	}
	function linearToSrgb255(c) {
		c = c <= 0.0031308 ? c * 12.92 : 1.055 * Math.pow(c, 1 / 2.4) - 0.055;
		return Math.max(0, Math.min(1, c)) * 255;
	}

	function colorMetrics(hex) {
		const rgb = hexToRgb(hex);
		if (!rgb) return null;
		const [r, g, b] = rgb;

		const v = Math.max(r, g, b) / 255;
		const l_hsl = (Math.max(r, g, b) + Math.min(r, g, b)) / 510;

		// WCAG 相对亮度 -> 再编码回 sRGB 显示值（屏幕感知亮度）
		const y_lin = 0.2126 * srgbToLinear(r) + 0.7152 * srgbToLinear(g) + 0.0722 * srgbToLinear(b);
		const y_srgb = linearToSrgb255(y_lin) / 255;
		const lstar = y_lin <= 216 / 24389 ? (24389 / 27) * y_lin : 116 * Math.cbrt(y_lin) - 16;

		return {
			hex: '#' + [r, g, b].map(n => n.toString(16).padStart(2, '0')).join(''),
			rgb,
			v: Math.round(v * 1000) / 10,
			l_hsl: Math.round(l_hsl * 1000) / 10,
			y_srgb: Math.round(y_srgb * 1000) / 10,
			y_linear: Math.round(y_lin * 1000) / 10,
			lstar: Math.round(lstar * 10) / 10
		};
	}

	/* ================================================================== *
	 * 测光算法
	 * ================================================================== */

	const METER_MODES = ['perceptual', 'light', 'value'];
	const METER_LABELS = {
		perceptual: '感知明度（sRGB 加权）',
		light: '线性光亮度（Rec.709）',
		value: 'HSV 明度 / V（max 通道）'
	};
	let meter_mode = METER_MODES.includes(localStorage.getItem(PLUGIN_ID + '.meter'))
		? localStorage.getItem(PLUGIN_ID + '.meter') : 'perceptual';

	function meterValue(metrics) {
		if (meter_mode === 'value') return metrics.v;
		if (meter_mode === 'light') return metrics.y_linear;
		return metrics.y_srgb;
	}
	function setMeterMode(mode) {
		if (!METER_MODES.includes(mode)) return;
		meter_mode = mode;
		try { localStorage.setItem(PLUGIN_ID + '.meter', mode); } catch (e) { }
		if (gray_pass.material) {
			gray_pass.material.uniforms.MODE.value = METER_MODES.indexOf(mode);
		}
		updateReadout(true);
	}

	/* ================================================================== *
	 * 灰度后处理
	 * ================================================================== */

	const gray_pass = {
		ready: false, failed: false, fallback_installed: false,
		target: null, target_w: 0, target_h: 0,
		scene: null, camera: null, mesh: null, material: null, fallback_node: null
	};

	function isGrayMode() {
		return !!window.Project && Project.view_mode === GRAY_MODE;
	}

	function makeGrayMaterial() {
		return new THREE.ShaderMaterial({
			uniforms: {
				tDiffuse: { value: null },
				MODE: { value: METER_MODES.indexOf(meter_mode) },
				FLIP_Y: { value: 0 }
			},
			vertexShader: `
				varying vec2 vUv;
				void main() {
					vUv = uv;
					gl_Position = vec4(position.xy, 0.0, 1.0);
				}
			`,
			fragmentShader: `
				uniform sampler2D tDiffuse;
				uniform int MODE;
				uniform float FLIP_Y;
				varying vec2 vUv;

				vec3 toLinear(vec3 c) {
					return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
				}
				vec3 toSrgb(vec3 c) {
					return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
				}

				void main() {
					vec2 uv = vUv;
					if (FLIP_Y > 0.5) uv.y = 1.0 - uv.y;
					vec4 tex = texture2D(tDiffuse, uv);
					float luma;
					if (MODE == 2) {
						luma = max(tex.r, max(tex.g, tex.b));
					} else if (MODE == 1) {
						luma = dot(toLinear(tex.rgb), vec3(0.2126, 0.7152, 0.0722));
						luma = toSrgb(vec3(luma)).r;
					} else {
						luma = dot(tex.rgb, vec3(0.2126, 0.7152, 0.0722));
					}
					// 保留 alpha（预乘），让视口背景/半透明物体正常叠加
					gl_FragColor = vec4(vec3(luma) * tex.a, tex.a);
				}
			`,
			blending: THREE.NoBlending,
			depthTest: false,
			depthWrite: false,
			transparent: false
		});
	}

	function installCssFallback() {
		if (gray_pass.fallback_installed) return;
		gray_pass.fallback_installed = true;
		gray_pass.fallback_node = Blockbench.addCSS(`
			body.bb_luminance_gray .preview > canvas {
				filter: grayscale(1) !important;
			}
		`);
		if (gray_pass.fallback_node) disposables.push(gray_pass.fallback_node);
	}
	function applyCssFallback(active) {
		if (!document.body) return;
		document.body.classList.toggle('bb_luminance_gray', !!active && gray_pass.failed);
	}

	function initGrayPass() {
		if (gray_pass.ready || gray_pass.failed) return gray_pass.ready;
		try {
			gray_pass.material = makeGrayMaterial();
			gray_pass.mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), gray_pass.material);
			gray_pass.mesh.frustumCulled = false;
			gray_pass.scene = new THREE.Scene();
			gray_pass.scene.add(gray_pass.mesh);
			gray_pass.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 2);
			gray_pass.camera.position.z = 1;

			// 复用预览自己的 WebGL 上下文：先渲染到 RT，再用同一上下文把灰度结果画回画布
			gray_pass.target = new THREE.WebGLRenderTarget(16, 16, {
				minFilter: THREE.NearestFilter,
				magFilter: THREE.NearestFilter,
				format: THREE.RGBAFormat,
				type: THREE.UnsignedByteType,
				depthBuffer: true,
				stencilBuffer: false
			});
			gray_pass.ready = true;
		} catch (error) {
			gray_pass.failed = true;
			installCssFallback();
			console.error('[bb-luminance] grayscale render failed, using CSS filter fallback', error);
		}
		return gray_pass.ready;
	}

	function drawingBufferSize(preview) {
		const renderer = preview.renderer;
		if (renderer && renderer.getContext) {
			const gl = renderer.getContext();
			if (gl && gl.drawingBufferWidth && gl.drawingBufferHeight) {
				return { x: gl.drawingBufferWidth, y: gl.drawingBufferHeight };
			}
		}
		return {
			x: Math.max(1, preview.canvas.width || 1),
			y: Math.max(1, preview.canvas.height || 1)
		};
	}

	function ensureTargetSize(size) {
		if (gray_pass.target_w === size.x && gray_pass.target_h === size.y) return;
		gray_pass.target_w = size.x;
		gray_pass.target_h = size.y;
		gray_pass.target.setSize(size.x, size.y);
		gray_pass.material.uniforms.tDiffuse.value = gray_pass.target.texture;
	}

	/** 把一次原本画到屏幕的 render 改为：场景 -> RT -> 灰度合成 -> 预览画布 */
	function renderThroughGray(preview, original_render, scope, args) {
		if (!isGrayMode() || !preview || !preview.canvas || preview.offscreen || !preview.canvas.isConnected) {
			applyCssFallback(false);
			return original_render.apply(scope, args);
		}
		if (!initGrayPass()) {
			applyCssFallback(true);
			return original_render.apply(scope, args);
		}
		applyCssFallback(false);

		const renderer = scope;
		const size = drawingBufferSize(preview);
		if (!size || !size.x || !size.y) return original_render.apply(scope, args);
		ensureTargetSize(size);

		const previous_target = renderer.getRenderTarget ? renderer.getRenderTarget() : null;
		const previous_auto_clear = renderer.autoClear;
		try {
			renderer.setRenderTarget(gray_pass.target);
			renderer.autoClear = previous_auto_clear;
			const result = original_render.apply(scope, args);

			// 用同一个 WebGL 上下文把灰度全屏四边形画回预览画布
			renderer.setRenderTarget(null);
			renderer.autoClear = false;
			original_render.call(renderer, gray_pass.scene, gray_pass.camera);
			return result;
		} catch (error) {
			gray_pass.failed = true;
			installCssFallback();
			applyCssFallback(true);
			console.error('[bb-luminance] grayscale pass failed, using CSS filter fallback', error);
			try { renderer.setRenderTarget(null); } catch (e) { }
			try { renderer.autoClear = previous_auto_clear; } catch (e) { }
			return original_render.apply(scope, args);
		} finally {
			try { renderer.setRenderTarget(previous_target); } catch (e) { }
			try { renderer.autoClear = previous_auto_clear; } catch (e) { }
		}
	}

	const hooked_renderers = new Map();

	function hookPreviews() {
		if (!window.Preview || !Array.isArray(Preview.all)) return;
		Preview.all.forEach(preview => {
			const renderer = preview.renderer;
			if (!renderer || hooked_renderers.has(renderer)) return;
			const original_render = renderer.render;
			if (typeof original_render !== 'function') return;
			const wrapper = function (...args) {
				return renderThroughGray(preview, original_render, this, args);
			};
			renderer.render = wrapper;
			hooked_renderers.set(renderer, { original_render });
		});
		if (window.__bb_luminance_debug) {
			const visible = Preview.all.find(p => p.canvas.isConnected && !p.offscreen);
			window.__bb_luminance_debug.renderer = visible ? visible.renderer : null;
			window.__bb_luminance_debug.preview = visible || null;
		}
	}

	function unhookPreviews() {
		hooked_renderers.forEach((entry, renderer) => {
			try { renderer.render = entry.original_render; } catch (e) { }
		});
		hooked_renderers.clear();
	}

	/* ================================================================== *
	 * 视图模式整合
	 * ================================================================== */

	function grayIconNode() {
		// 注意：Blockbench.getIconNode 只接受 HTMLElement（SVGElement 不算），
		// 所以这里用 span 包一层再返回。
		const wrap = document.createElement('span');
		wrap.className = 'icon bb_luminance_icon';
		wrap.style.cssText = 'display:inline-flex;align-items:center;justify-content:center;width:1em;height:1em;';

		const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
		svg.setAttribute('viewBox', '0 0 24 24');
		svg.setAttribute('width', '100%');
		svg.setAttribute('height', '100%');
		const left = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
		left.setAttribute('x', '3'); left.setAttribute('y', '3');
		left.setAttribute('width', '9'); left.setAttribute('height', '18');
		left.setAttribute('fill', 'currentColor');
		const right = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
		right.setAttribute('x', '12'); right.setAttribute('y', '3');
		right.setAttribute('width', '9'); right.setAttribute('height', '18');
		right.setAttribute('fill', 'none');
		right.setAttribute('stroke', 'currentColor');
		right.setAttribute('stroke-width', '1.6');
		svg.append(left, right);
		wrap.append(svg);
		return wrap;
	}

	function availableModes() {
		if (!window.BarItems || !BarItems.view_mode) return [];
		const select = BarItems.view_mode;
		return select.values.filter(key => {
			const option = select.options[key];
			if (!option) return false;
			if (typeof option.condition === 'function') {
				try { return window.Condition ? !!Condition(option.condition) : true; } catch (e) { return false; }
			}
			return true;
		});
	}

	function applyViewMode(mode, event) {
		if (!window.BarItems || !BarItems.view_mode) return false;
		if (!BarItems.view_mode.options[mode]) {
			Blockbench.showQuickMessage('当前工具不支持此视图模式');
			return false;
		}
		try {
			BarItems.view_mode.change(mode, event);
			return true;
		} catch (error) {
			console.error('[bb-luminance] failed to switch view mode', error);
			return false;
		}
	}

	function installViewMode() {
		if (!window.BarItems || !BarItems.view_mode) {
			console.warn('[bb-luminance] BarItems.view_mode not found');
			return;
		}
		const select = BarItems.view_mode;

		if (!select.options[GRAY_MODE]) {
			select.options[GRAY_MODE] = {
				name: 'action.view_mode.grayscale',
				icon: grayIconNode,
				condition: () => !!window.Project
			};
		}
		if (!select.values.includes(GRAY_MODE)) select.values.push(GRAY_MODE);

		const original_on_change = select.onChange;
		select.onChange = function (self, event) {
			if (typeof original_on_change === 'function') {
				original_on_change.call(this, self, event);
			}
			if (!isGrayMode()) applyCssFallback(false);
		};
		onUnload(() => { select.onChange = original_on_change; });

		// 补上视图模式工具条中的灰度按钮
		const first_button = select.node.querySelector('.select_option');
		if (first_button && !select.node.querySelector(`.select_option[key="${GRAY_MODE}"]`)) {
			const button = document.createElement('div');
			button.className = 'select_option';
			button.setAttribute('key', GRAY_MODE);
			button.append(grayIconNode());
			button.title = MODE_LABELS[GRAY_MODE];
			button.addEventListener('click', event => { BarItems.view_mode.change(GRAY_MODE, event); });
			button.addEventListener('mouseenter', () => {
				const text = select.node.firstElementChild && select.node.firstElementChild.firstChild;
				if (text) text.textContent = select.name + ': ' + MODE_LABELS[GRAY_MODE];
			});
			first_button.parentElement.append(button);
			if (select.value === GRAY_MODE) button.classList.add('selected');
		}

		keep(Blockbench.on('change_view_mode', event => {
			const button = select.node.querySelector(`.select_option[key="${GRAY_MODE}"]`);
			if (button) button.classList.toggle('selected', event.view_mode === GRAY_MODE);
			if (event.view_mode !== GRAY_MODE) applyCssFallback(false);
		}));

		keep(Blockbench.on('select_project', () => {
			setTimeout(() => {
				if (isGrayMode()) applyViewMode('textured');
			}, 50);
		}));
	}

	/**
	 * 画笔等工具只允许 textured/material，切到这些工具时 Blockbench 会把
	 * gray 重置掉。这里每当视图模式变化，就把 gray 补进这些工具的允许列表。
	 */
	function allowGrayInPaintTools() {
		const lists = [];
		try {
			if (window.Toolbox && Toolbox.selected && Toolbox.selected.allowed_view_modes) {
				lists.push(Toolbox.selected.allowed_view_modes);
			}
		} catch (e) { }
		try {
			if (window.Tool && Tool.all && typeof Tool.all.forEach === 'function') {
				Tool.all.forEach(tool => {
					if (tool && tool.allowed_view_modes && !lists.includes(tool.allowed_view_modes)) {
						lists.push(tool.allowed_view_modes);
					}
				});
			}
		} catch (e) { }
		lists.forEach(list => {
			if (Array.isArray(list) && !list.includes(GRAY_MODE)) list.push(GRAY_MODE);
		});
	}

	/* ================================================================== *
	 * 视图模式菜单（按住 Z 弹出）
	 * ================================================================== */

	const menu = {
		open: false, timer: null, node: null,
		items: [], selected: null, center: { x: 0, y: 0 }, last_x: 0, last_y: 0
	};

	const MENU_RADIUS = 150;          // 方框中心到鼠标的距离
	const MENU_DEAD_ZONE = 26;        // 指针离中心多近时不选中任何项

	function showMenu(mx, my) {
		if (menu.open) return;
		const modes = availableModes();
		if (!modes.length) return;

		menu.open = true;
		menu.selected = null;

		const count = modes.length;
		const step = (Math.PI * 2) / count;
		const margin = 10;
		// 方框最大尺寸的一半（估算），用于把整圈夹进视口
		const half_w = 82;
		const half_h = 22;

		let radius = MENU_RADIUS;
		const limit_x = Math.min(mx, window.innerWidth - mx) - half_w - margin;
		const limit_y = Math.min(my, window.innerHeight - my) - half_h - margin;
		radius = Math.max(96, Math.min(radius, limit_x, limit_y));

		const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
		const cx = clamp(mx, radius + half_w + margin, window.innerWidth - radius - half_w - margin);
		const cy = clamp(my, radius + half_h + margin, window.innerHeight - radius - half_h - margin);
		menu.center = { x: cx, y: cy };

		const overlay = document.createElement('div');
		overlay.className = 'bb_luminance_menu';
		overlay.style.cssText = 'position:fixed;inset:0;z-index:2147483000;pointer-events:none;';

		const items = modes.map((mode, index) => {
			const angle = -Math.PI / 2 + index * step;
			const x = cx + Math.cos(angle) * radius;
			const y = cy + Math.sin(angle) * radius;

			const box = document.createElement('div');
			box.className = 'bb_luminance_menu_item';
			box.setAttribute('data-mode', mode);
			// 硬边直角：无 border-radius；底色/文字/边框全部取 Blockbench 主题变量
			box.style.cssText = 'position:absolute;transform:translate(-50%,-50%);' +
				'display:flex;align-items:center;gap:6px;height:32px;padding:0 10px;' +
				'border-radius:0;cursor:pointer;white-space:nowrap;' +
				'background:var(--color-bright_ui, #2a2f36);' +
				'color:var(--color-bright_ui_text, #111);' +
				'border:1px solid var(--color-border, rgba(0,0,0,0.35));' +
				'box-shadow:0 2px 8px rgba(0,0,0,0.35);' +
				'font-size:13px;user-select:none;';

			const icon_holder = document.createElement('span');
			icon_holder.style.cssText = 'display:flex;align-items:center;justify-content:center;flex:0 0 16px;width:16px;height:16px;font-size:16px;';
			icon_holder.append(mode === GRAY_MODE ? grayIconNode() : Blockbench.getIconNode(MODE_ICONS[mode] || 'image'));

			const label = document.createElement('span');
			label.textContent = MODE_LABELS[mode] || mode;

			box.append(icon_holder, label);
			box.addEventListener('pointerdown', event => {
				event.preventDefault();
				event.stopPropagation();
				applyViewMode(mode, event);
				hideMenu();
			});
			overlay.append(box);
			return { mode, node: box, angle };
		});

		document.body.append(overlay);
		menu.node = overlay;
		menu.items = items;

		// 定位（方框尺寸已知后再放，避免首帧跳动）
		items.forEach(entry => {
			const x = cx + Math.cos(entry.angle) * radius;
			const y = cy + Math.sin(entry.angle) * radius;
			entry.node.style.left = x + 'px';
			entry.node.style.top = y + 'px';
		});

		updateMenuHover(mx, my);
	}

	function setMenuSelection(mode) {
		if (mode === menu.selected) return;
		menu.selected = mode || null;
		menu.items.forEach(entry => {
			const active = entry.mode === menu.selected;
			entry.node.classList.toggle('selected', active);
			// 选中态复用 Blockbench 原生的强调色 / 反色，自动适配自定义主题
			entry.node.style.background = active ? 'var(--color-accent)' : 'var(--color-bright_ui, #2a2f36)';
			entry.node.style.color = active ? 'var(--color-accent_text)' : 'var(--color-bright_ui_text, #111)';
			entry.node.style.borderColor = active ? 'var(--color-accent)' : 'var(--color-border, rgba(0,0,0,0.35))';
		});
	}

	function updateMenuHover(mx, my) {
		menu.last_x = mx;
		menu.last_y = my;
		if (!menu.open) return;
		const dx = mx - menu.center.x;
		const dy = my - menu.center.y;
		if (Math.hypot(dx, dy) < MENU_DEAD_ZONE) {
			setMenuSelection(null);
			return;
		}
		const pointer = Math.atan2(dy, dx);
		let selected = null;
		let best = Infinity;
		for (const entry of menu.items) {
			let delta = pointer - entry.angle;
			while (delta > Math.PI) delta -= Math.PI * 2;
			while (delta < -Math.PI) delta += Math.PI * 2;
			const distance = Math.abs(delta);
			if (distance < best) {
				best = distance;
				selected = entry.mode;
			}
		}
		setMenuSelection(selected);
	}

	function hideMenu() {
		menu.open = false;
		menu.selected = null;
		menu.items = [];
		if (menu.timer) {
			clearTimeout(menu.timer);
			menu.timer = null;
		}
		if (menu.node) {
			menu.node.remove();
			menu.node = null;
		}
	}

	function commitMenu() {
		if (!menu.open) return;
		const selected = menu.selected;
		hideMenu();
		if (selected) applyViewMode(selected);
	}

	function viewModeKeyCode() {
		if (window.BarItems && BarItems.view_mode && BarItems.view_mode.keybind) {
			return BarItems.view_mode.keybind.key;
		}
		return 90;
	}

	function installRadialInput() {
		const key_code = () => viewModeKeyCode();

		const onKeyDown = event => {
			if (event.keyCode !== key_code()) return;
			if (!window.Project) return;
			if (event.ctrlKey || event.altKey || event.metaKey) return;
			if (window.getFocusedTextInput && getFocusedTextInput()) return;
			if (window.Dialog && Dialog.open) return;

			/*
			 * 完全接管这个按键：
			 * 1. 原生“循环切换显示模式”被彻底禁用（短按、长按、自动重复都不会触发）；
			 * 2. 长按 MENU_DELAY 后弹出视图模式菜单；
			 * 3. 自动重复的 keydown 也一并拦截，避免原生逻辑在长按时连续切换导致闪烁。
			 */
			event.preventDefault();
			event.stopPropagation();
			if (menu.open || menu.timer) return;

			menu.timer = setTimeout(() => {
				menu.timer = null;
				showMenu(menu.last_x, menu.last_y);
			}, MENU_DELAY);
		};
		const onKeyUp = event => {
			if (event.keyCode !== key_code()) return;
			event.preventDefault();
			event.stopPropagation();
			if (menu.timer) {
				// 短按：只取消菜单，不做任何模式切换
				clearTimeout(menu.timer);
				menu.timer = null;
				return;
			}
			if (menu.open) {
				commitMenu();
			}
		};
		const onPointerMove = event => {
			menu.last_x = event.clientX;
			menu.last_y = event.clientY;
			if (menu.open) updateMenuHover(event.clientX, event.clientY);
		};
		const onBlur = () => { if (menu.open || menu.timer) hideMenu(); };

		menu.last_x = window.innerWidth / 2;
		menu.last_y = window.innerHeight / 2;

		window.addEventListener('keydown', onKeyDown, true);
		window.addEventListener('keyup', onKeyUp, true);
		window.addEventListener('pointermove', onPointerMove, { capture: true, passive: true });
		window.addEventListener('blur', onBlur);

		onUnload(() => {
			window.removeEventListener('keydown', onKeyDown, true);
			window.removeEventListener('keyup', onKeyUp, true);
			window.removeEventListener('pointermove', onPointerMove, true);
			window.removeEventListener('blur', onBlur);
			if (menu.open || menu.timer) hideMenu();
		});
	}

	/* ================================================================== *
	 * 顶部「工具」菜单入口
	 * ================================================================== */

	let tools_menu_item = null;

	function installToolsMenu() {
		if (tools_menu_item) return;
		const menu = window.MenuBar && MenuBar.menus && MenuBar.menus.tools;
		if (!menu || typeof menu.addAction !== 'function') {
			console.warn('[bb-luminance] tools menu not available');
			return;
		}
		tools_menu_item = {
			id: 'bb_luminance_view_mode',
			name: '视图显示模式（明度辅助）',
			icon: 'contrast',
			condition: () => !!window.Project,
			children: () => {
				const current = window.Project ? Project.view_mode : null;
				return availableModes().map(mode => ({
					name: MODE_LABELS[mode] || mode,
					icon: mode === current ? 'far.fa-dot-circle' : 'far.fa-circle',
					click: () => applyViewMode(mode)
				}));
			}
		};
		menu.addAction(tools_menu_item);
	}

	function removeToolsMenu() {
		const menu = window.MenuBar && MenuBar.menus && MenuBar.menus.tools;
		if (menu && Array.isArray(menu.structure) && tools_menu_item) {
			const index = menu.structure.indexOf(tools_menu_item);
			if (index !== -1) menu.structure.splice(index, 1);
		}
		tools_menu_item = null;
	}

	/* ================================================================== *
	 * 色相偏移拾色器（藏色）
	 * ================================================================== */

	const HUE_METERS = ['perceptual', 'light', 'value'];
	const HUE_METER_LABELS = {
		perceptual: '感知明度',
		light: '线性光',
		value: 'HSV V'
	};
	const HUE_CANVAS_W = 256;
	const HUE_CANVAS_H = 168;

	const hue_picker = {
		active: false,
		mode: localStorage.getItem(PLUGIN_ID + '.hue_mode') || 'perceptual',
		hue: 0,          // 0–360
		y: 0.5,          // 目标明度 0–1
		sat: (function () {
			const saved = parseFloat(localStorage.getItem(PLUGIN_ID + '.hue_sat'));
			return Number.isFinite(saved) ? Math.max(0, Math.min(1, saved)) : 0.85;
		})(),
		root: null,
		canvas: null,
		ctx: null,
		trace: null,
		handles: {},
		dragging: false,
		applying: false,
		applied_log: [],
		last_hex: ''
	};
	if (!HUE_METERS.includes(hue_picker.mode)) hue_picker.mode = 'perceptual';

	function rgbToHsv(r, g, b) {
		r /= 255; g /= 255; b /= 255;
		const max = Math.max(r, g, b), min = Math.min(r, g, b), delta = max - min;
		let h = 0;
		if (delta > 0) {
			if (max === r) h = ((g - b) / delta) % 6;
			else if (max === g) h = (b - r) / delta + 2;
			else h = (r - g) / delta + 4;
			h *= 60;
			if (h < 0) h += 360;
		}
		return { h, s: max === 0 ? 0 : delta / max, v: max };
	}

	function hsvToRgb(h, s, v) {
		h = ((h % 360) + 360) % 360;
		const c = v * s;
		const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
		const m = v - c;
		let rgb;
		if (h < 60) rgb = [c, x, 0];
		else if (h < 120) rgb = [x, c, 0];
		else if (h < 180) rgb = [0, c, x];
		else if (h < 240) rgb = [0, x, c];
		else if (h < 300) rgb = [x, 0, c];
		else rgb = [c, 0, x];
		return rgb.map(channel => Math.round((channel + m) * 255));
	}

	function hueMetric(rgb, mode) {
		if (mode === 'value') return Math.max(rgb[0], rgb[1], rgb[2]) / 255;
		if (mode === 'light') {
			return 0.2126 * srgbToLinear(rgb[0]) + 0.7152 * srgbToLinear(rgb[1]) + 0.0722 * srgbToLinear(rgb[2]);
		}
		return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255;
	}

	function hexFromRgb(rgb) {
		return '#' + rgb.map(c => Math.round(Math.max(0, Math.min(255, c))).toString(16).padStart(2, '0')).join('');
	}

	/**
	 * 把浮点 RGB 量化到 8 位，同时尽量把明度误差压到最小。
	 * 8 位颜色本身是离散的，完全零误差不可能，这里用“解一个通道”的方式逼近。
	 */
	/**
	 * 量化到 8 位。关键：只做“整体等比缩放”，不改单个通道的比例，
	 * 这样颜色的色相不会因为量化而偏移（之前解单通道会向右偏色）。
	 */
	function fitColorToMetric(rgb_float, y, mode) {
		const clamp255 = value => Math.max(0, Math.min(255, value));
		if (mode === 'value') {
			const target = Math.round(clamp255(y * 255));
			const float_max = Math.max(rgb_float[0], rgb_float[1], rgb_float[2]);
			if (float_max <= 0) return [0, 0, 0];
			const scale = target / float_max;
			const out = rgb_float.map(channel => Math.round(clamp255(channel * scale)));
			const index = out.indexOf(Math.max(out[0], out[1], out[2]));
			out[index] = target;
			return out;
		}

		let out = rgb_float.map(channel => Math.round(clamp255(channel)));
		for (let pass = 0; pass < 2; pass++) {
			const metric = mode === 'light'
				? 0.2126 * srgbToLinear(out[0]) + 0.7152 * srgbToLinear(out[1]) + 0.0722 * srgbToLinear(out[2])
				: (0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]) / 255;
			if (metric <= 1e-6) break;
			const ratio = y / metric;
			if (Math.abs(ratio - 1) < 0.004) break;
			if (mode === 'light') {
				out = out.map(channel => Math.round(linearToSrgb255(Math.min(1, srgbToLinear(channel) * ratio))));
			} else {
				out = out.map(channel => Math.round(clamp255(channel * ratio)));
			}
		}
		return out;
	}

	/**
	 * 给定色相、目标明度、基础饱和度和测光算法，返回颜色。
	 * 同一 y 下沿 x 移动，明度（按该算法）保持不变。
	 */
	function colorForHue(hue, y, sat, mode) {
		y = Math.max(0, Math.min(1, y));
		const base = hsvToRgb(hue, sat, 1);

		if (mode === 'light') {
			const lin = base.map(channel => srgbToLinear(channel));
			const m0 = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
			if (m0 <= 1e-6) return [0, 0, 0];
			let out;
			if (y <= m0) {
				const k = y / m0;
				out = lin.map(channel => channel * k);
			} else {
				const t = (y - m0) / (1 - m0);
				out = lin.map(channel => channel * (1 - t) + t);
			}
			return fitColorToMetric(out.map(channel => linearToSrgb255(channel)), y, mode);
		}

		const m0 = mode === 'value' ? Math.max(base[0], base[1], base[2]) / 255 : hueMetric(base, mode);
		if (m0 <= 1e-6) return [0, 0, 0];
		let out;
		if (y <= m0) {
			const k = y / m0;
			out = base.map(channel => channel * k);
		} else {
			const t = (y - m0) / (1 - m0);
			out = base.map(channel => channel * (1 - t) + 255 * t);
		}
		return fitColorToMetric(out, y, mode);
	}

	function renderHueCanvas() {
		if (!hue_picker.canvas || !hue_picker.ctx) return;
		const { ctx, canvas } = hue_picker;
		const w = canvas.width, h = canvas.height;
		const image = ctx.createImageData(w, h);
		const data = image.data;
		for (let py = 0; py < h; py++) {
			const y = 1 - py / (h - 1);
			for (let px = 0; px < w; px++) {
				const hue = (px / (w - 1)) * 360;
				const rgb = colorForHue(hue, y, hue_picker.sat, hue_picker.mode);
				const index = (py * w + px) * 4;
				data[index] = rgb[0];
				data[index + 1] = rgb[1];
				data[index + 2] = rgb[2];
				data[index + 3] = 255;
			}
		}
		ctx.putImageData(image, 0, 0);
		renderTrace();
	}

	/* ---------- Alt + 中键：32×32 正方形取样框（兼容色相拾色器与原版方形拾色器） ---------- */

	const TRACE_BOX = 32;
	const trace_ui = { points: [], layer: null, target_type: null };
	hue_picker.trace = trace_ui;

	function traceHuePoint(hex) {
		const rgb = hexToRgb(hex);
		if (!rgb) return null;
		const hsv = rgbToHsv(rgb[0], rgb[1], rgb[2]);
		return {
			hex,
			x: (hsv.h / 360) * 100,
			y: (1 - hueMetric(rgb, hue_picker.mode)) * 100,
			h: hsv.h,
			s: hsv.s,
			v: hsv.v
		};
	}
	function traceNativePoint(hex) {
		const rgb = hexToRgb(hex);
		if (!rgb) return null;
		const hsv = rgbToHsv(rgb[0], rgb[1], rgb[2]);
		return {
			hex,
			x: hsv.s * 100,
			y: (1 - hsv.v) * 100,
			h: hsv.h,
			s: hsv.s,
			v: hsv.v
		};
	}

	function getTraceTarget() {
		if (hue_picker.active && hue_picker.canvas && hue_picker.canvas.isConnected && hue_picker.canvas_wrap) {
			return { type: 'hue', host: hue_picker.canvas_wrap, rect: hue_picker.canvas.getBoundingClientRect() };
		}
		const sp_color = document.querySelector('#panel_color .sp-color');
		if (sp_color && sp_color.offsetParent && sp_color.getBoundingClientRect().width > 8 && window.Panels && Panels.color && Panels.color.vue) {
			return { type: 'native', host: null, rect: sp_color.getBoundingClientRect(), element: sp_color };
		}
		return null;
	}

	function traceSampleColor(target, point, dx, dy) {
		if (target.type === 'hue') {
			const rect = target.rect;
			const canvas = hue_picker.canvas;
			const scale_x = canvas.width / Math.max(1, rect.width);
			const scale_y = canvas.height / Math.max(1, rect.height);
			const base_x = (point.h / 360) * canvas.width;
			const base_y = (1 - point.y / 100) * canvas.height;
			const px = Math.max(0, Math.min(canvas.width, base_x + dx * scale_x));
			const py = Math.max(0, Math.min(canvas.height, base_y + dy * scale_y));
			return colorForHue((px / canvas.width) * 360, 1 - py / canvas.height, hue_picker.sat, hue_picker.mode);
		}
		const hue = (Panels.color && Panels.color.vue && Panels.color.vue.hsv) ? Panels.color.vue.hsv.h : 0;
		const s = point.s + (dx / Math.max(1, target.rect.width));
		const v = point.v - (dy / Math.max(1, target.rect.height));
		return hsvToRgb(hue, Math.max(0, Math.min(1, s)), Math.max(0, Math.min(1, v)));
	}

	function makeTraceBox(target, point) {
		const w = Math.max(1, target.rect.width);
		const h = Math.max(1, target.rect.height);
		const cx = Math.max(TRACE_BOX / 2, Math.min(w - TRACE_BOX / 2, (point.x / 100) * w));
		const cy = Math.max(TRACE_BOX / 2, Math.min(h - TRACE_BOX / 2, (point.y / 100) * h));
		const box = document.createElement('div');
		box.style.cssText = `position:absolute;left:${cx}px;top:${cy}px;` +
			`width:${TRACE_BOX}px;height:${TRACE_BOX}px;transform:translate(-50%,-50%);` +
			'border:1px solid #000;outline:1px solid #fff;box-sizing:content-box;' +
			'box-shadow:0 0 4px rgba(0,0,0,0.5);pointer-events:none;overflow:hidden;';
		const canvas = document.createElement('canvas');
		canvas.width = TRACE_BOX;
		canvas.height = TRACE_BOX;
		canvas.style.cssText = `width:${TRACE_BOX}px;height:${TRACE_BOX}px;display:block;`;
		const ctx = canvas.getContext('2d');
		const image = ctx.createImageData(TRACE_BOX, TRACE_BOX);
		for (let y = 0; y < TRACE_BOX; y++) {
			for (let x = 0; x < TRACE_BOX; x++) {
				const rgb = traceSampleColor(target, point, x - TRACE_BOX / 2 + 0.5, y - TRACE_BOX / 2 + 0.5);
				const index = (y * TRACE_BOX + x) * 4;
				image.data[index] = rgb[0];
				image.data[index + 1] = rgb[1];
				image.data[index + 2] = rgb[2];
				image.data[index + 3] = 255;
			}
		}
		ctx.putImageData(image, 0, 0);
		box.append(canvas);
		return box;
	}

	function renderTrace() {
		if (trace_ui.layer) {
			trace_ui.layer.remove();
			trace_ui.layer = null;
		}
		if (!trace_ui.points.length) return;
		const target = getTraceTarget();
		if (!target) return;
		trace_ui.target_type = target.type;

		const layer = document.createElement('div');
		layer.style.cssText = 'position:absolute;pointer-events:none;overflow:visible;z-index:2147483000;';
		if (target.type === 'hue') {
			layer.style.left = '0';
			layer.style.top = '0';
			layer.style.width = '100%';
			layer.style.height = '100%';
			target.host.append(layer);
		} else {
			layer.style.position = 'fixed';
			layer.style.left = target.rect.left + 'px';
			layer.style.top = target.rect.top + 'px';
			layer.style.width = target.rect.width + 'px';
			layer.style.height = target.rect.height + 'px';
			document.body.append(layer);
		}

		const points = trace_ui.points
			.map(hex => target.type === 'hue' ? traceHuePoint(hex) : traceNativePoint(hex))
			.filter(Boolean);
		if (!points.length) {
			layer.remove();
			return;
		}

		const merge_rect = target.rect;
		const line = document.createElement('canvas');
		line.width = Math.max(1, Math.round(merge_rect.width));
		line.height = Math.max(1, Math.round(merge_rect.height));
		line.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;';
		const ctx = line.getContext('2d');
		if (points.length > 1) {
			ctx.save();
			ctx.strokeStyle = 'rgba(255,255,255,0.6)';
			ctx.lineWidth = 1;
			ctx.setLineDash([3, 2]);
			ctx.beginPath();
			points.forEach((point, index) => {
				const x = (point.x / 100) * line.width;
				const y = (point.y / 100) * line.height;
				if (index === 0) ctx.moveTo(x, y);
				else ctx.lineTo(x, y);
			});
			ctx.stroke();
			ctx.restore();
		}
		layer.append(line);

		points.forEach(point => layer.append(makeTraceBox(target, point)));
		trace_ui.layer = layer;
	}

	function addTracePoint(hex) {
		const points = trace_ui.points;
		if (points[points.length - 1] === hex) return;
		points.push(hex);
		if (points.length > 64) points.shift();
		renderTrace();
	}

	function clearTrace() {
		trace_ui.points.length = 0;
		if (trace_ui.layer) {
			trace_ui.layer.remove();
			trace_ui.layer = null;
		}
	}

	function swatchHexFromEvent(event) {
		const target = event.target;
		if (!target || !target.closest) return null;
		const swatch = target.closest('#palette_list .color, #color_history li, .bb_luminance_swatch');
		if (!swatch) return null;
		if (swatch.dataset && swatch.dataset.hex) return swatch.dataset.hex.toLowerCase();
		const title = swatch.getAttribute('title') || '';
		const match = title.match(/#[0-9a-fA-F]{6}/);
		if (match) return match[0].toLowerCase();
		const background = getComputedStyle(swatch).backgroundColor;
		const rgb = background.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
		if (rgb) {
			return '#' + [rgb[1], rgb[2], rgb[3]].map(n => parseInt(n).toString(16).padStart(2, '0')).join('');
		}
		return null;
	}

	function installTraceInput() {
		const onPointerDown = event => {
			if (event.button !== 1 || !event.altKey) return;
			if (!getTraceTarget()) return;
			const hex = swatchHexFromEvent(event);
			if (!hex) return;
			event.preventDefault();
			event.stopPropagation();
			addTracePoint(hex);
		};
		const onKeyUp = event => {
			if (event.keyCode === 18) clearTrace();
		};
		const onBlur = () => clearTrace();
		window.addEventListener('pointerdown', onPointerDown, true);
		window.addEventListener('keyup', onKeyUp, true);
		window.addEventListener('blur', onBlur);
		onUnload(() => {
			window.removeEventListener('pointerdown', onPointerDown, true);
			window.removeEventListener('keyup', onKeyUp, true);
			window.removeEventListener('blur', onBlur);
		});
	}

	function currentHueColor() {
		return colorForHue(hue_picker.hue, hue_picker.y, hue_picker.sat, hue_picker.mode);
	}

	function updateHueHandles() {
		const { handles } = hue_picker;
		if (handles.x) handles.x.style.left = (hue_picker.hue / 360 * 100) + '%';
		if (handles.y) handles.y.style.top = ((1 - hue_picker.y) * 100) + '%';
		if (handles.sat) handles.sat.style.left = (hue_picker.sat * 100) + '%';
		if (handles.sat_track) {
			handles.sat_track.style.background = 'linear-gradient(90deg,#808080,' +
				hexFromRgb(hsvToRgb(hue_picker.hue, 1, 1)) + ')';
		}
		if (handles.marker) {
			handles.marker.style.left = (hue_picker.hue / 360 * 100) + '%';
			handles.marker.style.top = ((1 - hue_picker.y) * 100) + '%';
		}
		const rgb = currentHueColor();
		if (handles.preview) handles.preview.style.background = hexFromRgb(rgb);
		if (handles.value_label) {
			handles.value_label.textContent = hexFromRgb(rgb) + ' · ' + HUE_METER_LABELS[hue_picker.mode] +
				' ' + Math.round(hue_picker.y * 100) + '%';
		}
	}

	function applyHueColor(commit) {
		const rgb = currentHueColor();
		const hex = hexFromRgb(rgb);
		if (!commit && hex === hue_picker.last_hex) return;
		hue_picker.last_hex = hex;
		// 记录自己产生的颜色：Vue 的 change_color 是异步派发的，
		// 只靠 applying 标志拦不住，会在拖动时把饱和度滑块反向改掉
		const now = Date.now();
		hue_picker.applied_log = hue_picker.applied_log
			.filter(entry => now - entry.t < 900)
			.concat({ hex, t: now })
			.slice(-12);
		hue_picker.applying = true;
		try {
			if (commit) ColorPanel.set(hex);
			else ColorPanel.change(hex);
		} catch (error) {
			try { Panels.color.vue.main_color = hex; } catch (e) { }
		}
		hue_picker.applying = false;
		updateHueHandles();
	}

	function syncHueFromColor(hex) {
		const rgb = hexToRgb(hex);
		if (!rgb) return;
		const hsv = rgbToHsv(rgb[0], rgb[1], rgb[2]);
		// 从别处取色时，色相、明度、饱和度都要跟着走（饱和度滑块反映实际颜色）
		hue_picker.hue = hsv.h;
		hue_picker.y = hueMetric(rgb, hue_picker.mode);
		hue_picker.sat = hsv.s;
		try { localStorage.setItem(PLUGIN_ID + '.hue_sat', String(hue_picker.sat)); } catch (e) { }
		hue_picker.last_hex = hex;
		renderHueCanvas();
		updateHueHandles();
	}

	function bindPointer(el, handler, onEnd) {
		el.addEventListener('pointerdown', event => {
			event.preventDefault();
			event.stopPropagation();
			hue_picker.dragging = true;
			try { el.setPointerCapture(event.pointerId); } catch (e) { }
			handler(event);
		});
		el.addEventListener('pointermove', event => {
			if (!hue_picker.dragging) return;
			event.preventDefault();
			event.stopPropagation();
			handler(event);
		});
		const stop = event => {
			if (!hue_picker.dragging) return;
			hue_picker.dragging = false;
			try { el.releasePointerCapture(event.pointerId); } catch (e) { }
			if (typeof onEnd === 'function') onEnd();
		};
		el.addEventListener('pointerup', stop);
		el.addEventListener('pointercancel', stop);
	}

	function makeSliderTrack(vertical) {
		const track = document.createElement('div');
		track.style.cssText = 'position:relative;border-radius:0;box-sizing:border-box;' +
			'border:1px solid var(--color-border, rgba(255,255,255,0.25));' +
			(vertical
				? 'width:14px;height:100%;min-height:120px;background:linear-gradient(180deg,#fff,#000);'
				: 'height:12px;width:100%;background:linear-gradient(90deg,#f00,#ff0,#0f0,#0ff,#00f,#f0f,#f00);');
		const handle = document.createElement('div');
		handle.style.cssText = 'position:absolute;border-radius:0;box-sizing:border-box;' +
			'background:var(--color-bright_ui, #fff);border:2px solid var(--color-accent, #3e90ff);' +
			'box-shadow:0 0 3px rgba(0,0,0,0.6);' +
			(vertical
				? 'left:-4px;right:-4px;height:6px;transform:translateY(-50%);'
				: 'top:-4px;bottom:-4px;width:6px;transform:translateX(-50%);');
		track.append(handle);
		return { track, handle };
	}

	function buildHuePicker() {
		const root = document.createElement('div');
		root.id = 'bb_luminance_hue_picker';
		root.style.cssText = 'display:flex;flex-direction:column;gap:6px;padding:6px;box-sizing:border-box;width:100%;';

		// 三种测光算法
		const mode_row = document.createElement('div');
		mode_row.style.cssText = 'display:flex;gap:2px;';
		HUE_METERS.forEach(mode => {
			const button = document.createElement('button');
			button.textContent = HUE_METER_LABELS[mode];
			button.dataset.meter = mode;
			button.style.cssText = 'flex:1;height:24px;border-radius:0;border:1px solid var(--color-border, rgba(255,255,255,0.2));' +
				'background:var(--color-bright_ui, #2a2f36);color:var(--color-bright_ui_text, #111);' +
				'font-size:12px;cursor:pointer;';
			button.addEventListener('click', () => {
				hue_picker.mode = mode;
				try { localStorage.setItem(PLUGIN_ID + '.hue_mode', mode); } catch (e) { }
				// 切换算法时保持当前颜色不变，只重新解释 y
				const rgb = currentHueColor();
				hue_picker.y = hueMetric(rgb, mode);
				refreshModeButtons();
				renderHueCanvas();
				updateHueHandles();
			});
			mode_row.append(button);
		});
		root.append(mode_row);

		// 画布 + 纵向明度手柄
		const body = document.createElement('div');
		body.style.cssText = 'display:flex;gap:6px;align-items:flex-start;';

		const left_col = document.createElement('div');
		left_col.style.cssText = 'display:flex;flex-direction:column;gap:6px;flex:1;min-width:0;';

		const canvas_wrap = document.createElement('div');
		canvas_wrap.style.cssText = 'position:relative;width:100%;height:' + HUE_CANVAS_H + 'px;';
		const canvas = document.createElement('canvas');
		canvas.width = HUE_CANVAS_W;
		canvas.height = HUE_CANVAS_H;
		canvas.style.cssText = 'width:100%;height:100%;display:block;cursor:crosshair;image-rendering:auto;' +
			'border:1px solid var(--color-border, rgba(255,255,255,0.25));box-sizing:border-box;';
		hue_picker.canvas = canvas;
		hue_picker.ctx = canvas.getContext('2d', { willReadFrequently: false });

		const marker = document.createElement('div');
		marker.style.cssText = 'position:absolute;width:10px;height:10px;border-radius:0;' +
			'border:2px solid #fff;box-shadow:0 0 0 1px #000;transform:translate(-50%,-50%);pointer-events:none;';
		canvas_wrap.append(canvas);
		hue_picker.canvas_wrap = canvas_wrap;
		canvas_wrap.append(marker);
		hue_picker.handles.marker = marker;

		bindPointer(canvas, event => {
			const rect = canvas.getBoundingClientRect();
			const u = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
			const v = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
			hue_picker.hue = u * 360;
			hue_picker.y = 1 - v;
			applyHueColor(false);
		}, () => applyHueColor(true));

		const y_slider = makeSliderTrack(true);
		y_slider.track.dataset.role = 'y';
		y_slider.track.style.height = HUE_CANVAS_H + 'px';
		y_slider.track.style.background = 'linear-gradient(180deg,#fff,#000)';
		hue_picker.handles.y = y_slider.handle;
		bindPointer(y_slider.track, event => {
			const rect = y_slider.track.getBoundingClientRect();
			hue_picker.y = 1 - Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
			applyHueColor(false);
		}, () => applyHueColor(true));
		body.append(left_col, y_slider.track);
		left_col.append(canvas_wrap);
		root.append(body);

		// 横向色相手柄
		const x_slider = makeSliderTrack(false);
		x_slider.track.dataset.role = 'x';
		hue_picker.handles.x = x_slider.handle;
		bindPointer(x_slider.track, event => {
			const rect = x_slider.track.getBoundingClientRect();
			hue_picker.hue = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)) * 360;
			applyHueColor(false);
		}, () => applyHueColor(true));
		left_col.append(x_slider.track);

		// 饱和度手柄
		const sat_row = document.createElement('div');
		sat_row.style.cssText = 'display:flex;align-items:center;gap:6px;font-size:11px;';
		const sat_label = document.createElement('span');
		sat_label.textContent = '饱和';
		const sat_slider = makeSliderTrack(false);
		sat_slider.track.dataset.role = 'sat';
		sat_slider.track.style.flex = '1';
		hue_picker.handles.sat = sat_slider.handle;
		hue_picker.handles.sat_track = sat_slider.track;
		bindPointer(sat_slider.track, event => {
			const rect = sat_slider.track.getBoundingClientRect();
			hue_picker.sat = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
			try { localStorage.setItem(PLUGIN_ID + '.hue_sat', String(hue_picker.sat)); } catch (e) { }
			renderHueCanvas();
			applyHueColor(false);
		}, () => applyHueColor(true));
		sat_row.append(sat_label, sat_slider.track);
		left_col.append(sat_row);

		// 数值/预览
		const footer = document.createElement('div');
		footer.style.cssText = 'display:flex;align-items:center;gap:6px;font-size:11px;color:var(--color-subtle_text, #999);';
		const preview = document.createElement('span');
		preview.style.cssText = 'width:14px;height:14px;border:1px solid var(--color-border, rgba(255,255,255,0.3));';
		const value_label = document.createElement('span');
		value_label.style.cssText = 'font-family:var(--font-code, monospace);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;';
		footer.append(preview, value_label);
		root.append(footer);
		hue_picker.handles.preview = preview;
		hue_picker.handles.value_label = value_label;

		hue_picker.root = root;

		function refreshModeButtons() {
			mode_row.querySelectorAll('button').forEach(button => {
				const active = button.dataset.meter === hue_picker.mode;
				button.style.background = active ? 'var(--color-accent)' : 'var(--color-bright_ui, #2a2f36)';
				button.style.color = active ? 'var(--color-accent_text)' : 'var(--color-bright_ui_text, #111)';
				button.style.borderColor = active ? 'var(--color-accent)' : 'var(--color-border, rgba(255,255,255,0.2))';
			});
		}
		refreshModeButtons();
		hue_picker.refreshModeButtons = refreshModeButtons;

		return root;
	}

	function hideNativePicker(wrapper, hide) {
		Array.from(wrapper.children).forEach(child => {
			if (child === hue_picker.root) return;
			if (child.classList && child.classList.contains('toolbar_wrapper')) return;
			if (hide) {
				if (child.dataset.bbHueDisplay === undefined) child.dataset.bbHueDisplay = child.style.display || '';
				child.style.display = 'none';
			} else if (child.dataset.bbHueDisplay !== undefined) {
				child.style.display = child.dataset.bbHueDisplay;
				delete child.dataset.bbHueDisplay;
			}
		});
	}

	function attachHuePicker() {
		if (!hue_picker.active) return;
		const wrapper = document.querySelector('#panel_color .color_picker_wrapper');
		if (!wrapper) return;
		if (!hue_picker.root) buildHuePicker();
		if (!hue_picker.root.isConnected) {
			wrapper.append(hue_picker.root);
			const vue = window.Panels && Panels.color && Panels.color.vue;
			const current = vue && vue.selected_color;
			if (current) syncHueFromColor(current);
			else {
				renderHueCanvas();
				updateHueHandles();
			}
		}
		hideNativePicker(wrapper, true);
	}

	function deactivateHuePicker() {
		hue_picker.active = false;
		try { localStorage.removeItem(PLUGIN_ID + '.hue_active'); } catch (e) { }
		clearTrace();
		const wrapper = document.querySelector('#panel_color .color_picker_wrapper');
		if (wrapper) hideNativePicker(wrapper, false);
		if (hue_picker.root && hue_picker.root.isConnected) hue_picker.root.remove();
		try { if (window.Panels && Panels.color && typeof Panels.color.onResize === 'function') Panels.color.onResize(); } catch (e) { }
	}

	function activateHuePicker() {
		hue_picker.active = true;
		try { localStorage.setItem(PLUGIN_ID + '.hue_active', '1'); } catch (e) { }
		attachHuePicker();
	}

	/** 接管齿轮菜单：在「拾色器类型」里追加“色相偏移” */
	function installHuePickerMenu() {
		const vue = window.Panels && Panels.color && Panels.color.vue;
		if (!vue || vue.__bb_hue_menu) return;
		vue.__bb_hue_menu = true;
		const original = vue.colorPickerMenu;

		vue.colorPickerMenu = function (event) {
			const picker_icon = value => Settings.get('color_picker_style') === value ? 'far.fa-dot-circle' : 'far.fa-circle';
			new Menu('color_picker_menu', [
				{
					id: 'picker_type',
					name: 'menu.color_picker.picker_type',
					icon: 'palette',
					children: [
						{ name: 'menu.color_picker.picker_type.square', icon: picker_icon('box'), click: () => { deactivateHuePicker(); settings.color_picker_style.set('box'); Panels.color.onResize(); } },
						{ name: 'menu.color_picker.picker_type.wheel_static', icon: picker_icon('wheel'), click: () => { deactivateHuePicker(); settings.color_picker_style.set('wheel'); Panels.color.onResize(); } },
						{ name: 'menu.color_picker.picker_type.wheel', icon: picker_icon('wheel_rotate'), click: () => { deactivateHuePicker(); settings.color_picker_style.set('wheel_rotate'); Panels.color.onResize(); } },
						{ name: 'menu.color_picker.picker_type.normal', icon: picker_icon('normal'), click: () => { deactivateHuePicker(); settings.color_picker_style.set('normal'); Panels.color.onResize(); } },
						{
							name: '色相偏移拾色器（藏色）',
							icon: hue_picker.active ? 'far.fa-dot-circle' : 'far.fa-circle',
							click: () => activateHuePicker()
						}
					]
				},
				{
					id: 'slider_mode',
					name: 'menu.color_picker.slider_mode',
					icon: 'tune',
					children: [
						{
							name: 'menu.color_picker.slider_mode.hsv',
							icon: StateMemory.color_picker_rgb ? 'far.fa-circle' : 'far.fa-dot-circle',
							click: () => {
								StateMemory.set('color_picker_rgb', false);
								BARS.updateConditions();
								vue.updateSliders();
							}
						},
						{
							name: 'menu.color_picker.slider_mode.rgb',
							icon: StateMemory.color_picker_rgb ? 'far.fa-dot-circle' : 'far.fa-circle',
							click: () => {
								StateMemory.set('color_picker_rgb', true);
								BARS.updateConditions();
								vue.updateSliders();
							}
						}
					]
				}
			]).open(event.target);
		};

		onUnload(() => {
			if (original) vue.colorPickerMenu = original;
			delete vue.__bb_hue_menu;
			deactivateHuePicker();
		});
	}

	/* ================================================================== *
	 * 色板分组
	 * ================================================================== */

	const GROUP_STORE = PLUGIN_ID + '.groups';
	const PLUS_STORE = PLUGIN_ID + '.palette_plus';
	const SWATCH_SIZE = 25;
	const palette_groups = {
		lists: [], selected: null, root: null, original_name: '', list_display: undefined,
		signature: '', node_min_height: undefined, enabled: localStorage.getItem(PLUS_STORE) !== '0',
		unfold_done: false, paint_unfolded: false, drag_state: null, toggle_item: null
	};

	function groupUid() {
		return 'g' + Math.random().toString(36).slice(2, 8);
	}
	function isHexColor(value) {
		return typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value);
	}

	function loadPaletteGroups() {
		try {
			const data = JSON.parse(localStorage.getItem(GROUP_STORE));
			if (!Array.isArray(data)) return [];
			return data.filter(group => group && typeof group.name === 'string').map(group => ({
				id: group.id || groupUid(),
				name: group.name || '组',
				locked: !!group.locked,
				colors: Array.isArray(group.colors) ? group.colors.filter(isHexColor) : []
			}));
		} catch (error) {
			return [];
		}
	}
	function savePaletteGroups() {
		try { localStorage.setItem(GROUP_STORE, JSON.stringify(palette_groups.lists)); } catch (e) { }
	}

	function groupedColorSet() {
		const set = new Set();
		palette_groups.lists.forEach(group => group.colors.forEach(color => set.add(color)));
		return set;
	}
	function currentPaletteColors() {
		try { return (ColorPanel.palette || []).filter(isHexColor); } catch (error) { return []; }
	}
	function ungroupedColors() {
		const grouped = groupedColorSet();
		return currentPaletteColors().filter(color => !grouped.has(color));
	}
	function paletteSignature() {
		try { return (ColorPanel.palette || []).join('|'); } catch (error) { return ''; }
	}

	function hueFamilyName(hue) {
		const families = [[0, '红'], [30, '橙'], [55, '黄'], [90, '黄绿'], [140, '绿'], [175, '青'], [210, '天蓝'], [240, '蓝'], [275, '紫'], [305, '品红'], [335, '玫红']];
		let best = '红', best_distance = 999;
		for (const [center, name] of families) {
			const distance = Math.abs(((hue - center + 540) % 360) - 180);
			if (distance < best_distance) {
				best_distance = distance;
				best = name;
			}
		}
		return best;
	}
	function circularMeanHue(hues) {
		let x = 0, y = 0;
		hues.forEach(hue => {
			x += Math.cos(hue * Math.PI / 180);
			y += Math.sin(hue * Math.PI / 180);
		});
		return (Math.atan2(y, x) * 180 / Math.PI + 360) % 360;
	}
	function paletteColorInfo(hex) {
		const rgb = hexToRgb(hex);
		if (!rgb) return null;
		const hsv = rgbToHsv(rgb[0], rgb[1], rgb[2]);
		const lin = 0.2126 * srgbToLinear(rgb[0]) + 0.7152 * srgbToLinear(rgb[1]) + 0.0722 * srgbToLinear(rgb[2]);
		const lstar = lin <= 216 / 24389 ? (24389 / 27) * lin : 116 * Math.cbrt(lin) - 16;
		return { hex, h: hsv.h, s: hsv.s, l: lstar };
	}

	/** 色相相近 + 饱和度分档 + 明度连续，避免不同色相被按明度混在一起 */
	function smartClusterPalette(colors) {
		const items = colors.map(paletteColorInfo).filter(Boolean);
		if (!items.length) return [];
		const neutrals = items.filter(item => item.s < 0.12);
		const colored = items.filter(item => item.s >= 0.12);
		const entries = [];

		if (colored.length) {
			colored.sort((a, b) => a.h - b.h);
			const count = colored.length;
			let start = 0, max_gap = -1;
			for (let i = 0; i < count; i++) {
				const gap = (colored[(i + 1) % count].h - colored[i].h + 360) % 360;
				if (gap > max_gap) {
					max_gap = gap;
					start = (i + 1) % count;
				}
			}
			const ordered = [];
			for (let i = 0; i < count; i++) ordered.push(colored[(start + i) % count]);

			const clusters = [];
			let cluster = [ordered[0]];
			for (let i = 1; i < ordered.length; i++) {
				const gap = (ordered[i].h - ordered[i - 1].h + 360) % 360;
				if (gap <= 26) cluster.push(ordered[i]);
				else {
					clusters.push(cluster);
					cluster = [ordered[i]];
				}
			}
			clusters.push(cluster);

			clusters.forEach(hue_cluster => {
				const by_sat = hue_cluster.slice().sort((a, b) => a.s - b.s);
				const sat_parts = [];
				let sat_part = [by_sat[0]];
				for (let i = 1; i < by_sat.length; i++) {
					if (by_sat[i].s - by_sat[i - 1].s > 0.32) {
						sat_parts.push(sat_part);
						sat_part = [by_sat[i]];
					} else {
						sat_part.push(by_sat[i]);
					}
				}
				sat_parts.push(sat_part);

				sat_parts.forEach(part_colors => {
					const sorted = part_colors.slice().sort((a, b) => a.l - b.l);
					const parts = [];
					let part = [sorted[0]];
					for (let i = 1; i < sorted.length; i++) {
						if (sorted[i].l - sorted[i - 1].l > 34) {
							parts.push(part);
							part = [sorted[i]];
						} else {
							part.push(sorted[i]);
						}
					}
					parts.push(part);
					parts.forEach(sub_part => {
						const avg_s = sub_part.reduce((sum, item) => sum + item.s, 0) / sub_part.length;
						const avg_h = circularMeanHue(sub_part.map(item => item.h));
						const base_name = hueFamilyName(avg_h) + (avg_s < 0.34 ? '灰' : '');
						entries.push({
							name: base_name,
							colors: sub_part.slice().sort((a, b) => a.l - b.l).map(item => item.hex)
						});
					});
				});
			});
		}

		if (neutrals.length) {
			neutrals.sort((a, b) => a.l - b.l);
			entries.push({ name: '灰', colors: neutrals.map(item => item.hex) });
		}

		const used = {};
		entries.forEach(entry => {
			if (used[entry.name]) {
				used[entry.name] += 1;
				entry.name = entry.name + ' ' + used[entry.name];
			} else {
				used[entry.name] = 1;
			}
		});
		return entries;
	}

	function runSmartSort() {
		// 锁定的分组原样保留，只对未锁定的颜色重新聚类
		const locked = palette_groups.lists.filter(group => group.locked);
		const locked_colors = new Set();
		locked.forEach(group => group.colors.forEach(color => locked_colors.add(color)));
		const pool = currentPaletteColors().filter(color => !locked_colors.has(color));
		const entries = smartClusterPalette(pool);
		if (!entries.length && !locked.length) {
			Blockbench.showQuickMessage('当前调色板没有可整理的颜色', 1500);
			return;
		}
		const created = entries.map(entry => ({ id: groupUid(), name: entry.name, locked: false, colors: entry.colors }));
		palette_groups.lists = locked.concat(created);
		palette_groups.selected = created.length ? created[0].id : (locked[0] ? locked[0].id : null);
		savePaletteGroups();
		renderGroupsPanel();
		Blockbench.showQuickMessage('智能排序完成，共 ' + palette_groups.lists.length + ' 组（锁定 ' + locked.length + '）', 1600);
	}

	/* ---------- 颜色块拖动排序 ---------- */

	function dragStart(event, color, group) {
		palette_groups.drag_state = { color, group };
		try {
			event.dataTransfer.effectAllowed = 'move';
			event.dataTransfer.setData('text/plain', color);
		} catch (e) { }
	}

	function dragOver(event) {
		if (!palette_groups.drag_state) return;
		event.preventDefault();
		try { event.dataTransfer.dropEffect = 'move'; } catch (e) { }
	}

	function moveColor(source, target_list, index) {
		if (!source) return;
		const color = source.color;
		let remove_from = null;
		if (source.group) remove_from = source.group.colors;
		else remove_from = ColorPanel.palette;
		const old_index = remove_from.indexOf(color);
		if (old_index !== -1) remove_from.splice(old_index, 1);
		let insert_at = target_list.indexOf(color);
		if (insert_at === -1) insert_at = (typeof index === 'number') ? index : target_list.length;
		if (target_list === remove_from && old_index !== -1 && old_index < insert_at) insert_at -= 1;
		insert_at = Math.max(0, Math.min(target_list.length, insert_at));
		target_list.splice(insert_at, 0, color);
	}

	function dropOnSwatch(target_swatch, target_group) {
		const source = palette_groups.drag_state;
		palette_groups.drag_state = null;
		if (!source) return;
		const target_color = target_swatch.dataset.hex;
		if (source.color === target_color && source.group === target_group) return;
		const target_list = target_group ? target_group.colors : ColorPanel.palette;
		const index = target_list.indexOf(target_color);
		moveColor(source, target_list, index === -1 ? target_list.length : index);
		savePaletteGroups();
		palette_groups.signature = paletteSignature();
		renderGroupsPanel();
	}

	function dropOnContainer(target_group) {
		const source = palette_groups.drag_state;
		palette_groups.drag_state = null;
		if (!source) return;
		const target_list = target_group ? target_group.colors : ColorPanel.palette;
		moveColor(source, target_list, target_list.length);
		savePaletteGroups();
		palette_groups.signature = paletteSignature();
		renderGroupsPanel();
	}

	function renderGroupSwatches(container, colors, group) {
		if (!Array.isArray(colors)) return;
		colors.forEach(color => {
			const swatch = document.createElement('div');
			swatch.className = 'bb_luminance_swatch';
			swatch.dataset.hex = color;
			swatch.draggable = true;
			const info = paletteColorInfo(color);
			swatch.title = color + (info ? ' · L* ' + info.l.toFixed(0) : '') + '（左键取色 · 拖动排序 · Alt+中键标记）';
			// 原版色块尺寸 25×25，无边框
			swatch.style.cssText = `width:${SWATCH_SIZE}px;height:${SWATCH_SIZE}px;box-sizing:border-box;` +
				`background:${color};cursor:pointer;flex:0 0 auto;border:none;`;

			swatch.addEventListener('click', () => {
				try { ColorPanel.set(color); } catch (e) { }
			});
			swatch.addEventListener('dragstart', event => dragStart(event, color, group));
			swatch.addEventListener('dragend', () => { palette_groups.drag_state = null; });
			swatch.addEventListener('dragover', dragOver);
			swatch.addEventListener('drop', event => {
				event.preventDefault();
				event.stopPropagation();
				dropOnSwatch(swatch, group);
			});
			swatch.addEventListener('contextmenu', event => {
				event.preventDefault();
				event.stopPropagation();
				new Menu('bb_luminance_swatch_menu', [
					{ name: '复制色值 ' + color, icon: 'content_copy', click: () => { try { navigator.clipboard.writeText(color); } catch (e) { } } },
					{
						name: group ? '从分组移除' : '从色板移除',
						icon: 'remove_circle',
						click: () => {
							if (group) {
								const index = group.colors.indexOf(color);
								if (index !== -1) group.colors.splice(index, 1);
							} else {
								try { ColorPanel.palette.remove(color); } catch (e) { }
							}
							savePaletteGroups();
							palette_groups.signature = paletteSignature();
							renderGroupsPanel();
						}
					}
				]).open(event);
			});
			if (!group) {
				swatch.title += ' · 双击加入选中组';
				swatch.addEventListener('dblclick', () => {
					const target = palette_groups.lists.find(group_item => group_item.id === palette_groups.selected);
					if (!target) return;
					if (!target.colors.includes(color)) target.colors.push(color);
					savePaletteGroups();
					renderGroupsPanel();
				});
			}
			container.append(swatch);
		});
	}

	function makeGroupDropZone(group) {
		const zone = document.createElement('div');
		zone.style.cssText = `display:flex;flex-wrap:wrap;gap:2px;padding:3px 6px 5px 6px;min-height:${SWATCH_SIZE + 6}px;`;
		zone.addEventListener('dragover', dragOver);
		zone.addEventListener('drop', event => {
			event.preventDefault();
			event.stopPropagation();
			dropOnContainer(group);
		});
		return zone;
	}

	function renderGroupsPanelInner() {
		const root = palette_groups.root;
		if (!root) return;
		root.innerHTML = '';

		const toolbar = document.createElement('div');
		toolbar.style.cssText = 'display:flex;gap:4px;padding:6px 6px 2px 6px;flex-wrap:wrap;';
		const makeButton = (text, title, click) => {
			const button = document.createElement('button');
			button.textContent = text;
			button.title = title;
			button.style.cssText = 'height:22px;padding:0 8px;border-radius:0;font-size:11px;cursor:pointer;' +
				'background:var(--color-bright_ui, #2a2f36);color:var(--color-bright_ui_text, #111);' +
				'border:1px solid var(--color-border, rgba(0,0,0,0.35));';
			button.addEventListener('click', click);
			return button;
		};
		toolbar.append(
			makeButton('+ 新建组', '创建一个可命名的颜色分组', () => {
				const group = { id: groupUid(), name: '组 ' + (palette_groups.lists.length + 1), locked: false, colors: [] };
				palette_groups.lists.push(group);
				palette_groups.selected = group.id;
				savePaletteGroups();
				renderGroupsPanel();
			}),
			makeButton('智能排序', '按色相/饱和度/明度自动分组（锁定的组保持不变）', () => runSmartSort())
		);
		root.append(toolbar);

		const hint = document.createElement('div');
		hint.textContent = '拖动色块排序 / 跨组移动 · Alt+中键在拾色器标记';
		hint.style.cssText = 'padding:0 8px 6px 8px;font-size:11px;color:var(--color-subtle_text, #999);';
		root.append(hint);

		palette_groups.lists.forEach(group => {
			const block = document.createElement('div');
			block.style.cssText = 'border-top:1px solid var(--color-border, rgba(0,0,0,0.2));padding:4px 0;';
			if (group.id === palette_groups.selected) block.style.background = 'var(--color-selected, rgba(255,255,255,0.06))';

			const head = document.createElement('div');
			head.style.cssText = 'display:flex;align-items:center;gap:3px;padding:2px 2px 2px 6px;cursor:pointer;';
			head.addEventListener('click', () => {
				palette_groups.selected = group.id;
				renderGroupsPanel();
			});

			const name = document.createElement('input');
			name.type = 'text';
			name.value = group.name;
			// 宽度按名字长度自适应，让锁图标紧跟在组名右侧
			const name_width = Math.min(200, Math.max(56, (group.name.length || 1) * 13 + 26));
			name.style.cssText = `flex:0 0 auto;width:${name_width}px;height:22px;border-radius:0;border:1px solid transparent;` +
				'background:transparent;color:var(--color-text, #ddd);font-size:13px;padding:0 4px;';
			name.addEventListener('click', event => event.stopPropagation());
			name.addEventListener('change', () => {
				group.name = name.value.trim() || '组';
				savePaletteGroups();
			});
			name.addEventListener('keydown', event => {
				if (event.key === 'Enter') name.blur();
			});

			const lock = document.createElement('button');
			lock.title = group.locked ? '已锁定：智能排序会跳过该组' : '锁定分组：智能排序会跳过该组';
			// 无框风格，使用 BB 原生 Material 图标尺寸（22px）
			lock.style.cssText = 'width:24px;height:24px;min-width:24px;max-width:24px;padding:0;box-sizing:border-box;' +
				'border:none;border-radius:0;background:transparent;color:var(--color-text, #ddd);' +
				'cursor:pointer;display:flex;align-items:center;justify-content:center;';
			const lock_icon = Blockbench.getIconNode(group.locked ? 'lock' : 'lock_open');
			lock_icon.style.fontSize = '22px';
			lock.append(lock_icon);
			if (group.locked) lock.style.color = 'var(--color-accent, #4a90e2)';
			lock.addEventListener('click', event => {
				event.stopPropagation();
				group.locked = !group.locked;
				savePaletteGroups();
				renderGroupsPanel();
			});

			const count = document.createElement('span');
			count.textContent = group.colors.length;
			count.style.cssText = 'font-size:13px;color:var(--color-subtle_text, #999);';

			const remove = document.createElement('button');
			remove.title = '删除该分组（颜色会回到未分组）';
			remove.style.cssText = 'width:24px;height:24px;min-width:24px;max-width:24px;padding:0;box-sizing:border-box;' +
				'border:none;border-radius:0;background:transparent;color:var(--color-text, #ddd);' +
				'cursor:pointer;display:flex;align-items:center;justify-content:center;';
			const remove_icon = Blockbench.getIconNode('delete');
			remove_icon.style.fontSize = '22px';
			remove.append(remove_icon);
			remove.addEventListener('click', event => {
				event.stopPropagation();
				palette_groups.lists = palette_groups.lists.filter(item => item.id !== group.id);
				if (palette_groups.selected === group.id) palette_groups.selected = null;
				savePaletteGroups();
				renderGroupsPanel();
			});

			const spacer = document.createElement('span');
			spacer.style.cssText = 'flex:1;';
			// 锁按钮靠最右侧顶格
			head.append(name, spacer, count, remove, lock);

			const swatches = makeGroupDropZone(group);
			renderGroupSwatches(swatches, group.colors, group);

			block.append(head, swatches);
			root.append(block);
		});

		const remaining = ungroupedColors();
		if (remaining.length) {
			const block = document.createElement('div');
			block.style.cssText = 'border-top:1px solid var(--color-border, rgba(0,0,0,0.2));padding:4px 0;';
			const head = document.createElement('div');
			head.textContent = '未分组（' + remaining.length + '）';
			head.style.cssText = 'padding:2px 8px;font-size:12px;color:var(--color-subtle_text, #999);';
			const swatches = makeGroupDropZone(null);
			renderGroupSwatches(swatches, remaining, null);
			block.append(head, swatches);
			root.append(block);
		}
	}

	function renderGroupsPanel() {
		try {
			renderGroupsPanelInner();
		} catch (error) {
			console.error('[bb-luminance] groups panel render failed', error);
			try { restorePalettePanel(); } catch (e) { }
		}
	}

	/* ---------- 接管原版调色板 ---------- */

	function palettePanelNode() {
		return document.getElementById('panel_palette');
	}

	function applyPaletteTakeover() {
		if (!palette_groups.enabled) return;
		const panel = window.Panels && Panels.palette;
		const node = palettePanelNode();
		if (!panel || !node) return;
		if (!palette_groups.original_name) palette_groups.original_name = panel.name || '调色板';
		panel.name = '调色板++';
		const span = panel.handle && panel.handle.querySelector('span');
		if (span) span.textContent = '调色板++';
		const list = node.querySelector('#palette_list');
		if (list && list.style.display !== 'none') {
			if (palette_groups.list_display === undefined) palette_groups.list_display = list.style.display || '';
			list.style.display = 'none';
		}
		if (palette_groups.node_min_height === undefined) palette_groups.node_min_height = node.style.minHeight || '';
		if (!node.style.minHeight) node.style.minHeight = '200px';
		if (palette_groups.root && !palette_groups.root.isConnected) node.append(palette_groups.root);
		if (!palette_groups.unfold_done && palette_groups.root && palette_groups.root.isConnected) {
			palette_groups.unfold_done = true;
			if (panel.folded) {
				try { panel.fold(); } catch (error) { }
			}
		}
	}

	function restorePalettePanel() {
		const panel = window.Panels && Panels.palette;
		const node = palettePanelNode();
		if (panel) {
			panel.name = palette_groups.original_name || '调色板';
			const span = panel.handle && panel.handle.querySelector('span');
			if (span) span.textContent = panel.name;
		}
		const list = node && node.querySelector('#palette_list');
		if (list) list.style.display = palette_groups.list_display || '';
		if (node && palette_groups.node_min_height !== undefined) {
			node.style.minHeight = palette_groups.node_min_height;
			delete palette_groups.node_min_height;
		}
	}

	/* ---------- 排序 / 保存 菜单接管 ---------- */

	let original_sort_click = null;
	let original_save_click = null;
	let original_add_click = null;

	function installSortMenu() {
		const action = window.BarItems && BarItems.sort_palette;
		if (!action || action.__bb_luminance_sort) return;
		action.__bb_luminance_sort = true;
		original_sort_click = action.click;
		action.click = function (event) {
			new Menu('bb_luminance_sort_menu', [
				{ name: '原版排序（按颜色与亮度）', icon: 'sort', click: () => { if (typeof original_sort_click === 'function') original_sort_click.call(action, event); } },
				{ name: '智能排序（按色相/饱和度/明度分组）', icon: 'auto_awesome', click: () => runSmartSort() }
			]).open(event && event.target ? event.target : action.node);
		};
	}
	function restoreSortMenu() {
		const action = window.BarItems && BarItems.sort_palette;
		if (action && action.__bb_luminance_sort) {
			action.click = original_sort_click;
			delete action.__bb_luminance_sort;
		}
		original_sort_click = null;
	}

	function savedPalettes() {
		return (window.StateMemory && Array.isArray(StateMemory.color_palettes)) ? StateMemory.color_palettes : [];
	}
	function uniqueSavedName(base) {
		const list = savedPalettes();
		let index = 2;
		let name = base + '_' + index;
		while (list.some(entry => entry && entry.name && entry.name.toLowerCase() === name.toLowerCase())) {
			index += 1;
			name = base + '_' + index;
		}
		return name;
	}
	function savePaletteEntry(name, replace) {
		const list = savedPalettes();
		const colors = currentPaletteColors();
		if (replace) {
			const target = list.find(entry => entry && entry.name && entry.name.toLowerCase() === name.toLowerCase());
			if (target) {
				target.name = name;
				target.colors = colors;
			} else {
				list.push({ name, colors });
			}
		} else {
			list.push({ name, colors });
		}
		try { StateMemory.save('color_palettes'); } catch (e) { }
		Blockbench.showQuickMessage('已保存调色板：' + name, 1600);
	}
	function handleSavePaletteName(name) {
		name = (name || '').trim();
		if (!name) return;
		const existing = savedPalettes().find(entry => entry && entry.name && entry.name.toLowerCase() === name.toLowerCase());
		if (!existing) {
			savePaletteEntry(name, false);
			return;
		}
		Blockbench.showMessageBox({
			title: '名称重复',
			message: '已存在名为“' + name + '”的调色板，是否替换它？',
			buttons: ['取消', '替代', '仍然保存'],
			confirm: 1,
			cancel: 0
		}, result => {
			if (result === 1) savePaletteEntry(name, true);
			else if (result === 2) savePaletteEntry(uniqueSavedName(name), false);
		});
	}
	function openSavePaletteDialog() {
		new Dialog({
			id: 'bb_luminance_save_palette',
			title: 'action.save_palette',
			form: { name: { type: 'text', label: '调色板名称', value: '调色板' } },
			onConfirm(result) { handleSavePaletteName(result.name); }
		}).show();
	}
	function installSaveDialog() {
		const action = window.BarItems && BarItems.save_palette;
		if (!action || action.__bb_luminance_save) return;
		action.__bb_luminance_save = true;
		original_save_click = action.click;
		action.click = function () { openSavePaletteDialog(); };
	}
	function restoreSaveDialog() {
		const action = window.BarItems && BarItems.save_palette;
		if (action && action.__bb_luminance_save) {
			action.click = original_save_click;
			delete action.__bb_luminance_save;
		}
		original_save_click = null;
	}

	function dedupeSavedPaletteNames() {
		const list = savedPalettes();
		if (!list.length) return;
		const used = new Set();
		let changed = false;
		list.forEach(entry => {
			if (!entry || typeof entry.name !== 'string') return;
			const base = entry.name.trim() || '调色板';
			let name = base;
			let index = 2;
			while (used.has(name.toLowerCase())) {
				name = base + '_' + index;
				index += 1;
				changed = true;
			}
			used.add(name.toLowerCase());
			if (name !== entry.name) {
				entry.name = name;
				changed = true;
			}
		});
		if (changed) {
			try { StateMemory.save('color_palettes'); } catch (e) { }
		}
	}

	/* ---------- “添加到调色板”接管：有选中分组时放进分组 ---------- */

	function installAddToPalette() {
		const action = window.BarItems && BarItems.add_to_palette;
		if (!action || action.__bb_luminance_add) return;
		action.__bb_luminance_add = true;
		original_add_click = action.click;
		action.click = function (event) {
			const target = palette_groups.lists.find(group => group.id === palette_groups.selected);
			const color = (currentBrushColor() || '').toLowerCase();
			if (target && isHexColor(color)) {
				if (!ColorPanel.palette.includes(color)) ColorPanel.palette.push(color);
				if (!target.colors.includes(color)) target.colors.push(color);
				savePaletteGroups();
				palette_groups.signature = paletteSignature();
				renderGroupsPanel();
				Blockbench.showQuickMessage('已加入分组：' + target.name, 1200);
				return;
			}
			if (typeof original_add_click === 'function') original_add_click.call(action, event);
		};
	}
	function restoreAddToPalette() {
		const action = window.BarItems && BarItems.add_to_palette;
		if (action && action.__bb_luminance_add) {
			action.click = original_add_click;
			delete action.__bb_luminance_add;
		}
		original_add_click = null;
	}

	/* ---------- 开关 / 启用停用 ---------- */

	function ensurePaletteRoot() {
		if (palette_groups.root) return;
		const root = document.createElement('div');
		root.id = 'bb_luminance_groups_root';
		root.style.cssText = 'overflow:auto;box-sizing:border-box;width:100%;flex:1 1 auto;min-height:160px;';
		palette_groups.root = root;
	}

	function enablePalettePlus() {
		palette_groups.enabled = true;
		try { localStorage.setItem(PLUS_STORE, '1'); } catch (e) { }
		if (palette_groups.toggle_item && palette_groups.toggle_item.__update) palette_groups.toggle_item.__update();
		ensurePaletteRoot();
		applyPaletteTakeover();
		palette_groups.signature = paletteSignature();
		renderGroupsPanel();
		installSortMenu();
		installSaveDialog();
		installAddToPalette();
		palette_groups.paint_unfolded = false;
	}

	function disablePalettePlus() {
		palette_groups.enabled = false;
		try { localStorage.setItem(PLUS_STORE, '0'); } catch (e) { }
		if (palette_groups.toggle_item && palette_groups.toggle_item.__update) palette_groups.toggle_item.__update();
		restorePalettePanel();
		if (palette_groups.root) palette_groups.root.remove();
		restoreSortMenu();
		restoreSaveDialog();
		restoreAddToPalette();
		Blockbench.showQuickMessage('已切回原版调色板', 1400);
	}

	function installPaletteToggle() {
		if (palette_groups.toggle_item) return;
		const menu = window.MenuBar && MenuBar.menus && MenuBar.menus.tools;
		if (!menu || typeof menu.addAction !== 'function') return;
		const item = {
			id: 'bb_luminance_palette_plus',
			name: '调色板++',
			icon: 'palette',
			click: () => {
				if (palette_groups.enabled) disablePalettePlus();
				else enablePalettePlus();
			}
		};
		item.__update = () => {
			item.name = '调色板++：' + (palette_groups.enabled ? '开' : '关');
		};
		item.__update();
		menu.addAction(item);
		palette_groups.toggle_item = item;
	}

	function installPaletteTakeover() {
		installPaletteToggle();
		dedupeSavedPaletteNames();
		onUnload(() => {
			savePaletteGroups();
			if (palette_groups.root) {
				try { palette_groups.root.remove(); } catch (e) { }
			}
			palette_groups.root = null;
			// 移除顶部「工具」里的调色板++开关
			const tools_menu = window.MenuBar && MenuBar.menus && MenuBar.menus.tools;
			if (tools_menu && Array.isArray(tools_menu.structure) && palette_groups.toggle_item) {
				const index = tools_menu.structure.indexOf(palette_groups.toggle_item);
				if (index !== -1) tools_menu.structure.splice(index, 1);
			}
			palette_groups.toggle_item = null;
			restorePalettePanel();
			restoreSortMenu();
			restoreSaveDialog();
			restoreAddToPalette();
		});
		if (!palette_groups.enabled) return;
		ensurePaletteRoot();
		applyPaletteTakeover();
		palette_groups.signature = paletteSignature();
		renderGroupsPanel();
		installSortMenu();
		installSaveDialog();
		installAddToPalette();
	}

	/* ================================================================== *
	 * 颜色面板明度读数
	 * ================================================================== */

	const readout = { node: null, interval: null, key: '', fixups: [] };

	function currentBrushColor() {
		try {
			const vue = window.Panels && Panels.color && Panels.color.vue;
			if (!vue) return null;
			return vue.hover_color || (vue.second_color_selected ? vue.second_color : vue.main_color) || null;
		} catch (error) {
			return null;
		}
	}

	function buildReadout() {
		const node = document.createElement('div');
		node.id = 'bb_luminance_readout';
		node.style.cssText = 'position:static;width:100%;height:22px;display:flex;align-items:center;' +
			'gap:6px;font-size:15px;line-height:1;color:var(--color-text, #c8cdd4);' +
			'font-family:var(--font-code, monospace);cursor:pointer;user-select:none;overflow:hidden;' +
			'box-sizing:border-box;margin-top:1px;';

		const swatch = document.createElement('span');
		swatch.style.cssText = 'flex:0 0 14px;height:14px;border-radius:2px;border:1px solid rgba(255,255,255,0.35);';

		const bar = document.createElement('div');
		bar.style.cssText = 'flex:0 0 56px;height:7px;border-radius:3px;position:relative;overflow:hidden;' +
			'background:linear-gradient(90deg,#000,#fff);box-shadow:inset 0 0 0 1px rgba(0,0,0,0.35);';

		const marker = document.createElement('div');
		marker.style.cssText = 'position:absolute;top:-3px;bottom:-3px;width:2px;background:#ff5a5a;left:0;' +
			'box-shadow:0 0 2px rgba(0,0,0,0.9);';
		bar.append(marker);

		const text = document.createElement('span');
		text.style.cssText = 'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;';

		node.append(swatch, bar, text);

		node.addEventListener('click', () => {
			setMeterMode(METER_MODES[(METER_MODES.indexOf(meter_mode) + 1) % METER_MODES.length]);
			Blockbench.showQuickMessage('灰度测光: ' + METER_LABELS[meter_mode], 1500);
		});
		node.addEventListener('contextmenu', event => {
			event.preventDefault();
			event.stopPropagation();
			if (!window.Menu) return;
			new Menu(PLUGIN_ID + '_meter_menu', METER_MODES.map(mode => ({
				name: METER_LABELS[mode],
				icon: mode === meter_mode ? 'far.fa-dot-circle' : 'far.fa-circle',
				click: () => setMeterMode(mode)
			}))).open(event);
		});
		return { node, swatch, bar, marker, text };
	}

	function updateReadout(force) {
		if (!readout.node) return;
		if (window.Modes && !Modes.paint) {
			if (readout.node.isConnected) readout.node.remove();
			return;
		}
		if (!readout.node.isConnected) {
			const head = document.getElementById('color_panel_head');
			const side = head && head.querySelector('.side');
			if (!side) return;
			// 把头部加高，容纳和界面其它文字同样大小的明度读数
			readout.fixups.push([head, head.style.height]);
			head.style.height = '74px';
			side.append(readout.node);
			// 让取色器重新计算高度，避免被面板底部裁掉
			setTimeout(() => {
				try { if (window.Panels && Panels.color && typeof Panels.color.onResize === 'function') Panels.color.onResize(); } catch (e) { }
			}, 0);
		}
		const metrics = colorMetrics(currentBrushColor());
		if (!metrics) {
			readout.node.style.display = 'none';
			return;
		}
		readout.node.style.display = 'flex';

		const value = meterValue(metrics);
		const key = [metrics.hex, meter_mode, metrics.v, metrics.y_srgb, metrics.y_linear].join('|');
		if (!force && key === readout.key) return;
		readout.key = key;

		readout.marker.style.left = `calc(${Math.max(0, Math.min(100, value))}% - 1px)`;
		readout.swatch.style.background = metrics.hex;
		readout.text.innerHTML = `<b style="font-weight:600;color:#fff">${value.toFixed(0)}%</b>` +
			`<span style="opacity:.7"> 明度</span>` +
			`<span style="opacity:.35"> | </span>V ${metrics.v.toFixed(0)}` +
			`<span style="opacity:.35"> · </span>L* ${metrics.lstar.toFixed(0)}`;
		readout.node.title = `当前颜色 ${metrics.hex}\n` +
			`测光算法: ${METER_LABELS[meter_mode]}\n` +
			`HSV 明度 V: ${metrics.v}%\n` +
			`感知明度 (sRGB Y): ${metrics.y_srgb}%\n` +
			`线性光亮度: ${metrics.y_linear}%\n` +
			`CIE L*: ${metrics.lstar}\n` +
			`HSL 明度: ${metrics.l_hsl}%\n` +
			`点击：切换测光算法 · 右键：选择算法`;
	}

	function installReadout() {
		const parts = buildReadout();
		readout.node = parts.node;
		readout.swatch = parts.swatch;
		readout.bar = parts.bar;
		readout.marker = parts.marker;
		readout.text = parts.text;
		readout.interval = setInterval(() => updateReadout(false), 120);
		onUnload(() => {
			if (readout.interval) clearInterval(readout.interval);
			if (readout.node) readout.node.remove();
			readout.fixups.forEach(([element, previous]) => {
				try { element.style.height = previous || ''; } catch (e) { }
			});
			readout.fixups = [];
			readout.node = null;
			try { if (window.Panels && Panels.color && typeof Panels.color.onResize === 'function') Panels.color.onResize(); } catch (e) { }
		});
	}

	/* ================================================================== *
	 * 注册插件
	 * ================================================================== */

	/** 会话级单例清理：即使插件被重复加载，也保证只保留一份效果 */
	function fullCleanup() {
        window.K4PixelWorkbench?.cleanup();
		if (window.Project && Project.view_mode === GRAY_MODE && window.BarItems && BarItems.view_mode) {
			try { BarItems.view_mode.change('textured'); } catch (e) { }
		}
		const select = window.BarItems && BarItems.view_mode;
		if (select) {
			const button = select.node.querySelector(`.select_option[key="${GRAY_MODE}"]`);
			if (button) button.remove();
			delete select.options[GRAY_MODE];
			const index = select.values.indexOf(GRAY_MODE);
			if (index !== -1) select.values.splice(index, 1);
		}
		removeToolsMenu();
		unhookPreviews();
		if (menu.open || menu.timer) hideMenu();
		try { deactivateHuePicker(); } catch (e) { }
		applyCssFallback(false);
		if (gray_pass.target) {
			try { gray_pass.target.dispose(); } catch (e) { }
		}
		gray_pass.ready = false;
		gray_pass.failed = false;
		gray_pass.target = null;
		gray_pass.target_w = 0;
		gray_pass.target_h = 0;
		gray_pass.material = null;
		gray_pass.scene = null;
		gray_pass.mesh = null;
		disposables.forEach(disposable => {
			try { disposable.delete(); } catch (e) { }
		});
		disposables.length = 0;
		unload_tasks.forEach(task => {
			try { task(); } catch (e) { console.error(e); }
		});
		unload_tasks.length = 0;
		if (window.__bb_luminance_cleanup === fullCleanup) {
			window.__bb_luminance_cleanup = null;
			window.__bb_luminance_active = false;
			window.__bb_luminance_debug = null;
		}
		console.log('[bb-luminance] unloaded');
	}

	Plugin.register(PLUGIN_ID, {
		title: 'K4的色彩插件',
		author: 'DSH',
		description: '添加了类blender的显示切换，添加了基于后处理的明度显示模式，以及色相偏移拾色器，明度显示模式以及新拾色器以及支持“感知明度(sRGB加权)”“线性光(Rec.709)”“HSV明度/V(max通道)”三种算法；另外追加了可开关的可分组调色板，与原版调色板和gpl色板文件相互兼容',
		icon: 'contrast',
		version: PLUGIN_VERSION,
		min_version: '5.0.0',
		variant: 'both',
		tags: ['Utility', 'View'],

		onload() {
			// 重复加载（例如重复拖入同一个文件）时，先清掉上一份效果
			if (typeof window.__bb_luminance_cleanup === 'function') {
				try { window.__bb_luminance_cleanup(); } catch (error) { console.warn('[bb-luminance] previous cleanup failed', error); }
			}
			window.__bb_luminance_active = true;
			window.__bb_luminance_cleanup = fullCleanup;
			window.__bb_luminance_debug = {
				gray_pass, isGrayMode, renderer: null, preview: null,
				meter_mode: () => meter_mode,
				hue: hue_picker,
				hue_color_for: colorForHue,
				hue_metric: hueMetric,
				activate_hue: activateHuePicker,
				deactivate_hue: deactivateHuePicker,
				groups: palette_groups,
				smart_cluster: smartClusterPalette,
				render_groups: renderGroupsPanel,
				dedupe_saved: dedupeSavedPaletteNames,
				unique_saved_name: uniqueSavedName,
				save_palette_entry: savePaletteEntry,
				handle_save: handleSavePaletteName,
				toggle_plus: on => on ? enablePalettePlus() : disablePalettePlus(),
				plus_enabled: () => palette_groups.enabled
			};

			try {
				if (window.Language && Language.addTranslations) {
					const translations = {
						'zh': { 'action.view_mode.grayscale': '灰度（明暗）' },
						'zh_tw': { 'action.view_mode.grayscale': '灰階（明暗）' },
						'en': { 'action.view_mode.grayscale': 'Grayscale (Value)' }
					};
					for (const code in translations) {
						Language.addTranslations(code, translations[code]);
					}
				}
			} catch (error) {
				console.warn('[bb-luminance] translations failed', error);
			}

			installViewMode();
            window.K4PixelWorkbench?.install();
			installToolsMenu();
			installRadialInput();
			installReadout();
			installHuePickerMenu();
			installPaletteTakeover();
			installTraceInput();
			allowGrayInPaintTools();

			// 上次退出时如果正用着色相偏移拾色器，这里恢复
			if (localStorage.getItem(PLUGIN_ID + '.hue_active') === '1') {
				hue_picker.active = true;
			}

			hookPreviews();
			const preview_watch = setInterval(() => {
				hookPreviews();
				allowGrayInPaintTools();
				if (hue_picker.active) attachHuePicker();
				if (!palette_groups.toggle_item) installPaletteToggle();
				if (palette_groups.enabled && palette_groups.root) {
					applyPaletteTakeover();
					// 原版加色 / 载入色板会直接改 ColorPanel.palette，这里检测变化后刷新面板
					const signature = paletteSignature();
					if (signature !== palette_groups.signature) {
						palette_groups.signature = signature;
						renderGroupsPanel();
					}
					// 每次进入绘制模式时，若调色板面板是折叠的就展开一次
					if (window.Modes && Modes.paint) {
						if (!palette_groups.paint_unfolded) {
							palette_groups.paint_unfolded = true;
							if (Panels.palette && Panels.palette.folded) {
								try { Panels.palette.fold(); } catch (error) { }
							}
						}
					} else {
						palette_groups.paint_unfolded = false;
					}
				}
			}, 600);
			onUnload(() => clearInterval(preview_watch));

			keep(Blockbench.on('change_view_mode', () => allowGrayInPaintTools()));
			keep(Blockbench.on('select_project', () => allowGrayInPaintTools()));
			keep(Blockbench.on('render_frame', () => {
				if (isGrayMode()) applyCssFallback(false);
			}));
			keep(Blockbench.on('change_color', event => {
				if (!hue_picker.active || hue_picker.applying) return;
				if (event && event.secondary) return;
				if (!event || !event.color) return;
				const color = String(event.color).toLowerCase();
				const now = Date.now();
				// 忽略拾色器自己刚产生的颜色（拖动时不要回写饱和度）
				if (hue_picker.applied_log.some(entry => entry.hex === color && now - entry.t < 900)) return;
				syncHueFromColor(event.color);
			}));

			console.log(`[bb-luminance] loaded v${PLUGIN_VERSION}`);
		},

		onunload() {
			if (window.__bb_luminance_cleanup === fullCleanup) {
				fullCleanup();
			}
		}
	});
})();
