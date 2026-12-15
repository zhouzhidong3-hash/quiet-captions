"""Tiny local fixtures exercise the model setup path without real downloads."""
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import model_setup as setup


def spec(data):
    return len(data), hashlib.sha256(data).hexdigest()


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = self.root / "new model"
        self.archive = self.root / "sample.tar.bz2"
        self.vad = self.root / setup.VAD
        self.vad.write_bytes(b"vad")
        with tarfile.open(self.archive, "w:bz2") as tar:
            for name in ("sample/weights", "sample/test.wav", "../ignored"):
                entry = tarfile.TarInfo(name)
                entry.size = 4
                tar.addfile(entry, io.BytesIO(b"data"))
        self.members = {"weights": spec(b"data")}
        self.profile = (self.archive.name, spec(self.archive.read_bytes()), self.members)
        self.enterContext(patch.dict(setup.MODELS, {"test": self.profile}))
        self.enterContext(patch.object(setup, "VAD_SPEC", spec(b"vad")))
        self.net = self.enterContext(patch.object(setup, "urlopen", side_effect=AssertionError))

    def test_install_and_check_without_network(self):
        setup.install(self.target, "test", self.root)
        setup.verify(self.target, "test")
        self.assertEqual({p.name for p in self.target.iterdir()}, {"weights", setup.VAD})
        self.assertFalse((self.root / "ignored").exists())
        with self.assertRaises(ValueError):
            setup.install(self.target, "test", None)
        (self.target / "weights").write_bytes(b"oops")
        with self.assertRaisesRegex(ValueError, "verification"):
            setup.verify(self.target, "test")
        self.net.assert_not_called()

    def test_fetch_only_expected_urls(self):
        urls = {setup.BASE + self.archive.name: self.archive, setup.BASE + setup.VAD: self.vad}
        self.net.side_effect = lambda url, timeout: urls[url].open("rb")
        setup.install(self.target, "test", None)
        setup.verify(self.target, "test")
        self.assertEqual(self.net.call_count, 2)

    def test_bad_archive_never_parsed(self):
        self.archive.write_bytes(b"wrong")
        with patch.object(tarfile, "open", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "verification"):
                setup.install(self.target, "test", self.root)
        self.assertEqual(set(self.root.iterdir()), {self.vad, self.archive})

    def test_member_integrity_and_missing_member(self):
        self.members["weights"] = spec(b"oops")
        with self.assertRaisesRegex(ValueError, "verification"):
            setup.install(self.target, "test", self.root)
        self.members["weights"] = spec(b"data")
        self.members["other"] = spec(b"more")
        with self.assertRaisesRegex(ValueError, "Missing"):
            setup.install(self.target, "test", self.root)
        self.assertFalse(self.target.exists())

    def test_oversized_vad(self):
        self.vad.write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "exceeds"):
            setup.install(self.target, "test", self.root)
        self.assertFalse(self.target.exists())
