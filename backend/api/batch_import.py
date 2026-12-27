"""Validate untrusted private results before publishing into the existing expiring store."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import io
import math
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image

from backend.batch.protocol import (MEDIA, MAX_RESULT, check, decode_json, encode, hash_file,
                                    materialize, members, profile, sha, unpack)
from ..app.grounding.contracts import Candidate
from ..app.grounding.geometry import Box
from ..app.grounding.images import load_image
from ..app.grounding.spatial import Result as Spatial, plan_query, rank_pairs
from ..app.normalization import normalize_query
from ..app.segmentation.sam21 import Selection, pixel_box, validate_mask
from .contracts import Problem, Result, Task
from .media import FILES, MIB, describe
from .services import DETECTORS, resolve


def number(x):
    return type(x) in (int,float) and math.isfinite(x)


def png(data: bytes, size, mode):
    with Image.open(io.BytesIO(data),formats=["PNG"]) as im:
        check(im.size == size and not im.is_animated and im.mode == mode and data[24] == 8)
        im.load()
        if mode == "L":
            validate_mask(im,size)
        return im.copy()


def candidate(box, label, match, size):
    check(isinstance(label,str) and len(label) <= 300 and number(match) and 0 <= match <= 1)
    check(len(box)==4 and all(number(x) for x in box))
    b = Box(*box)
    check(b.clip(*size) == b)
    return Candidate(b,match,label)


def check_image(task, result, size):
    info = result.details
    check(info["size"]==list(size) and info["detector"]==task.detector)
    if task.operation=="ground":
        check(set(info)=={"detector","size","candidates"})
        hits=info["candidates"]
        check(isinstance(hits,list) and len(hits)<=4096)
        check(result.outcome==("detected" if hits else "not_detected"))
        for hit in hits:
            check(set(hit)=={"label","xyxy","match","normalized"})
            obj=candidate(hit["xyxy"],hit["label"],hit["match"],size)
            check(encode(obj.box.normalized(*size).as_list())==encode(hit["normalized"]))
        return
    plan=plan_query(task.expression.text,task.expression.language)
    check(info["engine"]=="spatial-1" and info["relation"]==plan.relation)
    decision=info["decision"]

    def role(name):
        regions=decision[name]
        check(isinstance(regions,list) and len(regions)<=512)
        candidates=[]
        for r in regions:
            c=r["candidate"]
            candidates.append(candidate([c["box"][k] for k in ("x1","y1","x2","y2")],c["label"],c["score"],size))
        return candidates

    targets,refs=role("targets"),role("references")
    check(len(targets)*len(refs)<=8192)
    ranked=rank_pairs(targets,refs,size,plan.relation)
    check(encode(asdict(ranked))==encode(decision))
    selected=Selection.from_spatial(Spatial(plan,ranked))
    check(info["selection"]==asdict(selected))
    fields={"size","detector","decision","selection","engine","relation"}
    if selected.state=="selected" and task.operation=="segment":
        check(result.outcome in ("segmented","empty_mask"))
        fields.update(("processing_ms","predicted_iou","object_logit"))
        check(number(info["processing_ms"]) and info["processing_ms"]>=0)
        check(all(info[k] is None or number(info[k]) for k in ("predicted_iou","object_logit")))
    else:
        check(result.outcome==selected.state and result.reason==ranked.reason
              and result.clarification==ranked.clarification)
    check(set(info)==fields)


def check_tracking(task: Task, result: Result, archive: Path):
    from evaluation.run_video import decode
    images,fps=decode(task.source,hash_file(task.source))
    size,count=images[0].size,len(images)
    del images
    with ZipFile(archive) as z:
        actual=members(z,193,320*MIB)
        check(z.getinfo("report.json").file_size<=2*MIB)
        doc=decode_json(z.read("report.json"))
        check(doc["version"]=="video-07-v1" and doc["status"]==result.outcome
              and doc["size"]==list(size) and math.isclose(doc["source_fps"],fps,rel_tol=1e-5)
              and doc["language"]==task.expression.language and doc["query_sha256"]==sha(task.expression.text.encode())
              and doc["revision"]==profile()["revision"] and doc["model"]==profile()["sam"]
              and doc["metadata"]=={"detector":task.detector} and doc["grounding"]["state"]=="selected")
        plan=plan_query(task.expression.text,task.expression.language)
        grounding=doc["grounding"]
        check(doc["grammar"]==profile()["grammar"] and doc["engine"]==profile()["spatial"]
              and grounding["relation"]==plan.relation and not grounding["clarification"])
        box=Box(**grounding["normalized"])
        Selection("selected",box,grounding["detector_match"],grounding["spatial_rank"])
        check(grounding["prompt_xyxy"]==pixel_box(box,size).as_list())
        check(encode(result.details)==encode({k:doc[k] for k in
              ("grounding","counts","size","source_fps","timing","metadata")}))
        check(all(n is None or (number(n) and n>=0) for n in doc["timing"].values()))
        rows=doc["frames"]
        check(len(rows)==count and Counter(r["status"] for r in rows)==doc["counts"])
        expected={"report.json"}
        gap=0
        for i,row in enumerate(rows):
            check(row["index"]==i and math.isclose(row["time_s"],i/fps,rel_tol=1e-5))
            if i and result.outcome=="initial_target_missing":
                check(row["status"]=="not_attempted" and not row["artifacts"]
                      and set(row)=={"index","time_s","status","artifacts"})
                continue
            check(row["object_id"]==1 and number(row["processing_ms"]) and row["processing_ms"]>=0)
            names={f"frame-{i:04}.png",f"mask-{i:04}.png"}
            check(set(row["artifacts"])==names)
            expected.update(names)
            for name in names:
                check(z.getinfo(name).file_size<=5*MIB)
                data=z.read(name)
                check(sha(data)==row["artifacts"][name])
                if name.startswith("frame"):
                    png(data,size,"RGB")
                else:
                    mask=png(data,size,"L")
                    bounds=mask.getbbox()
                    check(row["area_px"]==mask.histogram()[255]
                          and row["mask_xyxy"]==(list(bounds) if bounds else None)
                          and row["normalized_xyxy"]==(Box(*bounds).normalized(*size).as_list() if bounds else None))
                    score=row["presence_logit"]
                    check(score is None or number(score))
                    missing=score is not None and score<=0
                    status=("empty_mask" if not bounds else "presence_conflict" if missing else
                            "reappeared_unverified" if gap else "mask_present")
                    gap=gap+1 if missing or not bounds else 0
                    check(row["status"]==status and row["consecutive_missing"]==gap
                          and row["possible_occlusion_or_exit"] is bool(gap))
        check(actual==expected)
        gaps=any(r.get("possible_occlusion_or_exit") for r in rows)
        check(result.outcome==("initial_target_missing" if rows[0]["possible_occlusion_or_exit"]
                               else "completed_with_gaps" if gaps else "completed"))


def inspect_result(task, key, path, expected):
    check(hash_file(path)==expected,"Digest mismatch")
    with ZipFile(path) as z:
        names=members(z,4,MAX_RESULT)
        check(z.getinfo("result.json").file_size<=8*MIB)
        doc=decode_json(z.read("result.json"))
        check(set(doc)=={"request_id","profile","runtime","result","error","artifacts","elapsed_ms"}
              and doc["profile"]==profile() and doc["request_id"]==key
              and number(doc["elapsed_ms"]) and doc["elapsed_ms"]>=0)
        runtime=doc["runtime"]
        check(runtime["detector"]==DETECTORS[task.detector].MODEL_ID)
        check(isinstance(runtime["gpu"],str) and 0<len(runtime["gpu"])<=100)
        if doc["error"] is not None:
            stage=doc["error"]["stage"]
            kind=doc["error"]["kind"]
            check(names=={"result.json"} and doc["result"] is None and not doc["artifacts"]
                  and stage in ("initialization","detector_load","grounding","segmentation","tracking",
                                "video_decode","tracking_export","artifact_export")
                  and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}",kind))
            raise Problem(422,"batch_execution_failed",f"Remote {stage} failed ({kind}). No predictions imported.")
        result=Result.model_validate(doc["result"])
        check(not result.artifacts and all(x is None or isinstance(x,str) for x in
                                           (result.reason,result.clarification)))
        refusal=resolve(task)
        size=None
        if refusal:
            check(result==refusal)
        elif result.outcome=="unsupported_input":
            check(task.detector=="owlv2" and result.reason=="model_token_limit" and not result.details)
        elif task.operation=="track":
            if result.outcome in ("not_detected","clarify","uncertain"):
                check(not result.details)
            else:
                check(result.outcome in ("completed","completed_with_gaps","initial_target_missing"))
        else:
            size=load_image(task.source).size
            check_image(task,result,size)
        kinds={"segmented":["mask","overlay","cutout"],"completed":["tracking"],
               "completed_with_gaps":["tracking"],"initial_target_missing":["tracking"]}.get(result.outcome,[])
        check(set(doc["artifacts"])=={FILES[k] for k in kinds} and names=={"result.json",*doc["artifacts"]})
        for kind in kinds:
            name=FILES[kind]
            target=task.folder/name
            check(z.getinfo(name).file_size <= (320 if kind=="tracking" else 72)*MIB)
            with z.open(name) as src, target.open("xb") as dest:
                for chunk in iter(lambda:src.read(MIB),b""):
                    dest.write(chunk)
            check(hash_file(target)==doc["artifacts"][name])
            if kind=="tracking":
                check_tracking(task,result,target)
            else:
                img=png(target.read_bytes(),size,"L" if kind=="mask" else "RGBA")
                if kind=="mask":
                    check(img.getbbox())
                if kind=="cutout":
                    with Image.open(task.folder/"mask.png") as mask:
                        check(img.getchannel("A").tobytes()==mask.tobytes())
        result.artifacts=[describe(task,k) for k in kinds]
        result.details["batch"]=dict(request_id=key, result_sha256=expected, source="imported_batch",
                                     gpu=runtime["gpu"], elapsed_ms=doc["elapsed_ms"])
        return result


def receive(jobs, request_bytes: bytes, path: Path, digest: str):
    spec,data,key=unpack(request_bytes)
    task=jobs.reserve(spec.operation,spec.detector,spec.expression)
    try:
        materialize(spec,data,task.folder)
        result=inspect_result(task,key,path,digest)
        task.source.unlink()
        text=spec.expression
        response=dict(settings=dict(operation=spec.operation,detector=spec.detector,**text.model_dump()),
                      mime=spec.mime, offset=30+len(MEDIA), size=spec.size, media_sha256=spec.media_sha256,
                      normalization=normalize_query(text.text,text.language),result=result)
        return dict(response,job=jobs.publish_import(task,result))
    finally:
        jobs.discard(task)
