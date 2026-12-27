"""Shared byte contract. No paths, URLs, secrets, executable payloads or labels in requests."""
from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from pydantic import Field

from backend.api.contracts import Contract, DetectorName, Expression, Operation, Task
from backend.api.media import IMAGES, MIB, validate
from backend.app.normalization import LANGUAGES
from backend.app.segmentation.sam21 import MODEL, REVISION

VERSION = "batch-08c-v2"
ROOT = Path(__file__).resolve().parents[2]
CODE = (
    "backend/__init__.py", "backend/app/__init__.py", "backend/app/normalization.py",
    "backend/app/grounding/__init__.py", "backend/app/grounding/contracts.py",
    "backend/app/grounding/geometry.py", "backend/app/grounding/images.py",
    "backend/app/grounding/spatial.py", "backend/app/grounding/dino.py", "backend/app/grounding/owlv2.py",
    "backend/app/segmentation/__init__.py", "backend/app/segmentation/sam21.py",
    "backend/app/segmentation/render.py", "backend/app/tracking/__init__.py",
    "backend/app/tracking/sam_video.py", "backend/app/tracking/pipeline.py",
    "backend/api/__init__.py", "backend/api/contracts.py", "backend/api/media.py",
    "backend/api/services.py", "backend/batch/__init__.py", "backend/batch/protocol.py",
    "backend/batch/execution.py", "evaluation/__init__.py", "evaluation/run_video.py",
)
MANIFEST = "sceneseek-request.json"
MEDIA = "media.bin"
MAX_REQUEST = 65*MIB
MAX_RESULT = 330*MIB


def check(ok, message="Invalid batch exchange"):
    if not ok:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(MIB), b""):
            h.update(block)
    return h.hexdigest()


def encode(data) -> bytes:
    return json.dumps(data, allow_nan=False, sort_keys=True, separators=(",",":")).encode()


def decode_json(data: bytes):
    def unique(pairs):
        obj = dict(pairs)
        check(len(obj) == len(pairs))
        return obj
    doc = json.loads(data, object_pairs_hook=unique)
    check(isinstance(doc, dict))
    encode(doc)  # reject non-finite JSON numbers
    return doc


def sources():
    return {k:(ROOT/k).read_bytes().replace(b"\r\n",b"\n") for k in CODE}


def profile():
    return dict(version=VERSION, source_sha256=sha(encode({k:sha(v) for k,v in sources().items()})),
                sam=MODEL, revision=REVISION, grammar="local-grammar-2", spatial="spatial-1")


def write_member(z: ZipFile, name: str, content: bytes):
    entry = ZipInfo(name, date_time=(2026,1,1,0,0,0))
    entry.create_system, entry.external_attr = 3, 0o100600 << 16
    z.writestr(entry, content, compress_type=ZIP_STORED)


def members(z: ZipFile, count: int, limit: int):
    infos = z.infolist()
    check(0 < len(infos) <= count and len(set(z.namelist())) == len(infos))
    check(sum(i.file_size for i in infos) <= limit)
    for i in infos:
        check(i.orig_filename == i.filename and re.fullmatch(r"[a-z0-9.-]{1,50}", i.filename)
              and not i.filename.startswith(".") and not i.flag_bits and i.compress_type == ZIP_STORED
              and i.file_size == i.compress_size and not i.is_dir()
              and (i.external_attr >> 16) & 0o170000 in (0, 0o100000))
    return set(z.namelist())


class RequestSpec(Contract):
    operation: Operation
    detector: DetectorName
    expression: Expression
    mime: str
    size: int = Field(gt=0, le=64*MIB)
    media_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    profile: dict


def pack(spec: RequestSpec, data: bytes) -> bytes:
    check(spec.expression.language in LANGUAGES and spec.expression.text.strip())
    check(spec.profile == profile() and spec.media_sha256 == sha(data) and spec.size == len(data))
    check(spec.mime == "video/mp4" if spec.operation == "track" else
          spec.mime in IMAGES and spec.size <= 20*MIB)
    stream = io.BytesIO()
    with ZipFile(stream,"w") as z:
        write_member(z, MEDIA, data)
        write_member(z, MANIFEST, encode(spec.model_dump()))
    return stream.getvalue()


def export(task: Task, mime: str) -> bytes:
    data = task.source.read_bytes()
    return pack(RequestSpec(operation=task.operation, detector=task.detector, expression=task.expression,
                            mime=mime, size=len(data), media_sha256=sha(data), profile=profile()), data)


def unpack(source: bytes | Path, expected: str | None = None) -> tuple[RequestSpec,bytes,str]:
    if isinstance(source,Path) and source.is_dir():
        paths = [source/MANIFEST,source/MEDIA]
        check(all(p.is_file() and not p.is_symlink() for p in paths))
        check(paths[0].stat().st_size <= 16384 and paths[1].stat().st_size <= 64*MIB)
        metadata, data = (p.read_bytes() for p in paths)
        original = None
    else:
        if isinstance(source, Path):
            check(not source.is_symlink() and source.stat().st_size <= MAX_REQUEST)
            source = source.read_bytes()
        check(len(source) <= MAX_REQUEST)
        original = sha(source)
        with ZipFile(io.BytesIO(source)) as z:
            check(members(z,2,MAX_REQUEST) == {MANIFEST,MEDIA} and z.getinfo(MANIFEST).file_size <= 16384)
            metadata, data = z.read(MANIFEST), z.read(MEDIA)
    spec = RequestSpec.model_validate(decode_json(metadata))
    check(metadata == encode(spec.model_dump()))
    request_id = sha(pack(spec,data))
    check(original in (None,request_id) and expected in (None,request_id), "Request checksum mismatch")
    return spec,data,request_id


def materialize(spec: RequestSpec, data: bytes, folder: Path) -> Task:
    task = Task(spec.operation,spec.detector,spec.expression,folder)
    with task.source.open("xb") as stream:
        stream.write(data)
    validate(task,spec.mime)
    return task
