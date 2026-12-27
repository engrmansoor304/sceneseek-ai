import {BatchDialog} from "./batchDialog.tsx"
import {manualTransport} from "./batch.ts"
import {ApiError,client,monitor,objects,pairLauncher,workerNotice,type Artifact,type Capabilities,
  type Receipt,type Job,type Operation,type Parse,type Result,type Settings} from "./api.ts"
import {Icon,Logo} from "./icons.tsx"
import {inspect,sequence,type Media,type Sequence} from "./media.ts"
import {Viewer} from "./viewer.tsx"
import {Tour,type Chapter} from "./tour.tsx"

const {useState,useRef}=React
const operations:Record<Operation,string>={ground:"Grounding",spatial:"Spatial",segment:"Segmentation",track:"Tracking"}
const initial:Settings={operation:"ground",detector:"dino",language:"en",text:""}
const nice=(text:string)=>text.replaceAll("_"," ")
const messages:Partial<Record<Result["outcome"],string>>={
  not_detected:"No matching object was detected.",uncertain:"The candidate pairs did not support a confident selection.",
  unsupported_input:"The full expression exceeds the model input limit.",
  empty_mask:"SAM returned an empty mask.",initial_target_missing:"The initial target was missing. Propagation stopped.",
  completed_with_gaps:"Some frames lost the target. Check its identity after each gap."
}
function errorText(e:unknown){
  return e instanceof RangeError||e instanceof SyntaxError?"The file is damaged or unsupported.":e instanceof Error?e.message:"An unexpected error occurred."
}

function save(blob:Blob,name:string){
  const link=document.createElement("a")
  link.href=URL.createObjectURL(blob);link.download=name
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000)
}

