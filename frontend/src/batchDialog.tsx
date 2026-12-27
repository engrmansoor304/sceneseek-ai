import {ApiError,type Receipt,type Settings} from "./api.ts"
import {guidance,identify,instructions,isDigest,Originals,requestHint,requestLine,
  type BatchTransport,type RequestFile} from "./batch.ts"
import {entry,historyLog,limit,type Entry,type Meta} from "./batchHistory.ts"
import {Icon} from "./icons.tsx"

const {useState,useRef,useEffect}=React
const labels={ground:"Grounding",spatial:"Spatial",segment:"Segmentation",track:"Tracking"}
const states={prepared:"Request prepared",verified:"Verified",worker_failed:"Worker failed",rejected:"Import rejected"}
function describe(m:Meta){
  const sam=m.operation==="segment"||m.operation==="track"
  return labels[m.operation]+" · "+(m.detector==="dino"?"Grounding DINO Tiny":"OWLv2")+
    (sam?" + SAM 2.1":"")+" · "+m.language
}

function Guide({id}:{id:string}){
  const [note,setNote]=useState("")
  async function copy(text:string){
    try{await navigator.clipboard.writeText(text);setNote("Copied. Keep the clipboard private.")}
    catch{setNote("Clipboard unavailable. Select and copy the text manually.")}
  }
  return <div className="guide">
    <label>Request SHA-256<input readOnly value={id} onFocus={e=>e.currentTarget.select()}/></label>
    <code>{requestLine(id)}</code>
    <div className="copyRow">
      <button onClick={()=>copy(requestLine(id))}>Copy validation line</button>
      <button onClick={()=>copy(instructions(id))}>Copy all steps</button>
    </div>
    <small role="status">{note}</small>
    <details><summary>Notebook 08 v2 instructions</summary><p>{instructions(id)}</p></details>
  </div>
}

type Props={
  dialog:React.RefObject<HTMLDialogElement>;connected:boolean;source?:File;settings:Settings
  transport:()=>BatchTransport;save:(file:File,name:string)=>void
  accept:(r:Receipt & {file:File})=>Promise<void>;report:(e:unknown)=>void
}

