# Quiet Captions

[Report a problem](https://github.com/zhouzhidong3-hash/quiet-captions/issues/new?template=report.yml) · English or 中文. Do not upload private audio, video, voices, transcripts, checkpoints, file paths or model weights.

[中文指南](README.zh-CN.md)

Offline subtitles for local media. The tool detects speech before recognition and saves completed segments so a failed batch can resume. It runs on CPU and does not record a microphone. This is an early CLI release. [Test runs](../../actions/workflows/tests.yml)

## Setup

Use Python 3.12 in a clean environment. Install dependencies with the command below. FFmpeg is optional for mono 16 kHz PCM16 WAV. For other formats install FFmpeg on PATH, pass --ffmpeg PATH, or install imageio-ffmpeg.

    python -m pip install numpy sherpa-onnx

Follow the [official model guide](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) for SenseVoice int8 (2024-07-17) and silero_vad.onnx. Place model.int8.onnx and tokens.txt under model/ and silero_vad.onnx next to captions.py. Check upstream licenses. Weights and recordings are not bundled.

## Run and resume

    python captions.py --model model --vad silero_vad.onnx --out subs clip.mp4 talk.mp3
    python captions.py --model model --vad silero_vad.onnx --out subs --resume clip.mp4 talk.mp3
    python -m unittest -v

Use a new output directory and distinct input stems. The first audio stream is used. Add --language zh, en, ja, ko or yue to override auto. Read SRT in a player, WebVTT in web tools, or JSON for cue boundaries in milliseconds. Exit 1 indicates a failed file. Argument errors exit 2. Review failed filenames on stderr.

Resume repeats decoding to PCM and voice detection. It skips recognition of previously saved segments for matching decoded audio, models, language and runtime version. If settings or a saved subtitle changed, use a fresh directory. Keep the private .quiet.sqlite checkpoint with the output. It contains transcripts and file stems. Use only trusted local files and checkpoints. Do not run simultaneous jobs on the same output.

## Limitations

Normalization needs about 115 MB of temporary space per hour. Split very long media before the 4 GiB WAV limit. Timings are speech regions, not word alignment. Check cutoffs, low volume, overlapping voices, music and multilingual names manually. Tested on Windows with Python 3.12, sherpa-onnx 2.0.1 and FFmpeg 7.1. Sample tests are not accuracy estimates.
