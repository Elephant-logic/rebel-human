import assert from 'node:assert/strict';
import {test} from 'node:test';
import {modelPoint,prepareExpression,trackExpression} from '../static/live-mask-expression.mjs';

const p=Array.from({length:478},(_,i)=>[.02*Math.sin(i),.02*Math.cos(i),.02*Math.sin(i*.23)]);
p[33]=[-.14,0,0];p[263]=[.14,0,0];p[10]=[0,.18,-.015];p[152]=[0,-.22,-.012];
p[234]=[-.18,-.06,-.04];p[454]=[.18,-.06,-.04];p[13]=[0,-.105,.06];p[14]=[0,-.106,.06];
p[78]=[-.05,-.105,.045];p[308]=[.05,-.105,.045];
const encode=(ps,a=1)=>ps.map(([x,y,z])=>({x:.5+x/a,y:.5-y,z:-z/a}));
const base=new Float32Array(encode(p).flatMap(v=>modelPoint(v,1)));
const ref=prepareExpression(base,encode(p),1);
function rotate([x,y,z],yaw,pitch,roll){
 const [a,b,c,d,e,f]=[Math.cos(yaw),Math.sin(yaw),Math.cos(pitch),Math.sin(pitch),Math.cos(roll),Math.sin(roll)];
 const x1=a*x+b*z,z1=-b*x+a*z,y2=c*y-d*z1;
 return [e*x1-f*y2,f*x1+e*y2,d*y+c*z1];
}
const nearly=(a,b,tol=1e-6)=>assert.ok(Math.abs(a-b)<tol,`${a} != ${b}`);
function settled(pts,aspect){
 const attr={count:478,array:base.slice()};
 let result;for(let n=0;n<35;n++)result=trackExpression(attr,base,ref,encode(pts,aspect),aspect);
 return {result,arr:attr.array};
}
for(const deg of [-35,-25,15,25,35]){
 test(`yaw ${deg} degrees leaves the face shape and jaw alone`,()=>{
  const y=deg*Math.PI/180, {result,arr}=settled(p.map(v=>rotate(v,y,0,0)),1);
  nearly(result.jaw,0); nearly(result.pose[0][2],-Math.sin(y)); arr.forEach((v,i)=>nearly(v,base[i]));
 });
}
test('combined turn, tilt, translation, framing and magnification do not become expressions',()=>{
 const q=p.map(v=>rotate(v,.44,.23,-.31).map((x,j)=>x*1.22+[.051,-.082,.13][j]));
 const {arr,result}=settled(q,.66);
 nearly(result.jaw,0); arr.forEach((v,i)=>nearly(v,base[i]));
});
test('opening the mouth while turning moves the lower lip and drives the jaw without stretching the forehead',()=>{
 const q=p.map((v,i)=>rotate(i===14?[v[0],v[1]-.04,v[2]]:v,.52,.2,-.18));
 const {arr,result}=settled(q,.81);
 assert.ok(result.jaw>.7);
 nearly(arr[14*3+1],base[14*3+1]-.04);
 nearly(arr[10*3+1],base[10*3+1]);
 nearly(arr[13*3+1],base[13*3+1]);
});
test('invalid frame neither tracks nor rewrites vertices',()=>{
 const attr={count:478,array:base.slice()};
 const result=trackExpression(attr,base,ref,encode(p.map((v,i)=>i===33?p[263]:v)),1);
 assert.equal(result,null); assert.deepEqual(attr.array,base);
});

test('an opening during capture does not prevent the jaw from closing and reopening',()=>{
 const q=p.map((v,i)=>i===14?[v[0],v[1]-.025,v[2]]:v);
 const neutralOpen=prepareExpression(base,encode(q),1);
 const attr={count:478,array:base.slice()};
 const open=trackExpression(attr,base,neutralOpen,encode(q),1);
 const closed=trackExpression(attr,base,neutralOpen,encode(p),1);
 assert.ok(open.jaw>.4);
 nearly(closed.jaw,0);
});
