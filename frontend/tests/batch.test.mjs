import test from "node:test"
import assert from "node:assert/strict"
import {ApiError} from "../src/api.ts"
import {entry} from "../src/batchHistory.ts"
import {guidance,identify,instructions,manualTransport,Originals,requestHint,requestLine} from "../src/batch.ts"

const key="a".repeat(64),other="b".repeat(64)
const meta={operation:"track",language:"ur-Latn",detector:"owlv2"}
const original=await identify(new File(["test input"],"unrelated.zip"))
// Only a local ZIP header. A routing hint must never authorize an import.
function header(id,method=0){
  const bytes=Buffer.from(JSON.stringify({request_id:id}))
  const h=Buffer.alloc(30)
  h.writeUInt32LE(0x04034b50)
  h.writeUInt16LE(method,8)
  h.writeUInt32LE(bytes.length,18)
  h.writeUInt32LE(bytes.length,22)
  h.writeUInt16LE(11,26)
  return new File([h,"result.json",bytes],"result-"+other+".zip")
}
test("v2 instructions include only a validated request digest and gated steps",()=>{
  assert.equal(requestLine(key),'REQUESTS_08 = ["'+key+'"]')
  assert.match(instructions(key),/ALLOW_MODEL_DOWNLOAD_08 = False/)
  assert.throws(()=>instructions(key+'";'))
})
test("metadata excludes prompts, credentials, files and unchecked return fingerprints",()=>{
  for(const operation of ["ground","spatial","segment","track"]){
    const settings={...meta,operation}
    assert.deepEqual(entry(key,{...settings,text:"private",token:"secret",file:original.file},"rejected",other,"clarify",1),
      {...settings,request:key,at:1,status:"rejected"})
    assert.equal(entry(key,settings,"verified",other,"clarify").result,other)
  }
  assert.throws(()=>entry(key,meta,"verified",other,"untrusted"))
  assert.throws(()=>entry(key,{...meta,operation:"constructor"},"prepared"))
  assert.throws(()=>entry(key,{...meta,operation:["ground"]},"prepared"))
  assert.equal(entry(key,meta,"worker_failed",other).result,other)
  assert.throws(()=>entry(key,meta,"verified"))
})
test("bounded hint ignores filename, unknown layouts and malformed content",async()=>{
  assert.equal(await requestHint(header(key)),key)
  for(const blob of [header("bad"),header(key,8),header(key).slice(0,60),new Blob(["x"])])
    assert.equal(await requestHint(blob),"")
  await assert.rejects(requestHint({size:331*1024**2}))
  await assert.rejects(identify(new File([],"empty.zip")))
})
test("session originals are bounded and forgettable",()=>{
  const cache=new Originals()
  for(let i=0;i<5;i++)cache.remember({key:String(i).repeat(64),file:original.file})
  assert.equal(cache.find("0".repeat(64)),undefined)
  assert.ok(cache.find("1".repeat(64)))
  cache.remember({key,file:{size:55*1024**2}})
  cache.remember({key:other,file:{size:55*1024**2}})
  assert.equal(cache.find(key),undefined)
  cache.clear()
  assert.equal(cache.find(other),undefined)
})
test("missing checksum, mismatched ID or stale original never reach import",async()=>{
  let calls=0
  const transport=manualTransport({async importBatch(file,result,hash){
    calls++
    assert.equal(file,original.file)
    assert.equal(hash,other)
    throw new ApiError("batch_integrity","Invalid ZIP")
  }})
  const receive=(req,output,hash)=>transport.receive(req,output,hash,()=>{})
  await assert.rejects(receive(original,header(original.key),""),/checksum/)
  await assert.rejects(receive(original,header(original.key),original.key),/request ID/)
  await assert.rejects(receive(original,header(key),other),/does not match/)
  await assert.rejects(receive({...original,key},header(key),other),/does not match/)
  assert.equal(calls,0)
  await assert.rejects(receive(original,header(original.key)," "+other.toUpperCase()+" "),/Invalid ZIP/)
  await assert.rejects(receive(original,new Blob(["manual fallback"]),other),/Invalid ZIP/)
  assert.equal(calls,2)
  assert.match(guidance(new ApiError("batch_execution_failed","Stage failed")),/authorization/)
})
