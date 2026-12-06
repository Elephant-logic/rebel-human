import os,json,hmac,uuid,urllib.request,urllib.error,time
import boto3
import requests
import tempfile, subprocess, pathlib
from vision import inspect_frames
from flask import Blueprint,request,jsonify
from botocore.exceptions import ClientError
bp=Blueprint("generation",__name__)
def store():
    return boto3.client("s3",endpoint_url="https://"+os.environ["R2_ACCOUNT_ID"]+".r2.cloudflarestorage.com",aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],region_name="auto")
def bucket(): return os.environ["R2_BUCKET_NAME"]
def put(s,k,d): s.put_object(Bucket=bucket(),Key=k,Body=json.dumps(d).encode(),ContentType="application/json")
def get(s,k): return json.loads(s.get_object(Bucket=bucket(),Key=k)["Body"].read())
class CreditExhausted(Exception): pass
def api(method,path,payload=None):
    response=requests.request(method,"https://api.piapi.ai/api/v1/task"+path,json=payload,headers={"x-api-key":os.environ["PIAPI_API_KEY"],"Accept":"application/json"},timeout=30,allow_redirects=False)
    if response.status_code==402: raise CreditExhausted()
    if not response.ok:
        import io
        raise urllib.error.HTTPError(response.url,response.status_code,"Provider HTTP error",{},io.BytesIO(response.content))
    d=response.json()
    if not (isinstance(d.get("data"),dict) and d["data"].get("task_id")) and str(d.get("code"))!="200":
        msg=str(d.get("message","")).lower()
        if any(x in msg for x in ("insufficient credit","insufficient balance","not enough credit","insufficient funds")): raise CreditExhausted()
        raise RuntimeError("PiAPI rejected request")
    return d.get("data",d)
@bp.before_request
def auth():
    secret=os.getenv("STUDIO_ADMIN_TOKEN","")
    if not secret or not hmac.compare_digest(request.headers.get("Authorization",""),"Bearer "+secret): return jsonify(error="Admin token required"),401
