import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from shorts import captions, metadata, render, timestamp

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
