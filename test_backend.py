from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import captions


class BackendTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "out"
        self.vad = self.root / "vad.onnx"
        self.vad.write_bytes(b"test")
        self.clip = self.root / "clip.wav"
        with wave.open(str(self.clip), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(bytes(3200))
        for name in ("sensevoice", "zipformer-en"):
            for p in captions.engine_files(self.root, name).values():
                p.write_bytes(b"test")

    def invoke(self, *args):
        argv = ["captions.py", str(self.clip), "--model", str(self.root),
                "--vad", str(self.vad), "--out", str(self.out), *args]
        with patch("sys.argv", argv), patch("captions.transcribe", return_value=[]), \
                patch("captions.so.OfflineRecognizer") as recognizer:
            result = captions.main()
        return result, recognizer

    def test_no_itn_cache_mismatch(self):
        result, mock = self.invoke("--language", "en")
        self.assertEqual(result, 0)
        self.assertTrue(mock.from_sense_voice.call_args.kwargs["use_itn"])
        result, mock = self.invoke("--language", "en", "--no-itn", "--resume")
        self.assertEqual(result, 1)
        self.assertFalse(mock.from_sense_voice.call_args.kwargs["use_itn"])

    def test_zipformer(self):
        result, mock = self.invoke("--backend", "zipformer-en")
        self.assertEqual(result, 0)
        mock.from_transducer.assert_called_once()
        mock.from_sense_voice.assert_not_called()
        self.assertEqual(self.invoke("--resume", "--language", "en")[0], 1)

    def test_invalid_language(self):
        with self.assertRaises(SystemExit) as error:
            self.invoke("--backend", "zipformer-en", "--language", "ja")
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.out.exists())
