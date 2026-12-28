"""Executed by Blender's own Python. All meshes, materials and motion are generated here."""
import json
import math
import sys
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from animation import environment, GROUND, SKIES, OUTFITS, Mesh

MATERIALS={}
def material(rgb):
    key=tuple(rgb)
    if key in MATERIALS:return MATERIALS[key]
    def linear(c):
        c=c/255
        return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
    m=bpy.data.materials.new("Color "+"-".join(map(str,key)))
    m.diffuse_color=tuple(min(1,.022+linear(x)*1.18) for x in key)+(1,)
    # Workbench uses diffuse_color directly; no shader nodes are needed.
    MATERIALS[key]=m
    return m

def bevel(obj,width=.035):
    mod=obj.modifiers.new("Soft edges","BEVEL")
    mod.width=width;mod.segments=3
    mod.limit_method="ANGLE"
    normal=obj.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    normal.keep_sharp=True

def box(name,loc,size,color,parent=None,rounding=.035):
    x,y,z=(n/2 for n in size)
    verts=[(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    faces=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(verts,[],faces);mesh.update()
    obj=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(obj)
    obj.parent=parent;obj.location=loc;mesh.materials.append(material(color))
    if rounding:bevel(obj,min(rounding,min(size)*.22))
    return obj

def pivot(name,loc,parent=None):
    obj=bpy.data.objects.new(name,None);bpy.context.collection.objects.link(obj)
    obj.parent=parent;obj.location=loc
    return obj

def mesh_object(source,name,rounding):
    # Transform from the lightweight engine's Y-up to Blender Z-up coordinates.
    verts=[];lookup={};faces=[];colors=[]
    for points,color in source.faces:
        face=[]
        for x,y,z in points:
            p=(round(x,5),round(-z,5),round(y,5))
            if p not in lookup:lookup[p]=len(verts);verts.append(p)
            face.append(lookup[p])
        faces.append(face);colors.append(tuple(color))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces);mesh.update()
    obj=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(obj)
    mats={}
    for face,color in zip(mesh.polygons,colors):
        if color not in mats:mats[color]=len(mesh.materials);mesh.materials.append(material(color))
        face.material_index=mats[color]
    bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:]);bm.to_mesh(mesh);bm.free()
    bevel(obj,rounding)
    return obj

def make_environment(location):
    mesh_object(environment(location),"Environment",.036)
    ground=GROUND[location]
    box("Ground",(0,0,-.16),(200,200,.28),ground,rounding=0)
    if location in ("town","room"):
        # Individual pavers create genuine grooves and contact shadows.
        tiles=Mesh()
        for ix in range(-8,9):
            for iy in range(-8,8):
                shade=((ix*3+iy*17)%13)-6
                color=tuple(max(0,min(255,c+shade)) for c in ground)
                tiles.box((ix*1.04,.005,-iy*1.04),(1.018,.055,1.018),color)
        mesh_object(tiles,"Paved street",.012)
    if location!="room":
        # Sculpted cloud clusters, not external textures or assets.
        for cx,cy,cz in ((-6,19,7.2),(4.7,24,8.7),(10.3,22,6.9)):
            for dx,dz,scale in ((-1.4,0,.77),(-.48,.32,1),(.6,.45,1.05),(1.6,-.08,.70)):
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=1,location=(cx+dx,cy,cz+dz))
                cloud=bpy.context.object;cloud.name="Cloud";cloud.scale=(scale*1.5,scale*.65,scale*.56)
                cloud.data.materials.append(material((240,243,236)))
                for face in cloud.data.polygons:face.use_smooth=True
    if location=="forest":
        for x,y,z in [(-2.3,-1.1,.17),(2.7,-.3,.17),(-3.6,1.8,.15),(3.4,2.8,.12)]:
            box("Forest stone",(x,y,z),(.45,.36,.31),(118,126,111),rounding=.10)

