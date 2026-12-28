import base64
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from animation import validate_scenes, schedule, render_frame, preview, render_animation, pillow
from app import Handler, TOKEN

def scene(**changes):
    return dict(text="قصة قصيرة", location="town", action="talk", shot="medium", cast=2, seconds=1, **{}) | changes

def has_pillow():
    try: pillow();return True
    except RuntimeError:return False

class StoryTests(unittest.TestCase):
    def test_normalize_and_schedule(self):
        rows=validate_scenes([scene(),scene(seconds=3,location="forest")])
        timeline=schedule(rows,8)
        self.assertEqual([(a,b) for a,b,_ in timeline],[(0,2),(2,8)])
    def test_invalid(self):
        for rows in ([],[scene(text="")],[scene(seconds=float("inf"))],[scene(cast=3)],[scene(action="fly")],[scene(location="unknown")]):
            with self.assertRaises(ValueError):validate_scenes(rows)
    @unittest.skipUnless(has_pillow(),"Pillow required")
    def test_original_animation_changes_frame_and_location(self):
        a=render_frame(scene(),.1,180)
        b=render_frame(scene(),.7,180)
        c=render_frame(scene(location="forest"),.7,180)
        self.assertEqual(a.size,(180,320))
        self.assertNotEqual(a.tobytes(),b.tobytes())
        self.assertNotEqual(b.tobytes(),c.tobytes())
        for loc in ("town","desert","forest","room"):
            for shot in ("medium","wide","close","overhead"):
                self.assertEqual(render_frame(scene(location=loc,shot=shot),.5,180).size,(180,320))
    @unittest.skipUnless(has_pillow(),"Pillow required")
    def test_preview_and_http(self):
        self.assertTrue(preview(scene()).startswith(b"\x89PNG"))
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            url="http://127.0.0.1:"+str(server.server_port)
            with urllib.request.urlopen(url) as r:self.assertIn(b"Build storyboard",r.read())
            with urllib.request.urlopen(url+"/classic") as r:self.assertIn(b"Identify audio",r.read())
            req=urllib.request.Request(url+"/preview",data=json.dumps({"scene":scene()}).encode(),
                headers={"X-Studio-Token":TOKEN,"Content-Type":"application/json"})
            with urllib.request.urlopen(req) as r:
                self.assertEqual(r.headers["Content-Type"],"image/png")
                self.assertTrue(r.read().startswith(b"\x89PNG"))
        finally:server.shutdown();server.server_close();thread.join()
    @unittest.skipUnless(has_pillow() and shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg and Pillow required")
    def test_video_with_narration_and_background(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);voice=root/"voice.wav";bed=root/"bed.wav";out=root/"video.mp4"
            # Synthetic contact-free silence verifies audio streams and mixing, not music.
            for path,seconds in ((voice,2),(bed,.5)):
                subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono",
                                "-t",str(seconds),str(path)],check=True)
            result=render_animation([scene(),scene(text="النهاية",location="desert",action="react",shot="close")],
                                    out,narration=voice,bed=bed)
            self.assertEqual(result["duration"],2)
            streams=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(out)]))["streams"]
            self.assertEqual((streams[0]["width"],streams[0]["height"]),(720,1280))
            self.assertEqual({s["codec_type"] for s in streams},{"video","audio"})
            self.assertIn("النهاية",out.with_suffix(".srt").read_text())
