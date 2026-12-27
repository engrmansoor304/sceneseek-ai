"""Private notebook worker. Only the explicit GPU branch may construct models."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import re
from time import perf_counter
from zipfile import ZipFile

from backend.api.media import FILES, MIB
from backend.api.services import DETECTORS, ModelServices
from backend.app.segmentation.sam21 import Sam21
from backend.app.tracking.sam_video import SamVideo
from .protocol import (MANIFEST, MAX_RESULT, VERSION, check, encode, hash_file, materialize,
                       profile, unpack, write_member)


def locate(inputs: Path, expected: str) -> Path:
    check(re.fullmatch("[a-f0-9]{64}", expected), "Expected request SHA-256")
    candidates = list(inputs.rglob(f"request-{expected}.zip"))
    candidates.extend(p.parent for p in inputs.rglob(MANIFEST))
    for candidate in candidates:
        try:
            unpack(candidate, expected)
        except Exception:
            continue
        return candidate
    raise ValueError("No matching private request. Verify digest, request and source version.")


def package_result(task, request_id: str, service: ModelServices, runtime: dict, path: Path):
    stage = "initialization"

    def progress(n):
        nonlocal stage
        if task.operation == "track":
            stage = "video_decode" if n == 10 else "tracking" if n < 90 else "tracking_export"
        else:
            stage = "detector_load" if n < 30 else "grounding" if n < 55 else "segmentation"

    record = dict(profile=profile(), request_id=request_id, runtime=runtime,
                  result=None, error=None, artifacts={})
    start = perf_counter()
    try:
        result = service.run(task, progress)
        stage = "artifact_export"
        kinds = {"segmented":["mask","overlay","cutout"],"completed":["tracking"],
                 "initial_target_missing":["tracking"],"completed_with_gaps":["tracking"]}
        files = [task.folder/FILES[k] for k in kinds.get(result.outcome,())]
        check(all(p.is_file() and not p.is_symlink() and p.stat().st_size <= 320*MIB for p in files))
        check(sum(p.stat().st_size for p in files) <= 320*MIB)
        record["artifacts"] = {p.name:hash_file(p) for p in files}
        record["result"] = result.model_dump()
        check(len(encode(record)) < 8*MIB)
    except Exception as exc:
        files = []
        record.update(result=None, artifacts={}, error=dict(stage=stage, kind=type(exc).__name__))
    record["elapsed_ms"] = (perf_counter()-start)*1000
    with ZipFile(path,"x") as z:
        write_member(z,"result.json",encode(record))
        for p in files:
            z.write(p,p.name)
    with ZipFile(path) as z:
        check(path.stat().st_size <= MAX_RESULT and z.testzip() is None)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--request",required=True)
    parser.add_argument("--execute",action="store_true")
    parser.add_argument("--allow-download",action="store_true")
    args = parser.parse_args()
    source = locate(args.inputs,args.request)
    spec,data,key = unpack(source,args.request)
    args.output.mkdir(parents=True,exist_ok=False)
    task = materialize(spec,data,args.output)
    del data
    print("Validated",VERSION,key,spec.operation,spec.detector,spec.expression.language,flush=True)
    if not args.execute:
        return
    check(os.environ.get("CUDA_VISIBLE_DEVICES")=="1")
    check(args.allow_download or os.environ.get("HF_HUB_OFFLINE")=="1")
    import torch
    import torchvision
    import transformers
    check(torch.cuda.is_available() and torch.cuda.device_count()==1)
    runtime = dict(python=platform.python_version(), torch=str(torch.__version__),
                   torchvision=str(torchvision.__version__), transformers=transformers.__version__,
                   cuda=torch.version.cuda, gpu=torch.cuda.get_device_name(0), precision="fp32",
                   detector=DETECTORS[task.detector].MODEL_ID)

    def detector():
        adapter = DETECTORS[task.detector]()
        runtime.update(detector_revision=getattr(adapter.model.config,"_commit_hash",None),
                       thresholds=dict(box=adapter.box_threshold, nms=adapter.nms_threshold,
                                       text=getattr(adapter,"text_threshold",None)))
        return adapter

    service = ModelServices({task.detector:detector},
                            lambda:Sam21(allow_download=args.allow_download),
                            lambda:SamVideo(allow_download=args.allow_download))
    path = args.output/("result-"+key+".zip")
    doc = package_result(task,key,service,runtime,path)
    print("Outcome",doc["error"] or doc["result"]["outcome"])
    print("Private result",path)
    print("Result SHA-256",hash_file(path))


if __name__ == "__main__":
    main()
