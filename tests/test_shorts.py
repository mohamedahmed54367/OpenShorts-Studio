import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shorts import captions, metadata, render, timestamp, subtitle_filter, find_renderer

class UnitTests(unittest.TestCase):
    def test_captions(self):
        self.assertEqual(captions("One two three four", 10, 2), [(0,5,"One two"),(5,10,"three four")])
    def test_invalid(self):
        for script, duration, words in [("",10,3),("hello",181,3),("hello",5,0)]:
            with self.assertRaises(ValueError):
                captions(script,duration,words)
    def test_timestamp(self):
        self.assertEqual(timestamp(61.123), "00:01:01,123")
        self.assertEqual(timestamp(61.123, True), "0:01:01.12")
    def test_subtitle_filter_detection(self):
        with patch("shorts.run", return_value=" ... ass V->V Render subtitles"):
            self.assertEqual(subtitle_filter("/ffmpeg"), "ass")
        with patch("shorts.run", return_value=" ... subtitles V->V Render subtitles"):
            self.assertEqual(subtitle_filter("/ffmpeg"), "subtitles")
        with patch("shorts.run", return_value=" ... scale V->V Resize"):
            self.assertIsNone(subtitle_filter("/ffmpeg"))
    def test_homebrew_full_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            regular=root/"ffmpeg"
            full=root/"full"/"bin"/"ffmpeg"
            regular.touch()
            full.parent.mkdir(parents=True)
            full.touch()
            with patch("shorts.shutil.which", side_effect=lambda name: str(regular) if name=="ffmpeg" else "/brew"), \
                 patch("shorts.run", return_value=str(root/"full")), \
                 patch("shorts.subtitle_filter", side_effect=lambda exe: "ass" if exe==str(full) else None):
                self.assertEqual(find_renderer(), (str(full),"ass"))
    def test_metadata(self):
        self.assertIn("#Shorts", metadata("Desk tips", "Test")["hashtags"])

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class RenderTests(unittest.TestCase):
    def test_mp4_and_srt(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"test.mp4"
            render("Hello from OpenShorts Studio",p,2,resolution=720,words_per_card=2)
            data=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(p)]))
            stream=data["streams"][0]
            self.assertEqual((stream["width"],stream["height"]),(720,1280))
            self.assertEqual(stream["codec_name"],"h264")
            self.assertIn("Hello from",p.with_suffix(".srt").read_text())

if __name__ == "__main__":
    unittest.main()
