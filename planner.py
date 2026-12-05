"""Dry-run curriculum. No external generation or billing."""
VISEMES = ["rest","MBP","FV","TH","SZ","SHCHJ","L","R","AH","EE","IH","OH","OO","EH","UH"]
def curriculum(name, description):
    tasks=[]
    def add(kind,start,end,**extra):
        tasks.append(dict(id=len(tasks)+1,kind=kind,start=start,end=end,status="planned",**extra))
    add("reference",None,"neutral")
    for yaw in [-30,0,30]:
        for pitch in [-20,0,20]:
            if yaw==pitch==0: continue
            pose=f"head_{yaw}_{pitch}"
            add("reference","neutral",pose,yaw=yaw,pitch=pitch)
            add("transition","neutral",pose)
            add("transition",pose,"neutral")
    for shape in VISEMES:
        add("viseme","neutral",shape)
    for action in ["blink","breathe","smile","nod","laugh"]:
        add("loop","neutral","neutral",action=action)
    for a,b in [("sitting","standing"),("standing","sitting"),("standing","left"),("left","standing"),("standing","right"),("right","standing"),("standing","walking"),("walking","standing")]:
        add("body",a,b)
    return dict(name=name,description=description,tasks=tasks,paid_generation=False)
