"""Offline, original procedural 3D story animation. No models or AI services.

The renderer projects shaded mesh polygons with a perspective camera onto a Pillow
canvas, then streams frames into FFmpeg. All environments and actors are geometry.
"""
from __future__ import annotations
import io
import math
import random
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from shorts import (AUDIO_EXTS, captions, duration_of, find_renderer,
                    run, synthesize, validate_asset, write_captions)

LOCATIONS = ("town", "desert", "forest", "room")
ACTIONS = ("talk", "walk", "react", "stand")
SHOTS = ("medium", "wide", "close", "overhead")
OUTFITS = ((43, 119, 143), (177, 99, 56))
FPS = 24

def pillow():
    try:
        from PIL import Image, ImageDraw
        return Image, ImageDraw
    except ImportError:
        raise RuntimeError("Animation requires Pillow. Run setup.sh or install requirements.txt.") from None

def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,s): return tuple(x*s for x in a)
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def unit(a): return mul(a,1/max(1e-8,math.sqrt(dot(a,a))))
def rot(v,angle):
    c,s=math.cos(angle),math.sin(angle)
    return (c*v[0]+s*v[2],v[1],-s*v[0]+c*v[2])

def validate_scenes(scenes):
    if not isinstance(scenes,list) or not 1<=len(scenes)<=20:
        raise ValueError("Add between 1 and 20 scenes.")
    result=[]
    for row in scenes:
        if not isinstance(row,dict): raise ValueError("Invalid scene.")
        text=row.get("text","")
        if not isinstance(text,str) or not text.strip(): raise ValueError("Every scene needs narration text.")
        location,action,shot=row.get("location","town"),row.get("action","talk"),row.get("shot","medium")
        if location not in LOCATIONS or action not in ACTIONS or shot not in SHOTS:
            raise ValueError("Choose a valid location, action and camera shot.")
        try:
            seconds=float(row.get("seconds",5))
            cast=int(row.get("cast",2))
        except (ValueError,TypeError,OverflowError):
            raise ValueError("Invalid scene duration or cast.") from None
        if not math.isfinite(seconds) or not 1<=seconds<=60 or cast not in (1,2):
            raise ValueError("Scene duration must be 1–60 seconds; choose one or two actors.")
        result.append(dict(text=text.strip(),location=location,action=action,shot=shot,seconds=seconds,cast=cast))
    if sum(r["seconds"] for r in result)>180 or sum(len(r["text"].split()) for r in result)>900:
        raise ValueError("Limit the story to 180 seconds and 900 words.")
    return result

def schedule(scenes, duration=None):
    total=sum(s["seconds"] for s in scenes)
    duration=total if duration is None else float(duration)
    if not math.isfinite(duration) or not 1<=duration<=180:
        raise ValueError("The animation must be 1–180 seconds.")
    timeline=[]
    elapsed=0
    for s in scenes:
        length=duration*s["seconds"]/total
        timeline.append((elapsed,elapsed+length,s))
        elapsed+=length
    return timeline

class Mesh:
    def __init__(self): self.faces=[]
    def poly(self,points,color): self.faces.append((tuple(points),color))
    def box(self,center,size,color,yaw=0,pitch=0):
        hx,hy,hz=(n/2 for n in size)
        v=[(-hx,-hy,-hz),(hx,-hy,-hz),(hx,hy,-hz),(-hx,hy,-hz),
           (-hx,-hy,hz),(hx,-hy,hz),(hx,hy,hz),(-hx,hy,hz)]
        c,s=math.cos(pitch),math.sin(pitch)
        v=[add(center,rot((x,y*c-z*s,y*s+z*c),yaw)) for x,y,z in v]
        for idx in ((0,3,2,1),(4,5,6,7),(0,4,7,3),(1,2,6,5),(3,7,6,2),(0,1,5,4)):
            self.poly([v[i] for i in idx],color)
    def roof(self,x,y,z,w,d,h,color):
        v=[(x-w/2,y,z-d/2),(x+w/2,y,z-d/2),(x-w/2,y,z+d/2),(x+w/2,y,z+d/2),
           (x,y+h,z-d/2),(x,y+h,z+d/2)]
        for face in ((0,4,1),(2,3,5),(0,2,5,4),(1,4,5,3),(0,1,3,2)):
            self.poly([v[i] for i in face],color)
    def pyramid(self,x,y,z,r,h,color):
        v=[(x-r,y,z-r),(x+r,y,z-r),(x+r,y,z+r),(x-r,y,z+r),(x,y+h,z)]
        for i in range(4): self.poly((v[i],v[(i+1)%4],v[4]),color)

