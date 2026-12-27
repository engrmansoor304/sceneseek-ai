import {Icon,Illustration,type Glyph} from "./icons.tsx"
import type {Hit} from "./api.ts"
import type {Media,Sequence} from "./media.ts"
const {useState,useEffect,useRef}=React

function useURL(blob?:Blob) {
  const [value,set]=useState<{blob:Blob;url:string}>()
  useEffect(()=>{
    if(!blob)return
    const url=URL.createObjectURL(blob)
    set({blob,url})
    return ()=>URL.revokeObjectURL(url)
  },[blob])
  return value?.blob===blob?value?.url:undefined
}
function Mask({blob,opacity}:{blob:Blob;opacity:number}) {
  const ref=useRef<HTMLCanvasElement>(null)
  const [error,setError]=useState(false)
  useEffect(()=>{
    let active=true
    createImageBitmap(blob).then(bitmap=>{
      const canvas=ref.current
      if(!active||!canvas){bitmap.close();return}
      canvas.width=bitmap.width;canvas.height=bitmap.height
      const c=canvas.getContext("2d")!
      c.drawImage(bitmap,0,0);bitmap.close()
      const pixels=c.getImageData(0,0,canvas.width,canvas.height)
      for(let i=0;i<pixels.data.length;i+=4){
        pixels.data[i+3]=pixels.data[i]
        pixels.data[i]=46;pixels.data[i+1]=225;pixels.data[i+2]=185
      }
      c.putImageData(pixels,0,0)
    }).catch(()=>{if(active)setError(true)})
    return ()=>{active=false}
  },[blob])
  return error?<span role="alert">Mask decoding failed</span>:<canvas ref={ref} style={{opacity}} aria-label="Predicted target mask"/>
}

type Props={media?:Media; history:boolean; imported:boolean; archive?:Sequence; hits:Hit[]; mask?:Blob; locked:boolean
  browse:()=>void; drop:(file:File)=>void; clear:()=>void}