@bp.post("/generation/start")
def start():
    if os.getenv("GENERATION_ENABLED")!="true": return jsonify(error="Generation disabled"),403
    f=request.files.get("photo")
    if not f: return jsonify(error="Reference photo required"),400
    raw=f.read(10000001)
    if len(raw)>10000000 or not (raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG\r\n\x1a\n")): return jsonify(error="JPEG or PNG under 10 MB required"),400
    s=store(); job=uuid.uuid4().hex
    # One lifetime batch reservation, conditional write prevents concurrent spending.
    try: s.put_object(Bucket=bucket(),Key="generation/budget-lock.json",Body=json.dumps({"job":job,"reserved_usd":1.8}).encode(),IfNoneMatch="*")
    except ClientError:
        try:
            existing=get(s,"generation/budget-lock.json")
            return jsonify(get(s,"generation/"+existing["job"]+"/state.json"))
        except Exception:
            return jsonify(error="Existing reservation or storage unavailable; no new submission"),409
    key="generation/"+job+"/reference"
    s.put_object(Bucket=bucket(),Key=key,Body=raw,ContentType="image/jpeg" if raw.startswith(b"\xff") else "image/png")
    actions=["blink naturally","turn head gently left and return to neutral","turn head gently right and return to neutral","smile and return to neutral","nod gently and return to neutral","breathe naturally with subtle idle movement"]
    d={"job":job,"reference":key,"tasks":[{"action":a,"status":"queued"} for a in actions]}
    put(s,"generation/"+job+"/state.json",d)
    return jsonify(d)
@bp.post("/generation/step")
def step():
    s=store(); job=str((request.get_json(silent=True) or {}).get("job",""))
    if len(job)!=32 or any(c not in "0123456789abcdef" for c in job): return jsonify(error="Invalid job"),400
    k="generation/"+job+"/state.json"; d=get(s,k)
    
    for i,t in enumerate(d["tasks"]):
        if t["status"]=="completed" or t["status"]=="failed": continue
        if t["status"] in ("submitting","uncertain") and not t.get("task_id"): continue
        if t["status"]=="queued":
            if any(x.get("diagnostic_test") for x in d["tasks"]): continue
            if os.getenv("GENERATION_ENABLED")!="true" or d.get("submission_hold") or d.get("credit_retry_after",0)>time.time(): continue
            try: s.put_object(Bucket=bucket(),Key=k+".claim."+str(i),Body=b"reserved",IfNoneMatch="*")
            except ClientError: continue
            t["status"]="submitting";t["diagnostic_test"]=True;put(s,k,d)
            url=s.generate_presigned_url("get_object",Params={"Bucket":bucket(),"Key":d["reference"]},ExpiresIn=3600)
            try:
                result=api("POST","",{"model":"kling","task_type":"video_generation","input":{"version":"3.0","mode":"std","duration":3,"enable_audio":False,"image_url":url,"image_tail_url":url,"prompt":"Fixed camera, preserve identity and lighting. "+t["action"]},"config":{"service_mode":"public"}})
                t.update(status="pending",task_id=result["task_id"],provider_status=result.get("status"))
                put(s,k,d)
            except CreditExhausted:
                t["status"]="queued"
                d["pause_reason"]="PiAPI insufficient credit"
                d["credit_retry_after"]=time.time()+900
                put(s,k,d)
                s.delete_object(Bucket=bucket(),Key=k+".claim."+str(i))
                return jsonify(d)
            except urllib.error.HTTPError as e:
                t["status"]="uncertain"
                t["error"]="PiAPI HTTP "+str(e.code)
                import re
                detail=e.read(2048).decode("utf-8","replace")
                detail=re.sub(r'https?://[^\s"<>]+','[URL redacted]',detail)
                for secret in [os.getenv("PIAPI_API_KEY",""),os.getenv("R2_SECRET_ACCESS_KEY","")]:
                    if secret: detail=detail.replace(secret,"[redacted]")
                t["provider_detail"]=detail[:500]
                if e.code==403 and "1010" in detail:
                    t["error"]="PiAPI gateway denied HTTP client (Cloudflare 1010); contact PiAPI support"
                d["pause_reason"]="Provider submission error; review before continuing"
                d["submission_hold"]=True
            except Exception as e:
                t["status"]="uncertain";t["error"]="Submission uncertain: "+type(e).__name__
                d["submission_hold"]=True
            if t["status"]=="pending":
                d.pop("pause_reason",None)
                d.pop("credit_retry_after",None)
            put(s,k,d);break
        try:
            result=api("GET","/"+t["task_id"])
        except Exception:
            t["poll_errors"]=t.get("poll_errors",0)+1
            t["error"]="Polling interrupted; will retry saved task ID"
            put(s,k,d)
            continue
        t["provider_status"]=result.get("status")
        t.pop("provider_detail",None)
        t.pop("error",None)
        put(s,k,d)
        if str(result.get("status","")).lower() in ("completed","finished","succeeded","success"):
            output=result.get("output") or {}
            url=output.get("video")
            if isinstance(url,dict): url=url.get("url")
            if not isinstance(url,str):
                t["error"]="Provider finished but video URL missing; output keys: "+str(list(output.keys()))
                put(s,k,d);continue
            if not url.startswith("https://"): raise RuntimeError("Invalid output URL")
            try:
                with requests.get(url,timeout=(10,25),stream=True) as response:
                    response.raise_for_status()
                    buf=bytearray()
                    for chunk in response.iter_content(65536):
                        buf.extend(chunk)
                        if len(buf)>50000000: raise ValueError("Video too large")
                    raw=bytes(buf)
            except Exception as exc:
                t["error"]="Video download failed: "+type(exc).__name__
                if getattr(exc,"response",None) is not None: t["download_http_status"]=exc.response.status_code
                put(s,k,d);continue
            if len(raw)>50000000: raise RuntimeError("Video too large")
            key="generation/"+job+"/"+str(i)+".mp4"
            s.put_object(Bucket=bucket(),Key=key,Body=raw,ContentType="video/mp4")
            t.update(status="completed",asset=key,review={"decision":"unreviewed"})
            if os.getenv("VISION_REVIEW_ENABLED")=="true":
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        p=pathlib.Path(tmp)
                        (p/"clip.mp4").write_bytes(raw)
                        ref=s.get_object(Bucket=bucket(),Key=d["reference"])["Body"].read()
                        (p/"reference").write_bytes(ref)
                        import imageio_ffmpeg
                        ff=imageio_ffmpeg.get_ffmpeg_exe()
                        subprocess.run([ff,"-y","-i",str(p/"reference"),"-vf","scale=640:-2","-frames:v","1",str(p/"ref.jpg")],check=True,capture_output=True,timeout=20)
                        subprocess.run([ff,"-i",str(p/"clip.mp4"),"-vf","fps=2,scale=640:-2","-frames:v","8",str(p/"frame%02d.jpg")],check=True,capture_output=True,timeout=30)
                        frames=[x.read_bytes() for x in sorted(p.glob("frame*.jpg"))]
                        if not frames: raise ValueError("No frames")
                        t["review"]=inspect_frames((p/"ref.jpg").read_bytes(),frames,t["action"])
                except Exception:
                    t["review"]={"decision":"unreviewed","reason":"Frame extraction or vision request failed"}
            t["library_eligible"]=t["review"]["decision"]=="accept"
        elif str(result.get("status","")).lower() in ("failed","error"): t["status"]="failed"
        put(s,k,d);break
    else:
        # Recovery is opt-in until actual provider pricing is verified.
        if False: # Recovery disabled during diagnostic test
            for i,t in enumerate(d["tasks"][:6]):
                if t["status"]=="failed" or t.get("review",{}).get("decision")=="reject":
                    if any(x.get("retry_of")==i for x in d["tasks"]): continue
                    try: s.put_object(Bucket=bucket(),Key=k+".recovery."+str(i),Body=b"reserved",IfNoneMatch="*")
                    except ClientError: continue
                    d["tasks"].append({"action":t["action"],"status":"queued","retry_of":i})
                    put(s,k,d);break
    return jsonify(d)

@bp.post("/generation/status")
def status():
    job=str((request.get_json(silent=True) or {}).get("job",""))
    if len(job)!=32 or any(c not in "0123456789abcdef" for c in job): return jsonify(error="Invalid job"),400
    return jsonify(get(store(),"generation/"+job+"/state.json"))

@bp.post("/generation/recover")
def recover():
    data=request.get_json(silent=True) or {}
    job=str(data.get("job",""))
    if len(job)!=32 or any(c not in "0123456789abcdef" for c in job): return jsonify(error="Invalid job"),400
    s=store(); k="generation/"+job+"/state.json"; d=get(s,k)
    mapping=data.get("tasks",{})
    for idx,tid in mapping.items():
        i=int(idx); tid=str(uuid.UUID(tid))
        if i<0 or i>=len(d["tasks"]): return jsonify(error="Invalid index"),400
        result=api("GET","/"+tid)
        if result.get("task_id")!=tid or d["tasks"][i]["action"] not in result.get("input",{}).get("prompt",""): return jsonify(error="Task does not match movement"),400
        if any(t.get("task_id")==tid for j,t in enumerate(d["tasks"]) if j!=i): return jsonify(error="Duplicate task ID"),400
        d["tasks"][i].update(task_id=tid,status="pending")
    d["submission_hold"]=True
    put(s,k,d)
    return jsonify(d)

@bp.post("/generation/current")
def current():
    s=store()
    try:
        lock=get(s,"generation/budget-lock.json")
        return jsonify(get(s,"generation/"+lock["job"]+"/state.json"))
    except ClientError:
        return jsonify(error="No accessible existing job"),404

@bp.post("/generation/diagnostic")
def diagnostic():
    try:
        api("GET","/00000000-0000-0000-0000-000000000000")
        return jsonify(result="Provider reachable")
    except urllib.error.HTTPError as e:
        detail=e.read(1024).decode("utf-8","replace")
        return jsonify(http_status=e.code,cloudflare_1010="1010" in detail,paid_submission=False)
    except Exception as e:
        return jsonify(result=type(e).__name__,paid_submission=False)

@bp.post("/generation/test-existing")
def test_existing():
    s=store()
    lock=get(s,"generation/budget-lock.json")
    k="generation/"+lock["job"]+"/state.json"
    d=get(s,k)
    if any(t.get("diagnostic_test") or t.get("task_id") for t in d["tasks"]):
        return jsonify(error="Existing test or provider task must be reconciled first"),409
    candidates=[t for t in d["tasks"] if t.get("provider_detail","").strip()=="error code: 1010"]
    if not candidates: return jsonify(error="No explicitly gateway-rejected task available"),409
    i=d["tasks"].index(candidates[0])
    try: s.put_object(Bucket=bucket(),Key=k+".gateway-test",Body=b"reserved",IfNoneMatch="*")
    except ClientError: return jsonify(error="Test already reserved"),409
    t=d["tasks"][i]
    t.update(status="queued")
    t.pop("error",None)
    d.pop("submission_hold",None)
    d.pop("pause_reason",None)
    put(s,k,d)
    s.delete_object(Bucket=bucket(),Key=k+".claim."+str(i))
    return jsonify(d)
