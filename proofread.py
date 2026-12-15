"""Prepare an editable cue list, then export reviewed subtitles without ASR."""
import argparse
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

if __package__:
    from .media_io import export, stamp
else:
    from media_io import export, stamp


def load_source(path):
    raw = path.read_bytes()
    rows = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array of captions")
    previous = 0
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            raise ValueError(f"Invalid text at cue {index}")
        start, end = row.get("start_ms"), row.get("end_ms")
        if type(start) is not int or type(end) is not int or not previous <= start < end:
            raise ValueError(f"Invalid times at cue {index}")
        previous = end
    return rows, hashlib.sha256(raw).hexdigest()


def words(text):
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())


def differences(original, suggestion):
    left, right = words(original), words(suggestion)
    return [dict(original=" ".join(left[a:b]), alternative=" ".join(right[c:d]))
            for kind, a, b, c, d in SequenceMatcher(None, left, right, autojunk=False).get_opcodes()
            if kind != "equal"]


def prepare(source, draft, alternative=None):
    rows, signature = load_source(source)
    other = {}
    if alternative:
        guesses, _ = load_source(alternative)
        other = {(r["start_ms"], r["end_ms"]): r["text"] for r in guesses}
    edits = []
    for i, row in enumerate(rows, 1):
        key = row["start_ms"], row["end_ms"]
        suggestion = other.pop(key, None)
        if alternative and suggestion is not None and words(row["text"]) == words(suggestion):
            continue
        edits.append(dict(cue=i, time=stamp(key[0], "."), original=row["text"],
                          alternative=suggestion,
                          differences=differences(row["text"], suggestion) if suggestion is not None else [],
                          replacement=""))
    result = dict(source_sha256=signature, unmatched_alternatives=len(other), edits=edits)
    with draft.open("x", encoding="utf8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return len(edits), len(other)


def apply(source, draft, destination):
    rows, signature = load_source(source)
    changes = json.loads(draft.read_text(encoding="utf-8-sig"))
    if not isinstance(changes, dict) or changes.get("source_sha256") != signature:
        raise ValueError("Source JSON changed. Prepare a new review file.")
    if not isinstance(changes.get("edits"), list):
        raise ValueError("Expected an edits array")
    seen = set()
    count = 0
    for edit in changes["edits"]:
        n = edit.get("cue") if isinstance(edit, dict) else None
        if type(n) is not int or not 1 <= n <= len(rows) or n in seen:
            raise ValueError("Invalid or repeated cue number")
        seen.add(n)
        row = rows[n - 1]
        if edit.get("original") != row["text"] or edit.get("time") != stamp(row["start_ms"], "."):
            raise ValueError(f"Original or time changed at cue {n}")
        replacement = edit.get("replacement")
        if not isinstance(replacement, str) or len(replacement.splitlines()) > 1 or "\x00" in replacement:
            raise ValueError(f"Expected one line of text at cue {n}")
        if replacement.strip():
            row["text"] = replacement.strip()
            count += 1
    destination.mkdir(parents=True, exist_ok=False)
    export(destination, source.stem, rows)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("prepare", help="Create a new review JSON")
    create.add_argument("source", type=Path)
    create.add_argument("draft", type=Path)
    create.add_argument("--compare", type=Path, help="Show word differences at matching cue times")
    save = commands.add_parser("apply", help="Apply explicit replacements to a new directory")
    save.add_argument("source", type=Path)
    save.add_argument("draft", type=Path)
    save.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            n, extra = prepare(args.source, args.draft, args.compare)
            print(f"{n} cues to review, {extra} unmatched alternatives. Edit replacement fields only.")
        else:
            print(f"{apply(args.source, args.draft, args.out)} replacements exported")
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
