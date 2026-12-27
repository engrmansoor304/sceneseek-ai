"""Offline ASGI integration. Never connects to a listener or reads research files."""
import asyncio
import hashlib
import io
import os
from pathlib import Path
import secrets
import struct
import zlib
import subprocess
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch
from urllib.parse import quote
from zipfile import ZipFile

import httpx
from PIL import Image

from backend.api import media
from backend.api.main import BASE, create_app
from backend.api.contracts import Expression, Result, Task
from backend.api.worker import ProcessWorker
from backend.api.services import ModelServices
from backend.app.grounding.contracts import Candidate
from backend.app.grounding.geometry import Box
from backend.app.grounding.owlv2 import UnsupportedTextLength
from backend.app.segmentation.sam21 import Prediction, Sam21
from backend.app.tracking.sam_video import Observation


def image_bytes(fmt="PNG", size=(80,40)):
    buf = io.BytesIO()
    Image.new("RGB",size,"navy").save(buf, format=fmt)
    return buf.getvalue()


def clip():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"fixture.mp4"
        subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","color=blue:s=80x40:r=10:d=0.4",
                        "-an","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(path)],
                       check=True, timeout=15)
        return path.read_bytes()


TARGET = Candidate(Box(10,10,30,30),.7,"cup")
REF = Candidate(Box(45,10,60,30),.9,"book")
TEXT = "cup left of book"


class Doubles:
    def __init__(self):
        self.detector = Mock()
        self.detector.detect.side_effect = lambda image, query: [REF] if query=="book" else [TARGET]
        self.predictor = Mock()
        self.mask = Image.new("L",(80,40))
        self.mask.paste(255,(10,10,30,30))
        self.predictor.predict.return_value = Prediction(self.mask,.8,3.)
        self.stream = Mock()
        self.stream.step.side_effect = [Observation(i,1,self.mask,2.) for i in range(4)]
        self.factories = {name:Mock(return_value=self.detector) for name in ("dino","owlv2")}
        self.service = ModelServices(self.factories,lambda:Sam21(factory=lambda:self.predictor),
                                     lambda:self.stream)
        self.calls = 0

    def execute(self, task, progress, cancel):
        self.calls += 1
        return self.service.run(task, progress)


class API(unittest.IsolatedAsyncioTestCase):
    def worker(self):
        return None

    async def asyncSetUp(self):
        self.token = secrets.token_urlsafe(32)
        self.engine = self.worker()
        self.app = create_app(self.token,worker=self.engine)
        await self.enterAsync(self.app.router.lifespan_context(self.app))
        self.jobs = self.app.state.jobs
        self.client = await self.enterAsync(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://127.0.0.1:8000"+BASE+"/",
            headers={"Authorization":"Bearer "+self.token}))

    async def enterAsync(self, manager):
        value = await manager.__aenter__()
        self.addAsyncCleanup(manager.__aexit__, None,None,None)
        return value

    async def submit(self, endpoint="images/spatial", text=TEXT, lang="en",
                     data=None, mime="image/png", detector="owlv2"):
        headers = {"Content-Type":mime,"X-Expression":quote(text,safe=""),
                   "X-Language":lang,"X-Detector":detector}
        return await self.client.post(endpoint,headers=headers,content=image_bytes() if data is None else data)

    async def wait(self, key, expected="completed"):
        for _ in range(100):
            view = (await self.client.get("jobs/"+key)).json()
            if view["status"] in ("completed","failed","cancelled"):
                self.assertEqual(view["status"],expected,view)
                return view
            await asyncio.sleep(.01)
        self.fail("Job did not settle")

    async def finished(self, *args, **kwargs):
        response = await self.submit(*args,**kwargs)
        self.assertEqual(response.status_code,202,response.text)
        key = response.json()["id"]
        self.assertEqual((await self.wait(key))["progress"],100)
        return key,(await self.client.get("jobs/"+key+"/result")).json()