function Results({parse,result,download,elapsed,history,archive}:{parse?:Parse;result?:Result;
  download:(a:Artifact)=>void;elapsed?:number;history:boolean;archive?:Sequence}){
  const decision=result?.details.decision,hits=objects(result)
  const timing=result?.details.timing??archive?.report.timing
  const metric=(name:string,value?:number|null,suffix="")=>typeof value==="number"&&
    <div className="metric"><span>{name}</span><code>{value.toFixed(suffix?1:4)}{suffix}</code></div>
  if(!parse&&!result&&!history)return <div className="waiting"><Icon name="results" size={32}/><h3>No results yet</h3>
    <p>Normalize a query or run an analysis to inspect results here.</p></div>
  return <div className="report">
    {result&&<section className="outcome"><small>{result.details.batch?"ARCHIVED OUTCOME":"JOB OUTCOME"}</small>
      <h3>{nice(result.outcome)}</h3>
      <p>{result.clarification??messages[result.outcome]??nice(result.reason??"")}</p>
      <small>Independent accuracy is unmeasured.</small></section>}
    {result?.details.batch&&<section className="batchRec"><h3>Imported batch result</h3>
      <p>{result.details.batch.gpu} · Manual exchange</p>
      {metric("Worker processing",result.details.batch.elapsed_ms," ms")}
      <details><summary>Verified checksums</summary><p>Request</p><code>{result.details.batch.request_id}</code>
        <p>Result</p><code>{result.details.batch.result_sha256}</code></details></section>}
    {history&&<section><h3>Historical visualization</h3><p>Opened locally. Authenticity and review status are not established by import.</p></section>}
    {parse&&<section><h3>Normalization</h3><p lang={parse.language} dir="auto">{parse.raw}</p>
      <strong dir="ltr">{parse.prompt??parse.clarification??nice(parse.status)}</strong>
      {parse.reason&&<p>{parse.reason}</p>}
      {parse.relation&&<p>{parse.target?.noun} → {nice(parse.relation)} → {parse.reference?.noun}</p>}
      <small>{parse.version}</small></section>}
    {hits.length>0&&<section><h3>Detector matches · {hits.length}</h3>
      {hits.map((h,i)=><div key={i} className="metric"><span>{h.label}{h.role?" · "+h.role:""}</span><code>{h.match.toFixed(4)}</code></div>)}
      <small>Uncalibrated scores. Compare within the same detector and prompt.</small></section>}
    {decision&&<section><h3>Spatial ranking</h3><p>{result?.details.engine} · {nice(result?.details.relation??"")}</p>
      {metric("Selected rank",decision.selected?.rank_score)}{metric("Geometry",decision.selected?.geometry)}
      {metric("Margin",decision.margin)}
      <small>Pair ranking combines geometry and detector evidence. The margin measures separation between alternatives.</small>
      <details><summary>Candidate pairs ({decision.ranking.length})</summary>
        {decision.ranking.map((pair,i)=><p key={i}>T{pair.target.index} / R{pair.reference.index} · {pair.rank_score.toFixed(3)} · {nice(pair.rejection??"eligible")}</p>)}
      </details></section>}
    {result?.details.predicted_iou!=null&&<section><h3>Mask quality estimate</h3>{metric("SAM predicted IoU",result.details.predicted_iou)}<small>Model estimate. Measuring overlap requires a reviewed reference mask.</small></section>}
    {result?.details.object_logit!=null&&<section>{metric("SAM object logit",result.details.object_logit)}</section>}
    {result?.details.grounding&&<section><h3>Initial selection</h3>
      {metric("Detector match",result.details.grounding.detector_match)}
      {metric("Spatial rank",result.details.grounding.spatial_rank)}
      <p>Prompt · xyxy in pixels</p><code>{result.details.grounding.prompt_xyxy.map(v=>v.toFixed(1)).join(", ")}</code>
      <small>Uncalibrated model and geometry scores.</small></section>}
    {result?.details.counts&&<section><h3>Tracking frames</h3>
      <small>Frame coverage alone cannot establish identity or boundary accuracy.</small>
      {Object.entries(result.details.counts).map(([name,n])=><div className="metric" key={name}>
        <span>{nice(name)}</span><code>{n}</code></div>)}</section>}
    {(elapsed!=null||timing||result?.details.processing_ms!=null)&&<section><h3>Timing</h3>
      {metric("Client elapsed",elapsed," ms")}{metric("Segmentation",result?.details.processing_ms," ms")}
      {metric("Initialization",timing?.initialization_ms," ms")}{metric("Propagation median",timing?.propagation_median_ms," ms")}
      {metric("Propagation rate",timing?.propagation_fps," fps")}{metric("Pipeline",timing?.pipeline_ms," ms")}
      <small>Stage timings and client wait measure different intervals. Throughput excludes manual transfer.</small></section>}
    {result?.artifacts.map(a=><button key={a.id} className="secondary" onClick={()=>download(a)}><Icon name="download"/>Download {a.kind}</button>)}
  </div>
}

