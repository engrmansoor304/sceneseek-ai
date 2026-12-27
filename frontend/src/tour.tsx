import {Icon} from "./icons.tsx"
import type {Language,Operation,Parse,Settings} from "./api.ts"

const chapters=[
  {id:"ground",label:"Grounding",title:"Find an object",text:"A detector matches the expression to regions in a photograph. Inspect the label and box together. A strong match can still be wrong.",
    focus:"Toggle boxes and labels. Check whether the strongest match covers the intended object."},
  {id:"language",label:"Language",title:"Three ways to ask",text:"Choose a language and run the local grammar. Compare the object roles and the direction of the relation.",
    focus:"The parser receives only the expression and language. No image is needed."},
  {id:"spatial",label:"Spatial",title:"Which cup?",text:"The detector searches for cups and a book separately. SceneSeek ranks candidate pairs using their relative positions.",
    focus:"Inspect the selected pair, rejected alternatives and margin. An unclear reference can trigger abstention."},
  {id:"segment",label:"Segmentation",title:"Trace the boundary",text:"A selected box prompts SAM 2.1. Ambiguous selections stop before segmentation.",
    focus:"Adjust mask opacity and inspect the handle and rim. Predicted IoU estimates mask quality without a reference mask."},
  {id:"track",label:"Tracking",title:"Follow one object",text:"SAM 2.1 starts from the selected object in frame one and propagates the mask across the clip.",
    focus:"Step through frames. Check for gaps, occlusion and identity drift even if every frame has a mask."}
] as const
export type Chapter=Operation|"language"
const examples:Record<Language,string>={en:"cup left of book",ur:"کتاب کے بائیں طرف کپ","ur-Latn":"kitab ke baen cup"}

// Original diagram for the guide only. Never converted to media or sent to a model.
function Scene(){
  return <svg className="stillLife" viewBox="0 0 620 300" role="img" aria-label="Illustration of two teal cups with a closed orange book between them">
    <defs>
      <linearGradient id="glaze">
        <stop stopColor="#217e80"/><stop offset=".26" stopColor="#77ebce"/><stop offset=".64" stopColor="#32bcae"/><stop offset="1" stopColor="#146168"/>
      </linearGradient>
      <linearGradient id="cover" x2="1" y2="1"><stop stopColor="#ffda91"/><stop offset="1" stopColor="#df864e"/></linearGradient>
      <linearGradient id="paper"><stop stopColor="#e1b78c"/><stop offset=".48" stopColor="#ffe3c4"/><stop offset=".5" stopColor="#cca278"/><stop offset="1" stopColor="#9b744f"/></linearGradient>
      <radialGradient id="shade"><stop stopColor="#000b"/><stop offset="1" stopColor="#0000"/></radialGradient>
      <g id="vessel">
        <ellipse cx="8" cy="45" rx="103" ry="29" fill="url(#shade)"/>
        <path d="M48 -27 C111 -57 85 22 43 20" fill="none" stroke="#25888a" strokeWidth="16"/>
        <path d="M50 -31 C104 -58 85 10 48 16" fill="none" stroke="#74dfc6" strokeWidth="5"/>
        <path d="M-58 -47 Q-58 18 -43 37 C-30 54 30 54 43 37 Q58 18 58 -47Z" fill="url(#glaze)"/>
        <ellipse cy="-47" rx="58" ry="21" fill="#b2f9dc"/>
        <ellipse cy="-47" rx="52" ry="17" fill="#16555b"/>
        <path d="M-49 -42 Q-4 -65 49 -42 C40 -25 -38 -25 -49 -42" fill="#392929"/>
        <path d="M-44 -39 Q-17 -50 2 -47" stroke="#af7a52" strokeWidth="2" fill="none"/>
        <path d="M-39 -18 Q-39 7 -32 19" stroke="#aff7d8" opacity=".46" strokeLinecap="round" strokeWidth="6" fill="none"/>
      </g>
    </defs>
    <path d="M16 176 302 58 605 167 316 285Z" fill="#1a383f" fillOpacity=".5" stroke="#376169"/>
    <path d="M77 150 378 260 M139 125 440 234 M201 99 502 209 M257 75 561 184 M79 199 367 81 M141 221 428 103 M201 243 490 126 M264 266 554 148" fill="none" stroke="#305259" strokeWidth=".8"/>
    <use href="#vessel" transform="translate(477 127) scale(.82)"/>
    <ellipse cx="317" cy="216" rx="149" ry="49" fill="url(#shade)"/>
    <path d="M202 197 334 140 424 176 290 239Z" fill="#af5639"/>
    <path d="M208 173 290 203 418 148 418 175 290 234 208 199Z" fill="url(#paper)"/>
    <path d="M212 181 291 212 416 157 M212 188 290 221 417 166" stroke="#a6744d" strokeWidth="1" fill="none"/>
    <path d="M202 169 333 112 424 147 290 207Z" fill="url(#cover)" stroke="#fedb9d"/>
    <path d="M202 169 290 207 290 239 202 201Q193 184 202 169" fill="#c66c42"/>
    <path d="M219 176 349 119" stroke="#ad6749" strokeWidth="2"/>
    <path d="M280 165 336 140 M294 169 329 154" stroke="#fff1ce" strokeWidth="4"/>
    <path d="M389 186 389 217 381 214 372 224 372 194Z" fill="#eb6659"/>
    <use href="#vessel" transform="translate(141 139) scale(-1 1)"/>
  </svg>
}

