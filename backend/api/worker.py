"""Optional separate worker for an operator-provisioned GPU host. No network client."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event
from time import monotonic
from typing import Protocol

from .contracts import Expression, Result, Task
from .services import ModelServices, Progress


class Worker(Protocol):
    def execute(self, task: Task, progress: Progress, cancel: Event) -> Result: ...


class ProcessWorker:
    """One isolated process per request. Only this process can be cancelled."""
    def execute(self, task: Task, progress: Progress, cancel: Event) -> Result:
        if cancel.is_set():
            raise TimeoutError()
        root = Path(__file__).resolve().parents[2]
        env = {k:v for k,v in os.environ.items() if k.upper() in {
            "PATH","SYSTEMROOT","WINDIR","TMP","TEMP","HOME","USERPROFILE","LOCALAPPDATA",
            "LD_LIBRARY_PATH","CUDA_VISIBLE_DEVICES","HF_HOME","HF_HUB_CACHE"}}
        env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                   HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
        code = ("import sys; sys.path.insert(0,sys.argv[1]); "
                "from backend.api.worker import _child; _child()")
        request = dict(operation=task.operation, detector=task.detector,
                       expression=task.expression.model_dump())
        with (task.folder/"request.json").open("x", encoding="utf8") as file:
            json.dump(request, file)
        deadline = monotonic()+600
        with subprocess.Popen([sys.executable,"-I","-B","-c",code,str(root)],
                              env=env, cwd=task.folder, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as child:
            try:
                while child.poll() is None:
                    if cancel.wait(.1) or monotonic() > deadline:
                        raise TimeoutError()
                    marker = task.folder/"progress"
                    if marker.is_file():
                        value = marker.read_text()
                        if value.isdigit():
                            progress(int(value))
                if child.returncode:
                    raise RuntimeError("Inference worker exited")
                return Result.model_validate_json((task.folder/"result.json").read_bytes())
            finally:
                if child.poll() is None:
                    child.kill()


def _child() -> None:
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Offline cache required")
    import torch
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("Provide one isolated GPU")
    folder = Path.cwd()
    data = json.loads((folder/"request.json").read_bytes())
    task = Task(data["operation"], data["detector"], Expression(**data["expression"]), folder)
    result = ModelServices().run(task, lambda n: (folder/"progress").write_text(str(n)))
    with (folder/"result.json").open("x", encoding="utf8") as file:
        file.write(result.model_dump_json())