def character(index,x,y,action,cast):
    shirt=OUTFITS[index];skin=(216,169,129) if index==0 else (178,127,94)
    hair=(49,39,32) if index==0 else (78,54,41)
    pants=(51,64,76) if index==0 else (66,57,52)
    root=pivot("Actor "+str(index+1),(x,y,.04))
    root.rotation_euler.z=(-.22 if index==0 and cast==2 else .27 if index else .05)
    torso=box("Jacket",(0,0,1.16),(.79,.44,.70),shirt,root,.065)
    box("Collar",(0,-.022,1.48),(.35,.30,.10),tuple(int(c*.74) for c in shirt),root,.024)
    box("Waist",(0,0,.79),(.79,.43,.13),tuple(int(c*.75) for c in shirt),root,.026)
    box("Neck",(0,0,1.55),(.26,.26,.18),skin,root,.035)
    head=pivot("Head",(0,0,1.91),root)
    box("Face",(0,0,0),(.66,.58,.62),skin,head,.068)
    box("Hair",(0,.015,.29),(.72,.65,.19),hair,head,.055)
    box("Hair back",(0,.252,.085),(.69,.17,.40),hair,head,.040)
    box("Hair fringe",(-.16,-.24,.20),(.41,.16,.14),hair,head,.035)
    for side in (-1,1):
        box("Ear",(side*.34,0,-.005),(.11,.16,.18),skin,head,.040)
        box("Eye",(side*.14,-.294,.045),(.113,.027,.110),(244,237,219),head,.022)
        box("Pupil",(side*.14,-.312,.043),(.058,.022,.072),(42,34,31),head,.013)
        box("Eye glint",(side*.14-.015,-.325,.062),(.019,.012,.021),(245,248,239),head,.004)
        box("Eyebrow",(side*.14,-.298,.141),(.14,.025,.030),hair,head,.008)
    box("Nose",(0,-.312,-.048),(.105,.096,.095),tuple(int(c*.94) for c in skin),head,.025)
    mouth=box("Mouth",(0,-.299,-.151),(.17,.026,.045),(101,55,48),head,.010)
    arms=[];legs=[]
    for side in (-1,1):
        arm=pivot("Shoulder",(side*.53,0,1.43),root)
        box("Sleeve",(0,0,-.18),(.27,.29,.37),shirt,arm,.04)
        box("Arm",(0,0,-.43),(.23,.24,.24),skin,arm,.04)
        box("Hand",(0,-.015,-.59),(.25,.26,.16),skin,arm,.04)
        arms.append(arm)
        leg=pivot("Hip",(side*.20,0,.77),root)
        box("Trouser",(0,0,-.31),(.33,.36,.56),pants,leg,.045)
        box("Shoe",(0,-.067,-.63),(.36,.49,.20),(236,223,198),leg,.035)
        box("Sole",(0,-.067,-.715),(.37,.50,.055),(103,100,94),leg,.012)
        legs.append(leg)
    return root,head,mouth,arms,legs

def animate(actor,index,action,frame_count,fps,origin):
    root,head,mouth,arms,legs=actor
    for frame in list(range(1,frame_count+1,3))+([frame_count] if frame_count%3!=1 else []):
        t=(frame-1)/fps;phase=t*5.4+index*1.4
        root.location=(origin[0]+(.20*math.sin(t*.9+index) if action=="walk" else 0),
                       origin[1]-(.40*math.sin(t*.7) if action=="walk" else 0),
                       .04+(.045*abs(math.sin(phase)) if action=="walk" else .019*math.sin(phase*.55)))
        head.rotation_euler=(.025*math.sin(t*2.5),.024*math.sin(t*2),.055*math.sin(t*1.9+index))
        mouth.scale.z=1+(1.1*max(0,math.sin(t*14)) if action=="talk" and index==0 else .9 if action=="react" and index==0 else 0)
        for i,(arm,leg) in enumerate(zip(arms,legs)):
            side=-1 if i==0 else 1
            arm.rotation_euler.x=(side*.45*math.sin(phase) if action=="walk"
                else -.22+.48*math.sin(t*3.4) if action=="talk" and index==0 and i==1
                else -.82+.13*math.sin(t*5) if action=="react" and index==0 else .045*math.sin(phase))
            arm.rotation_euler.y=side*.055
            leg.rotation_euler.x=-side*.42*math.sin(phase) if action=="walk" else 0
            for obj in (arm,leg):obj.keyframe_insert("rotation_euler",frame=frame)
        root.keyframe_insert("location",frame=frame);head.keyframe_insert("rotation_euler",frame=frame);mouth.keyframe_insert("scale",frame=frame)
    for obj in [root,head,mouth,*arms,*legs]:
        a=obj.animation_data
        if a and a.action and hasattr(a.action,"fcurves"):
            for curve in a.action.fcurves:
                for point in curve.keyframe_points:point.interpolation="LINEAR"

