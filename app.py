"""Open the local editing interface. No cloud services required."""
from __future__ import annotations
import base64
import json
import secrets
import tempfile
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from shorts import render, metadata, IMAGE_EXTS, VIDEO_EXTS, AUDIO_EXTS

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
        if path == "/":
            body = (ROOT/"web"/"index.html").read_text().replace("__TOKEN__",TOKEN)
            self.reply(200,body.encode(),"text/html; charset=utf-8")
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
        if self.path != "/render" or self.headers.get("X-Studio-Token") != TOKEN:
            return self.reply(403,{"error":"Invalid request."})
        try:
            length = int(self.headers.get("Content-Length","0"))
            if not 0 < length <= MAX_REQUEST:
                raise ValueError("Project too large. Use smaller media files.")
            data = json.loads(self.rfile.read(length))
            with tempfile.TemporaryDirectory() as temp:
                temp = Path(temp)
                background = save_asset(data.get("background"),IMAGE_EXTS|VIDEO_EXTS,temp,"background")
                narration = save_asset(data.get("narration"),AUDIO_EXTS,temp,"narration")
                identifier = str(uuid.uuid4())
                output = OUTPUT / (identifier+".mp4")
                result = render(data["script"],output,float(data.get("duration",30)),background,narration,
                     bool(data.get("tts")),data.get("theme","midnight"),data.get("fit","crop"),
                     int(data.get("words",6)),int(data.get("resolution",720)))
                self.reply(200,{"video":"/exports/"+output.name,"captions":"/exports/"+output.with_suffix(".srt").name,
                    "duration":result["duration"],"metadata":metadata(data.get("topic",""),data["script"])})
        except Exception as exc:
            self.reply(400,{"error":str(exc)})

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
