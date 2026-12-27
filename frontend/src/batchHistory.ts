import {isDigest} from "./batch.ts"
import {routes,type Settings,type Result} from "./api.ts"

type Status="prepared"|"verified"|"rejected"|"worker_failed"
export type Meta=Pick<Settings,"operation"|"language"|"detector">
export type Entry=Meta & {request:string;at:number;status:Status;result?:string;outcome?:Result["outcome"]}
const outcomes=new Set(["detected","selected","not_detected","uncertain","clarify","unsupported",
  "unsupported_input","invalid","segmented","empty_mask","initial_target_missing","completed","completed_with_gaps"])
export const limit=100

// Reconstruct an allowlist on both write and read. Never spread a receipt or settings into storage.
export function entry(request:string,meta:Meta,status:Status,result?:string,outcome?:Result["outcome"],at=Date.now()):Entry{
  const {operation,language,detector}=meta
  if(!isDigest(request)||typeof operation!=="string"||!Object.hasOwn(routes,operation)||!["dino","owlv2"].includes(detector)||
     !["en","ur","ur-Latn"].includes(language)||!Number.isSafeInteger(at)||at<=0||at>8640000000000000||
     !["prepared","verified","rejected","worker_failed"].includes(status))throw Error("Invalid history entry")
  const item:Entry={request,operation,language,detector,at,status}
  if(status==="verified"||status==="worker_failed"){
    if(!isDigest(result))throw Error("Missing return digest")
    item.result=result
  }
  if(status==="verified"){
    if(!outcome||!outcomes.has(outcome))throw Error("Missing verified receipt")
    item.outcome=outcome
  }
  return item
}

function sanitize(raw:Entry){
  if(!Number.isSafeInteger(raw.at))throw Error("Missing timestamp")
  return entry(raw.request,raw,raw.status,raw.result,raw.outcome,raw.at)
}

/** One read/write transaction for append and retention, including across multiple Studio tabs. */
export async function historyLog(change?:Entry|"clear"):Promise<Entry[]>{
  const value=change&&change!=="clear"?sanitize(change):change
  const db=await new Promise<IDBDatabase>((resolve,reject)=>{
    const open=indexedDB.open("sceneseek-private-history",1)
    open.onupgradeneeded=()=>open.result.createObjectStore("events",{autoIncrement:true})
    open.onerror=()=>reject(open.error)
    open.onsuccess=()=>resolve(open.result)
  })
  try {
    return await new Promise<Entry[]>((resolve,reject)=>{
      const tx=db.transaction("events",value?"readwrite":"readonly")
      const store=tx.objectStore("events")
      const rows:Entry[]=[]
      tx.onabort=()=>reject(tx.error)
      tx.oncomplete=()=>resolve(rows)
      if(value==="clear")store.clear()
      else if(value)store.add(value)
      const cursor=store.openCursor(null,"prev")
      cursor.onsuccess=()=>{
        const c=cursor.result
        if(!c)return
        if(rows.length>=limit){
          if(value)c.delete()
          else return
        }else{
          try{rows.push(sanitize(c.value))}catch{if(value)c.delete()}
        }
        c.continue()
      }
    })
  }finally{db.close()}
}
