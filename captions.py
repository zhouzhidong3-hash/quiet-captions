"""Offline speech-gated subtitles from local audio and video."""
import argparse
import sys
from media_io import Cache, checkpoint, digest, export, normalized
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx as so

RATE = 16000


def segments(src, model):
    cfg = so.VadModelConfig()
    cfg.silero_vad.model = str(model)
    cfg.silero_vad.min_silence_duration = 0.45
    cfg.silero_vad.min_speech_duration = 0.22
    cfg.silero_vad.max_speech_duration = 15
    cfg.sample_rate = RATE
    cfg.num_threads = 1
    vad = so.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)
    while True:
        raw = src.readframes(512)
        if raw:
            x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
            vad.accept_waveform(np.pad(x, (0, 512 - len(x))))
        else:
            vad.flush()
        while not vad.empty():
            part = vad.front
            yield part.start, np.asarray(part.samples, dtype=np.float32)
            vad.pop()
        if not raw:
            break


def transcribe(path, vad, engine, cache):
    rows = []
    with wave.open(str(path), "rb") as src:
        if src.getparams()[:3] != (1, 2, RATE):
            raise ValueError("Expected 16 kHz mono PCM16 WAV")
        frames = src.getnframes()
        for pos, samples in segments(src, vad):
            def recognize():
                stream = engine.create_stream()
                # Give ASR the original edges that the speech detector may trim.
                resume = src.tell()
                src.setpos(max(0, pos - 4000))
                raw = src.readframes(min(frames, pos + len(samples) + 4000) - src.tell())
                src.setpos(resume)
                speech = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
                # Normalize leading/trailing quiet samples across different block alignments.
                active = np.flatnonzero(np.abs(speech) > 0.01)
                if not active.size:
                    return ""
                left = max(0, active[0] - 1600)
                right = active[-1] + 1601
                stream.accept_waveform(RATE, speech[left:right])
                engine.decode_stream(stream)
                return ' '.join(stream.result.text.split())
            text = cache.decode(pos, len(samples), recognize)
            start = max(rows[-1]["end_ms"] if rows else 0, pos // 16)
            end = min(frames, pos + len(samples)) // 16
            if text and end > start:
                rows.append(dict(start_ms=start, end_ms=end, text=text))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio", nargs="+", type=Path)
    p.add_argument("--model", required=True, type=Path)
    p.add_argument("--vad", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--language", choices=["auto", "zh", "en", "ja", "ko", "yue"], default="auto")
    p.add_argument("--ffmpeg", type=Path, help="Local FFmpeg executable")
    p.add_argument("--resume", action="store_true", help="Reuse recognized speech in --out")
    args = p.parse_args()
    model = args.model / "model.int8.onnx"
    tokens = args.model / "tokens.txt"
    if not all(x.is_file() for x in [model, tokens, args.vad, *args.audio]):
        p.error("Missing model, tokens, VAD or audio")
    if len({x.stem.casefold() for x in args.audio}) != len(args.audio):
        p.error("Output names collide")
    if args.out.exists() and not args.resume:
        p.error("Choose a new output directory")
    engine = so.OfflineRecognizer.from_sense_voice(
        model=str(model), tokens=str(tokens), language=args.language, num_threads=2, use_itn=True)
    settings = dict(version=1, language=args.language, runtime=so.__version__,
                    model=digest(model), tokens=digest(tokens), vad=digest(args.vad))
    failures = 0
    with checkpoint(args.out, args.resume) as db:
        for path in args.audio:
            try:
                with normalized(path, args.out, args.ffmpeg) as wav:
                    cache = Cache(db, path.stem, dict(settings, audio=digest(wav)))
                    rows = transcribe(wav, args.vad, engine, cache)
                    export(args.out, path.stem, rows)
                    print(f"{path.name}: {len(rows)} cues, {cache.hits} cached segments")
            except (OSError, ValueError, RuntimeError, wave.Error, EOFError) as exc:
                print(f"{path.name}: {exc}", file=sys.stderr)
                failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