function Studio(){
  const token=useRef(""),dialog=useRef<HTMLDialogElement>(null),password=useRef<HTMLInputElement>(null)
  const fileInput=useRef<HTMLInputElement>(null),importInput=useRef<HTMLInputElement>(null)
  const stop=useRef(false),live=useRef(false)
  const [cap,setCap]=useState<Capabilities>(),[connectedError,authError]=useState(""),[connecting,setConnecting]=useState(false)
  const [media,setMedia]=useState<Media>(),[archive,setArchive]=useState<Sequence>(),[history,setHistory]=useState(false)
  const [s,set]=useState(initial),[tab,choose]=useState("Setup"),[busy,work]=useState(""),[error,fail]=useState("")
  const [job,update]=useState<Job>(),[parse,parsed]=useState<Parse>(),[result,finished]=useState<Result>()
  const [mask,setMask]=useState<Blob>(),[elapsed,time]=useState<number>(),[cancelling,stopping]=useState(false)
  const [retry,setRetry]=useState<Job>()
  const exchange=useRef<HTMLDialogElement>(null)
  const [step,move]=useState<Chapter>()
  const imported=result?.details.batch
  const locked=!!busy
  function connect(){authError("");dialog.current?.showModal()}
  function disconnect(){token.current="";setCap(undefined);if(imported)clear();else if(!history)reset();dialog.current?.close()}
  async function authenticate(){
    const field=password.current!,input=field.value.trim()
    field.value=""
    setConnecting(true);authError("")
    try{
      if(!/^\d{8}$/.test(input)&&!/^[A-Za-z0-9_-]{32,128}$/.test(input))
        throw Error("Use the 8-digit launcher code or your manual API token.")
      const key=/^\d{8}$/.test(input)?await pairLauncher(input):input
      const api=client(key),data=await api.capabilities()
      if(!dialog.current?.open)return
      token.current=key;setCap(data);fail("");dialog.current.close()
    }catch(e){authError(errorText(e))}
    finally{setConnecting(false)}
  }
  function reset(){
    parsed(undefined);finished(undefined);time(undefined);setMask(undefined);update(undefined);setRetry(undefined)
    setArchive(undefined);choose("Setup");fail("")
  }
  function change(next:Partial<Settings>){
    reset();set({...s,...next})
  }
  function clear(){reset();setHistory(false);setMedia(undefined)}
  function report(e:unknown){
    if(e instanceof ApiError&&["unauthorized","offline"].includes(e.code)){token.current="";setCap(undefined)}
    fail(errorText(e))
  }
  async function open(file:File,historical=false){
    if(locked||live.current)return
    live.current=true;work("Checking file");fail("")
    try{
      const zip=historical&&file.name.toLowerCase().endsWith(".zip")?await sequence(file):undefined
      const item=zip?{file,width:zip.report.size[0],height:zip.report.size[1]}:await inspect(file,cap)
      reset();setMedia(item);setHistory(historical);setArchive(zip)
      if(historical)choose("Results")
      else set({...s,operation:file.type==="video/mp4"?"track":s.operation==="track"?"ground":s.operation})
    }catch(e){report(e)}
    finally{work("");live.current=false}
  }
  async function run(normalizeOnly=false,resume?:Job){
    if(live.current||history||imported)return
    if(!token.current)return connect()
    live.current=true;stop.current=false;stopping(false)
    const api=client(token.current), start=performance.now()
    let current=resume
    if(!resume)reset()
    fail("");work("Normalizing")
    try{
      if(!resume){
        const p=await api.normalize(s)
        if(stop.current){fail("Request cancelled.");return}
        parsed(p)
        if(normalizeOnly||p.status!=="ok"){choose("Results");return}
        if(!media||stop.current)return
        work("Submitting")
        current=await api.submit(media.file,s)
      }
      work("Processing")
      const r=await monitor(api,current!,j=>{current=j;update(j)},()=>stop.current)
      setRetry(undefined)
      if(!r){fail("Job cancelled.");return}
      finished(r);time(performance.now()-start);choose("Results")
      const layer=r.artifacts.find(a=>a.kind==="mask"||a.kind==="tracking")
      if(layer){
        work("Verifying output")
        const blob=await api.artifact(current!.id,layer)
        if(layer.kind==="mask")setMask(blob)
        else setArchive(await sequence(blob))
      }
    }catch(e){
      if(current&&!["failed","cancelled"].includes(current.status))setRetry(current)
      report(e)
    }finally{live.current=false;work("");stopping(false)}
  }
  async function download(a:Artifact){
    if(!token.current)return connect()
    if(!job||locked)return
    work("Verifying download")
    try{
      const blob=await client(token.current).artifact(job.id,a)
      save(blob,"sceneseek-"+a.kind+(a.kind==="tracking"?".zip":".png"))
    }catch(e){report(e)}finally{work("")}
  }
  const browse=()=>fileInput.current?.click()
  async function sample(settings:Settings){
    fail("");work("Normalizing example")
    try{return await client(token.current).normalize(settings)}
    catch(e){report(e);throw e}
    finally{work("")}
  }
  function replay(){
    exchange.current?.showModal()
    exchange.current?.querySelector<HTMLInputElement>("input[type=file]")?.focus()
  }
  const canRun=!!media&&!!s.text.trim()&&!history&&!locked&&!imported
  async function accept(receipt:Receipt & {file:File}){
    const item=await inspect(receipt.file,cap)
    const {result:r,job:j}=receipt
    const layer=r.artifacts.find(a=>a.kind==="mask"||a.kind==="tracking")
    const data=layer&&await client(token.current).artifact(j.id,layer)
    const video=data&&layer?.kind==="tracking"?await sequence(data):undefined
    reset();setMedia(item);setHistory(false);set(receipt.settings);parsed(receipt.normalization)
    update(j);finished(r);setArchive(video);setMask(video?undefined:data);choose("Results")
    if(step)move(receipt.settings.operation)
  }
  const status=cap?.worker_configured?"Worker configured":cap?"Local API · No worker":"API disconnected"
  return <>
    <header><div className="wrap">
      <div className="brand"><Logo/>SceneSeek <em>AI</em></div>
      <div className="divider"/><div className="product"><Icon name="layers"/>Local workspace</div>
      <span className="spacer"/>
      <span className={"status "+(cap?"online":"")}><b/>{status}</span>
      <button className="secondary" disabled={locked} onClick={connect}><Icon name="plug" size={16}/>{cap?"Connection":"Connect API"}</button>
    </div></header>
    <main className="wrap">
      <div className="heading"><h1>Vision Studio</h1><div className="spacer"/>
        <button className="secondary" disabled={locked} onClick={()=>cap?exchange.current?.showModal():connect()}><Icon name="layers"/>GPU batch</button>
        <button className="secondary" disabled={locked} onClick={()=>importInput.current?.click()} title="Open a historical PNG, JPEG, WebP, MP4 or tracking ZIP locally"><Icon name="history"/>Open visual</button>
        <button className="secondary startTour" disabled={locked} aria-pressed={!!step}
          onClick={()=>move(step?undefined:imported?s.operation:"ground")}><Icon name="play"/>{step?"Exit demo":"Guided demo"}</button>
        {media&&<button className="primary" aria-label="New media" disabled={locked} onClick={browse}><Icon name="upload"/><span>New media</span></button>}
      </div>
      {[false,true].map(h=><input type="file" hidden key={String(h)} ref={h?importInput:fileInput}
        accept={"image/png,image/jpeg,image/webp,video/mp4"+(h?",.zip":"")} onChange={e=>{
          const f=e.target.files?.[0]; e.target.value=""; if(f)void open(f,h)
        }}/>)}
      {error&&<div className="notice" role="alert"><Icon name="info"/><span>{error}</span>
        {retry&&<button disabled={locked} onClick={()=>run(false,retry)}>Resume job</button>}
        <button aria-label="Dismiss message" onClick={()=>fail("")}><Icon name="close"/></button></div>}
      {imported&&<div className="notice"><Icon name="layers"/><span>Imported Kaggle batch · {operations[s.operation]} · {s.detector==="owlv2"?"OWLv2":"Grounding DINO"} · No live connection</span>
        <button onClick={clear} disabled={locked}>Close result</button></div>}
      {step&&<Tour {...{step,move,locked,connect,replay}} connected={!!cap} hasMedia={!!media}
        current={imported?s.operation:undefined} normalize={sample}/>}
      {(!step||media)&&<div className="workspace">
        <Viewer {...{media,history,archive,mask,locked,browse,clear}} imported={!!imported} drop={f=>void open(f)} hits={objects(result)}/>
        <aside className="panel">
          <div className="tabs">{["Setup","Results"].map(name=><button key={name} aria-pressed={tab===name}
            onClick={()=>choose(name)}><Icon name={name==="Setup"?"controls":"results"}/>{name}
            {name==="Results"&&(parse||result||history)&&<b/>}</button>)}</div>
          {tab==="Results"?<Results {...{parse,result,download,elapsed,history,archive}}/>:
          <fieldset disabled={locked||history||!!imported} className="settings">
            <div><h2>Operation</h2>
              <div className="ops">{(Object.keys(operations) as Operation[]).map(op=>
                <button aria-pressed={s.operation===op} key={op} onClick={()=>{
                  if(media&&!!media.count!==(op==="track")){fail("Choose "+(op==="track"?"an MP4":"an image")+" with New media to switch operation.");return}
                  change({operation:op})
                }}><Icon name={op}/>{operations[op]}</button>)}</div>
            </div>
            <label>Detector<div className="select"><Icon name="model"/>
              <select value={s.detector} onChange={e=>change({detector:e.target.value as Settings["detector"]})}>
                <option value="dino">Grounding DINO Tiny</option><option value="owlv2">OWLv2 Base</option>
              </select><Icon name="down" size={16}/></div></label>
            <div className="rule"/>
            <div><h2>Query language</h2>
              <div className="languages">{(["en","ur","ur-Latn"] as const).map((language,i)=>
                <button lang={language} key={language} aria-pressed={s.language===language}
                  onClick={()=>change({language})}>{["English","اردو","Roman Urdu"][i]}</button>)}</div>
            </div>
            <div><div className="between"><label htmlFor="expression">Expression</label>
              <button className="normalize" disabled={!s.text.trim()} onClick={()=>run(true)}><Icon name="text" size={16}/>Normalize</button></div>
              <div className="prompt"><textarea lang={s.language} dir={s.language==="ur"?"rtl":"ltr"}
                id="expression" maxLength={300} rows={3} value={s.text}
                placeholder={s.language==="ur"?"کتاب کے بائیں طرف کپ":s.language==="ur-Latn"?"Kitab ke baen cup":s.operation==="ground"?"Describe the object to find…":"The cup to the left of the book"}
                onChange={e=>change({text:e.target.value})}/><output>{s.text.length}/300</output></div>
              {s.operation!=="ground"&&<small>Include one target, a relation and a reference object.</small>}
            </div>
          </fieldset>}
          <div className="actions">
            {locked?
              <div className="running" role="status"><div className="between">{cancelling?"Cancelling…":busy+"…"}
                {["Normalizing","Submitting","Processing"].includes(busy)&&<button disabled={cancelling} onClick={()=>{stop.current=true;stopping(true)}}>Cancel</button>}
                </div><progress aria-label={busy} max="100" value={busy==="Processing"?job?.progress:undefined}/></div>:
              imported?<button className="secondary wide" onClick={clear}>Close imported result</button>:history?<button className="secondary wide" onClick={clear}>Close historical result</button>:
              <button className="primary wide" disabled={!canRun} onClick={()=>run()}><Icon name="play" size={17}/>Run analysis</button>}
            <small className={cap&&!cap.worker_configured?"warn":""}>{imported?"Imported outcome · No human review":history?"No data sent to the API":cap&&!cap.worker_configured?"No live worker · Normalize or use GPU batch":!cap?"Connect the local API to analyze media":s.operation==="track"&&!cap.video_validator?"Video validator unavailable":"Local API · Worker configured"}</small>
          </div>
        </aside>
      </div>}
      <footer><Icon name="lock" size={14}/> Private workspace <span>·</span> Local files only <div className="spacer"/><span className="mono">API v1</span></footer>
    </main>
    <dialog ref={dialog} aria-labelledby="connect-title" onCancel={e=>{if(connecting)e.preventDefault()}} onClose={()=>{if(password.current)password.current.value=""}}>
      <div className="between"><h2 id="connect-title">Local API connection</h2><button disabled={connecting} aria-label="Close" onClick={()=>dialog.current?.close()}><Icon name="close"/></button></div>
      <p>127.0.0.1:8000 · FastAPI v1</p>
      {cap?<><p>{cap.worker_configured?"Inference worker configured.":workerNotice}</p>
        <button className="secondary wide" onClick={disconnect}>Disconnect and clear results</button></>:
        <><label>Launcher code or temporary API token<input type="password" ref={password} autoComplete="off" spellCheck={false}
          disabled={connecting} onKeyDown={e=>{if(e.key==="Enter")void authenticate()}}/></label>
        <p>Enter the 8 digits in the SceneSeek launcher. For manual startup use your API token. Disconnect or refresh to clear this tab’s token.</p>
        {connectedError&&<p role="alert">{connectedError}</p>}
        <button className="primary wide" disabled={connecting} onClick={authenticate}>{connecting?"Connecting…":"Connect API"}</button></>}
    </dialog>
    <BatchDialog dialog={exchange} connected={!!cap} source={canRun?media?.file:undefined} settings={s}
      transport={()=>manualTransport(client(token.current))} {...{save,accept,report}}/>
  </>
}
declare const ReactDOM:typeof import("react-dom/client")
ReactDOM.createRoot(document.getElementById("root")!).render(<Studio/>)
