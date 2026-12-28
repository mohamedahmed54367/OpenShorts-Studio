"""Open the local editing interface, with optional AudD recognition."""
from __future__ import annotations
import base64
import json
import os
import secrets
import tempfile
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from shorts import render, metadata, IMAGE_EXTS, VIDEO_EXTS, AUDIO_EXTS

from audd import recognize_file, RecognitionError
from animation import preview, render_animation
from studio3d import find_blender

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "exports"
TOKEN = secrets.token_urlsafe(24)
MAX_REQUEST = 180 * 1024 * 1024

def save_asset(data, allowed, temp, name):
    if not data:
        return None
    ext = Path(data["name"]).suffix.lower()
    if ext not in allowed:
        raise ValueError(f"Unsupported {name} format.")
    path = temp / (name + ext)
    path.write_bytes(base64.b64decode(data["data"], validate=True))
    return path

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, mime="application/json", headers=None):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for k,v in (headers or {}).items():
            self.send_header(k,v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/classic"):
            page = "story.html" if path == "/" else "index.html"
            body = (ROOT/"web"/page).read_text().replace("__TOKEN__",TOKEN)
            self.reply(200,body.encode(),"text/html; charset=utf-8")
        elif path == "/capabilities":
            self.reply(200,{"studio":bool(find_blender())})
        elif path.startswith("/exports/"):
            filename = path.removeprefix("/exports/")
            # Export names are random UUIDs. Never accept an arbitrary local path.
            try:
                stem, ext = filename.rsplit(".",1)
                uuid.UUID(stem)
                if ext not in ("mp4","srt"):
                    raise ValueError()
                file = OUTPUT / filename
                if not file.is_file():
                    raise ValueError()
                kind = "video/mp4" if ext == "mp4" else "application/x-subrip"
                self.reply(200,file.read_bytes(),kind)
            except ValueError:
                self.reply(404,{"error":"File not found"})
        else:
            self.reply(404,{"error":"Not found"})

    def do_POST(self):
        if self.path not in ("/render", "/recognize", "/animate", "/preview") or self.headers.get("X-Studio-Token") != TOKEN:
            return self.reply(403,{"error":"Invalid request."})
        try:
            length = int(self.headers.get("Content-Length","0"))
            if not 0 < length <= MAX_REQUEST:
                raise ValueError("Project too large. Use smaller media files.")
            data = json.loads(self.rfile.read(length))
            if self.path == "/preview":
                return self.reply(200, preview(data["scene"],data.get("renderer","fast")), "image/png")
            with tempfile.TemporaryDirectory() as temp:
                temp = Path(temp)
                if self.path == "/recognize":
                    media = save_asset(data.get("media"), AUDIO_EXTS|VIDEO_EXTS, temp, "sample")
                    if media is None:
                        raise RecognitionError("Choose an audio or video file.")
                    result = recognize_file(media, data.get("api_token") or os.environ.get("AUDD_API_TOKEN", ""),
                                            data.get("start", 0))
                    return self.reply(200, {"match": result})
                if self.path == "/animate":
                    narration = save_asset(data.get("narration"), AUDIO_EXTS, temp, "narration")
                    bed = save_asset(data.get("bed"), AUDIO_EXTS, temp, "bed")
                    output = OUTPUT / (str(uuid.uuid4()) + ".mp4")
                    result = render_animation(data["scenes"], output, narration,
                                bool(data.get("tts")), bed, float(data.get("volume", .14)),
                                bool(data.get("muffle", True)), int(data.get("words", 2)),
                                int(data.get("resolution", 720)), str(data.get("voice", "")), data.get("renderer","fast"))
                    script = "\n".join(s["text"] for s in data["scenes"])
                    return self.reply(200, {"video": "/exports/" + output.name,
                            "captions": "/exports/" + output.with_suffix(".srt").name,
                            "duration": result["duration"], "metadata": metadata(data.get("topic",""),script)})
                background = save_asset(data.get("background"),IMAGE_EXTS|VIDEO_EXTS,temp,"background")
                narration = save_asset(data.get("narration"),AUDIO_EXTS,temp,"narration")
                identifier = str(uuid.uuid4())
                output = OUTPUT / (identifier+".mp4")
                result = render(data["script"],output,float(data.get("duration",30)),background,narration,
                     bool(data.get("tts")),data.get("theme","midnight"),data.get("fit","crop"),
                     int(data.get("words",6)),int(data.get("resolution",720)))
                self.reply(200,{"video":"/exports/"+output.name,"captions":"/exports/"+output.with_suffix(".srt").name,
                    "duration":result["duration"],"metadata":metadata(data.get("topic",""),data["script"])})
        except RecognitionError as exc:
            self.reply(400, {"error": str(exc)})
        except Exception as exc:
            # Never echo unexpected recognition errors: they may include request data.
            self.reply(400, {"error": "Unable to identify audio." if self.path == "/recognize" else str(exc)})

def main():
    server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"OpenShorts Studio: {url}\nPress Ctrl+C to stop.",flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
