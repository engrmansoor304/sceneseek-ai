export const base = "http://127.0.0.1:8000/api/v1"

export async function pairLauncher(code:string){
  const error="Pairing failed. Get a new code from the running launcher and try again."
  if(!/^\d{8}$/.test(code))throw Error(error)
  try{
    const response=await fetch("/pair",{method:"POST",mode:"same-origin",credentials:"omit",
      headers:{"Content-Type":"application/octet-stream"},body:code,cache:"no-store",
      referrerPolicy:"same-origin",redirect:"error",signal:AbortSignal.timeout(5000)})
    if(response.ok){
      const value=await response.text()
      if(/^[A-Za-z0-9_-]{43}$/.test(value))return value
    }
  }catch{/* Do not display request or response details. */}
  throw Error(error)
}
export const routes = {
  ground: "images/grounding", spatial: "images/spatial",
  segment: "images/segmentation", track: "video/tracking"
}
export type Operation = keyof typeof routes
export type Language = "en" | "ur" | "ur-Latn"
export type Detector = "dino" | "owlv2"
export type Settings = {operation: Operation; language: Language; detector: Detector; text: string}
export type Capabilities = {
  worker_configured: boolean; video_validator: boolean; mode: string
  limits: {image_bytes:number; video_bytes:number; frames:number; pixels:number}
}
export type Phrase = {noun:string; attributes:string[]; quantity:number|null; plural:boolean}
export type Parse = {
  status:"ok"|"clarify"|"unsupported"|"invalid"; raw:string; version:string; language:string
  target:Phrase|null; reference:Phrase|null; relation:string|null; prompt:string|null
  clarification:string|null; reason:string|null
}
export type Job = {id:string; operation:Operation; progress:number
  status:"queued"|"running"|"cancelling"|"cancelled"|"completed"|"failed"
  error:{message:string;code:string}|null}
export type Box = [number,number,number,number]
type Rect = {x1:number;y1:number;x2:number;y2:number}
export type Hit = {label:string; normalized:Box; match:number; role?:string}
type Region = {index:number; normalized:Rect; candidate:{label:string; score:number}}
type Pair = {target:Region;reference:Region;rank_score:number;geometry:number;rejection:string|null}
type Decision = {targets:Region[];references:Region[];selected:Pair|null;ranking:Pair[];margin:number|null}
export type Artifact = {id:string; kind:"mask"|"overlay"|"cutout"|"tracking";size:number;sha256:string;media_type:string}
export type Result = {
  outcome:"detected"|"selected"|"not_detected"|"uncertain"|"clarify"|"unsupported"|"unsupported_input"|
    "invalid"|"segmented"|"empty_mask"|"initial_target_missing"|"completed"|"completed_with_gaps"
  reason:string|null; clarification:string|null; artifacts:Artifact[]
  details:{candidates?:Hit[];decision?:Decision;relation?:string;engine?:string;processing_ms?:number;
    predicted_iou?:number|null;object_logit?:number|null;timing?:Record<string,number|null>; counts?:Record<string,number>
    grounding?:{detector_match:number;spatial_rank:number;prompt_xyxy:Box}
    batch?:{request_id:string;result_sha256:string;gpu:string;source:"imported_batch";elapsed_ms:number}}
}
export type Receipt={settings:Settings;mime:string;offset:number;size:number;media_sha256:string;
  normalization:Parse;job:Job;result:Result}

export function objects(result?:Result): Hit[] {
  const d=result?.details.decision
  if(!d) return result?.details.candidates ?? []
  const region=(r:Region,role:"target"|"reference"):Hit=>{
    const {x1,y1,x2,y2}=r.normalized
    return {label:r.candidate.label,match:r.candidate.score,normalized:[x1,y1,x2,y2],
      role:d.selected?.[role].index===r.index?role:role+" candidate"}
  }
  return [...d.targets.map(r=>region(r,"target")),...d.references.map(r=>region(r,"reference"))]
}