def character(mesh,x,z,yaw,shirt,skin,action,t,actor):
    # Block-built figures with original proportions, soft colours and expressions.
    phase=t*5.5+actor*1.8
    bob=0.05*abs(math.sin(phase)) if action=="walk" else .023*math.sin(phase*.5)
    def at(p): return add((x,bob,z),rot(p,yaw))
    def box(p,size,color,pitch=0): mesh.box(at(p),size,color,yaw,pitch)
    pants=(47,55,64) if actor==0 else (77,61,54)
    hair=(45,36,28) if actor==0 else (77,52,36)
    for side in (-1,1):
        swing=side*.55*math.sin(phase) if action=="walk" else 0
        box((side*.19,.43,.12*math.sin(swing)),(.32,.72,.34),pants,swing)
        box((side*.19,.105,.09+.23*math.sin(swing)),(.36,.18,.50),(232,225,206),swing)
    box((0,1.13,0),(.80,.72,.42),shirt)
    box((0,.80,0),(.82,.12,.44),tuple(max(0,int(c*.68)) for c in shirt))
    box((0,1.53,0),(.24,.15,.23),skin)
    box((0,1.91,0),(.64,.60,.58),skin)
    box((0,2.23,-.035),(.69,.14,.63),hair)
    box((0,2.08,-.25),(.68,.26,.12),hair)
    for side in (-1,1):
        box((side*.34,1.91,.0),(.09,.15,.16),skin)
        box((side*.14,1.99,.296),(.078,.092,.014),(43,34,35))
        box((side*.14,2.095,.299),(.14,.027,.015),hair)
        # Eyebrow and tiny eye glint.
        box((side*.14+.014,2.01,.306),(.022,.025,.011),(242,235,213))
    box((0,1.91,.313),(.085,.075,.065),tuple(max(0,int(c*.91)) for c in skin))
    mouth=.058 if action=="talk" and actor==0 and math.sin(t*13)>0 else .025
    if action=="react" and actor==0: mouth=.085
    box((0,1.785,.302),(.16,mouth,.018),(89,49,46))
    for side in (-1,1):
        if action=="walk": angle=side*.55*math.sin(phase)
        elif action=="talk" and actor==0: angle=(-.7+.31*math.sin(t*4.2)) if side==1 else .12
        elif action=="react" and actor==0: angle=-1.1+.10*math.sin(t*4)
        else: angle=.06*math.sin(phase)
        # Forearm and sleeve share a shoulder pivot.
        cy=1.43-.215*math.cos(angle); cz=-.215*math.sin(angle)
        box((side*.53,cy,cz),(.23,.43,.27),shirt,angle)
        cy=1.43-.56*math.cos(angle); cz=-.56*math.sin(angle)
        box((side*.53,cy,cz),(.225,.28,.25),skin,angle)

SKIES={"town":((110,173,208),(224,230,208)), "desert":((151,190,210),(246,210,153)),
       "forest":((107,164,157),(214,229,191)), "room":((177,157,136),(230,207,172))}
GROUND={"town":(160,159,147),"desert":(197,163,107),"forest":(105,137,91),"room":(148,120,91)}

