import {createServer} from "node:http"
import {readFile} from "node:fs/promises"
import {timingSafeEqual} from "node:crypto"
import {createInterface} from "node:readline"
import {performance} from "node:perf_hooks"

const managed=process.argv.includes("--managed")
const host="127.0.0.1:5173"
let pending,expiry
function forget(){
  clearTimeout(expiry)
  pending=undefined
}

// Only the launcher can arm a single exchange over its private stdin pipe.
async function pair(req,res){
  res.setHeader("Cache-Control","no-store")
  res.setHeader("X-Content-Type-Options","nosniff")
  res.setHeader("Content-Type","text/plain")
  const attempt=pending
  if(!attempt||req.headers.origin!=="http://"+host||req.headers["sec-fetch-site"]!=="same-origin"||
     req.headers["content-type"]!=="application/octet-stream"||req.headers["content-length"]!=="8"||
     req.headers["transfer-encoding"]||performance.now()>=attempt.until){
    res.writeHead(403).end()
    return
  }
  const chunks=[]
  try{for await(const chunk of req)chunks.push(chunk)}catch{return res.destroy()}
  const body=Buffer.concat(chunks)
  if(attempt!==pending||performance.now()>=attempt.until||body.length!==8||
     !timingSafeEqual(body,attempt.code)){
    if(attempt===pending&&--attempt.remaining<=0)forget()
    res.writeHead(403).end()
    return
  }
  forget()
  res.end(attempt.token)
  console.log("PAIRED")
}

const types={js:"text/javascript",css:"text/css",html:"text/html"}
const files=new Set(["index.html","react.js","react-dom.js","main.js","api.js","media.js","studio.css","viewer.js","icons.js",
  "batch.js","batchHistory.js","batchDialog.js","tour.js"])
const server=createServer(async (req,res)=>{
  const name=req.url==="/"?"index.html":req.url.slice(1)
  if(managed&&req.headers.host===host&&req.method==="POST"&&req.url==="/pair")return pair(req,res)
  if(req.headers.host!==host || req.method!=="GET" || !files.has(name)){
    res.writeHead(404).end()
    return
  }
  const data=await readFile(new URL("./dist/"+name,import.meta.url)).catch(()=>null)
  if(!data){res.writeHead(503).end("Run npm run build first.");return}
  res.writeHead(200,{
    "Content-Type":types[name.split(".").pop()]+"; charset=utf-8",
    "Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
    "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src blob:; connect-src http://127.0.0.1:8000"+(managed?" http://"+host+"/pair":"")+"; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
  })
  res.end(data)
})
if(managed){
  // Don't announce readiness with a partial build.
  for(const name of files){
    if(!(await readFile(new URL("./dist/"+name,import.meta.url))).length)throw Error("Incomplete build")
  }
}
server.listen(5173,"127.0.0.1",()=>console.log(managed?"READY":"SceneSeek Studio   http://"+host))
if(managed){
  const control=createInterface({input:process.stdin})
  control.on("line",line=>{
    if(!/^[0-9]{8} [A-Za-z0-9_-]{43}$/.test(line))return
    const [code,token]=line.split(" ")
    forget()
    pending={code:Buffer.from(code),token,until:performance.now()+120000,remaining:5}
    expiry=setTimeout(forget,120000).unref()
  })
  control.on("close",()=>{
    forget()
    server.close()
    setTimeout(()=>server.closeAllConnections(),3000).unref()
  })
}
