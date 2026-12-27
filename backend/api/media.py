"""Bounded private uploads. File paths and public names are never client inputs."""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess

from PIL import Image

from ..app.tracking.pipeline import validate_clip
from .contracts import Artifact, Problem, Task

MIB = 1024**2
IMAGES = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
FFPROBE = shutil.which("ffprobe", path=os.pathsep.join(
    p for p in os.get_exec_path() if Path(p).is_absolute() and Path(p).resolve() != Path.cwd()))
if FFPROBE and Path(FFPROBE).resolve().parent == Path.cwd():
    FFPROBE = None
FILES = {"mask":"mask.png", "overlay":"overlay.png", "cutout":"cutout.png", "tracking":"tracking.zip"}


def invalid() -> Problem:
    return Problem(422, "invalid_media", "Unreadable or unsupported media, dimensions or duration.")


def validate_image(source: Path, mime: str) -> None:
    with Image.open(source, formats=[IMAGES[mime]]) as image:
        # Pillow's single-frame JPEG decoder omits the optional animation fields.
        if (getattr(image, "is_animated", False) or getattr(image, "n_frames", 1) != 1
                or image.width * image.height > 16_000_000):
            raise invalid()
        image.verify()
    with Image.open(source, formats=[IMAGES[mime]]) as image:
        image.load()


def validate_video(source: Path) -> None:
    with source.open("rb") as stream:
        head = stream.read(12)
    if head[4:8] != b"ftyp" or head[8:12] not in (b"isom", b"iso2", b"mp41", b"mp42", b"avc1"):
        raise invalid()
    if not FFPROBE:
        raise Problem(503, "validator_unavailable", "Video validation requires local FFprobe.")
    # Demux only MOV/MP4 on the supplied pipe. No external data references or URL protocols.
    command = [FFPROBE, "-v", "error", "-max_alloc", "67108864", "-protocol_whitelist", "pipe",
               "-f", "mov", "-enable_drefs", "0", "-use_absolute_path", "0",
               "-show_entries", "stream=codec_type,codec_name,width,height,avg_frame_rate,nb_frames,duration",
               "-of", "json", "-i", "pipe:0"]
    try:
        with source.open("rb") as stream:
            result = subprocess.run(command, stdin=stream, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    check=True, timeout=10)
    except (FileNotFoundError, PermissionError):
        raise Problem(503, "validator_unavailable", "Video validator unavailable.") from None
    streams = json.loads(result.stdout)["streams"]
    if len(streams) != 1 or streams[0]["codec_type"] != "video" or streams[0]["codec_name"] != "h264":
        raise invalid()
    video = streams[0]
    fps = float(Fraction(video["avg_frame_rate"]))
    count = int(video["nb_frames"])
    validate_clip((video["width"], video["height"]), count, fps)
    if not abs(float(video["duration"]) - count/fps) <= 0.01:
        raise invalid()


def validate(task: Task, mime: str) -> None:
    try:
        if task.operation == "track":
            validate_video(task.source)
        else:
            validate_image(task.source, mime)
    except Problem:
        raise
    except (OSError, ValueError, TypeError, ArithmeticError, KeyError, SyntaxError, EOFError,
            subprocess.SubprocessError, Image.DecompressionBombError):
        raise invalid() from None


def artifact_path(task: Task, kind: str) -> Path:
    path = task.folder / FILES[kind]
    if (task.folder.is_symlink() or path.is_symlink() or not path.is_file()
            or path.resolve().parent != task.folder.resolve() or path.stat().st_nlink != 1):
        raise Problem(404, "artifact_missing", "Artifact unavailable.")
    return path


def describe(task: Task, kind: str) -> Artifact:
    path = artifact_path(task, kind)
    size = path.stat().st_size
    if not 0 < size <= 320*MIB:
        raise ValueError("Unexpected artifact size")
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(MIB), b""):
            digest.update(block)
    return Artifact(id=secrets.token_hex(16), kind=kind, size=size, sha256=digest.hexdigest(),
                    media_type="application/zip" if kind == "tracking" else "image/png")
