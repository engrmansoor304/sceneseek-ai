import {ApiError,digest,type client,type Receipt,type Settings} from "./api.ts"

const MiB=1024**2
export const isDigest=(v:unknown):v is string=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)
export const requestLine=(id:string)=>{
  if(!isDigest(id))throw Error("Invalid request ID.")
  return 'REQUESTS_08 = ["'+id+'"]'
}
export function instructions(id:string){
  return [
    "Private Kaggle · Notebook 08 v2",
    "1. Only with approval, attach sceneseek-batch-08c-v2.zip and request-"+id+".zip as separate private inputs.",
    "2. Use a fresh private copy of 08_private_batch_v2.ipynb. Run preflight alone. Require 26 verified files, compatible environment, free resources, idle GPU 1 and FFprobe for tracking.",
    "3. Replace the request list in the validation cell with this line and run that cell.",
    requestLine(id),
    "4. After successful validation and explicit GPU approval, set ALLOW_BATCH_08 = True and run the last cell once. Keep ALLOW_MODEL_DOWNLOAD_08 = False unless downloads are separately approved.",
    "5. Save result-"+id+".zip and copy its Import checksum from the notebook output. Keep each attempt separate. Reset the execution flags.",
    "6. In Studio choose the result ZIP and paste that trusted checksum. Keep the original request ZIP for verification."
  ].join("\n")
}

/** A local routing hint only. Never render predictions or trust integrity from this header. */
export async function requestHint(file:Blob):Promise<string>{
  if(!file.size||file.size>330*MiB)throw Error("Choose a nonempty result ZIP up to 330 MiB.")
  try{
    // v2 writes result.json first, uncompressed. Ignore unknown layouts and use manual pairing.
    if(file.size<41)return ""
    const header=new DataView(await file.slice(0,30).arrayBuffer())
    const size=header.getUint32(18,true)
    if(header.getUint32(0,true)!==0x04034b50||header.getUint16(6,true)!==0||
       header.getUint16(8,true)!==0||header.getUint16(26,true)!==11||
       header.getUint16(28,true)!==0||size!==header.getUint32(22,true)||
       size>8*MiB||41+size>file.size||await file.slice(30,41).text()!=="result.json")return ""
    const id=JSON.parse(await file.slice(41,41+size).text())?.request_id
    return isDigest(id)?id:""
  }catch{return ""}
}

export type RequestFile={key:string;file:File}
export async function identify(file:File):Promise<RequestFile>{
  if(!file.size||file.size>65*MiB)throw Error("Choose a nonempty original request ZIP up to 65 MiB.")
  return {file,key:await digest(file)}
}

/** Explicitly selected or exported originals stay in this tab for a bounded time only. */
export class Originals {
  private entries=new Map<string,File>()
  remember({key,file}:RequestFile){
    if(!isDigest(key)||!file.size||file.size>65*MiB)throw Error("Invalid request.")
    this.entries.delete(key)
    this.entries.set(key,file)
    while(this.entries.size>4||[...this.entries.values()].reduce((a,f)=>a+f.size,0)>96*MiB){
      this.entries.delete(this.entries.keys().next().value!)
    }
  }
  find(key:string){
    const file=this.entries.get(key)
    return file?{file,key}:undefined
  }
  clear(){this.entries.clear()}
}

type Progress=(stage:string)=>void
export interface BatchTransport {
  prepare(file:File,settings:Settings,progress:Progress):Promise<RequestFile>
  receive(original:RequestFile,result:File,checksum:string,progress:Progress):Promise<Receipt & {file:File}>
}

// Only the authenticated local API can validate a return. No remote URL or polling here.
export function manualTransport(api:Pick<ReturnType<typeof client>,"exportRequest"|"importBatch">):BatchTransport{
  return {
    async prepare(file,settings,progress){
      progress("Validating media and preparing the request ZIP")
      return api.exportRequest(file,settings)
    },
    async receive(original,result,checksum,progress){
      const hash=checksum.trim().toLowerCase()
      if(!isDigest(hash))throw Error("Paste the 64-character Import checksum printed by Notebook 08.")
      if(hash===original.key)throw Error("Paste the result checksum instead of the request ID.")
      progress("Matching the original request")
      const hint=await requestHint(result)
      if((hint&&hint!==original.key)||(await identify(original.file)).key!==original.key)
        throw Error("The request does not match. Select the original ZIP for this return.")
      progress("Checking the trusted checksum, manifest and artifacts locally")
      return api.importBatch(original.file,result,hash)
    }
  }
}

export function guidance(e:unknown){
  if(e instanceof ApiError){
    const tips:Record<string,string>={
      batch_integrity:"Use the unchanged v2 ZIPs and paste the Import checksum from this exact attempt. Never substitute the request ID or a locally computed hash.",
      batch_execution_failed:"Keep this failed ZIP. Check the reported stage and notebook preflight. Only retry with authorization and a fresh output folder.",
      import_busy:"Wait for the current import to finish before retrying.",
      queue_full:"Wait for previous local jobs to expire, then retry with the same files.",
      job_missing:"Reimport the same ZIP pair with the trusted notebook checksum to restore downloads.",
      offline:"Check the local API and reconnect. Your exported request remains in Downloads if saved.",
      unauthorized:"Reconnect to your local API before retrying."
    }
    return [e.message,tips[e.code]].filter(Boolean).join(" ")
  }
  return e instanceof Error?e.message:"Unable to process this exchange. Check the original files and retry."
}
