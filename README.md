# OpenShorts Studio

A lightweight, open-source toolkit for turning original scripts and user-provided media into vertical short-form videos. Render locally without a cloud API, an account or a subscription. Optional audio recognition uses AudD.

## Features

- Local browser-based editor and command-line interface.
- Vertical 720 × 1280 or 1080 × 1920 MP4 export.
- Background images, looping clips or solid colors.
- Burned-in captions and separate SRT files.
- Optional uploaded narration or offline text-to-speech (macOS `say` or Linux eSpeak).
- Editable YouTube metadata suggestions generated from your title and script.
- Optional AudD audio recognition for user-provided files.
- Local export directory; no automatic publishing or media downloading.

This is an initial release. It does not include an LLM or speech recognition. Captions use approximate timing proportional to word count; review the exported video before publishing. Speech length determines the duration when narration is supplied.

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

Clone or download the repository, open a terminal in its folder, and run:

```sh
python3 app.py
```

On Windows, use `py app.py` if `python3` is unavailable. The local editor opens automatically. Enter a script, add your own media, choose settings, and click **Render MP4**. Exported files are also saved in `exports/`.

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

## Development

No third-party Python packages required.

```sh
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