def build(row,width,fps,frames,preview=False):
    bpy.ops.wm.read_factory_settings(use_empty=True);MATERIALS.clear()
    scene=bpy.context.scene
    # Workbench is a genuine depth-tested 3D renderer with bevels, studio lights,
    # cavity shading, contact shadows and multisample antialiasing. It is much
    # faster for multi-minute scripts than real-time ray-traced material rendering.
    scene.render.engine="BLENDER_WORKBENCH"
    shading=scene.display.shading
    shading.light="STUDIO";shading.color_type="MATERIAL";shading.show_shadows=True
    shading.show_cavity=True;shading.cavity_type="BOTH";shading.curvature_ridge_factor=.68
    shading.curvature_valley_factor=.68;shading.cavity_ridge_factor=.72;shading.cavity_valley_factor=.80
    shading.show_specular_highlight=True;shading.show_object_outline=False
    shading.background_type="WORLD";scene.world=bpy.data.worlds.new("Sky")
    scene.world.color=tuple(c/255 for c in SKIES[row["location"]][0])
    scene.display.render_aa="8"
    scene.view_settings.view_transform="Standard"
    make_environment(row["location"])
    cast=row["cast"];action=row["action"]
    positions=[(-.68,0),(.76,.12)] if cast==2 else [(0,0)]
    for i,(x,y) in enumerate(positions):
        actor=character(i,x,y,action,cast)
        animate(actor,i,action,frames,fps,(x,y))
    shot=row["shot"];dist,height,target={"wide":(9.2,3.9,1.27),"medium":(6.9,2.75,1.31),
        "close":(4.7,2.10,1.60),"overhead":(7.9,5.9,1.20)}[shot]
    if cast==1:dist*=.88
    cam_data=bpy.data.cameras.new("Story lens");cam_data.lens=42;cam_data.sensor_width=36
    cam=bpy.data.objects.new("Story camera",cam_data);bpy.context.collection.objects.link(cam);scene.camera=cam
    for frame in (1,max(2,frames)):
        progress=(frame-1)/max(1,frames-1);angle=.11-.12*progress
        cam.location=(dist*math.sin(angle),-(dist-.24*progress)*math.cos(angle),height)
        cam.rotation_euler=(Vector((0,0,target))-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.keyframe_insert("location",frame=frame);cam.keyframe_insert("rotation_euler",frame=frame)
    scene.render.resolution_x=width;scene.render.resolution_y=width*16//9;scene.render.resolution_percentage=100
    scene.render.fps=fps;scene.frame_start=1;scene.frame_end=frames;scene.frame_set(1)
    return scene

def main():
    manifest=Path(sys.argv[sys.argv.index("--")+1])
    payload=json.loads(manifest.read_text(encoding="utf-8"));width=int(payload["width"])
    fps=int(payload.get("fps",24));preview_mode=payload["mode"]=="preview"
    for shot in payload["shots"]:
        scene=build(shot["scene"],width,fps,int(shot["frames"]),preview_mode)
        if preview_mode:
            scene.frame_set(1);scene.render.image_settings.file_format="PNG";scene.render.filepath=payload["output"]
            bpy.ops.render.render(write_still=True)
        else:
            # PNG is available in Blender builds without integrated video encoding,
            # including versions where FFMPEG is not an image_settings enum.
            scene.render.image_settings.file_format="PNG"
            scene.render.image_settings.color_mode="RGB"
            scene.render.image_settings.compression=15
            scene.render.filepath=str(Path(shot["frames_dir"])/"frame-")
            scene.render.use_file_extension=True
            bpy.ops.render.render(animation=True)
if __name__=="__main__":main()
