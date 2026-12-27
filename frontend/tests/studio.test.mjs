import test from "node:test"
import assert from "node:assert/strict"
import {client, monitor, objects, digest, routes, workerNotice} from "../src/api.ts"
import {inspect, limits, mp4, sequence} from "../src/media.ts"
import {spawnSync} from "node:child_process"

const id="1".repeat(32)
const sample=new File(["fixture"],"test.png",{type:"image/png"})
test("binary upload sends Urdu only in encoded headers to loopback", async t=>{
  const mock=t.mock.method(globalThis,"fetch",async()=>Response.json({id,status:"queued"}))
  const expression="کتاب کے بائیں طرف کپ"
  for(const [operation,path] of Object.entries(routes)){
    await client("test-only").submit(sample,{text:expression,language:"ur",detector:"owlv2",operation})
    const [url,opts]=mock.mock.calls.at(-1).arguments
    assert.equal(url,"http://127.0.0.1:8000/api/v1/"+path)
    assert.equal(opts.redirect,"error")
    assert.equal(opts.headers["X-Detector"],"owlv2")
    assert.equal(decodeURIComponent(opts.headers["X-Expression"]),expression)
    assert.equal(opts.body,sample)
  }
})

test("batch export sends the exact preview snapshot even when the source becomes unreadable",async t=>{
  const original=new File([Uint8Array.of(137,80,78,71,13,10,26,10)],"fixture.png",{type:"image/png"})
  const expected=await digest(original)
  let preview
  // The Node test double supplies only browser image decoding.
  globalThis.createImageBitmap=async file=>{
    preview=file
    return {width:80,height:40,close(){}}
  }
  t.after(()=>{delete globalThis.createImageBitmap})
  const media=await inspect(original)
  t.mock.method(original,"arrayBuffer",async()=>{throw Error("source changed")})
  t.mock.method(globalThis,"fetch",async (_url,{body})=>{
    assert.equal(body,preview)
    assert.equal(body.type,"image/png")
    assert.equal(await digest(body),expected)
    return new Response("fixture",{headers:{"Content-Type":"application/zip"}})
  })
  await client("test-only").exportRequest(media.file,{
    operation:"spatial",language:"en",detector:"dino",text:"cup left of notebook"})
})

test("worker unavailable stays an explicit error",async t=>{
  t.mock.method(globalThis,"fetch",async()=>Response.json({error:{code:"worker_unavailable"}},{status:503}))
  await assert.rejects(client("").capabilities(),e=>e.code==="worker_unavailable"&&e.message===workerNotice)
})

test("polls to completion and preserves clarification",async()=>{
  const seen=[]
  const states=["running","completed"]
  const result=await monitor({status:async()=>({id,status:states.shift()}),result:async()=>({outcome:"clarify"})},
    {id,status:"queued"},j=>seen.push(j.status),()=>false,1)
  assert.deepEqual(seen,["queued","running","completed"])
  assert.equal(result.outcome,"clarify")
})

test("cancel is sent once and never requests a cancelled result",async()=>{
  let calls=0
  const result=await monitor({cancel:async()=>{calls++;return {id,status:"cancelling"}},
    status:async()=>({id,status:"cancelled"})},{id,status:"running"},()=>{},()=>true,1)
  assert.equal(calls,1)
  assert.equal(result,undefined)
})

test("job failures never request a result",async()=>{
  await assert.rejects(monitor({},{status:"failed",error:{message:"Worker failed"}},()=>{},()=>false),/Worker failed/)
})

test("role indices are matched independently",()=>{
  const region={index:0,candidate:{label:"test",score:.5},normalized:{x1:.1,x2:.5,y1:.2,y2:.8}}
  const hits=objects({details:{decision:{targets:[region],references:[region],selected:{target:region,reference:region}}}})
  assert.deepEqual(hits.map(h=>h.role),["target","reference"])
  assert.deepEqual(hits[0].normalized,[.1,.2,.5,.8])
  assert.deepEqual(objects(),[])
})

test("upload size, MIME and unsupported MP4 rejected",()=>{
  for(const [type,size] of [["image/png",0],["image/jpeg",21*1024**2],["video/mp4",65*1024**2],["text/html",15]])
    assert.throws(()=>limits({type,size}))
  assert.equal(limits(sample),false)
  assert.throws(()=>mp4(new DataView(new ArrayBuffer(40))))
})

test("artifact IDs and hashes checked before use",async t=>{
  const api=client("test-only")
  const mock=t.mock.method(globalThis,"fetch",async()=>new Response(sample))
  const a={id,size:sample.size,media_type:sample.type,sha256:await digest(sample)}
  await assert.rejects(api.artifact("../",a))
  assert.equal(mock.mock.calls.length,0)
  assert.equal((await api.artifact(id,a)).size,sample.size)
  await assert.rejects(api.artifact(id,{...a,sha256:"wrong"}),/integrity/)
})

test("history archive rejects unexpected data",async()=>{
  await assert.rejects(sequence(new Blob([new Uint8Array(55)])))
  await assert.rejects(sequence(new Blob(["invalid"])))
})

test("fragmented H.264 clip without a full sample table is rejected",()=>{
  const {stdout,status}=spawnSync("ffmpeg",["-v","error","-f","lavfi","-i","color=blue:s=80x40:r=10:d=0.4",
    "-an","-c:v","libx264","-f","mp4","-movflags","frag_keyframe+empty_moov","pipe:1"])
  assert.equal(status,0)
  // Fragmented clips have no full sample table and must not enter the worker.
  assert.throws(()=>mp4(new DataView(stdout.buffer,stdout.byteOffset,stdout.length)))
})
