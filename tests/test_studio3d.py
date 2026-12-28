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
                for shot in payload["shots"]:
                    frame_dir=Path(shot["frames_dir"])
                    for frame in range(1,shot["frames"]+1):
                        (frame_dir/f"frame-{frame:04d}.png").touch()
            def fake_ffmpeg(args,**kwargs):
                Path(args[-1]).touch()
            with patch("studio3d.invoke",side_effect=simulated),patch("studio3d.subprocess.run",side_effect=fake_ffmpeg) as run:
                render_studio([(0,.6,{}),(.6,2.2,{})],root,"ffmpeg")
                self.assertEqual((root/"shots.txt").read_text(),"file 'shot-00.mp4'\nfile 'shot-01.mp4'\n")
                self.assertEqual(run.call_count,3)
                self.assertIn("-framerate",run.call_args_list[0].args[0])
                self.assertIn("libx264",run.call_args_list[0].args[0])
                self.assertTrue(run.call_args_list[0].args[0][-1].endswith("shot-00.mp4"))
                self.assertIn("-safe",run.call_args.args[0])
                self.assertFalse((root/"frames-00").exists())
    def test_missing_frames_stops_before_encoding(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("studio3d.invoke"),patch("studio3d.subprocess.run") as run:
                with self.assertRaisesRegex(RuntimeError,"animation frames"):
                    render_studio([(0,1,{})],Path(folder),"ffmpeg")
                run.assert_not_called()
