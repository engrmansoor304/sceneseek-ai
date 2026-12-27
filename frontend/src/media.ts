import {digest, type Capabilities, type Box} from "./api.ts"
const MB=1024**2
const str=(b:DataView,start:number,n:number)=>String.fromCharCode(...new Uint8Array(b.buffer,b.byteOffset+start,n))
export type Media = {file:File; width:number; height:number; fps?:number; count?:number}
type Row = {index:number;status:string;artifacts:Record<string,string>;mask_xyxy?:Box;area_px?:number;object_id?:number;processing_ms?:number}
type Report = {version:string;size:[number,number];source_fps:number;frames:Row[];timing:Record<string,number|null>}
export type Sequence = {report:Report; read:(index:number)=>Promise<Blob|undefined>}

export function limits(file:File,cap?:Capabilities) {
  const video=file.type==="video/mp4"
  if(!video&&!["image/png","image/jpeg","image/webp"].includes(file.type))
    throw Error("Choose a PNG, JPEG, WebP or MP4 file.")
  const max=video?Math.min(64*MB,cap?.limits.video_bytes??Infinity):Math.min(20*MB,cap?.limits.image_bytes??Infinity)
  if(!file.size||file.size>max) throw Error("Select a nonempty file up to "+max/MB+" MiB.")
  return video
}

// Check MP4 table metadata without reading samples or following external references.
export function mp4(b:DataView) {
  function children(start:number,end:number) {
    const entries:{name:string;start:number;end:number}[]=[]
    while(start<end) {
      const bytes=b.getUint32(start)
      if(bytes<8||start+bytes>end||entries.length>4096) throw Error("Unsupported MP4 structure.")
      entries.push({name:str(b,start+4,4),start:start+8,end:start+bytes})
      start+=bytes
    }
    return entries
  }
  function one(blocks:ReturnType<typeof children>,name:string) {
    const matches=blocks.filter(e=>e.name===name)
    if(matches.length!==1) throw Error("Use a silent, single-track H.264 MP4.")
    return matches[0]
  }
  function sub(blocks:ReturnType<typeof children>,name:string) {
    const e=one(blocks,name)
    return children(e.start,e.end)
  }
  if(str(b,4,4)!=="ftyp"||!["isom","iso2","mp41","mp42","avc1"].includes(str(b,8,4)))
    throw Error("Unsupported MP4 brand.")
  const mdia=sub(sub(sub(children(0,b.byteLength),"moov"),"trak"),"mdia")
  const tables=sub(sub(mdia,"minf"),"stbl")
  const codec=str(b,one(tables,"stsd").start+12,4)
  if(!["avc1","avc3"].includes(codec)||str(b,one(mdia,"hdlr").start+8,4)!=="vide")
    throw Error("Choose an H.264 video.")
  const count=b.getUint32(one(tables,"stsz").start+8)
  if(count<2||count>96) throw Error("Tracking requires 2–96 frames.")
  return count
}

export async function inspect(file:File,cap?:Capabilities):Promise<Media> {
  const video=limits(file,cap)
  const bytes=new DataView(await file.arrayBuffer())
  // Keep preview and export on the same bounded snapshot. A disk-backed File
  // can become unreadable to fetch if another program replaces it after preview.
  file=new File([bytes],file.name,{type:file.type,lastModified:file.lastModified})
  if(video) {
    const count=mp4(bytes)
    const element=document.createElement("video")
    const url=URL.createObjectURL(file)
    try {
      await new Promise<void>((ok,fail)=>{
        const timeout=setTimeout(()=>fail(Error("Video metadata timed out.")),10000)
        element.onloadedmetadata=()=>{clearTimeout(timeout);ok()}
        element.onerror=()=>{clearTimeout(timeout);fail(Error("Unable to decode this video."))}
        element.preload="metadata"; element.src=url
      })
      const {videoWidth:width,videoHeight:height,duration}=element, fps=count/duration
      if(!Number.isFinite(fps)||fps<1||fps>30.1||duration>8.01||Math.max(width,height)>1280||
        Math.min(width,height)<32||width*height>1280*720||count>(cap?.limits.frames??96))
        throw Error("Use a clip up to 720p, 8 seconds and 1–30 FPS.")
      return {file,width,height,count,fps}
    } finally { URL.revokeObjectURL(url) }
  }
  const png=bytes.getUint32(0)===0x89504e47
  const webp=str(bytes,0,4)==="RIFF"&&str(bytes,8,4)==="WEBP"
  if(file.type!==(png?"image/png":webp?"image/webp":bytes.getUint16(0)===0xffd8?"image/jpeg":""))
    throw Error("The image contents do not match the selected file type.")
  if(png||webp) {
    for(let i=png?8:12;i+8<=bytes.byteLength;) {
      const type=str(bytes,i+(png?4:0),4)
      if(type==="acTL"||type==="ANIM") throw Error("Choose a single-frame image.")
      if(type==="IDAT") break
      const size=bytes.getUint32(i+(png?0:4),webp)
      i+=png?size+12:size+8+size%2
    }
  }
  const bitmap=await createImageBitmap(file).catch(()=>{throw Error("Cannot decode this image.")})
  const {width,height}=bitmap
  bitmap.close()
  if(width*height>Math.min(16_000_000,cap?.limits.pixels??Infinity)) throw Error("Use an image up to 16 megapixels.")
  return {file,width,height}
}

