"""Loopback API factory. No implicit GPU, remote URL, model download or public docs."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from hashlib import sha256
import re
import secrets
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import unquote

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse, Response
from fastapi.security import HTTPBearer
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from ..app.normalization import LANGUAGES, VERSION, normalize_query
from .contracts import (Capabilities, DetectorName, Error, Expression, Failure,
                        Health, JobView, Normalized, Problem, Result)
from .jobs import Jobs, MAX_ACTIVE, TTL
from .media import FFPROBE, FILES, IMAGES, MIB, validate
from .worker import Worker
from ..batch.protocol import MAX_REQUEST, MAX_RESULT, export
from .batch_import import receive

BASE = "/api/v1"
ORIGINS = [f"http://{host}:{port}" for host in ("127.0.0.1","localhost") for port in (5173,8000)]


def failure(code: int, error: Error):
    return JSONResponse(Failure(error=error).model_dump(), status_code=code,
                        headers={"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff"})


def reject(code: int, name: str, message: str):
    return failure(code, Error(code=name, message=message))


def create_app(token: str, *, worker: Worker | None = None) -> FastAPI:
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise ValueError("Provide a fresh 32–128 character URL-safe API secret")

    @asynccontextmanager
    async def lifespan(app):
        jobs = app.state.jobs = Jobs(worker)
        app.state.imports = asyncio.Semaphore(1)

        async def expire():
            while True:
                await asyncio.sleep(30)
                await run_in_threadpool(jobs.purge)

        timer = asyncio.create_task(expire())
        try:
            yield
        finally:
            timer.cancel()
            with suppress(asyncio.CancelledError):
                await timer
            await run_in_threadpool(jobs.close)

    app = FastAPI(title="SceneSeek AI", version="1.0.0", lifespan=lifespan, docs_url=None,
                  redoc_url=None, openapi_url=BASE+"/openapi.json", redirect_slashes=False,
                  dependencies=[Depends(HTTPBearer(auto_error=False))],
                  responses={n:{"model":Failure} for n in (400,401,403,404,409,413,415,422,429,500,503)})
    app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET","POST","DELETE"],
                       allow_headers=["Authorization","Content-Type","X-Expression","X-Language","X-Detector",
                                      "X-Request-Bytes","X-Result-SHA256"])

    @app.middleware("http")
    async def guard(request: Request, call_next):
        headers = request.headers
        if (len(headers.getlist("host")) != 1 or len(headers.getlist("origin")) > 1
                or not re.fullmatch(r"(localhost|127\.0\.0\.1)(:[0-9]{1,5})?", headers.get("host",""))
                or headers.get("origin") not in [None, *ORIGINS]):
            return reject(403, "origin_denied", "Local requests only.")
        if request.method != "OPTIONS":
            auth = headers.getlist("authorization")
            if len(auth) != 1 or not secrets.compare_digest(auth[0].encode(), ("Bearer "+token).encode()):
                return reject(401, "unauthorized", "Bearer authentication required.")
        if request.url.query:
            return reject(400, "unexpected_query", "URL parameters are not accepted.")
        if request.method == "POST":
            lengths = headers.getlist("content-length")
            if ("transfer-encoding" in headers or "content-encoding" in headers or len(lengths)!=1
                    or not re.fullmatch("[0-9]{1,12}", lengths[0])):
                return reject(400, "length_required", "Use a fixed-size unencoded body.")
            limit = {BASE+"/normalize":4096, BASE+"/video/tracking":64*MIB,
                     BASE+"/batch/export/track":64*MIB,
                     BASE+"/batch/import":MAX_REQUEST+MAX_RESULT}.get(request.url.path,20*MIB)
            if int(lengths[0]) > limit:
                return reject(413, "too_large", "Upload exceeds the endpoint limit.")
            request.state.limit = limit
        try:
            response = await call_next(request)
        except Exception:
            # The guard wraps CORSMiddleware. A failure here would otherwise look
            # like a network outage even to the authenticated Studio origin.
            response = reject(500, "internal_error", "The request could not be completed.")
            origin = headers.get("origin")
            if origin in ORIGINS:
                response.headers["Access-Control-Allow-Origin"] = origin
                response.headers["Vary"] = "Origin"
        response.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
                                 "Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'none'"})
        return response

    @app.exception_handler(Problem)
    async def problem(request, exc):
        return failure(exc.status, exc.error)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return reject(422, "invalid_request", "Check the body and required headers.")

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return reject(exc.status_code, "http_error", "Unavailable route or method.")

    @app.get(BASE+"/health", response_model=Health)
    def health():
        return dict(status="ok", api="v1", mode="local_development" if worker is None else "worker_configured",
                    worker_configured=worker is not None)

    @app.get(BASE+"/capabilities", response_model=Capabilities)
    def capabilities():
        return dict(health(), languages=list(LANGUAGES), grammar=VERSION, spatial="spatial-1",
                    detectors=["dino","owlv2"], segmentation="sam2.1-hiera-tiny", normalization=True,
                    video_validator=bool(FFPROBE), limits=dict(image_bytes=20*MIB, video_bytes=64*MIB,
                    pixels=16_000_000, frames=96, max_active=MAX_ACTIVE, retention_seconds=TTL))

    @app.post(BASE+"/normalize", response_model=Normalized)
    def normalize(expression: Expression):
        return normalize_query(expression.text, expression.language)

    def register(path: str, operation: str, batch=False):
        mimes = ["video/mp4"] if operation=="track" else list(IMAGES)
        body = {"required":True, "content":{mime:{"schema":{"type":"string","format":"binary"}}
                                            for mime in mimes}}

        name = ("export_" if batch else "")+operation
        @app.post(BASE+path, name=name, operation_id=name, status_code=200 if batch else 202,
                  response_model=None if batch else JobView, openapi_extra={"requestBody":body},
                  response_class=Response if batch else JSONResponse,
                  responses={200:{"content":{"application/zip":{}}}} if batch else {})
        async def submit(request: Request, x_detector: DetectorName = Header(),
                         x_expression: str = Header(min_length=1, max_length=3600,
                                                    description="encodeURIComponent(original expression)"),
                         x_language: str = Header(min_length=1, max_length=24)):
            h = request.headers
            if any(len(h.getlist(k))!=1 for k in ("content-type","x-expression","x-language","x-detector")):
                raise Problem(400,"ambiguous_headers","Supply each required header once.")
            mime = h["content-type"].lower()
            if mime not in mimes:
                raise Problem(415,"unsupported_media","Supply a supported binary media type.")
            try:
                if not x_expression.isascii() or re.search(r"%(?![0-9a-fA-F]{2})",x_expression):
                    raise ValueError()
                expression = Expression(text=unquote(x_expression, errors="strict"), language=x_language)
            except ValueError:
                raise Problem(422,"invalid_expression","Provide a UTF-8 percent-encoded expression.") from None
            jobs = request.app.state.jobs
            task = jobs.reserve(operation, x_detector, expression)
            try:
                size = 0
                with task.source.open("xb") as file:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > request.state.limit or size > int(h["content-length"]):
                            raise Problem(413,"too_large","Body exceeds declared or allowed length.")
                        if chunk:
                            await run_in_threadpool(file.write, chunk)
                if not size or size != int(h["content-length"]):
                    raise Problem(400,"invalid_length","Missing or incomplete body.")
                await run_in_threadpool(validate, task, mime)
                if batch:
                    try:
                        data = await run_in_threadpool(export, task, mime)
                    except ValueError:
                        raise Problem(422,"batch_request","Check language and expression.") from None
                    return Response(data, media_type="application/zip", headers={
                        "Content-Disposition":f'attachment; filename="request-{sha256(data).hexdigest()}.zip"'})
                return jobs.submit(task)
            finally:
                jobs.discard(task)

    register("/images/grounding","ground")
    register("/images/spatial","spatial")
    register("/images/segmentation","segment")
    register("/video/tracking","track")
    for op in ("ground","spatial","segment","track"):
        register("/batch/export/"+op,op,True)

    @app.post(BASE+"/batch/import",openapi_extra={"requestBody":{"required":True,
              "content":{"application/octet-stream":{"schema":{"type":"string","format":"binary"}}}}})
    async def batch_import(request: Request, x_request_bytes:int=Header(gt=0,le=MAX_REQUEST),
                           x_result_sha256:str=Header(pattern="^[a-fA-F0-9]{64}$")):
        h=request.headers
        size=int(h["content-length"])
        if (any(len(h.getlist(k))!=1 for k in ("content-type","x-request-bytes","x-result-sha256"))
                or h["content-type"]!="application/octet-stream"
                or not 0<size-x_request_bytes<=MAX_RESULT):
            raise Problem(400,"batch_pair","Expected one request and one result ZIP.")
        if app.state.imports.locked():
            raise Problem(429,"import_busy","Wait for the current verification to finish.")
        async with app.state.imports:
            with TemporaryDirectory(dir=app.state.jobs.root) as tmp:
                path=Path(tmp)/"incoming.zip"
                original=bytearray()
                received=0
                with path.open("xb") as dest:
                    async for block in request.stream():
                        received+=len(block)
                        if received>size:
                            raise Problem(413,"too_large","Invalid batch length.")
                        take=min(len(block),x_request_bytes-len(original))
                        original.extend(block[:take])
                        if block[take:]:
                            await run_in_threadpool(dest.write,block[take:])
                if received!=size:
                    raise Problem(400,"batch_pair","Incomplete exchange.")
                try:
                    return await run_in_threadpool(receive,app.state.jobs,bytes(original),path,x_result_sha256.lower())
                except Problem:
                    raise
                except Exception:
                    raise Problem(422,"batch_integrity","Verification failed. Check both ZIPs, source version and notebook checksum.") from None

    @app.get(BASE+"/jobs/{job_id}", response_model=JobView)
    def status(job_id: str):
        return app.state.jobs.status(job_id)

    @app.delete(BASE+"/jobs/{job_id}", response_model=JobView)
    def cancel(job_id: str):
        return app.state.jobs.cancel(job_id)

    @app.get(BASE+"/jobs/{job_id}/result", response_model=Result)
    def result(job_id: str):
        return app.state.jobs.result(job_id)

    @app.get(BASE+"/jobs/{job_id}/artifacts/{artifact_id}", response_class=StreamingResponse,
             responses={200:{"content":{"image/png":{}, "application/zip":{}}}})
    def download(job_id: str, artifact_id: str):
        jobs = app.state.jobs
        entry, asset, file = jobs.acquire(job_id, artifact_id)
        try:
            digest = sha256()
            for chunk in iter(lambda:file.read(MIB), b""):
                digest.update(chunk)
            if digest.hexdigest() != asset.sha256:
                raise Problem(409, "artifact_changed", "Artifact integrity check failed.")
            file.seek(0)
        except Exception:
            jobs.release(entry, file)
            raise

        class Download(StreamingResponse):
            async def __call__(self, scope, receive, send):
                try:
                    await super().__call__(scope, receive, send)
                finally:
                    jobs.release(entry, file)

        return Download(iter(lambda:file.read(MIB), b""), media_type=asset.media_type,
                        headers={"Content-Length":str(asset.size),
                                 "Content-Disposition":f'attachment; filename="{FILES[asset.kind]}"'})

    return app