export const workerNotice="Inference worker unavailable. You can still normalize expressions and view previous results."
export class ApiError extends Error {
  code:string
  constructor(code:string,message:string) {
    super(code==="worker_unavailable"?workerNotice:message)
    this.code=code
  }
}
export async function digest(blob:Blob) {
  const bytes=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer())
  return Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,"0")).join("")
}
function id(value:string) {
  if(!/^[0-9a-f]{32}$/.test(value)) throw Error("Invalid API identifier.")
  return value
}
export function client(token:string) {
  async function request(path:string,init:RequestInit={}) {
    let response:Response
    try {
      response=await fetch(base+"/"+path,{...init,headers:{...init.headers,Authorization:"Bearer "+token},
        credentials:"omit",redirect:"error",cache:"no-store",referrerPolicy:"no-referrer",
        signal:AbortSignal.timeout(path==="batch/import"?300000:90000)})
    } catch {
      throw new ApiError("offline","Cannot reach the local API. Check port 8000 and your connection.")
    }
    if(!response.ok) {
      const body=await response.json().catch(()=>null)
      throw new ApiError(body?.error?.code??"http_error",response.status===401?
        "Authentication failed. Reconnect with the current API token.":body?.error?.message??"Request failed.")
    }
    return response
  }
  async function json<T>(path:string,init?:RequestInit):Promise<T> {
    return (await request(path,init)).json()
  }
  return {
    capabilities:()=>json<Capabilities>("capabilities"),
    async exportRequest(file:File,s:Settings) {
      const response=await request("batch/export/"+s.operation,{method:"POST",body:file,
        headers:{"Content-Type":file.type,"X-Expression":encodeURIComponent(s.text),
          "X-Language":s.language,"X-Detector":s.detector}})
      const blob=await response.blob()
      if(blob.type!=="application/zip"||blob.size>65*1024**2)throw Error("Unexpected request package.")
      const key=await digest(blob)
      return {file:new File([blob],"request-"+key+".zip",{type:blob.type}),key}
    },
    async importBatch(original:File,output:File,checksum:string) {
      const hash=checksum.trim().toLowerCase()
      if(!/^[a-f0-9]{64}$/.test(hash)||!original.size||!output.size||
          original.size>65*1024**2||output.size>330*1024**2)throw Error("Check both file sizes and the notebook checksum.")
      const receipt=await json<Receipt>("batch/import",{method:"POST",body:new Blob([original,output]),
        headers:{"Content-Type":"application/octet-stream","X-Request-Bytes":String(original.size),"X-Result-SHA256":hash}})
      const {offset,size,mime,result}=receipt
      if(result.details.batch?.source!=="imported_batch"||result.details.batch.result_sha256!==hash||
         result.details.batch.request_id!==await digest(original))throw Error("The response does not match this request.")
      const file=new File([original.slice(offset,offset+size)],"Batch input",{type:mime})
      if(file.size!==size||await digest(file)!==receipt.media_sha256)throw Error("Source media failed verification.")
      return {...receipt,file}
    },
    normalize:({text,language}:Settings)=>json<Parse>("normalize",{method:"POST",
      headers:{"Content-Type":"application/json"},body:JSON.stringify({text,language})}),
    submit:(file:File,s:Settings)=>json<Job>(routes[s.operation],{method:"POST",body:file,
      headers:{"Content-Type":file.type,"X-Expression":encodeURIComponent(s.text),
        "X-Language":s.language,"X-Detector":s.detector}}),
    status:(job:string)=>json<Job>("jobs/"+id(job)),
    cancel:(job:string)=>json<Job>("jobs/"+id(job),{method:"DELETE"}),
    result:(job:string)=>json<Result>("jobs/"+id(job)+"/result"),
    async artifact(job:string,a:Artifact) {
      if(a.size>320*1024**2) throw Error("Artifact exceeds the private download limit.")
      const data=await (await request("jobs/"+id(job)+"/artifacts/"+id(a.id))).blob()
      if(data.type!==a.media_type||data.size!==a.size||await digest(data)!==a.sha256)
        throw Error("Artifact integrity check failed.")
      return data
    }
  }
}

export async function monitor(api:ReturnType<typeof client>,initial:Job,changed:(job:Job)=>void,
                              cancel:()=>boolean,delay=900):Promise<Result|undefined> {
  let job=initial, sent=false
  for(;;) {
    changed(job)
    if(job.status==="cancelled") return
    if(job.status==="failed") throw Error(job.error?.message??"Inference failed.")
    if(job.status==="completed") return api.result(job.id)
    if(cancel()&&!sent) {
      sent=true
      job=await api.cancel(job.id)
    } else {
      await new Promise(resolve=>setTimeout(resolve,delay))
      job=await api.status(job.id)
    }
  }
}
