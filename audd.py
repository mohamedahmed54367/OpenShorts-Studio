"""Optional AudD recognition of a short, user-selected local audio excerpt."""
from __future__ import annotations
import json
import math
import re
import secrets
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from shorts import find_renderer

ENDPOINT = "https://api.audd.io/"
SAMPLE_SECONDS = 12

class RecognitionError(RuntimeError):
    """A safe, user-readable recognition error."""

class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward an API credential to a redirect destination."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def recognize_file(path, token, start=0):
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]{1,256}", token):
        raise RecognitionError("Enter a valid AudD API token.")
    try:
        start = float(start)
    except (TypeError, ValueError):
        raise RecognitionError("Start time must be a nonnegative number.") from None
    if not math.isfinite(start) or start < 0:
        raise RecognitionError("Start time must be a nonnegative number.")
    try:
        ffmpeg = shutil.which("ffmpeg") or find_renderer()[0]
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "sample.wav"
            # Restrict the input to local files and do not follow network media references.
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "file",
                            "-ss", str(start), "-i", str(path), "-t", str(SAMPLE_SECONDS),
                            "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "44100",
                            "-c:a", "pcm_s16le", str(sample)],
                           check=True, capture_output=True, timeout=60)
            clip = sample.read_bytes()
    except (RuntimeError, OSError, subprocess.SubprocessError):
        raise RecognitionError("Could not extract audio. Check FFmpeg, the file, and start time.") from None
    if len(clip) < 1000:
        raise RecognitionError("No audio at this start time. Choose an earlier point.")
    return recognize_sample(clip, token)

def recognize_sample(clip, token):
    boundary = "OpenShorts-" + secrets.token_hex(16)
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="api_token"\r\n\r\n{token}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="sample.wav"\r\n'
        'Content-Type: audio/wav\r\n\r\n'
    ).encode("ascii") + clip + f"\r\n--{boundary}--\r\n".encode("ascii")
    request = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "application/json",
    })
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=35) as response:
            data = json.loads(response.read(1024 * 1024))
    except urllib.error.HTTPError as exc:
        raise RecognitionError(f"AudD returned HTTP {exc.code}. Check your token and quota.") from None
    except (OSError, ValueError):
        raise RecognitionError("Could not contact AudD or read its response. Try again later.") from None
    if not isinstance(data, dict) or data.get("status") != "success":
        raise RecognitionError("AudD rejected the request. Check your token and remaining quota.")
    result = data.get("result")
    if result is None:
        return None
    if not isinstance(result, dict):
        raise RecognitionError("AudD returned an unexpected result.")
    return {key: str(result.get(key) or "")[:500] for key in
            ("title", "artist", "album", "release_date", "song_link")}