@lru_cache(maxsize=4)
def environment(location):
    mesh=Mesh()
    if location=="town":
        for i in range(9):
            x=(i-4)*2.1; z=-10.5-(i%2)*1.1; h=3.5+(i%3)*.65
            mesh.box((x,h/2,z),(2,h,2),(169,184,183))
            mesh.roof(x,h,z,2.1,2.15,.65,(123,138,137))
        for i,x in enumerate((-6,-2.8,2.8,6)):
            z=-4.5-(i%2)*1.3; color=[(218,186,151),(169,193,188),(195,211,202),(220,178,160)][i]
            mesh.box((x,1.5,z),(2.65,3,2.35),color)
            mesh.roof(x,3,z,2.9,2.6,1.05,(123,71,61))
            front=z+1.185
            mesh.box((x,.65,front),(.63,1.30,.07),(106,84,66))
            mesh.box((x,.52,front+.045),(.06,.06,.045),(236,198,108))
            mesh.box((x,1.40,front+.06),(.83,.10,.12),(166,137,109))
            for dx in (-.72,.72):
                mesh.box((x+dx,2.13,front),(.63,.75,.07),(75,115,136))
                mesh.box((x+dx,2.13,front+.045),(.055,.72,.025),(232,225,205))
                mesh.box((x+dx,2.13,front+.045),(.60,.05,.025),(232,225,205))
                mesh.box((x+dx,1.70,front+.08),(.75,.12,.19),(165,128,90))
                for q in (-.18,0,.18):
                    mesh.box((x+dx+q,1.82,front+.10),(.16,.15,.12),(87,130,79))
        for x in (-3.8,3.8):
            mesh.box((x,1.15,-.9),(.12,2.3,.12),(68,82,79))
            mesh.box((x,2.4,-.9),(.36,.38,.36),(245,207,127))
            mesh.roof(x,2.59,-.9,.43,.43,.20,(76,86,78))
    elif location=="desert":
        for i,x in enumerate((-7,-3.4,3.7,7)):
            z=-5-i%2*1.5
            mesh.box((x,1.35,z),(3.0,2.7,2.4),(212,178,120))
            mesh.box((x,2.8,z),(3.15,.20,2.55),(231,197,139))
            mesh.box((x,.76,z+1.22),(.85,1.52,.06),(129,94,64))
            for dx in (-.9,.9): mesh.box((x+dx,1.96,z+1.22),(.38,.48,.07),(142,109,74))
        for x,z in ((-4,-1),(4,-2),(-7,-4),(3,-7)):
            mesh.box((x,1.3,z),(.23,2.6,.23),(119,83,53))
            for n in range(6):
                a=n*math.pi/3
                mesh.box((x+.52*math.cos(a),2.65,z+.52*math.sin(a)),(1.22,.16,.47),(66,124,86),-a)
    elif location=="forest":
        rng=random.Random(55)
        for i in range(25):
            x=rng.uniform(-10,10); z=rng.uniform(-11,-2.1)
            if abs(x)<1.9 and z>-4: continue
            h=rng.uniform(2.0,3.9)
            mesh.box((x,h*.24,z),(.28,h*.48,.28),(103,79,53))
            for j in range(3): mesh.pyramid(x,h*(.3+j*.19),z,h*(.34-j*.055),h*.50,(54+j*12,106+j*10,76+j*7))
        for x,z in ((-3.5,0),(3.5,-.4),(-2.8,-3),(3.5,-4)):
            mesh.box((x,.23,z),(.62,.46,.58),(125,135,117),.5)
    else:
        mesh.box((0,2.3,-4.2),(14,4.6,.32),(205,178,148))
        mesh.box((-5.6,2.3,-.5),(.25,4.6,7.3),(189,162,132))
        for x in (-3,3):
            mesh.box((x,2.45,-4),(1.8,1.65,.08),(75,115,131))
            mesh.box((x,2.45,-3.94),(.075,1.65,.04),(233,214,185))
            mesh.box((x,2.45,-3.94),(1.8,.075,.04),(233,214,185))
            mesh.box((x,1.56,-3.9),(2,.14,.22),(143,100,70))
        for x in (-.8,.8):
            mesh.box((x,.35,-2.8),(.12,.7,.12),(107,72,51))
        mesh.box((0,.80,-2.8),(2.0,.18,.9),(140,91,58))
    return mesh

class Camera:
    def __init__(self,pos,target,w,h):
        self.pos=pos; self.f=unit(sub(target,pos)); self.r=unit(cross(self.f,(0,1,0))); self.u=cross(self.r,self.f)
        self.w=w;self.h=h;self.focal=h*.91
    def space(self,p):
        v=sub(p,self.pos);return (dot(v,self.r),dot(v,self.u),dot(v,self.f))
    def project(self,p): return (self.w*.5+self.focal*p[0]/p[2],self.h*.5-self.focal*p[1]/p[2])
    def clip(self,points):
        out=[]; prev=points[-1]; near=.15
        for cur in points:
            if (prev[2]>=near)!=(cur[2]>=near):
                t=(near-prev[2])/(cur[2]-prev[2])
                out.append(add(prev,mul(sub(cur,prev),t)))
            if cur[2]>=near: out.append(cur)
            prev=cur
        return out

def shade(points,color):
    normal=unit(cross(sub(points[1],points[0]),sub(points[2],points[0])))
    k=.68+.32*max(0,dot(normal,unit((-0.45,0.85,0.5))))
    return tuple(min(255,int(n*k)) for n in color)