export function Viewer({media,history,imported,archive,hits,mask,locked,browse,drop,clear}:Props) {
  const [zoom,setZoom]=useState(100),[boxes,showBoxes]=useState(true),[labels,showLabels]=useState(true)
  const [opacity,setOpacity]=useState(45),[visible,showMask]=useState(true)
  const [drag,setDrag]=useState(false),[frame,change]=useState(0)
  const [preview,show]=useState<Blob>(),[error,warn]=useState("")
  const video=useRef<HTMLVideoElement>(null),panel=useRef<HTMLElement>(null),area=useRef<HTMLDivElement>(null)
  const [space,resize]=useState({w:1,h:1})
  const url=useURL(archive?preview:media?.file)
  const row=archive?.report.frames[frame]
  const total=archive?.report.frames.length??media?.count??0
  const fps=archive?.report.source_fps??media?.fps
  useEffect(()=>{
    const observer=new ResizeObserver(([e])=>resize({w:e.contentRect.width,h:e.contentRect.height}))
    observer.observe(area.current!)
    return ()=>observer.disconnect()
  },[])
  useEffect(()=>{
    change(0);setZoom(100);warn("");show(undefined)
  },[media,archive])
  useEffect(()=>{
    if(!archive)return
    let active=true
    show(undefined);warn("")
    archive.read(frame).then(blob=>{if(active)show(blob)}).catch(()=>{if(active)warn("The exported frame failed verification.")})
    return ()=>{active=false}
  },[frame,archive])
  const w=media?.width??1,h=media?.height??1
  const scale=Math.min(space.w/w,space.h/h)*zoom/100
  function go(index:number) {
    change(index)
    if(video.current&&fps){video.current.pause();video.current.currentTime=(index+.1)/fps}
  }
  function tool(icon:Glyph,title:string,action:()=>void,disabled=false){
    return <button type="button" className="tool" title={title} aria-label={title} disabled={disabled} onClick={action}><Icon name={icon}/></button>
  }
  function toggle(icon:Glyph,name:string,on:boolean,fn:(v:boolean)=>void,disabled=false) {
    return <button type="button" className="layer" aria-pressed={on&&!disabled} disabled={disabled} onClick={()=>fn(!on)}><Icon name={icon} size={16}/>{name}</button>
  }
  return <section ref={panel} className="viewport panel" aria-label="Media viewer">
    <div className="bar">
      <Icon name="picture"/><strong title={media?.file.name}>{media?.file.name??"Media canvas"}</strong>
      {media&&tool("close","Remove media",clear,locked)}
      <div className="spacer"/>
      {tool("minus","Zoom out",()=>setZoom(zoom-25),!media||zoom<=25)}
      <output className="mono zoom">{zoom}%</output>
      {tool("plus","Zoom in",()=>setZoom(zoom+25),!media||zoom>=400)}
      <i/>{tool("fit","Fit to view",()=>setZoom(100),!media)}
      {tool("expand","Toggle fullscreen",()=>{(document.fullscreenElement?document.exitFullscreen():panel.current!.requestFullscreen()).catch(()=>warn("Fullscreen unavailable."))})}
    </div>
    {(history||imported)&&<div className="historic"><Icon name="history" size={16}/>
      {imported?"Imported v2 archive · Integrity checked":"Historical visual · Local view only"} · No new inference</div>}
    <div ref={area} className={"stage"+(drag?" dragging":"")}
      onDragOver={e=>{e.preventDefault();if(!locked)setDrag(true)}} onDragLeave={e=>{if(!(e.relatedTarget instanceof Node)||!e.currentTarget.contains(e.relatedTarget))setDrag(false)}}
      onDrop={e=>{e.preventDefault();setDrag(false);if(!locked&&e.dataTransfer.files[0])drop(e.dataTransfer.files[0])}}>
      {!media?<div className="empty">
        <Illustration/>
        <h2>{drag?"Release to preview":"Drop an image or video here"}</h2>
        <p>JPG, PNG, WebP up to 20 MiB <span>·</span> MP4 up to 64 MiB</p>
        <button type="button" className="primary" onClick={browse} disabled={locked}><Icon name="upload"/>Choose media</button>
      </div>:error?<p role="alert">{error}</p>:!url?<p role="status">{row&&!Object.keys(row.artifacts).length?"No exported preview for this frame.":"Loading media…"}</p>:
      <div className="plane" style={{width:w*scale,height:h*scale}}>
        {media.count&&!archive?<video src={url} controls playsInline ref={video}
          onTimeUpdate={e=>change(Math.min(total-1,Math.floor(e.currentTarget.currentTime*fps!)))}/>:
          <img src={url} alt={archive?"Exported annotated frame "+(frame+1):"Selected media"} onError={()=>warn("Unable to render the preview.")}/>}
        {visible&&mask&&<Mask blob={mask} opacity={opacity/100}/>}
        {hits.map(({normalized:[x,y,u,v],role,label,match},i)=>
          <div className={"region "+(role?.startsWith("reference")?"reference ":"")+(role?.includes("candidate")?"candidate":"")}
            key={i} style={{left:x*100+"%",top:y*100+"%",width:(u-x)*100+"%",height:(v-y)*100+"%",borderWidth:boxes?2:0}}>
            {labels&&<span style={{bottom:y*scale*h<28?"auto":"100%",right:x>.65?0:"auto"}}>{label} · {match.toFixed(3)}</span>}
          </div>)}
      </div>}
    </div>
    {total>0&&<div className="frameNav">
      {tool("left","Previous frame",()=>go(frame-1),frame===0)}
      <input type="range" min={0} max={total-1} value={frame} aria-label="Frame" onChange={e=>go(+e.target.value)}/>
      {tool("right","Next frame",()=>go(frame+1),frame===total-1)}
      <output className="mono">{frame+1} / {total}</output>
    </div>}
    {row&&<div className="frameMeta">{row.status.replaceAll("_"," ")} {row.object_id!=null&&" · ID "+row.object_id}
      {row.area_px!=null&&" · "+row.area_px.toLocaleString()+" px"} {row.processing_ms!=null&&" · "+row.processing_ms.toFixed(1)+" ms"}</div>}
    <div className="layers">
      {archive||history?<small>Exported visualization · Fixed layers</small>:<>
        {toggle("ground","Boxes",boxes,showBoxes,!hits.length)}
        {toggle("tag","Labels",labels,showLabels,!hits.length)}
        {toggle("segment","Mask",visible,showMask,!mask)}
        <i/><label>Opacity<input aria-label="Mask opacity" type="range" min={0} max={100} value={opacity} onChange={e=>setOpacity(+e.target.value)} disabled={!mask||!visible}/><span className="mono">{opacity}%</span></label>
      </>}
      {media&&<small className="dimensions mono">{w} × {h}{fps?" · "+fps.toFixed(1)+" fps":""}</small>}
    </div>
  </section>
}
