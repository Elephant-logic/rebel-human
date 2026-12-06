import os,time,threading,logging
from generation import store,bucket,get
log=logging.getLogger(__name__)
def run(app):
    while True:
        try:
            if os.getenv("GENERATION_ENABLED")=="true" and os.getenv("STUDIO_ADMIN_TOKEN"):
                s=store()
                try: lock=get(s,"generation/budget-lock.json")
                except s.exceptions.NoSuchKey: lock=None
                if lock:
                    with app.test_client() as client:
                        response=client.post("/generation/step",json={"job":lock["job"]},headers={"Authorization":"Bearer "+os.environ["STUDIO_ADMIN_TOKEN"]})
                        if response.status_code!=200: log.warning("Generation controller step returned %s",response.status_code)
        except Exception as exc:
            log.warning("Generation controller interrupted: %s",type(exc).__name__)
        time.sleep(30)
def start(app):
    threading.Thread(target=run,args=(app,),daemon=True,name="generation-controller").start()
