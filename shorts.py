"""Local, offline short-form video renderer."""
from __future__ import annotations
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".aiff", ".opus"}
THEMES = {"midnight": "0x101B35", "forest": "0x103B32", "plum": "0x40234B", "charcoal": "0x1B1D25"}

def require(name):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"{name} is missing. Install FFmpeg and ensure ffmpeg and ffprobe are on your PATH.")
    return path

def run(args, cwd=None, timeout=600):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stderr[-1800:] or "Rendering failed.")
    return result.stdout

def subtitle_filter(ffmpeg):
    """Return a supported libass filter name, if this build has one."""
    listing = run([ffmpeg, "-hide_banner", "-filters"], timeout=15)
    names = set(re.findall(r"^\s*[.A-Z]+\s+(ass|subtitles)\s+", listing, re.MULTILINE))
    return "ass" if "ass" in names else "subtitles" if "subtitles" in names else None

def find_renderer():
    """Try the default FFmpeg, then Homebrew's keg-only full build."""
    candidates = [shutil.which("ffmpeg")]
    brew = shutil.which("brew")
    if brew:
        try:
            prefix = run([brew, "--prefix", "ffmpeg-full"], timeout=15).strip()
            if prefix:
                candidates.append(str(Path(prefix) / "bin" / "ffmpeg"))
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            pass
    for candidate in dict.fromkeys(candidates):
        if not candidate or not Path(candidate).is_file():
            continue
        try:
            name = subtitle_filter(candidate)
            if name:
                return candidate, name
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            continue
    raise RuntimeError(
        "FFmpeg with libass subtitle support is required. On macOS, run "
        "'brew install ffmpeg-full', then restart OpenShorts Studio. "
        "On other systems install an FFmpeg build with libass enabled."
    )

def duration_of(path, ffmpeg=None):
    sibling = Path(ffmpeg).with_name("ffprobe") if ffmpeg else None
    probe = str(sibling) if sibling and sibling.is_file() else require("ffprobe")
    return float(run([probe, "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=noprint_wrappers=1:nokey=1", str(path)]).strip())

def captions(script, duration, words_per_card=6):
    words = script.split()
    if not words:
        raise ValueError("Enter a script first.")
    if not 1 <= words_per_card <= 12:
        raise ValueError("Choose 1–12 words per caption.")
    if not 1 <= duration <= 180:
        raise ValueError("Duration must be 1–180 seconds.")
    if len(words) > 900:
        raise ValueError("The script must contain at most 900 words.")
    groups = [words[i:i+words_per_card] for i in range(0, len(words), words_per_card)]
    out = []
    consumed = 0
    for group in groups:
        start = duration * consumed / len(words)
        consumed += len(group)
        out.append((start, duration * consumed / len(words), " ".join(group)))
    return out

def timestamp(seconds, ass=False):
    units = round(seconds * (100 if ass else 1000))
    base = 100 if ass else 1000
    total, sub = divmod(units, base)
    minutes, sec = divmod(total, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours}:{minute:02}:{sec:02}.{sub:02}" if ass else f"{hours:02}:{minute:02}:{sec:02},{sub:03}"

