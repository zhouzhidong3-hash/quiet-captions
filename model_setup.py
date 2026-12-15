"""Prepare verified local models. Only the fetch subcommand uses the network."""
import argparse
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
VAD = "silero_vad.onnx"
VAD_SPEC = (643854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6")
# Expected source archive and selected members, each pinned by byte length and SHA-256.
MODELS = {
    "sensevoice": (
        "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2",
        (163002883, '7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e'),
        {
            "tokens.txt":
                (315894, 'f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc'),
            "model.int8.onnx":
                (239233841, 'c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51'),
        },
    ),
    "zipformer-en": (
        "sherpa-onnx-zipformer-small-en-2023-06-26.tar.bz2",
        (112232184, 'c8bff1091c26c49731cddbcd60ef18061142ea11523df1b73bf1b14451b9c15e'),
        {
            "tokens.txt":
                (5048, '49e3c2646595fd907228b3c6787069658f67b17377c60aeb8619c4551b2316fb'),
            "encoder-epoch-99-avg-1.int8.onnx":
                (26015366, '3a6ac78a31cc2c60ca8c1e2e2f43c878fbbcaf051ada4900e0a42ef8ba53d375'),
            "decoder-epoch-99-avg-1.onnx":
                (2092621, '1621a13eaa7f6fc52380f025ee2a6a05b56a87754ab5a0f4f580a3928f3467a2'),
            "joiner-epoch-99-avg-1.int8.onnx":
                (259335, '6b183b6ec656e4d3ca6b86d0aeca992dac14df80aae6b416d7c068d0ff2bd4d7'),
        },
    ),
}


def transfer(source, expected, name, output=None):
    size, digest = expected
    total = 0
    actual = sha256()
    while block := source.read(1024 * 1024):
        total += len(block)
        if total > size:
            raise ValueError(f"{name} exceeds expected size")
        actual.update(block)
        if output is not None:
            output.write(block)
    if total != size or actual.hexdigest() != digest:
        raise ValueError(f"{name} failed size or SHA-256 verification")


def obtain(folder, name, expected, target):
    if folder is None:
        print(f"Fetching {name} ({expected[0]} bytes)", file=sys.stderr, flush=True)
        stream = urlopen(BASE + name, timeout=60)
    else:
        stream = (folder / name).open("rb")
    with stream, target.open("xb") as out:
        transfer(stream, expected, name, out)


def verify(destination, backend):
    for name, expected in {**MODELS[backend][2], VAD: VAD_SPEC}.items():
        path = destination / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular file: {name}")
        with path.open("rb") as stream:
            transfer(stream, expected, name)


def install(destination, backend, folder):
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new model directory or run check")
    archive, spec, files = MODELS[backend]
    prefix = archive.removesuffix(".tar.bz2") + "/"
    wanted = {prefix + name: name for name in files}
    with TemporaryDirectory(dir=destination.parent) as tmp:
        work = Path(tmp)
        stage = work / "ready"
        stage.mkdir()
        obtain(folder, VAD, VAD_SPEC, stage / VAD)
        obtain(folder, archive, spec, work / archive)
        print("Validating model files...", file=sys.stderr, flush=True)
        with tarfile.open(work / archive, "r|bz2") as tar:
            for member in tar:
                if member.name not in wanted:
                    continue
                name = wanted.pop(member.name)
                if not member.isfile() or member.size != files[name][0]:
                    raise ValueError(f"Unexpected archive entry: {name}")
                with tar.extractfile(member) as src, (stage / name).open("xb") as out:
                    transfer(src, files[name], name, out)
        if wanted:
            raise ValueError("Missing required model files")
        destination.mkdir()
        for file in stage.iterdir():
            file.rename(destination / file.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for command, help_text in [
        ("fetch", "Download the upstream model and VAD into a new directory"),
        ("install", "Install from a local archive and VAD without network access"),
        ("check", "Verify model and VAD files without network access"),
    ]:
        sub = commands.add_parser(command, help=help_text)
        sub.add_argument("destination", type=Path)
        sub.add_argument("--backend", choices=MODELS, default="sensevoice")
        if command == "install":
            sub.add_argument("--from-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.action != "check":
            install(args.destination, args.backend, getattr(args, "from_dir", None))
        verify(args.destination, args.backend)
    except (OSError, ValueError, tarfile.TarError, HTTPException, EOFError) as exc:
        parser.error(str(exc))
    print(f"Verified {args.backend} and Silero VAD")


if __name__ == "__main__":
    main()
