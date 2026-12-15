# Quiet Captions

[Report a problem](https://github.com/zhouzhidong3-hash/quiet-captions/issues/new?template=report.yml) · English or 中文. Do not upload private audio, video, voices, transcripts, checkpoints, file paths or model weights.

[中文指南](README.zh-CN.md)

Offline subtitles for local media. The tool detects speech before recognition and saves completed segments so a failed batch can resume. It runs on CPU and does not record a microphone. This is an early CLI release. [Test runs](../../actions/workflows/tests.yml)

## Install the commands

Use a fresh Python 3.12+ virtual environment. Once installed, the commands work outside the repository. From an extracted release, use python -m pip install . instead. Examples below use the installed commands. Models and FFmpeg are separate.

    python -m pip install "https://github.com/zhouzhidong3-hash/quiet-captions/archive/refs/tags/v0.4.0.zip"
    quiet-models --help
    quiet-captions --help
    quiet-proofread --help

## First subtitles

Review the [SenseVoice model information](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) and upstream licenses before downloading. Use a new folder called model. Only fetch contacts the upstream GitHub release. It downloads about 164 MB for the int8 recognizer and Silero VAD. Allow 450 MB free during setup. Models and recordings are not included.

    quiet-models fetch model
    quiet-models check model
    quiet-captions --model model --vad model/silero_vad.onnx --out first-run clip.wav

Replace clip.wav with your file. Look for first-run/clip.srt. Mono 16 kHz PCM16 WAV works directly. For other formats install FFmpeg on PATH, pass --ffmpeg PATH, or install imageio-ffmpeg.

For offline setup, put [the original archive](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2) and [silero_vad.onnx](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx) in a local folder called bundles. Run this **instead of fetch**.

    quiet-models install model --from-dir bundles

The installer checks file sizes and SHA-256 against the tested release before unpacking selected files. Existing destinations are refused. A check failure can mean an incomplete download or an upstream change. Check the source before trying again. For an existing manual setup, keep passing your own --model and --vad paths. To use the setup tool directly from source, substitute python model_setup.py for quiet-models.

## Run and resume

    quiet-captions --model model --vad model/silero_vad.onnx --out subs clip.mp4 talk.mp3
    quiet-captions --model model --vad model/silero_vad.onnx --out subs --resume clip.mp4 talk.mp3

Use a new output directory and distinct input stems. The first audio stream is used. Add --language zh, en, ja, ko or yue to override auto. Read SRT in a player, WebVTT in web tools, or JSON for cue boundaries in milliseconds. Exit 1 indicates a failed file. Argument errors exit 2. Review failed filenames on stderr.

Resume repeats decoding to PCM and voice detection. It skips recognition of previously saved segments for matching decoded audio, models, language and runtime version. If settings or a saved subtitle changed, use a fresh directory. Keep the private .quiet.sqlite checkpoint with the output. It contains transcripts and file stems. Use only trusted local files and checkpoints. Do not run simultaneous jobs on the same output.

## Proofread without running recognition again

    quiet-proofread prepare subs/clip.json review.json
    quiet-proofread apply subs/clip.json review.json --out corrected

Between commands, edit only the **replacement** fields in review.json. Type the complete corrected line. An empty field keeps the original. The second command creates new SRT, WebVTT and JSON files with the original cue times. It checks the source SHA-256, cue numbers, original text and timestamps. It refuses an existing output directory. Keep review files private. These commands use only Python's standard library.

## Compare two English passes

For an independent second opinion, use the [small English Zipformer archive](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-small-en-2023-06-26.tar.bz2). See [upstream documentation](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/offline-transducer/zipformer-transducer-models.html) for model details. Use the same audio and VAD for both runs, with fresh output folders.

Fetch the English model and VAD into a new directory (about 113 MB). For offline setup put the original Zipformer archive and VAD in bundles and replace the first line with `quiet-models install english --from-dir bundles --backend zipformer-en`.

    quiet-models fetch english --backend zipformer-en
    quiet-captions --model model --language en --no-itn --vad model/silero_vad.onnx --out first clip.wav
    quiet-captions --backend zipformer-en --model english --vad english/silero_vad.onnx --out second clip.wav
    quiet-proofread prepare first/clip.json english-review.json --compare second/clip.json
    quiet-proofread apply first/clip.json english-review.json --out reviewed

The optional --no-itn disables SenseVoice inverse text normalization. This helps compare spoken numbers to written-out references. The English-only backend uses the int8 encoder and joiner, standard decoder and tokens.txt. Do not mix checkpoints from different settings.

Before applying, listen to the marked sections and fill in replacement for changes you want. For instance, if one pass says “blue train” and another says “blue rain”, use the audio to decide. No suggestion is automatically accepted. Comparison pairs exact start/end times, ignores punctuation and case, and lists unmatched primary cues without suggestions. Extra alternative cues are counted but never inserted. The differences list uses normalized tokens, so check both full lines for spelling and punctuation. Agreement does not guarantee accuracy.

## Limitations

Normalization needs about 115 MB of temporary space per hour. Split very long media before the 4 GiB WAV limit. Timings are speech regions, not word alignment. Check cutoffs, low volume, overlapping voices, music and multilingual names manually. Tested on Windows with Python 3.12, sherpa-onnx 2.0.1 and FFmpeg 7.1. Sample tests are not accuracy estimates.