def render_frame(scene,t=0,width=540):
    Image,ImageDraw=pillow()
    height=width*16//9
    location=scene["location"]; shot=scene["shot"]; action=scene["action"]
    sky=SKIES[location]; im=Image.new("RGB",(width,height)); d=ImageDraw.Draw(im)
    for y in range(height):
        a=min(1,y/(height*.68)); d.line((0,y,width,y),fill=tuple(int(c+(b-c)*a) for c,b in zip(sky[0],sky[1])))
    distance,y,target_y={"wide":(9.6,3.9,1.3),"medium":(6.8,2.6,1.31),"close":(4.3,2.05,1.55),"overhead":(7.8,6.1,1.1)}[shot]
    if scene["cast"]==1: distance*=.87
    approach=min(t,10)*.035
    angle=.16*math.sin(t*.38)+.10
    pos=((distance-approach)*math.sin(angle),y,(distance-approach)*math.cos(angle))
    cam=Camera(pos,(0,target_y,0),width,height)
    if location != "room":
        # Soft geometric cloud clusters, entirely drawn from deterministic polygons.
        for cx,cy,r in ((.13,.1,.072),(.67,.08,.08),(.87,.19,.044)):
            cx=cx*width-width*.025*math.sin(t*.2);cy=cy*height;r*=width
            for dx,dy,scale in ((-.9,.16,.55),(-.35,-.15,.74),(.35,-.27,1),(.97,.14,.58)):
                x=cx+r*dx;y=cy+r*dy;k=r*scale
                d.polygon([(x+k*math.cos(i*math.tau/10),y+k*.52*math.sin(i*math.tau/10)) for i in range(10)],
                          fill=(233,239,232))
    ground=GROUND[location]
    # Ground extends through the horizon; projected tiles add perspective.
    horizon=cam.project(cam.space((0,0,-10000)))[1]
    d.rectangle((0,max(0,int(horizon)),width,height),fill=ground)
    step=1.25 if location=="town" else 1.7
    for iz in range(-9,12):
        for ix in range(-10,10):
            x=ix*step; z=iz*step
            poly=cam.clip([cam.space(p) for p in ((x,0,z),(x+step,0,z),(x+step,0,z+step),(x,0,z+step))])
            if len(poly)<3:continue
            pts=[cam.project(p) for p in poly]
            tint=((ix*17+iz*37)%11)-5
            color=tuple(max(0,min(255,c+tint)) for c in ground)
            d.polygon(pts,fill=color)
            if location in ("town","room"): d.line(pts+[pts[0]],fill=tuple(int(c*.86) for c in ground),width=1)
    mesh=Mesh();mesh.faces.extend(environment(location).faces)
    actors=[(-.65 if scene["cast"]==2 else 0,0,.27 if scene["cast"]==2 else -.05,OUTFITS[0],(211,160,116))]
    if scene["cast"]==2: actors.append((.79,-.25,-.35,OUTFITS[1],(175,122,85)))
    for i,(x,z,yaw,shirt,skin) in enumerate(actors):
        if action=="walk": z+=.38*math.sin(t*.8); x+=.21*math.sin(t*.9+i)
        shadow=tuple(int(c*.70) for c in ground)
        points=[cam.space((x+.58*math.cos(a*math.tau/20)+.18,0,z+.34*math.sin(a*math.tau/20)-.16)) for a in range(20)]
        clipped=cam.clip(points)
        if len(clipped)>2: d.polygon([cam.project(p) for p in clipped],fill=shadow)
        character(mesh,x,z,yaw,shirt,skin,action,t,i)
    faces=[]
    for points,color in mesh.faces:
        normal=cross(sub(points[1],points[0]),sub(points[2],points[0]))
        # Draw both sides for roofs and other simple meshes; depth ordering and face lighting.
        if dot(normal,sub(cam.pos,points[0])) < -1e-6: continue
        coords=[cam.space(p) for p in points]
        clipped=cam.clip(coords)
        if len(clipped)<3:continue
        faces.append((sum(p[2] for p in clipped)/len(clipped),[cam.project(p) for p in clipped],shade(points,color)))
    for _,pts,color in sorted(faces,key=lambda x:x[0],reverse=True): d.polygon(pts,fill=color)
    return im

def preview(scene, renderer="fast"):
    scene=validate_scenes([scene])[0]
    if renderer=="studio":
        from studio3d import studio_preview
        return studio_preview(scene)
    if renderer!="fast":raise ValueError("Choose Fast or Studio renderer.")
    image=render_frame(scene,.7,360)
    out=io.BytesIO();image.save(out,format="PNG");return out.getvalue()