def write_captions(rows, ass, srt, width, height):
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{int(width*.069)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{max(2,int(width*.006))},2,2,{int(width*.11)},{int(width*.13)},{int(height*.23)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # ASS override tags/backslashes must not be injected by a script.
    def safe(value):
        return value.replace("\\", "＼").replace("{", "｛").replace("}", "｝")
    ass.write_text(header + "".join(f"Dialogue: 0,{timestamp(a,True)},{timestamp(b,True)},Default,,0,0,0,,{safe(t)}\n" for a,b,t in rows), encoding="utf-8")
    srt.write_text("".join(f"{i}\n{timestamp(a)} --> {timestamp(b)}\n{t}\n\n" for i,(a,b,t) in enumerate(rows,1)), encoding="utf-8")

def synthesize(script, output, voice=""):
    if shutil.which("say"):
        output = output.with_suffix(".aiff")
        if not voice and re.search(r"[\u0600-\u06ff]", script):
            voices = run(["say", "-v", "?"], timeout=10)
            for line in voices.splitlines():
                match = re.match(r"^(.+?)\s+ar_[A-Z]+\s+#", line)
                if match:
                    voice = match.group(1).strip()
                    break
            if not voice:
                raise RuntimeError("Install an Arabic system voice in macOS Accessibility settings, or upload narration.")
        options = ["-v", voice] if voice else []
        run(["say", *options, "-o", str(output), "--", script])
    elif shutil.which("espeak-ng") or shutil.which("espeak"):
        lang = "ar" if re.search(r"[\u0600-\u06ff]", script) else "en"
        run([shutil.which("espeak-ng") or shutil.which("espeak"), "-v", voice or lang, "-w", str(output), script])
    else:
        raise RuntimeError("Local text-to-speech requires macOS say or eSpeak. Upload narration instead.")
    return output

def validate_asset(path, extensions, label):
    if path is not None:
        path = Path(path).resolve()
        if not path.is_file() or path.suffix.lower() not in extensions:
            raise ValueError(f"Choose a supported {label} file.")
    return path

def render(script, output, duration=30, background=None, narration=None, tts=False,
           theme="midnight", fit="crop", words_per_card=6, resolution=1080):
    output = Path(output).resolve()
    if output.suffix.lower() != ".mp4":
        raise ValueError("Output must be an MP4 file.")
    if theme not in THEMES or fit not in {"crop", "contain"} or resolution not in {720, 1080}:
        raise ValueError("Choose a valid theme, size and fit.")
    background = validate_asset(background, IMAGE_EXTS | VIDEO_EXTS, "background")
    narration = validate_asset(narration, AUDIO_EXTS, "narration")
    if narration and tts:
        raise ValueError("Choose uploaded narration or local speech, not both.")
    duration = float(duration)
    captions(script, duration, words_per_card)
    output.parent.mkdir(parents=True, exist_ok=True)
    width, height = resolution, resolution * 16 // 9
    ffmpeg, caption_filter = find_renderer()
    with tempfile.TemporaryDirectory(prefix="openshorts-") as tmp:
        tmp = Path(tmp)
        if tts:
            narration = synthesize(script, tmp / "voice.wav")
        if narration:
            duration = duration_of(narration, ffmpeg)
        rows = captions(script, duration, words_per_card)
        write_captions(rows, tmp / "captions.ass", tmp / "captions.srt", width, height)
        args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-nostdin"]
        if background is None:
            args += ["-f", "lavfi", "-i", f"color=c={THEMES[theme]}:s={width}x{height}:r=30"]
        elif background.suffix.lower() in IMAGE_EXTS:
            args += ["-loop", "1", "-framerate", "30", "-i", str(background)]
        else:
            args += ["-stream_loop", "-1", "-i", str(background)]
        if narration:
            args += ["-i", str(narration)]
        if fit == "crop":
            resize = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        else:
            resize = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={THEMES[theme]}"
        video = f"{resize},setsar=1,fps=30,{caption_filter}=filename=captions.ass"
        rendered = tmp / "render.mp4"
        args += ["-map", "0:v:0", "-vf", video]
        if narration:
            args += ["-map", "1:a:0", "-c:a", "aac", "-b:a", "160k"]
        else:
            args += ["-an"]
        args += ["-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(rendered)]
        run(args, cwd=tmp)
        shutil.copyfile(rendered, output)
        shutil.copyfile(tmp / "captions.srt", output.with_suffix(".srt"))
    return {"video": str(output), "captions": str(output.with_suffix(".srt")),
            "duration": round(duration, 2), "width": width, "height": height}

def metadata(topic, script):
    topic = " ".join(topic.split())[:100] or "A quick explainer"
    tokens = re.findall(r"\b[\w-]+\b", topic, flags=re.UNICODE)
    tag = "".join(t.title().replace("-", "") for t in tokens[:4])
    tags = "#Shorts" + (" #" + tag if tag else "")
    return {"title": topic, "description": script.strip() + "\n\n" + tags, "hashtags": tags}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", type=Path, required=True, help="UTF-8 script text file")
    parser.add_argument("--output", type=Path, default=Path("short.mp4"))
    parser.add_argument("--background", type=Path)
    parser.add_argument("--narration", type=Path)
    parser.add_argument("--tts", action="store_true")
    parser.add_argument("--duration", type=float, default=30)
    parser.add_argument("--theme", choices=THEMES, default="midnight")
    parser.add_argument("--fit", choices=["crop", "contain"], default="crop")
    parser.add_argument("--resolution", type=int, choices=[720,1080], default=1080)
    parser.add_argument("--words-per-card", type=int, default=6)
    args = parser.parse_args()
    try:
        print(json.dumps(render(args.script.read_text(encoding="utf-8"), args.output,
          args.duration, args.background, args.narration, args.tts, args.theme,
          args.fit, args.words_per_card, args.resolution), indent=2))
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        parser.exit(1, f"Error: {e}\n")

if __name__ == "__main__":
    main()
