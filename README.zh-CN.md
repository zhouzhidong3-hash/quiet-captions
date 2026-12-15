# Quiet Captions 本地字幕工具

[用中文或英文反馈问题](https://github.com/zhouzhidong3-hash/quiet-captions/issues/new?template=report.yml)。反馈内容会公开，请使用合成示例，去掉私人文件、路径和账号信息。

用 CPU 为本地音视频批量生成 SRT、WebVTT 和带毫秒时间的 JSON。识别前先检测语音。无需麦克风。这是早期命令行版本。

## 安装为命令行工具

在新的 Python 3.12 或更高版本虚拟环境中运行。安装后可在任意目录调用命令。已解压源码时也可在项目根目录运行 python -m pip install .。下文使用安装后的命令。 安装不包含模型或 FFmpeg。

    python -m pip install "https://github.com/zhouzhidong3-hash/quiet-captions/archive/refs/tags/v0.4.0.zip"
    quiet-models --help
    quiet-captions --help
    quiet-proofread --help

## 首次生成字幕

下载前请核对[上游模型信息](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html)和使用许可。准备一个尚不存在的目录名 model。只有 fetch 会联网，从上游 GitHub 下载约 164 MB 的 SenseVoice int8 和 Silero VAD。安装期间建议预留 450 MB 空间。仓库不含模型或录音。

    quiet-models fetch model
    quiet-models check model
    quiet-captions --model model --vad model/silero_vad.onnx --out first-run clip.wav

将 clip.wav 换成自己的音频，生成的字幕在 first-run/clip.srt。单声道 16 kHz PCM16 WAV 可直接处理。其他格式需安装 FFmpeg 并加入 PATH，也可以用 --ffmpeg 指定可执行文件，或安装 imageio-ffmpeg。

离线安装时将[原始模型压缩包](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2)和 [silero_vad.onnx](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx) 放在 bundles 目录，用下面这条命令代替 fetch。

    quiet-models install model --from-dir bundles

程序先核对文件大小和 SHA-256，再提取指定文件，拒绝覆盖已有目录。校验失败可能是下载不完整或上游文件发生变化，请先核对来源。手动安装过模型的用户可以继续用 --model 和 --vad 指定原路径。直接使用源码时可把 quiet-models 换成 python model_setup.py。

## 使用

    quiet-captions --model model --vad model/silero_vad.onnx --out subs clip.mp4 talk.mp3
    quiet-captions --model model --vad model/silero_vad.onnx --out subs --resume clip.mp4 talk.mp3

首次运行请使用新输出目录，输入文件主名不能重复。默认选第一条音轨，自动识别语言。可使用 --language 指定 zh、en、ja、ko 或 yue。单文件失败时继续处理其他文件，最终返回 1。参数错误返回 2。

中断后加 --resume。程序会重新转码和检测语音，复用已识别片段。音频、模型、语言、运行库版本变化或手改字幕发生冲突时，请换新目录。隐藏文件 .quiet.sqlite 含文件主名和识别文本，请妥善保管。只处理可信本地媒体和自己生成的恢复文件，不要并发写同一目录。

每小时素材转码约需 115 MB 临时空间。接近 WAV 的 4 GiB 限制前请先切分。时间戳按语音段生成，没有逐字对齐。低音量、多人重叠、专名和多语混说需要人工校对。测试样本无法代表总体识别准确率。

## 手动校对，不重复跑识别

    quiet-proofread prepare subs/clip.json review.json
    quiet-proofread apply subs/clip.json review.json --out corrected

两步之间只改 review.json 的 replacement 字段，填写完整的新台词，留空保留原文。应用时检查源文件摘要、序号、原文和时间，在新目录输出 SRT、WebVTT 和 JSON。保留原始时间轴，不覆盖已有目录。只需 Python 标准库。校对文件含原文，请勿公开。

## 用两个英语模型交叉检查

使用[英语 Zipformer Small 模型](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-small-en-2023-06-26.tar.bz2)时请核对[上游模型说明](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/offline-transducer/zipformer-transducer-models.html)。两个模型使用相同录音和语音检测模型，输出到不同新目录。

用以下命令下载英语模型和语音检测文件（约 113 MB）。离线时将英语原始压缩包和 VAD 放到 bundles 目录，把第一行替换为 `quiet-models install english --from-dir bundles --backend zipformer-en`。

    quiet-models fetch english --backend zipformer-en
    quiet-captions --model model --language en --no-itn --vad model/silero_vad.onnx --out first clip.wav
    quiet-captions --backend zipformer-en --model english --vad english/silero_vad.onnx --out second clip.wav
    quiet-proofread prepare first/clip.json english-review.json --compare second/clip.json
    quiet-proofread apply first/clip.json english-review.json --out reviewed

--no-itn 关闭 SenseVoice 的逆文本规范化，便于对照用英文单词写出的数字。英语专用模型读取 int8 编码器和连接器、普通解码器和 tokens.txt。不同模型或参数不能共用恢复目录。

执行最后一步前先回听分歧片段，只修改 replacement。对照按完全相同的起止时间配对，忽略标点和大小写。没有配对的原字幕保留供校对，额外候选只计数，不插入。differences 显示归一化后的差异，原句保留在旁边。两个模型可能都听错，不会自动采纳候选。
