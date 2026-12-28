"""Optional local Blender backend: executable discovery, previews and shot rendering."""
from __future__ import annotations
import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def find_blender():
    candidates=[os.environ.get("OPENSHORTS_BLENDER"),shutil.which("blender"),
                "/Applications/Blender.app/Contents/MacOS/Blender"]
    for p in candidates:
        if p and Path(p).is_file() and os.access(p,os.X_OK): return str(Path(p).resolve())
    return None

def invoke(payload,folder,timeout):
    blender=find_blender()
    if not blender:
        raise RuntimeError("Install the free Blender desktop app (4.2 or later) from blender.org, or choose Fast renderer.")
    manifest=folder/"studio.json"
    manifest.write_text(json.dumps(payload),encoding="utf-8")
    log=folder/"blender.log"
    with log.open("w+b") as f:
        try:
            subprocess.run([blender,"-b","--factory-startup","-t","4","--python-exit-code","1",
                            "--python",str(ROOT/"studio_scene.py"),"--",str(manifest)],
                            stdout=f,stderr=subprocess.STDOUT,check=True,timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError("Blender render timed out. Try a shorter story or Fast renderer.") from None
        except (subprocess.CalledProcessError,OSError):
            f.seek(0,2);f.seek(max(0,f.tell()-4000));tail=f.read().decode(errors="replace")
            raise RuntimeError("Blender could not render this scene.\n"+tail[-2000:]) from None

def studio_preview(scene):
    with tempfile.TemporaryDirectory(prefix="openshorts-studio-") as d:
        root=Path(d);output=root/"preview.png"
        invoke({"mode":"preview","output":str(output),"width":360,"shots":[{"scene":scene,"frames":1}]},root,180)
        if not output.is_file():raise RuntimeError("Blender did not produce a preview.")
        return output.read_bytes()

def render_studio(timeline,folder,ffmpeg,width=540,fps=24):
    # Round scene boundaries, preserving the total requested frame count.
    shots=[]
    for i,(a,b,scene) in enumerate(timeline):
        start=math.ceil(a*fps-1e-8);end=math.ceil(b*fps-1e-8)
        if end<=start:continue
        frames_dir=folder/f"frames-{i:02d}"
        frames_dir.mkdir()
        shots.append({"scene":scene,"frames":end-start,"frames_dir":str(frames_dir),
                      "output":str(folder/f"shot-{i:02d}.mp4")})
    if not shots:raise ValueError("No frames to render.")
    invoke({"mode":"animation","width":width,"fps":fps,"shots":shots},folder,7200)
    # Encode via the already-validated external FFmpeg rather than Blender's
    # version-dependent built-in movie encoder. Discard images after each shot.
    for shot in shots:
        frames_dir=Path(shot["frames_dir"])
        if not (frames_dir/"frame-0001.png").is_file() or not (frames_dir/f"frame-{shot['frames']:04d}.png").is_file():
            raise RuntimeError("Blender did not produce all animation frames.")
        try:
            subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y","-nostdin",
                            "-framerate",str(fps),"-start_number","1",
                            "-i",str(frames_dir/"frame-%04d.png"),"-frames:v",str(shot["frames"]),
                            "-an","-c:v","libx264","-preset","veryfast","-crf","19",
                            "-pix_fmt","yuv420p",shot["output"]],check=True,timeout=180)
        except (OSError,subprocess.SubprocessError) as exc:
            raise RuntimeError("FFmpeg could not encode Blender's image frames.") from exc
        if not Path(shot["output"]).is_file():
            raise RuntimeError("FFmpeg did not produce the expected animation shot.")
        shutil.rmtree(frames_dir)
    # Filenames are generated internally, relative to this directory.
    concat=folder/"shots.txt"
    concat.write_text("".join("file '"+Path(s["output"]).name+"'\n" for s in shots),encoding="utf-8")
    subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y","-f","concat","-safe","1",
                    "-i",str(concat),"-map","0:v:0","-c","copy",str(folder/"base.mp4")],check=True,timeout=180)