export function BatchDialog({dialog,connected,source,settings,transport,save,accept,report}:Props){
  const cache=useRef(new Originals())
  const [rows,list]=useState<Entry[]>([]),[localOnly,warn]=useState(false)
  const [history,showHistory]=useState(false),[stage,progress]=useState(""),[error,fail]=useState("")
  const [active,select]=useState(""),[manual,original]=useState<RequestFile>(),[output,result]=useState<File>()
  const [hint,route]=useState(""),[checksum,paste]=useState("")
  const busy=!!stage
  const id=hint||manual?.key||active
  const match=rows.find(r=>r.request===id)
  const mismatch=!!manual&&manual.key!==id
  const pair=manual??cache.current.find(id)
  const hash=checksum.trim().toLowerCase()
  const valid=isDigest(hash)&&hash!==id

  async function log(change?:Entry|"clear"){
    try{list(await historyLog(change));warn(false)}
    catch{
      warn(true)
      if(change==="clear")list([])
      else if(change)list(old=>[change,...old].slice(0,limit))
    }
  }
  useEffect(()=>{
    if(connected)void log()
    else {cache.current.clear();list([]);reset()}
  },[connected])

  function reset(key=""){
    showHistory(false);fail("");select(key);original(undefined);result(undefined);route("");paste("")
    dialog.current?.querySelectorAll<HTMLInputElement>("input[type=file]").forEach(i=>{i.value=""})
    dialog.current?.scrollTo(0,0)
  }
  function handle(e:unknown){
    if(e instanceof ApiError&&["offline","unauthorized"].includes(e.code)){
      dialog.current?.close();report(new ApiError(e.code,guidance(e)))
    }else fail(guidance(e))
  }
  async function prepare(){
    if(!source||busy)return
    fail("")
    try{
      const pkg=await transport().prepare(source,settings,progress)
      cache.current.remember(pkg);reset(pkg.key)
      await log(entry(pkg.key,settings,"prepared"))
      save(pkg.file,pkg.file.name)
    }catch(e){handle(e)}
    finally{progress("")}
  }
  async function choose(file:File|undefined,isResult:boolean){
    fail("")
    if(isResult){paste("");result(undefined);route("")}
    else original(undefined)
    if(!file)return
    progress(isResult?"Reading the result request ID":"Hashing the original request")
    try{
      if(isResult){route(await requestHint(file));result(file)}
      else original(await identify(file))
    }catch(e){handle(e)}
    finally{progress("")}
  }
  async function receive(){
    if(busy||!output||!pair||mismatch||!valid)return
    fail("")
    let verified=false
    try{
      const receipt=await transport().receive(pair,output,checksum,progress)
      verified=true
      cache.current.remember(pair)
      progress("Verified · Opening local media and artifacts")
      await log(entry(pair.key,receipt.settings,"verified",receipt.result.details.batch!.result_sha256,receipt.result.outcome))
      await accept(receipt)
      dialog.current?.close()
    }catch(e){
      if(!verified&&match&&e instanceof ApiError&&["batch_execution_failed","batch_integrity"].includes(e.code))
        await log(entry(pair.key,match,e.code==="batch_execution_failed"?"worker_failed":"rejected",hash))
      handle(e)
    }finally{progress("")}
  }
  async function clear(){
    if(!confirm("Clear this browser’s batch history and forget requests in this tab? Downloaded files will stay on disk."))return
    progress("Clearing local history")
    try{cache.current.clear();reset();await log("clear")}
    finally{progress("")}
  }
  return <dialog className="exchange" ref={dialog} aria-labelledby="batch-title"
    onCancel={e=>{if(busy)e.preventDefault()}} onClose={()=>reset()}>
    <div className="between"><h2 id="batch-title">Private GPU batch</h2>
      <button disabled={busy} aria-label="Close batch" onClick={()=>dialog.current?.close()}><Icon name="close"/></button></div>
    <p>Manual exchange · Studio connects only to the local API. Keep both ZIPs private.</p>
    <fieldset disabled={busy}>
      <div className="switchBatch">
        <button aria-pressed={!history} onClick={()=>showHistory(false)}>Exchange</button>
        <button aria-pressed={history} onClick={()=>{showHistory(true);if(!localOnly)void log()}}>Local history ({rows.length})</button>
      </div>
      {localOnly&&<p role="alert">Browser storage unavailable. Changes including clears may not persist.</p>}
      {history?<section className="events">
        <p>Last {limit} events in this browser profile. Local times. No media or prompts saved here.</p>
        {!rows.length?<p>Nothing recorded yet. Prepare a request or verify a return in Exchange.</p>:
          <button onClick={clear}>Clear history</button>}
        {rows.map((r,i)=><article key={i}>
          <strong>{describe(r)}</strong>
          <time dateTime={new Date(r.at).toISOString()}>{new Date(r.at).toLocaleString()}</time>
          <h3>{states[r.status]} {r.outcome&&"· "+r.outcome.replaceAll("_"," ")}</h3>
          <details><summary>Request {r.request.slice(0,12)}…</summary>
            <code>{r.request}</code>{r.result&&<><small>Result fingerprint</small><code>{r.result}</code></>}
          </details>
          <button onClick={()=>reset(r.request)}>Use request</button>
        </article>)}
      </section>:<>
        <h3>1 · Prepare a request</h3>
        <p>{source?describe(settings):"Choose new media and enter an expression in Setup to export. You can still import below."}</p>
        <button className="secondary wide" disabled={!source} onClick={prepare}><Icon name="download"/>Download private request</button>
        {active&&id===active&&<><Guide key={active} id={active}/>
          {cache.current.find(active)&&<button className="repeat" onClick={()=>save(cache.current.find(active)!.file,"request-"+active+".zip")}>Save this ZIP again</button>}</>}
        <div className="rule"/>
        <h3>2 · Verify a return</h3>
        <p>Choose the result to find the matching request in this tab. After a refresh, reselect the original too.</p>
        <label>Original request ZIP<input type="file" accept=".zip" onChange={e=>choose(e.target.files?.[0],false)}/></label>
        <label>Result ZIP from Kaggle<input type="file" accept=".zip" onChange={e=>choose(e.target.files?.[0],true)}/></label>
        {id&&<div className="match" role="status">
          {match&&<strong>{describe(match)}</strong>}
          {mismatch?"Different request. Choose the matching original.":pair?"Original ready · Verification pending":"Reselect the original ZIP"}
          <code>request-{id}.zip</code>
        </div>}
        {output&&!hint&&<p>No readable request ID. Choose the original manually for API verification.</p>}
        <label>Trusted Import checksum from Notebook 08<input value={checksum} autoComplete="off" spellCheck={false}
          placeholder="Paste the 64-character import checksum" onChange={e=>{paste(e.target.value);fail("")}}/></label>
        {checksum&&!valid&&<p role="alert">{id&&hash===id?"That is the request ID. Paste the result’s Import checksum.":"Expected 64 hexadecimal characters. Copy the entire Import checksum."}</p>}
        {error&&<p role="alert">{error}</p>}
        <button className="primary wide" disabled={!pair||mismatch||!output||!valid}
          onClick={receive}><Icon name="check"/>Verify and open result</button>
      </>}
    </fieldset>
    {busy&&<div className="batchProgress" role="status">{stage}<progress aria-label={stage}/></div>}
  </dialog>
}
