// Face Landmarker screen coordinates are not metric. Use the same width
// convention for X and depth, then remove a rigid frame using upper-face points.
const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const sub = (a,b) => a.map((x,i)=>x-b[i]);
const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const mul = (a,s) => a.map(x=>x*s);
const plus = (a,b) => a.map((x,i)=>x+b[i]);
const length = a => Math.hypot(...a);

export function modelPoint(p,aspect){
 return [(p.x-.5)*aspect,-(p.y-.5),-p.z*aspect];
}
export function upperFaceFrame(points,aspect){
 if(points?.length!==478||!(aspect>0))return null;
 const [left,right,forehead]=[33,263,10].map(i=>modelPoint(points[i],aspect));
 const dx=sub(right,left),span=length(dx);
 if(!Number.isFinite(span)||span<.015)return null;
 const origin=mul(plus(left,right),.5);
 const x=mul(dx,1/span);
 const up=sub(forehead,origin);
 const perpendicular=sub(up,mul(x,dot(up,x)));
 const height=length(perpendicular);
 if(!Number.isFinite(height)||height<span*.12)return null;
 const y=mul(perpendicular,1/height),z=cross(x,y);
 return {origin,axis:[x,y,z],span};
}
function relative(point,frame){return frame.axis.map(a=>dot(sub(point,frame.origin),a)/frame.span);}
function mouthRatio(points,aspect,frame){
 const at=i=>relative(modelPoint(points[i],aspect),frame);
 const gap=at(13)[1]-at(14)[1]; // only separation along the local face-up axis
 const width=Math.max(.025,length(sub(at(308),at(78))));
 return {gap,width};
}
export function prepareExpression(base,points,aspect){
 const frame=upperFaceFrame(points,aspect);
 if(!frame||base.length!==points.length*3)return null;
 const first=modelPoint(points[0],aspect);
 return {frame, neutral:points.map(p=>relative(modelPoint(p,aspect),frame)),
  pivot:frame.origin.map((o,i)=>o-first[i]+base[i]),
  mouth:mouthRatio(points,aspect,frame)};
}
export function trackExpression(attribute,base,reference,points,aspect){
 const frame=upperFaceFrame(points,aspect);
 if(!reference||!frame||attribute.count!==points.length||base.length!==attribute.array.length)return null;
 const arr=attribute.array, ref=reference.frame, scale=frame.span/ref.span;
 if(scale<.25||scale>4)return null;
 for(let i=0;i<attribute.count;i++){
  const k=i*3;
  const local=relative(modelPoint(points[i],aspect),frame);
  const delta=mul(sub(local,reference.neutral[i]),ref.span);
  for(let j=0;j<3;j++){
   const d=delta[0]*ref.axis[0][j]+delta[1]*ref.axis[1][j]+delta[2]*ref.axis[2][j];
   arr[k+j]=arr[k+j]*.55+(base[k+j]+d)*.45;
  }
 }
 attribute.needsUpdate=true;
 const {gap,width}=mouthRatio(points,aspect,frame);
 return {pose:frame.axis, jaw:Math.max(0,Math.min(1,(gap-reference.mouth.gap)/width*2.1))};
}
