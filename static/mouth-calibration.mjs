export const cues = [
  ['rest', 'Relax your face and gently close your lips'],
  ['ah', 'Say and hold AH, as in “father”'],
  ['ee', 'Say and hold EE, as in “see”'],
  ['oh', 'Say and hold OH, as in “go”'],
  ['oo', 'Say and hold OO, as in “moon”'],
  ['fv', 'Say and hold FFF, as in “five”'],
  ['closed', 'Say MMM and keep your lips together']
];
const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));
const median = a => [...a].sort((a,b) => a-b)[Math.floor(a.length / 2)];
const keys = ['gap', 'width', 'top', 'bottom'];
const fallback = {
  rest: {gap:0,width:0,top:0,bottom:0},
  ah: {gap:.25,width:.04,top:.02,bottom:-.20},
  ee: {gap:.08,width:.15,top:.01,bottom:-.045},
  oh: {gap:.16,width:-.15,top:.035,bottom:-.13},
  oo: {gap:.075,width:-.24,top:.025,bottom:-.05},
  fv: {gap:.025,width:-.015,top:0,bottom:.025},
  closed: {gap:0,width:0,top:0,bottom:0}
};
export const rest = fallback.rest;
export function landmarks(points, aspect) {
  if (!points || !Number.isFinite(aspect) || aspect <= 0) return null;
  const [a,b,n,u,l,ml,mr] = [33,263,1,13,14,78,308].map(i => points[i]);
  if ([a,b,n,u,l,ml,mr].some(p => !p || !Number.isFinite(p.x) || !Number.isFinite(p.y))) return null;
  const dx = (b.x-a.x)*aspect, dy = b.y-a.y;
  const scale = Math.hypot(dx,dy);
  if (scale < .09 || Math.abs(dy)/scale > .24) return null;
  if (a.x < .04 || b.x > .96 || u.y < .08 || l.y > .94 ||
      Math.abs((n.x-a.x)*aspect*dx+(n.y-a.y)*dy - scale*scale/2) > scale*scale*.26) return null;
  const y = p => (-(p.x-n.x)*aspect*dy+(p.y-n.y)*dx)/(scale*scale);
  const x = (p,q) => ((p.x-q.x)*aspect*dx+(p.y-q.y)*dy)/(scale*scale);
  const width = x(mr,ml), gap = y(l)-y(u);
  if (width < .18 || width > .8 || gap < -.03 || gap > .6) return null;
  return {gap: Math.max(0,gap), width, top:y(u), bottom:y(l)};
}
export function calibrate(samples) {
  const measured = {};
  for (const [id] of cues) {
    const s = (samples[id] || []).filter(p => p && keys.every(k => Number.isFinite(p[k])));
    if (s.length < 4) throw Error('Your face wasn’t clear for every cue. Face the camera and try again.');
    measured[id] = Object.fromEntries(keys.map(k => [k,median(s.map(p=>p[k]))]));
  }
  const neutral = measured.rest;
  if (measured.ah.gap-neutral.gap < .045 || measured.ee.width-measured.oo.width < .04 ||
      measured.closed.gap > .028 || neutral.gap > .04)
    throw Error('The mouth shapes were too similar. Hold each sound until the next cue.');
  return Object.fromEntries(cues.map(([id]) => {
    const p=measured[id], relative=(n)=>n/neutral.width;
    return [id,{
      gap: id==='closed'||id==='rest' ? 0 : clamp(relative(p.gap),0,.8),
      width:clamp(relative(p.width-neutral.width),-.36,.32),
      top:clamp(relative(neutral.top-p.top),-.24,.24),
      bottom:clamp(relative(neutral.bottom-p.bottom),-.64,.24)
    }];
  }));
}
export function valid(profile) {
  return !!profile && cues.every(([id])=> keys.every(k=>typeof profile[id]?.[k]==='number' &&
    Number.isFinite(profile[id][k]) && Math.abs(profile[id][k])<=1));
}
export function mouth(id, profile) { return profile?.[id] || fallback[id] || fallback.rest; }
export function mix(a,b,t) { return Object.fromEntries(keys.map(k => [k,a[k]+(b[k]-a[k])*t])); }

// Spelling is an estimate, used only for the device-voice preview. Re-anchor it
// at actual word boundaries on engines that report them. This isn't a phoneme timer.
const pairs={ee:'ee',ea:'ee',oo:'oo',ou:'oh',ow:'oh',oa:'oh',oi:'oh',ay:'ee',ai:'ee',au:'oh',ph:'fv'};
const single={a:'ah',e:'ee',i:'ee',o:'oh',u:'oo',w:'oo',f:'fv',v:'fv',m:'closed',b:'closed',p:'closed',y:'ee'};
export function script(text) {
  const steps=[];
  let t=0;
  for (const m of text.matchAll(/[a-z]+|[.!?,;:]|\s+|[^a-z]/gi)) {
    const str=m[0].toLowerCase();
    if (!/^[a-z]/.test(str)) {
      if (/^\s|[.!?,;:]/.test(str)) {
        steps.push({id:'rest',start:t,index:m.index});
        t+=/\s/.test(str)? .028 : .20;
      }
      continue;
    }
    for(let i=0;i<str.length;i++) {
      const pair=pairs[str.slice(i,i+2)];
      if(str[i]==='e' && i===str.length-1 && i>=2 && /[aeiou]/.test(str.slice(0,-2))) continue;
      const id = pair || single[str[i]] || 'ah';
      steps.push({id,start:t,index:m.index+i});
      t+=pair?.115:/[aeiou]/.test(str[i])?.095:/closed|fv/.test(id)?.065:.046;
      if(pair) i++;
    }
  }
  steps.push({id:'rest',start:t,index:text.length});
  return steps;
}
export function guessedMouth(steps, seconds, profile) {
  if(seconds < 0 || !steps.length) return rest;
  let lo=0,hi=steps.length-1;
  while(lo<hi){const mid=(lo+hi+1)>>1;if(steps[mid].start<=seconds)lo=mid;else hi=mid-1;}
  const a=steps[lo], b=steps[lo+1];
  if(!b)return rest;
  const fade=Math.min(.035, (b.start-a.start)*.55);
  const fadeAmount=clamp(1-(b.start-seconds)/fade,0,1);
  return mix(mouth(a.id,profile),mouth(b.id,profile),fadeAmount);
}