// Both SceneSeek tracking writers use uncompressed ZIP entries. No disk extraction.
export async function sequence(zip:Blob):Promise<Sequence> {
  if(zip.size>320*MB) throw Error("Tracking archive exceeds 320 MiB.")
  const entries=new Map<string,Blob>()
  let offset=0
  while(offset+30<=zip.size) {
    const b=new DataView(await zip.slice(offset,offset+30).arrayBuffer())
    if(b.getUint32(0,true)===0x02014b50) break
    const n=b.getUint16(26,true), len=b.getUint32(18,true)
    const start=offset+30+n+b.getUint16(28,true)
    if(b.getUint32(0,true)!==0x04034b50||b.getUint16(8,true)!==0||b.getUint16(6,true)&9||
      len!==b.getUint32(22,true)||n>32||!len||len>5*MB||start+len>zip.size||entries.size>=193)
      throw Error("Expected a SceneSeek uncompressed tracking ZIP.")
    const name=await zip.slice(offset+30,offset+30+n).text()
    if(!/^(report\.json|(mask|frame)-\d{4}\.png)$/.test(name)||entries.has(name)) throw Error("Unexpected ZIP entry.")
    entries.set(name,zip.slice(start,start+len,"image/png"))
    offset=start+len
  }
  const report:Report=JSON.parse(await entries.get("report.json")?.text()??"null")
  if(report?.version!=="video-07-v1"||!Array.isArray(report.frames)||report.frames.length<2||
     report.frames.length>96||!Array.isArray(report.size)||report.size.length!==2||
     report.size.some(n=>!Number.isInteger(n)||n<32||n>1280)||report.size[0]*report.size[1]>921600||
     !Number.isFinite(report.source_fps)||report.source_fps<1||report.source_fps>30.1)
    throw Error("Invalid tracking report.")
  let expected=1
  for(const [i,r] of report.frames.entries()) {
    const names=Object.keys(r.artifacts)
    const skipped=["failed","not_attempted"].includes(r.status)
    if(i!==r.index||typeof r.status!=="string"||names.length!==(skipped?0:2)||
      names.some(name=>!entries.has(name)||!["frame","mask"].some(k=>name===k+"-"+String(i).padStart(4,"0")+".png"))||
      [r.object_id,r.area_px,r.processing_ms].some(n=>n!=null&&!Number.isFinite(n))) throw Error("Invalid frame metadata.")
    expected+=names.length
  }
  if(entries.size!==expected) throw Error("Archive membership does not match the report.")
  return {report,async read(i) {
    const key="frame-"+String(i).padStart(4,"0")+".png"
    const blob=entries.get(key)
    if(!blob)return
    const head=new DataView(await blob.slice(0,24).arrayBuffer())
    if(head.getUint32(0)!==0x89504e47||head.getUint32(16)!==report.size[0]||head.getUint32(20)!==report.size[1]||
       await digest(blob)!==report.frames[i].artifacts[key]) throw Error("Frame integrity check failed.")
    return blob
  }}
}
