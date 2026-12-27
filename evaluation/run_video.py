"""Private video-07-v1 child process. No review data or annotation imports."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
from time import perf_counter_ns
from zipfile import ZipFile

from PIL import Image

from backend.app.grounding.dino import GroundingDino
from backend.app.grounding.owlv2 import OwlV2
from backend.app.tracking.pipeline import VERSION, elapsed, track, validate_clip
from backend.app.tracking.sam_video import SamVideo

DETECTORS = {"dino": GroundingDino, "owlv2": OwlV2}


def decode(path: Path, expected: str):
    import cv2

    if path.stat().st_size > 64*1024**2 or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Unexpected clip size or digest")
    cap = cv2.VideoCapture(str(path))
    frames = []
    try:
        if not cap.isOpened():
            raise ValueError("Cannot open video")
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        size = tuple(int(cap.get(p)) for p in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
        validate_clip(size, count, fps)
        for _ in range(count):
            ok, bgr = cap.read()
            if not ok or bgr.shape != (size[1], size[0], 3):
                raise ValueError("Truncated video or unexpected frame layout")
            frames.append(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))
        if cap.read()[0]:
            raise ValueError("Extra frames beyond declared length")
    finally:
        cap.release()
    return frames, fps


def archive(folder: Path, report: dict) -> Path:
    path = folder.parent / (folder.parent.name + ".zip")
    names = {"report.json": hashlib.sha256((folder/"report.json").read_bytes()).hexdigest()}
    for row in report["frames"]:
        names.update(row["artifacts"])
    with ZipFile(path, "x") as z:
        for name in sorted(names):
            z.write(folder/name, name)
    with ZipFile(path) as z:
        if z.testzip() or any(hashlib.sha256(z.read(k)).hexdigest() != v for k, v in names.items()):
            raise RuntimeError("Archive verification failed")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--clip", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--execute-video", action="store_true", required=True)
    parser.add_argument("--allow-download", action="store_true")
    args = parser.parse_args()
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "1" or (
            not args.allow_download and os.environ.get("HF_HUB_OFFLINE") != "1"):
        raise RuntimeError("Use the isolated notebook launcher")
    import cv2
    import torch
    import torchvision
    import transformers
    import sys

    query = json.load(sys.stdin)
    detector = DETECTORS[query["detector"]]
    clock = perf_counter_ns()
    frames, fps = decode(args.clip, args.sha)
    settings = dict(decode_ms=elapsed(clock), clip_sha256=args.sha, detector=detector.MODEL_ID,
                    python=platform.python_version(), torch=torch.__version__, cuda=torch.version.cuda,
                    gpu=torch.cuda.get_device_name(0), torchvision=torchvision.__version__,
                    transformers=transformers.__version__, opencv=cv2.__version__,
                    run=args.run.parent.name, precision="fp32", source=query["pins"])

    def load_detector():
        model = detector()
        settings["detector_revision"] = getattr(model.model.config, "_commit_hash", None)
        settings["thresholds"] = dict(box=model.box_threshold, nms=model.nms_threshold,
                                      text=getattr(model, "text_threshold", None))
        model.synchronize()
        return model

    report = track(frames, fps, query["text"], query["language"], load_detector,
                   lambda: SamVideo(allow_download=args.allow_download), args.run, metadata=settings)
    archive(args.run, report)
    print(VERSION, report["status"], report.get("failure_stage"), report.get("error"))


if __name__ == "__main__":
    main()
