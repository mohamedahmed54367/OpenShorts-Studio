import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from studio3d import find_blender, render_studio

class StudioBackendTests(unittest.TestCase):
    def test_explicit_executable(self):
        with tempfile.TemporaryDirectory() as folder:
            executable=Path(folder)/"blender"
            executable.touch();executable.chmod(0o755)
            with patch.dict("os.environ",{"OPENSHORTS_BLENDER":str(executable)}):
                self.assertEqual(find_blender(),str(executable.resolve()))
    def test_frame_boundaries_and_concat(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            def simulated(payload,working,timeout):
                self.assertEqual(payload["mode"],"animation")
                self.assertEqual(sum(s["frames"] for s in payload["shots"]),math.ceil(2.2*24))
                for shot in payload["shots"]:Path(shot["output"]).touch()
            with patch("studio3d.invoke",side_effect=simulated),patch("studio3d.subprocess.run") as run:
                render_studio([(0,.6,{}),(.6,2.2,{})],root,"ffmpeg")
                self.assertEqual((root/"shots.txt").read_text(),"file 'shot-00.mp4'\nfile 'shot-01.mp4'\n")
                self.assertIn("-safe",run.call_args.args[0])
