# OpenShorts Studio

An open-source toolkit for turning original scripts into procedural 3D animated stories and vertical short-form videos. All characters, scenes, lighting and animation are generated from code; no AI image, video, or music API is needed. Render locally without a cloud API, an account or a subscription. Optional audio recognition uses AudD.

## Features

- Procedural 3D storytelling editor: build storyboards from Arabic or English script text, edit scene order and duration, choose original locations, one or two block characters, gestures, and camera shots.
- Four original scenes (old town, desert village, forest, interior), four actions and four camera framings.
- Two interchangeable rendering engines: lightweight CPU polygon rendering, or optional Blender Studio 3D with beveled geometry, depth-tested studio lighting, contact shadows, cavity shading, and antialiasing.
- Preview generated scene framing; render animated scenes, captions and optional local narration, with optional uploaded background vocals and volume/low-pass controls.
- Save and reopen storyboard JSON projects; audio files must be selected again.

- Local browser-based editor and command-line interface.
- Vertical 720 × 1280 or 1080 × 1920 MP4 export.
- Background images, looping clips or solid colors.
- Burned-in captions and separate SRT files.
- Optional uploaded narration or offline text-to-speech (macOS `say` or Linux eSpeak).
- Editable YouTube metadata suggestions generated from your title and script.
- Optional AudD audio recognition for user-provided files.
- Local export directory; no automatic publishing or media downloading.

The procedural animation renderer does not include an LLM, AI asset generation, speech recognition, or automatic understanding of the story. Storyboarding splits text by lines and punctuation and suggests scene settings using simple Arabic and English keywords; review and adjust the scene settings yourself. Captions use approximate timing proportional to word count; review the exported video before publishing. Speech length determines the duration when narration is supplied.

## Getting started

Install **Python 3.10+** and **FFmpeg** (including ffprobe, libx264 and libass).

**macOS** (with Homebrew):

```sh
brew install python ffmpeg-full
```

Homebrew's regular `ffmpeg` build may not include the required subtitle filter. OpenShorts automatically detects an installed `ffmpeg-full` even when it is not on PATH. If you already installed regular FFmpeg, you can keep it.

**Ubuntu/Debian**:

```sh
sudo apt install python3 ffmpeg
# Optional offline narration
sudo apt install espeak-ng
```

On Windows, install Python and an FFmpeg build with libass support, then add both to PATH. Uploaded voiceovers work without a separate text-to-speech tool.

Clone or download the repository and open a terminal in its folder. For the 3D editor, install the single Python dependency in an isolated environment and launch:

```sh
sh setup.sh
```

This creates `.venv`, installs Pillow, and opens the editor. After setup, start it with `.venv/bin/python app.py`. On Windows, use `py -m venv .venv`, `.venv\Scripts\python -m pip install -r requirements.txt`, then `.venv\Scripts\python app.py`. The classic editor remains available without Pillow at `/classic`.

### Optional Studio 3D renderer

For more polished visuals, install the free [Blender desktop application](https://www.blender.org/download/) (4.2 or later). On macOS, place Blender in Applications; the editor detects it automatically. On Linux and Windows, add the Blender executable to PATH, or set the `OPENSHORTS_BLENDER` environment variable to its executable's absolute path.

In the Export panel, choose **Studio 3D · Blender**. The preview and final video both use the same Blender renderer. The entire scene is built from original Python-generated meshes and animated transforms; no external models, AI services, or subscriptions are required. Blender Workbench uses true 3D depth, bevels, studio lighting, material colors, shadows and cavity shading. It is not photorealistic and may render substantially slower than Fast mode; start with a short scene. Studio renders at 12 animation frames per second and exports at 24 fps to keep local render times manageable. It writes temporary PNG frames and encodes them with the installed FFmpeg, so it works with Blender builds that lack a built-in movie encoder. Longer projects may require additional temporary disk space. On systems without Blender, the Fast renderer remains available. Blender is an optional separately licensed application.

### Create an animated story

1. Write your original story in Arabic or English, then click **Build storyboard**.
2. Edit scene text, scene durations (1–60 seconds each, maximum 180 seconds total), camera framing, characters and action. Reorder, duplicate or remove scenes.
3. Choose local text-to-speech, upload a voice recording, or export silently. On macOS, install an Arabic system voice in Accessibility settings if it is missing; optional voice name overrides automatic selection. On Linux, eSpeak NG provides local speech.
4. Optionally upload authorized vocals or ambience, adjust its level and muffle it. The application does not obtain or generate music.
5. Choose the export resolution and words per caption (1–2 gives fast-paced captions), preview a selected shot, then click **Render animated MP4**. Rendering takes time on longer projects; keep the browser tab open.

Fast mode uses 3D polygon projection and directional shading. Studio mode uses Blender Workbench for depth-tested geometry and studio lighting, not a physically based cinematic renderer. Character gestures are procedural, not phoneme-level lip sync. Narration duration scales all scene weights; captions are word-proportional, not perfectly speech-aligned. Save projects as JSON for editing later (media files are not embedded). Exported MP4 and SRT are saved to `exports/`.

### Classic media editor

Choose **Media editor** in the top navigation to open the classic editor. Enter a script, add your own media, choose settings, and click **Render MP4**. Exported files are also saved in `exports/`.

Use assets you own or have permission to use. The tool intentionally does not fetch copyrighted media or publish to YouTube on your behalf.

## Optional audio recognition

Get an API token from [AudD](https://audd.io/). In the local editor, scroll to **Identify audio**, select an audio or video file you have permission to upload, choose a start time in seconds, and enter your API token. Click **Identify audio** to send up to 12 seconds of extracted audio to the AudD recognition endpoint. Requests may consume your AudD quota. A match is not guaranteed, especially with overlapping narration or an unindexed nasheed.

The token is used for that request only and is not saved to disk or GitHub. Alternatively, configure the `AUDD_API_TOKEN` environment variable locally before starting the editor. Temporary files are deleted after the request. Rendering still works offline and does not contact AudD.

## Command-line usage

```sh
python3 shorts.py --script example.txt --duration 12 --resolution 720 --output demo.mp4
python3 shorts.py --script example.txt --background footage.mp4 --narration voice.wav --output my-short.mp4
```

Use `--tts` for offline narration on supported systems. Run `python3 shorts.py --help` for all options.

See [rendering architecture and contribution opportunities](docs/architecture.md) for implementation details.

## Development

Install Pillow for 3D animation tests; classic mode uses Python’s standard library.

```sh
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

### Planned improvements

- Editable per-caption timestamps and speech-aligned subtitles.
- Multiple scene and clip support.
- Optional user-configured AI providers for script development.
- Batch export and reusable presets.
- Improved accessibility, localization and more caption themes.

Feedback and contributions are welcome. Please include your OS, Python/FFmpeg versions and reproduction steps when reporting bugs. See CONTRIBUTING.md.

## License

MIT. FFmpeg and any optional speech tools are separate programs with their own licenses.
