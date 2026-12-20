import {test} from 'node:test';
import assert from 'node:assert/strict';
import {cues,landmarks,calibrate,valid,mouth,script,guessedMouth} from '../static/mouth-calibration.mjs';
function frame({width=.16,gap=.008,tip=.5,offset=0}={}) {
 const p=[];
 p[33]={x:.3,y:.36};p[263]={x:.7,y:.36};p[1]={x:tip,y:.45};
 p[13]={x:.5,y:.54+offset};p[14]={x:.5,y:.54+offset+gap};
 p[78]={x:.5-width/2,y:.54};p[308]={x:.5+width/2,y:.54};
 return p;
}
const sample=(mod=1)=>Object.fromEntries(cues.map(([id])=>[id,Array.from({length:9},(_,i)=>landmarks(frame({
  width:{ee:.197,oo:.12,oh:.14}[id]??.16,
  gap:({ah:.082,ee:.021,oh:.045,oo:.027,fv:.006,closed:.002}[id]??.008)*mod,
  offset:(id==='fv' ? -.011 : 0) + (i-4)*.0003
}),1))]));
test('actual tracked geometry drives opening, spreading, rounding, and lower lip lift',()=>{
 const shape=calibrate(sample());
 assert(valid(shape));
 assert(shape.ah.gap>shape.oo.gap);
 assert(shape.ee.width>0 && shape.oo.width<0);
 assert(shape.fv.bottom>shape.rest.bottom);
 assert.equal(shape.closed.gap,0);
});
test('different video measurements produce different mouth motion',()=>{
 const a=calibrate(sample(.85)), b=calibrate(sample(1.20));
 assert(a.ah.gap<b.ah.gap);
 assert(a.oh.bottom>b.oh.bottom);
});
test('camera rotation and aspect ratio do not change normalized measurements',()=>{
 const raw=frame({gap:.075,width:.19});
 const a=landmarks(raw,1), angle=.15;
 const b=landmarks(raw.map(p=>({x:(.5+(p.x-.5)*Math.cos(angle)-(p.y-.5)*Math.sin(angle))*.8,y:.5+(p.x-.5)*Math.sin(angle)+(p.y-.5)*Math.cos(angle)})),1.25);
 for(const key of Object.keys(a))assert(Math.abs(a[key]-b[key])<1e-12);
});
test('invalid clip never overwrites an earlier profile',()=>{
 const wrong=sample();wrong.oo=wrong.oo.slice(0,2);
 assert.throws(()=>calibrate(wrong),/face wasn’t clear/);
 const repeated=Object.fromEntries(cues.map(([id])=>[id,sample().rest]));
 assert.throws(()=>calibrate(repeated),/too similar/);
 assert.equal(landmarks(frame({tip:.72}),1),null);
 assert.equal(valid({rest:{gap:3}}),false);
});
test('a new line uses measured mouth poses and rests when the speech ends',()=>{
 const p=calibrate(sample()),s=script('Bob waved at the blue balloon.');
 for(const id of ['closed','oo','fv','ee','rest'])assert(s.some(x=>x.id===id),id);
 for(const id of ['closed','oo','fv'])assert.deepEqual(guessedMouth(s,s.find(x=>x.id===id).start,p),mouth(id,p));
 assert.deepEqual(guessedMouth(s,100,p),mouth('rest',p));
 assert(s.every((x,i)=>i===0 || x.start>s[i-1].start));
});