class Local(API):
    async def test_duplicate_metadata_and_bad_percent_encoding(self):
        data = image_bytes()
        headers = [("Content-Type","image/png"),("X-Detector","dino"),("X-Language","en"),
                   ("X-Expression","%ff")]
        for extra,code in (([],422),([("X-Detector","owlv2")],400)):
            r = await self.client.post("images/spatial",headers=headers+extra,content=data)
            self.assertEqual(r.status_code,code)
        self.assertFalse(self.jobs.pending)

    async def test_pixel_limit_and_animated_images(self):
        output = io.BytesIO()
        Image.new("RGB",(48,48),"red").save(output,format="PNG",save_all=True,
                                             append_images=[Image.new("RGB",(48,48),"blue")])
        self.assertEqual((await self.submit(data=output.getvalue())).status_code,422)
        oversized = bytearray(image_bytes())
        oversized[16:24] = struct.pack(">II",4001,4000)
        oversized[29:33] = struct.pack(">I",zlib.crc32(oversized[12:29]))
        with patch("PIL.PngImagePlugin.PngImageFile.load",side_effect=AssertionError):
            self.assertEqual((await self.submit(data=bytes(oversized))).status_code,422)

    async def test_local_no_predictions_or_model_import(self):
        self.assertEqual((await self.client.get("health")).json()["mode"],"local_development")
        self.assertFalse((await self.client.get("capabilities")).json()["worker_configured"])
        with patch("backend.api.services.ModelServices.run", side_effect=AssertionError) as called:
            for name in ("grounding","segmentation","spatial"):
                response = await self.submit("images/"+name)
                self.assertEqual(response.status_code,503)
                self.assertEqual(response.json()["error"]["code"],"worker_unavailable")
            called.assert_not_called()
        self.assertFalse(list(self.jobs.root.iterdir()))

    async def test_normalization_contract(self):
        text = "کتاب کے بائیں طرف کپ"
        r = await self.client.post("normalize",json=dict(text=text,language="ur"))
        self.assertEqual(r.json()["raw"],text)
        self.assertEqual(r.json()["relation"],"left_of")
        r = await self.client.post("normalize",json=dict(text="cup",language="en",target_xyxy=[0,0,1,1]))
        self.assertEqual(r.status_code,422)
        self.assertNotIn("target_xyxy",r.text)

    async def test_refusals_available_offline(self):
        for text,lang,status in (("cup","en","clarify"),("cup","zz","unsupported"),
                                  ("unrecognizedwidget","en","unsupported"),("!!!","en","invalid")):
            key, result = await self.finished(text=text,lang=lang)
            self.assertEqual(result["outcome"],status)
            self.assertFalse(result["artifacts"])
            self.assertTrue(result["clarification"])
            self.assertFalse(list((self.jobs.root/key).iterdir()))

    async def test_request_boundary(self):
        for headers,status in (({"Authorization":"Bearer bad"},401),({"Host":"external.invalid"},403),
                               ({"Origin":"https://external.invalid"},403)):
            r = await self.client.get("health",headers=headers)
            self.assertEqual(r.status_code,status)
            self.assertNotIn(self.token,r.text)
        r = await self.client.get("health?path=file")
        self.assertEqual(r.status_code,400)
        self.assertEqual((await self.client.get("jobs/unknown")).status_code,404)
        r = await self.client.options("images/grounding",headers={"Origin":"http://localhost:5173",
                                      "Access-Control-Request-Method":"POST"})
        self.assertEqual(r.headers["access-control-allow-origin"],"http://localhost:5173")
        with self.assertRaises(ValueError):
            create_app("weak")

    async def test_openapi_and_limits(self):
        r = await self.client.get("openapi.json")
        self.assertNotIn(self.token,r.text)
        self.assertEqual(len(r.json()["paths"]),15)
        self.assertIn("image/jpeg",r.json()["paths"][BASE+"/images/spatial"]["post"]["requestBody"]["content"])
        self.assertEqual(r.headers["cache-control"],"no-store")
        for path,size in (("images/grounding",20),("video/tracking",64)):
            result = await self.client.post(path,headers={"Content-Length":str(size*media.MIB+1)},content=b"x")
            self.assertEqual(result.status_code,413)
        r = await self.client.post("normalize",headers={"Content-Encoding":"gzip"},content=b"x")
        self.assertEqual(r.status_code,400)

    async def test_reject_malformed_and_mislabeled(self):
        for args,code in [({"mime":"application/octet-stream"},415),({"data":b"fake"},422),
                          ({"data":image_bytes("JPEG")},422),({"detector":"../../x"},422),
                          ({"endpoint":"video/tracking","mime":"video/mp4","data":b"http://invalid"},422),
                          ({"data":b""},400),({"data":image_bytes()[:35]},422)]:
            self.assertEqual((await self.submit(**args)).status_code,code)
        self.assertFalse(self.jobs.pending)
        self.assertFalse(self.jobs.jobs)
        self.assertFalse(list(self.jobs.root.iterdir()))

    async def test_no_external_preflight(self):
        with patch.object(media,"FFPROBE",None):
            r = await self.submit("video/tracking",data=b"0000ftypisom",mime="video/mp4")
            self.assertEqual(r.status_code,503)
            self.assertEqual(r.json()["error"]["code"],"validator_unavailable")


