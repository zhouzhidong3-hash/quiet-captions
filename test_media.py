import tempfile
import unittest
import wave
from pathlib import Path

from media_io import Cache, checkpoint, export, normalized, render, stamp


class Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "captions"
        self.row = dict(start_ms=20, end_ms=2310, text="三 & <test>")

    def test_cache_interrupt(self):
        with self.assertRaises(KeyboardInterrupt):
            with checkpoint(self.out, False) as db:
                cache = Cache(db, "demo", {"audio": "A"})
                cache.decode(10, 20, lambda: "ok")
                cache.decode(40, 50, lambda: (_ for _ in ()).throw(KeyboardInterrupt()))
        with checkpoint(self.out, True) as db:
            cache = Cache(db, "demo", {"audio": "A"})
            self.assertEqual(cache.decode(10, 20, self.fail), "ok")
            self.assertEqual(cache.decode(40, 50, lambda: "new"), "new")
            self.assertEqual(cache.hits, 1)

    def test_changed_identity(self):
        with checkpoint(self.out, False) as db:
            Cache(db, "demo", {"model": "A", "language": "zh"})
            for data in ({"model": "B", "language": "zh"}, {"model": "A", "language": "en"}):
                with self.assertRaises(ValueError):
                    Cache(db, "demo", data)

    def test_missing_checkpoint(self):
        with self.assertRaises(ValueError):
            with checkpoint(self.root, True):
                self.fail()

    def test_keep_manual_edits(self):
        target = self.root / "clip.json"
        target.write_text("manual")
        with self.assertRaises(ValueError):
            export(self.root, "clip", [self.row])
        self.assertEqual(target.read_text(), "manual")
        self.assertFalse((self.root / "clip.srt").exists())

    def test_webvtt(self):
        self.assertEqual(render([self.row], True),
                         "WEBVTT\n\n1\n00:00:00.020 --> 00:00:02.310\n三 &amp; &lt;test&gt;\n\n")
        self.assertEqual(stamp(360000007, ","), "100:00:00,007")

    def test_silence(self):
        self.assertEqual(render([], True), "WEBVTT\n\n")
        self.assertEqual(render([]), "")

    def test_truncated_wave(self):
        source = self.root / "truncated.wav"
        with wave.open(str(source), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(bytes(3200))
        source.write_bytes(source.read_bytes()[:-16])
        with self.assertRaisesRegex(ValueError, "Truncated"):
            with normalized(source, self.root):
                self.fail()

    def test_wave_fast_path(self):
        source = self.root / "audio.wav"
        with wave.open(str(source), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(bytes(3200))
        with normalized(source, self.root, self.root / "nonexistent") as direct:
            self.assertEqual(direct, source)
