"""Local media normalization, checkpointing and protected exports."""
from contextlib import contextmanager, closing
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import wave


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def converter(binary):
    if binary:
        return str(Path(binary).resolve(strict=True))
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as exc:
        raise ValueError("Install FFmpeg or pass --ffmpeg PATH") from exc


@contextmanager
def normalized(source, folder, binary=None):
    try:
        with wave.open(str(source), "rb") as f:
            direct = f.getparams()[:3] == (1, 2, 16000) and f.getnframes() > 0
    except (wave.Error, EOFError):
        direct = False
    if direct:
        with wave.open(str(source), "rb") as f:
            f.setpos(f.getnframes() - 1)
            if len(f.readframes(1)) != 2:
                raise ValueError("Truncated PCM WAV")
        yield source
        return
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        wav = Path(tmp) / "audio.wav"
        cmd = [converter(binary), "-nostdin", "-hide_banner", "-loglevel", "error",
               "-n", "-xerror", "-protocol_whitelist", "file", "-i", str(source.resolve()),
               "-map", "0:a:0", "-vn", "-af", "aresample=async=1:first_pts=0",
               "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)]
        result = subprocess.run(cmd, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError(result.stderr.decode("utf8", "replace")[-600:] or "Conversion failed")
        with wave.open(str(wav), "rb") as f:
            if f.getnframes() == 0:
                raise ValueError("No audio frames")
        yield wav


@contextmanager
def checkpoint(folder, resume):
    path = folder / ".quiet.sqlite"
    if resume:
        if not path.is_file() or path.is_symlink():
            raise ValueError("No local checkpoint in this directory")
    else:
        folder.mkdir(parents=True, exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        if not resume:
            db.executescript("""
                CREATE TABLE jobs (stem TEXT PRIMARY KEY, fingerprint TEXT NOT NULL);
                CREATE TABLE cues (stem TEXT, start INTEGER, frames INTEGER, text TEXT,
                                   PRIMARY KEY (stem, start, frames));
            """)
        yield db


class Cache:
    def __init__(self, db, stem, identity):
        self.db = db
        self.stem = stem
        self.hits = 0
        key = json.dumps(identity, sort_keys=True)
        with db:
            db.execute("INSERT OR IGNORE INTO jobs VALUES (?,?)", (stem, key))
            saved = db.execute("SELECT fingerprint FROM jobs WHERE stem=?", (stem,)).fetchone()
            if saved[0] != key:
                raise ValueError(f"{stem}: audio, model or settings changed. Choose a new --out")

    def decode(self, start, frames, compute):
        key = self.stem, start, frames
        row = self.db.execute("SELECT text FROM cues WHERE stem=? AND start=? AND frames=?", key).fetchone()
        if row:
            self.hits += 1
            return row[0]
        text = compute()
        with self.db:
            self.db.execute("INSERT INTO cues VALUES (?,?,?,?)", (*key, text))
        return text


def stamp(ms, separator):
    seconds, ms = divmod(ms, 1000)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{ms:03}"


def render(rows, vtt=False):
    parts = ["WEBVTT\n\n"] if vtt else []
    sep = "." if vtt else ","
    for i, row in enumerate(rows, 1):
        start, end = stamp(row["start_ms"], sep), stamp(row["end_ms"], sep)
        text = row["text"]
        if vtt:
            text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        parts.append(f"{i}\n{start} --> {end}\n{text}\n\n")
    return "".join(parts)


def export(folder, stem, rows):
    outputs = {"srt": render(rows), "vtt": render(rows, True),
               "json": json.dumps(rows, ensure_ascii=False, indent=2)}
    pending = []
    for ext, content in outputs.items():
        path = folder / f"{stem}.{ext}"
        data = content.encode("utf8")
        if path.is_symlink() or (path.exists() and path.read_bytes() != data):
            raise ValueError(f"Refusing to overwrite {path.name}. Choose a new --out")
        if not path.exists():
            pending.append((path, data))
    for path, data in pending:
        with path.open("xb") as f:
            f.write(data)
