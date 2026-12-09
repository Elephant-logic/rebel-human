from flask import Blueprint,render_template_string
bp3d=Blueprint("studio3d",__name__)
@bp3d.get("/studio3d")
def studio():
    return render_template_string("""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rebel 3D Studio</title><style>body{background:#101820;color:white;font:16px system-ui;max-width:800px;margin:auto;padding:20px}section{background:#20303d;padding:16px;border-radius:12px;margin:12px 0}button,input{margin:6px;padding:10px}video,model-viewer{width:100%;height:320px;background:#111}</style><script type="module" src="https://unpkg.com/@google/model-viewer@4.0.0/dist/model-viewer.min.js"></script><h1>Rebel 3D Studio</h1><a href="/" style="color:white">Existing video studio</a><section><h2>1. Scan your face</h2><p>Keep your head still. Move the phone slowly from left to right. Capture a neutral expression in even lighting.</p><video id="cam" autoplay muted playsinline></video><button id="start">Start camera</button><button id="capture">Capture angle</button><button id="stop">Stop camera</button><p id="motion">Orientation unavailable</p><div id="shots"></div><button id="mask">Build local 3D face</button><p id="maskstatus"></p><div id="maskview" style="height:360px"></div><button id="saveMask" disabled>Export face GLB</button><p>Create a textured facial surface from a neutral camera frame using local facial landmarks. This is a front-face approximation, not full multi-view reconstruction.</p></section><section><h2>2. Generate a 3D model</h2><p>Use Meshy image-to-3D, export GLB, then import below. Automatic provider integration is not yet enabled.</p><a style="color:white" href="https://www.meshy.ai/" target="_blank" rel="noopener">Open Meshy</a></section><section><h2>3. Import and preview GLB</h2><input id="model" type="file" accept=".glb"><model-viewer id="viewer" camera-controls auto-rotate shadow-intensity="1"></model-viewer><p id="info"></p></section><script>
const $=id=>document.getElementById(id);let stream,orientation=null,modelURL;let count=0;
function motion(e){orientation={alpha:e.alpha,beta:e.beta,gamma:e.gamma};$('motion').textContent='Phone orientation: '+[e.alpha,e.beta,e.gamma].map(x=>x==null?'?':Math.round(x)).join(' / ')}
$('start').onclick=async()=>{try{if(typeof DeviceOrientationEvent!=='undefined'){if(typeof DeviceOrientationEvent.requestPermission==='function'){if(await DeviceOrientationEvent.requestPermission()==='granted')window.addEventListener('deviceorientation',motion)}else window.addEventListener('deviceorientation',motion)}if(!stream){stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user'},audio:false});$('cam').srcObject=stream}}catch(e){$('motion').textContent=e.message}};
$('stop').onclick=()=>{if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;$('cam').srcObject=null;window.removeEventListener('deviceorientation',motion)};
$('capture').onclick=()=>{let v=$('cam');if(!stream||!v.videoWidth)return;let c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);let meta=orientation?{...orientation}:null;let n=++count;c.toBlob(b=>{let a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='face-angle-'+n+'.jpg';a.textContent='Save angle '+n+' '+JSON.stringify(meta);a.style.display='block';a.style.color='white';$('shots').append(a)},'image/jpeg',0.95)};
$('model').onchange=()=>{let f=$('model').files[0];if(!f)return;if(modelURL)URL.revokeObjectURL(modelURL);modelURL=URL.createObjectURL(f);$('viewer').src=modelURL;$('info').textContent='Loading '+f.name};
$('viewer').addEventListener('load',()=>{$('info').textContent='Model loaded. Embedded animations: '+($('viewer').availableAnimations||[]).join(', ')});
$('viewer').addEventListener('error',()=>{$('info').textContent='Unable to load GLB'});
</script><script type="module">
import * as THREE from 'https://esm.sh/three@0.170.0';
import {OrbitControls} from 'https://esm.sh/three@0.170.0/examples/jsm/controls/OrbitControls.js';
import {GLTFExporter} from 'https://esm.sh/three@0.170.0/examples/jsm/exporters/GLTFExporter.js';
import {FaceLandmarker,FilesetResolver} from 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/+esm';
let mesh,scene,renderer,detector;
document.getElementById('mask').onclick=async()=>{const status=document.getElementById('maskstatus');try{
const v=document.getElementById('cam');if(!v.videoWidth)throw Error('Start camera first');
status.textContent='Loading local face model…';
if(!detector)detector=await FaceLandmarker.createFromOptions(await FilesetResolver.forVisionTasks('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm'),{baseOptions:{modelAssetPath:'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'},runningMode:'IMAGE',numFaces:1});
const c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);
const p=detector.detect(c).faceLandmarks[0];if(!p)throw Error('No face detected');
const positions=[],uv=[],indices=[],aspect=c.width/c.height;
for(const q of p){positions.push((q.x-.5)*aspect,-(q.y-.5),-q.z*aspect);uv.push(q.x,1-q.y)}
// MediaPipe tessellation connections describe triangles in consecutive triples.
const edges=FaceLandmarker.FACE_LANDMARKS_TESSELATION;
for(let i=0;i+2<edges.length;i+=3){const a=edges[i],b=edges[i+1],d=edges[i+2];if(a.end===b.start&&b.end===d.start&&d.end===a.start)indices.push(a.start,a.end,b.end)}
if(indices.length<300)throw Error('Face topology unavailable');
const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));g.setAttribute('uv',new THREE.Float32BufferAttribute(uv,2));g.setIndex(indices);g.computeVertexNormals();g.center();
const tex=new THREE.CanvasTexture(c);tex.colorSpace=THREE.SRGBColorSpace;
if(!renderer){const host=document.getElementById('maskview');renderer=new THREE.WebGLRenderer({antialias:true});renderer.setSize(host.clientWidth,360);host.append(renderer.domElement);scene=new THREE.Scene();const camera=new THREE.PerspectiveCamera(40,host.clientWidth/360,.01,100);camera.position.z=1.5;const controls=new OrbitControls(camera,renderer.domElement);renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera)})}
if(mesh){scene.remove(mesh);mesh.geometry.dispose();mesh.material.map.dispose();mesh.material.dispose()}
mesh=new THREE.Mesh(g,new THREE.MeshBasicMaterial({map:tex,side:THREE.DoubleSide}));scene.add(mesh);document.getElementById('saveMask').disabled=false;status.textContent='Textured facial surface created. Drag to rotate. Not yet rigged.';
}catch(e){status.textContent=e.message}};
document.getElementById('saveMask').onclick=()=>{if(!mesh)return;new GLTFExporter().parse(mesh,data=>{const url=URL.createObjectURL(new Blob([data],{type:'model/gltf-binary'}));const a=document.createElement('a');a.href=url;a.download='rebel-face.glb';a.click();setTimeout(()=>URL.revokeObjectURL(url),10000)},e=>document.getElementById('maskstatus').textContent=String(e),{binary:true})};
</script>""")
