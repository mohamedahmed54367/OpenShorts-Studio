# Rendering architecture

OpenShorts Studio is a local-first, script-to-video editor with no hosted service requirement.

- `web/story.html`: rule-based storyboard, editable scene controls, JSON project files, and render/preview requests.
- `app.py`: loopback-only HTTP server with a per-process request token and private temporary upload directories.
- `animation.py`: scene validation, timing, original procedural meshes, Python/Pillow fast renderer and shared FFmpeg export pipeline.
- `studio3d.py`: optional local Blender executable discovery, manifests, shot duration quantization, external FFmpeg encoding of PNG frame sequences, and MP4 concatenation.
- `studio_scene.py`: Blender Python code for bevelled environment meshes, articulated characters, animated cameras and Workbench lighting.
- `shorts.py`: captions, Arabic-capable system speech selection, FFmpeg capability discovery and classic media editor.

## Reproducibility

A storyboard specifies text, location, action, camera, cast and duration per scene. Geometry and gestures are deterministic; no model assets or AI calls are needed. The render process creates a temporary video track, adds the selected voice recording or local system speech, optionally mixes user-provided background audio, and encodes MP4 and SRT. Both renderers share the same scene timing and output process.

The Fast renderer needs Python, Pillow and FFmpeg. The Studio renderer adds a separately installed Blender executable. The optional AudD recognition tool, available in the classic editor, is independent of both renderers and is the only feature which contacts a third-party API when explicitly invoked.

## Limitations and contribution opportunities

- Story direction is editable and keyword-based, not story understanding.
- Gestures are template animations, not speech-synchronized facial animation.
- Captions are weighted by word length rather than speech alignment.
- Blender performance depends on hardware and graphics drivers.
- Contributions are welcome for new procedurally generated environments, gesture sets, Arabic caption layout and reproducible renderer tests. Keep assets original, openly licensed, or user-provided.

Run `python3 -m unittest discover -s tests -v` for core tests. Optional Blender smoke tests can be run with a local installation by selecting Studio 3D in the editor and rendering one second.