def render_animation(scenes, output, narration=None, tts=False, bed=None, volume=.14,
                     muffle=True, words=2, resolution=720, voice="", renderer="fast"):
    scenes=validate_scenes(scenes)
    if renderer not in ("fast","studio"):raise ValueError("Choose Fast or Studio renderer.")
    if resolution not in (720,1080) or not 1<=int(words)<=12:
        raise ValueError("Choose a supported resolution and caption size.")
    volume=float(volume)
    if not math.isfinite(volume) or not 0<=volume<=.6: raise ValueError("Background volume must be between 0 and 60%.")
    narration=validate_asset(narration,AUDIO_EXTS,"narration")
    bed=validate_asset(bed,AUDIO_EXTS,"background audio")
    if tts and narration: raise ValueError("Choose narration or text-to-speech, not both.")
    output=Path(output).resolve();output.parent.mkdir(parents=True,exist_ok=True)
    ffmpeg,cf=find_renderer();width=540;height=960
    pillow()
    with tempfile.TemporaryDirectory(prefix="openshorts-animation-") as folder:
        tmp=Path(folder)
        if tts: narration=synthesize("\n".join(s["text"] for s in scenes),tmp/"voice.wav",voice=voice)
        duration=duration_of(narration,ffmpeg) if narration else None
        timeline=schedule(scenes,duration);duration=timeline[-1][1]
        rows=[]
        for a,b,scene in timeline:
            # Subsecond shots also receive captions without changing their timing.
            local=captions(scene["text"],max(1,b-a),int(words))
            rows.extend((a+x*(b-a)/max(1,b-a),a+y*(b-a)/max(1,b-a),text) for x,y,text in local)
        write_captions(rows,tmp/"captions.ass",tmp/"captions.srt",resolution,resolution*16//9)
        if renderer=="studio":
            from studio3d import render_studio
            render_studio(timeline,tmp,ffmpeg,width=width,fps=12)
        else:
            command=[ffmpeg,"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pixel_format","rgb24",
                     "-video_size",f"{width}x{height}","-framerate",str(FPS),"-i","pipe:0",
                     "-an","-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p",str(tmp/"base.mp4")]
            with open(tmp/"encoder.log","w+b") as errors:
                process=subprocess.Popen(command,stdin=subprocess.PIPE,stderr=errors)
                try:
                    current=0
                    for frame in range(math.ceil(duration*FPS)):
                        t=frame/FPS
                        while current<len(timeline)-1 and t>=timeline[current][1]:current+=1
                        a,_,scene=timeline[current]
                        process.stdin.write(render_frame(scene,t-a,width).tobytes())
                    process.stdin.close()
                    if process.wait(timeout=60): raise RuntimeError("FFmpeg could not encode the animation.")
                except BaseException:
                    if process.poll() is None:process.kill()
                    process.wait()
                    raise
        args=[ffmpeg,"-hide_banner","-loglevel","error","-y","-nostdin","-i",str(tmp/"base.mp4")]
        if narration:args+=["-i",str(narration)]
        if bed:args+=["-stream_loop","-1","-i",str(bed)]
        filters=[f"[0:v]scale={resolution}:{resolution*16//9}:flags=lanczos,setsar=1,fps={FPS},{cf}=filename=captions.ass[v]"]
        if bed:
            bi=2 if narration else 1
            filters.append(f"[{bi}:a]volume={volume}"+(",lowpass=f=1600" if muffle else "")+"[bed]")
            if narration:filters.append("[1:a][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        args+=["-filter_complex",";".join(filters),"-map","[v]"]
        if narration and bed:args+=["-map","[a]"]
        elif narration:args+=["-map","1:a:0"]
        elif bed:args+=["-map","[bed]"]
        else:args+=["-an"]
        args+=["-t",f"{duration:.3f}","-c:v","libx264","-preset","fast","-crf","20","-pix_fmt","yuv420p",
               "-c:a","aac","-b:a","160k","-movflags","+faststart",str(tmp/"final.mp4")]
        run(args,cwd=tmp,timeout=600)
        import shutil
        shutil.copyfile(tmp/"final.mp4",output);shutil.copyfile(tmp/"captions.srt",output.with_suffix(".srt"))
    return {"duration":round(duration,2),"video":str(output),"captions":str(output.with_suffix(".srt"))}
