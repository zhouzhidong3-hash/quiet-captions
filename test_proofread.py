import json
from pathlib import Path
import tempfile
import unittest

from proofread import differences, apply, load_source, prepare


class Proofreading(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "source.json"
        self.alt = self.root / "other.json"
        self.draft = self.root / "review.json"
        self.out = self.root / "done"
        self.rows = [dict(start_ms=0, end_ms=1000, text="Hello!"),
                     dict(start_ms=1200, end_ms=2500, text="Blue train.")]
        self.src.write_text(json.dumps(self.rows), encoding="utf8")

    def change(self, fn):
        data = json.loads(self.draft.read_text(encoding="utf8"))
        fn(data["edits"])
        self.draft.write_text(json.dumps(data), encoding="utf8")

    def test_compare_and_export(self):
        other = [dict(self.rows[0], text="HELLO"), dict(self.rows[1], text="Blue rain.")]
        self.alt.write_text(json.dumps(other))
        self.assertEqual(prepare(self.src, self.draft, self.alt), (1, 0))
        self.change(lambda rows: rows[0].update(replacement="蓝色 & 雨"))
        self.assertEqual(apply(self.src, self.draft, self.out), 1)
        self.assertIn("蓝色 &amp; 雨", (self.out / "source.vtt").read_text(encoding="utf8"))
        self.assertIn("00:00:01,200 --> 00:00:02,500", (self.out / "source.srt").read_text(encoding="utf8"))
        self.assertEqual(load_source(self.src)[0], self.rows)
        with self.assertRaises(FileExistsError):
            apply(self.src, self.draft, self.out)

    def test_shifted_cues_never_paired(self):
        self.alt.write_text(json.dumps([dict(self.rows[0], end_ms=990)]))
        self.assertEqual(prepare(self.src, self.draft, self.alt), (2, 1))
        self.assertEqual(apply(self.src, self.draft, self.out), 0)
        self.assertEqual(load_source(self.out / "source.json")[0], self.rows)

    def test_word_differences(self):
        self.assertEqual(differences("Bright blue sky!", "BRIGHT gray SKY"),
                         [dict(original="blue", alternative="gray")])
        self.assertEqual(differences("warm tea", "warm green tea"),
                         [dict(original="", alternative="green")])

    def test_duplicate_cue(self):
        prepare(self.src, self.draft)
        self.change(lambda entries: entries.append(entries[0]))
        with self.assertRaises(ValueError):
            apply(self.src, self.draft, self.out)
        self.assertFalse(self.out.exists())

    def test_source_changed(self):
        prepare(self.src, self.draft)
        self.src.write_text("[]")
        with self.assertRaises(ValueError):
            apply(self.src, self.draft, self.out)

    def test_time_changed(self):
        prepare(self.src, self.draft)
        self.change(lambda entries: entries[0].update(time="01:02:03.456"))
        with self.assertRaises(ValueError):
            apply(self.src, self.draft, self.out)

    def test_invalid_replacement(self):
        prepare(self.src, self.draft)
        self.change(lambda entries: entries[0].update(replacement="first\n\nsecond"))
        with self.assertRaises(ValueError):
            apply(self.src, self.draft, self.out)

    def test_overlap(self):
        self.rows[1]["start_ms"] = 500
        self.src.write_text(json.dumps(self.rows))
        with self.assertRaises(ValueError):
            prepare(self.src, self.draft)
