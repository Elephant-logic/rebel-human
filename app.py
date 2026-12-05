import os
from flask import request
from planner import curriculum
from flask import Flask, jsonify, render_template_string
import boto3
app=Flask(__name__)
@app.post('/plan')
def plan():
    data=request.get_json(silent=True) or {}
    name=str(data.get("name","")).strip()[:100]
    description=str(data.get("description","")).strip()[:4000]
    if not name or not description: return jsonify(error="Name and description required"),400
    return jsonify(curriculum(name,description))
@app.get('/health')
def health():
    return jsonify(ok=True,generation_enabled=False,storage_configured=all(os.getenv(k) for k in ['R2_ACCOUNT_ID','R2_ACCESS_KEY_ID','R2_SECRET_ACCESS_KEY','R2_BUCKET_NAME']),piapi_configured=bool(os.getenv('PIAPI_API_KEY')))
@app.get('/')
def home():
    return render_template_string("""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rebel Human Studio</title><style>body{background:#101820;color:#edf5fa;font:18px system-ui;padding:24px;max-width:800px;margin:auto}section{background:#20303d;padding:20px;border-radius:16px;margin:16px 0}button{padding:12px;border-radius:8px}video{width:100%}</style><h1>Rebel Human Studio</h1><section><h2>Connection status</h2><pre id="status">Checking...</pre><button onclick="check()">Refresh</button></section><section><h2>Auto Build Character — planning mode</h2><input id="name" placeholder="Character name"><textarea id="desc" placeholder="Appearance and personality"></textarea><button onclick="plan()">Create movement plan</button><p id="summary"></p><div id="tasks"></div></section><section><h2>Motion graph lab</h2><p>Import local transition videos with named start and end poses. Playback finds a connected route.</p><input id="a" placeholder="Start pose"><input id="b" placeholder="End pose"><input id="f" type="file" accept="video/*"><button onclick="add()">Add transition</button><p id="edges"></p><input id="target" placeholder="Target pose"><button onclick="go()">Move</button><p id="pose"></p><video id="v" playsinline controls></video></section><script>const $=id=>document.getElementById(id);let edges=[],current='',busy=false;async function check(){try{$('status').textContent=JSON.stringify(await (await fetch('/health')).json(),null,2)}catch(e){$('status').textContent=e.message}}check();async function plan(){try{let r=await fetch('/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:$('name').value,description:$('desc').value})});let d=await r.json();if(!r.ok)throw Error(d.error);$('summary').textContent=d.tasks.length+' planned tasks. No paid generation.';$('tasks').replaceChildren(...d.tasks.map(t=>{let p=document.createElement('p');p.textContent=t.id+'. '+t.kind+': '+(t.start||'new')+' → '+t.end+(t.action?' ('+t.action+')':'');return p}))}catch(e){$('summary').textContent=e.message}}function add(){let a=$('a').value.trim(),b=$('b').value.trim(),f=$('f').files[0];if(!a||!b||!f)return;edges.push({a,b,url:URL.createObjectURL(f)});if(!current)current=a;$('edges').textContent=edges.map(e=>e.a+' → '+e.b).join(' | ');$('pose').textContent=current}async function go(){if(busy)return;let target=$('target').value.trim(),q=[[current,[]]],seen=new Set([current]),path=null;while(q.length){let [p,r]=q.shift();if(p===target){path=r;break}for(let e of edges.filter(e=>e.a===p&&!seen.has(e.b))){seen.add(e.b);q.push([e.b,[...r,e]])}}if(!path){$('pose').textContent='Missing transition from '+current;return}busy=true;try{for(let e of path){let v=$('v');v.src=e.url;await new Promise((resolve,reject)=>{v.onended=resolve;v.onerror=reject;v.play().catch(reject)});current=e.b;$('pose').textContent=current}}catch(e){$('pose').textContent='Playback interrupted; last completed pose: '+current}finally{busy=false}}</script>""")
