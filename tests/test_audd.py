import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from audd import recognize_file, recognize_sample, RecognitionError, ENDPOINT

class AudDTests(unittest.TestCase):
    def mock_response(self, opener, data):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(data).encode()
        opener.return_value.open.return_value = response

    @patch("audd.urllib.request.build_opener")
    def test_match(self, opener):
        self.mock_response(opener, {"status":"success", "result":{"title":"Example","artist":"Test"}})
        result = recognize_sample(b"test-audio", "dummy-token")
        self.assertEqual(result["title"], "Example")
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, ENDPOINT)
        self.assertEqual(request.get_method(), "POST")
        self.assertIn(b'dummy-token', request.data)
        self.assertIn(b'test-audio', request.data)

    @patch("audd.urllib.request.build_opener")
    def test_no_match(self, opener):
        self.mock_response(opener, {"status":"success","result":None})
        self.assertIsNone(recognize_sample(b"sample", "dummy-token"))

    @patch("audd.urllib.request.build_opener")
    def test_error_does_not_echo_token(self, opener):
        self.mock_response(opener, {"status":"error","error":{"message":"dummy-token"}})
        with self.assertRaises(RecognitionError) as ctx:
            recognize_sample(b"sample", "dummy-token")
        self.assertNotIn("dummy-token", str(ctx.exception))

    def test_input_validation(self):
        for token, start in [("", 0), ("dummy-token", -1), ("dummy-token", float("nan"))]:
            with self.assertRaises(RecognitionError):
                recognize_file("not-a-file", token, start)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg unavailable")
    @patch("audd.recognize_sample")
    def test_excerpt_length(self, recognize):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "silence.wav"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","20",str(path)],check=True)
            recognize_file(path, "dummy-token", 2)
            clip, token = recognize.call_args.args
            self.assertEqual(token, "dummy-token")
            self.assertTrue(1_050_000 < len(clip) < 1_070_000)