class Services(API):
    async def test_timeout_and_no_false_success(self):
        self.engine.execute = Mock(side_effect=TimeoutError)
        key = (await self.submit()).json()["id"]
        view = await self.wait(key,"failed")
        self.assertEqual(view["error"]["code"],"worker_timeout")
        self.assertFalse((self.jobs.root/key).exists())

    async def test_no_unapproved_file_download(self):
        key, result = await self.finished("images/segmentation")
        asset = result["artifacts"][0]
        path = self.jobs.root/key/"mask.png"
        second = self.jobs.root/"unrelated"
        os.link(path,second)
        r = await self.client.get("jobs/"+key+"/artifacts/"+asset["id"])
        self.assertEqual(r.status_code,404)

    def worker(self):
        return Doubles()

    async def test_ground_and_spatial(self):
        first,a = await self.finished("images/grounding","cup",detector="dino")
        self.assertEqual(a["outcome"],"detected")
        self.assertEqual(a["details"]["candidates"][0]["match"],.7)
        second,b = await self.finished(text="kitab ke baen cup",lang="ur-Latn")
        self.assertNotEqual(first,second)
        self.assertEqual(b["outcome"],"selected")
        self.assertEqual(b["details"]["engine"],"spatial-1")
        self.assertEqual(b["details"]["relation"],"left_of")
        for factory in self.engine.factories.values():
            factory.assert_called_once()
        self.assertEqual([c.args[1] for c in self.engine.detector.detect.call_args_list],["cup","cup","book"])

    async def test_ambiguous_missing_uncertain_unsupported(self):
        for hits,want in (([[],[REF]],"not_detected"),([[REF],[TARGET]],"uncertain"),
                          ([[TARGET],[REF,REF]],"clarify"),(UnsupportedTextLength(21,16),"unsupported_input")):
            self.engine.detector.detect.side_effect = hits
            _, result = await self.finished("images/segmentation")
            self.assertEqual(result["outcome"],want)
            self.assertFalse(result["artifacts"])
        self.engine.predictor.predict.assert_not_called()

    async def test_artifact_isolation_integrity_expiry(self):
        key,result = await self.finished("images/segmentation")
        self.assertEqual(result["outcome"],"segmented")
        self.assertEqual(self.engine.predictor.predict.call_args.args[1],TARGET.box)
        self.assertEqual({a["kind"] for a in result["artifacts"]},{"overlay","mask","cutout"})
        self.assertEqual(len(list((self.jobs.root/key).iterdir())),3)
        other,_ = await self.finished()
        for a in result["artifacts"]:
            suffix = "/artifacts/"+a["id"]
            response = await self.client.get("jobs/"+key+suffix)
            self.assertEqual(hashlib.sha256(response.content).hexdigest(),a["sha256"])
            self.assertIn("attachment",response.headers["content-disposition"])
            self.assertEqual((await self.client.get("jobs/"+other+suffix)).status_code,404)
            self.assertEqual((await self.client.get("jobs/"+key+suffix,headers={"Authorization":"bad"})).status_code,401)
        self.assertEqual((await self.client.get("jobs/"+key+"/artifacts/mask.png")).status_code,404)
        output = self.jobs.root/key/(a["kind"]+".png")
        output.write_bytes(b"x"*a["size"])
        self.assertEqual((await self.client.get("jobs/"+key+suffix)).status_code,409)
        self.jobs.jobs[key].expires = 0
        self.assertEqual((await self.client.get("jobs/"+key)).status_code,404)
        self.assertFalse((self.jobs.root/key).exists())

    async def test_empty_mask(self):
        self.engine.predictor.predict.return_value = Prediction(Image.new("L",(80,40)))
        _,response = await self.finished("images/segmentation")
        self.assertEqual(response["outcome"],"empty_mask")
        self.assertEqual(response["artifacts"],[])

    async def test_secret_redaction_and_failed_cleanup(self):
        self.engine.detector.detect.side_effect = RuntimeError("C:/private/"+self.token)
        key = (await self.submit()).json()["id"]
        job = await self.wait(key,"failed")
        self.assertEqual(job["error"]["code"],"inference_failed")
        self.assertNotIn(self.token,str(job))
        self.assertFalse((self.jobs.root/key).exists())
        self.assertEqual((await self.client.get("jobs/"+key+"/result")).status_code,409)

    async def test_running_queued_cancel_and_pressure(self):
        started = Event()
        def blocked(task,progress,cancel):
            progress(30)
            progress(10)
            started.set()
            cancel.wait(4)
            return Result(outcome="not_detected")
        self.engine.execute = blocked
        first = (await self.submit()).json()["id"]
        self.assertTrue(await asyncio.to_thread(started.wait,1))
        keys = [(await self.submit()).json()["id"] for _ in range(3)]
        self.assertEqual((await self.submit()).status_code,429)
        self.assertEqual((await self.client.get("jobs/"+first)).json()["progress"],30)
        for k in keys:
            self.assertEqual((await self.client.delete("jobs/"+k)).json()["status"],"cancelled")
        await self.client.delete("jobs/"+first)
        await self.wait(first,"cancelled")
        self.assertEqual((await self.client.get("jobs/"+first+"/result")).status_code,409)
        self.assertFalse(list(self.jobs.root.iterdir()))

    async def test_bounded_video_decode_and_zip(self):
        data = await asyncio.to_thread(clip)
        key,result = await self.finished("video/tracking",mime="video/mp4",data=data)
        self.assertEqual(result["outcome"],"completed")
        self.assertEqual(self.engine.stream.step.call_count,4)
        asset, = result["artifacts"]
        r = await self.client.get("jobs/"+key+"/artifacts/"+asset["id"])
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()),9)
            self.assertNotIn("input.mp4",z.namelist())
        self.assertEqual(len(list((self.jobs.root/key).iterdir())),1)

    async def test_video_abstention_preserved(self):
        self.engine.detector.detect.side_effect = [[TARGET],[REF,REF]]
        _,r = await self.finished("video/tracking",mime="video/mp4",data=await asyncio.to_thread(clip))
        self.assertEqual(r["outcome"],"clarify")
        self.assertEqual(r["reason"],"ambiguous_reference")
        self.engine.stream.step.assert_not_called()


class WorkerBoundary(unittest.TestCase):
    def test_cancel_private_child_and_scrub_environment(self):
        with tempfile.TemporaryDirectory() as base, patch.dict(os.environ,HF_TOKEN="private",
             SCENESEEK_API_TOKEN="private"), patch("backend.api.worker.subprocess.Popen") as popen:
            task = Task("spatial","dino",Expression(text=TEXT,language="en"),Path(base))
            proc = popen.return_value.__enter__.return_value
            proc.poll.return_value = None
            stop = Event()
            proc.poll.side_effect = lambda: stop.set()
            with self.assertRaises(TimeoutError):
                ProcessWorker().execute(task,Mock(),stop)
            proc.kill.assert_called_once()
            self.assertNotIn(TEXT,str(popen.call_args.args))
            env = popen.call_args.kwargs["env"]
            self.assertNotIn("HF_TOKEN",env)
            self.assertNotIn("SCENESEEK_API_TOKEN",env)
            self.assertEqual(env["HF_HUB_OFFLINE"],"1")
            self.assertNotIn("shell",popen.call_args.kwargs)