type Props={
  step:Chapter;move:(step?:Chapter)=>void;connected:boolean;locked:boolean;hasMedia:boolean
  current?:Operation;connect:()=>void;replay:()=>void
  normalize:(sample:Settings)=>Promise<Parse>
}

export function Tour({step,move,connected,locked,hasMedia,current,connect,replay,normalize}:Props){
  const [language,setLanguage]=React.useState<Language>("ur")
  const [parsed,setParsed]=React.useState<Parse>(),[pending,wait]=React.useState(false)
  const index=chapters.findIndex(c=>c.id===step),chapter=chapters[index]
  const grammar=step==="language",compact=hasMedia&&!grammar
  const busy=locked||pending
  async function run(){
    wait(true);setParsed(undefined)
    try{setParsed(await normalize({text:examples[language],language,operation:"spatial",detector:"owlv2"}))}
    catch{/* Studio displays the API error and handles lost authorization. */}
    finally{wait(false)}
  }
  return <section className={"tour panel"+(compact?" compact":"")} aria-label="Guided demo">
    <nav aria-label="Demo chapters">{chapters.map((item,i)=>
      <button key={item.id} aria-current={step===item.id?"step":undefined} disabled={busy}
        onClick={()=>move(item.id)}><span>0{i+1}</span>{item.label}</button>)}</nav>
    <div className="lesson">
      {!compact&&<div className="concept"><Scene/><small>Concept illustration · No model output</small></div>}
      <div className="narrative" key={step}>
        <small className="kicker">GUIDED DEMO &nbsp; / &nbsp; 0{index+1} OF 05</small>
        <h2>{chapter.title}</h2><p>{chapter.text}</p>
        {grammar?<div className="sample">
          <div className="languages">{(["en","ur","ur-Latn"] as const).map((lang,i)=>
            <button key={lang} disabled={busy} aria-pressed={language===lang}
              onClick={()=>{setParsed(undefined);setLanguage(lang)}}>{["English","اردو","Roman Urdu"][i]}</button>)}</div>
          <div className="phrase" lang={language} dir={language==="ur"?"rtl":"ltr"}>{examples[language]}</div>
          <button disabled={busy} className="primary" onClick={connected?run:connect}><Icon name="language"/>{pending?"Normalizing…":connected?"Normalize example":"Connect API"}</button>
          <div role="status" className="parsed">
            {parsed?<><small>{parsed.version} · {parsed.status}</small>
              <strong>{parsed.prompt??parsed.clarification??parsed.reason??parsed.status}</strong>
              {parsed.relation&&<dl>{[["Target",parsed.target?.noun],["Relation",parsed.relation.replaceAll("_"," ")],["Reference",parsed.reference?.noun]].map(([k,v])=>
                <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}</>:<small>{pending?"Waiting for the local API…":chapter.focus}</small>}
          </div>
        </div>:<>
          <p className="focus">{chapter.focus}</p>
          <button className="primary" disabled={busy} onClick={connected?replay:connect}><Icon name="history"/>{connected?"Import past result":"Connect to import"}</button>
          <small>{current===step?"Matching archive open below. Check the reported outcome.":current?"Another operation is open below.":"Use an approved v2 ZIP pair and trusted checksum. No live inference."}</small>
        </>}
      </div>
    </div>
    <div className="tourNav">
      <button disabled={busy||!index} onClick={()=>move(chapters[index-1].id)}><Icon name="left"/>Back</button>
      <button disabled={busy} onClick={()=>move()}>Exit guide</button>
      <button disabled={busy} onClick={()=>move(chapters[index+1]?.id)}>{index===4?"Finish":"Next"}<Icon name="right"/></button>
    </div>
  </section>
}
