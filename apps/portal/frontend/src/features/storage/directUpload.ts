import {storageApi, StorageRequestError} from "./api"

type Session = {id:string, chunk_size:number, received:number, direct_part_size?:number}
type Status = {parts:number[], size:number, received:number}
type Ticket = {url:string, headers:Record<string,string>, size:number}

async function cache(key:string, value?:Session|null):Promise<Session|undefined> {
  if (!globalThis.indexedDB) return
  return new Promise<Session|undefined>((resolve,reject)=>{
    const open = indexedDB.open("cloudbox-uploads",1)
    open.onupgradeneeded=()=>open.result.createObjectStore("sessions")
    open.onerror=()=>reject(open.error)
    open.onblocked=()=>resolve(undefined)
    open.onsuccess=()=>{
      const db=open.result
      const tx=db.transaction("sessions",value===undefined?"readonly":"readwrite")
      const store=tx.objectStore("sessions")
      const op=value===undefined?store.get(key):value?store.put(value,key):store.delete(key)
      tx.oncomplete=()=>{db.close(); resolve(value===undefined?op.result:undefined)}
      tx.onabort=()=>{db.close(); reject(tx.error)}
    }
  }).catch(()=>undefined)
}

async function hash(blob:Blob) {
  const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer())
  return btoa(String.fromCharCode(...new Uint8Array(digest)))
}

export async function openSession(base:string,file:File,body:string,signal:AbortSignal) {
  const key=globalThis.crypto?.subtle ? await hash(new Blob([JSON.stringify([base,body,file.lastModified]),
    file.slice(0,65536),file.slice(-65536)])) : ""
  const saved=key?await cache(key):undefined
  if(saved?.direct_part_size) {
    try {
      const state=await storageApi<Status>(base+"/"+saved.id+"/parts",{signal})
      if(state.size===file.size) return {...saved,key}
    } catch(error) {
      if(!(error instanceof StorageRequestError) || ![404,409,403].includes(error.status??0))throw error
    }
    await cache(key,null)
  }
  const session=await storageApi<Session>(base,{method:"POST",body,signal})
  if(key && session.direct_part_size)await cache(key,session)
  return {...session,key}
}

export async function directUpload(base:string,file:File,session:Session & {key:string},signal:AbortSignal,
    progress:(percent:number,details:string)=>void,paused:()=>boolean=()=>false) {
  const size=session.direct_part_size
  if(!size || !globalThis.crypto?.subtle)return false
  const path=base+"/"+session.id
  const post={method:"POST",signal}
  const state=await storageApi<Status>(path+"/parts",{signal})
  const done=new Set(state.parts)
  const total=Math.ceil(file.size/size)
  const start=performance.now()
  let next=1,bytes=0,sent=0,stopped=false
  const part=(n:number)=>file.slice((n-1)*size,n*size)
  for(const n of done)bytes+=part(n).size
  async function worker(){
    while(!stopped && next<=total){
      signal.throwIfAborted()
      while(!stopped&&paused()&&!signal.aborted)await new Promise(r=>setTimeout(r,200))
      signal.throwIfAborted()
      // Other workers may have claimed the final part during the pause.
      if(stopped || next>total)return
      const number=next++
      const data=part(number)
      const checksum=await hash(data)
      // Re-sign already received parts too: the server rejects changes in a reselected file.
      for(let attempt=0;attempt<=5;attempt++){
        try{
          const ticket=await storageApi<Ticket>(path+"/parts/presign",{...post,body:JSON.stringify({number,checksum})})
          if(done.has(number))break
          if(ticket.size!==data.size)throw Error("Kích thước phần không hợp lệ.")
          const r=await fetch(ticket.url,{method:"PUT",body:data,headers:ticket.headers,credentials:"omit",
            referrerPolicy:"no-referrer",redirect:"error",signal})
          if(!r.ok && r.status!==412)throw Error("S3 "+r.status)
          done.add(number); bytes+=data.size; sent+=data.size
          const rate=sent*1000/Math.max(1,performance.now()-start)
          progress(Math.floor(bytes/file.size*100),done.size+"/"+total+" phần · "+(rate/1048576).toFixed(1)+" MiB/s · còn "+Math.ceil((file.size-bytes)/rate)+" giây")
          break
        }catch(error){
          signal.throwIfAborted()
          if(error instanceof StorageRequestError && [400,401,403,404,409,413].includes(error.status??0))throw error
          if(attempt===5){stopped=true;return}
          await new Promise(r=>setTimeout(r,250*2**attempt))
        }
      }
    }
  }
  const workers=await Promise.allSettled(Array.from({length:Math.min(4,total)},worker))
  for(const result of workers)if(result.status==="rejected")throw result.reason
  const confirmed=await storageApi<Status>(path+"/parts/confirm",post)
  // A blocked CORS request or unavailable S3 endpoint can fall back to same-origin PUT.
  let offset=confirmed.received
  while(offset<file.size){
    const data=file.slice(offset,offset+size)
    const ack=await storageApi<Status>(path,{method:"PUT",signal,body:data,
      headers:{"Content-Type":"application/octet-stream","Upload-Offset":String(offset)}})
    if(ack.received!==offset+data.size)throw Error("Vị trí tải lên không hợp lệ.")
    offset=ack.received
    progress(Math.floor(offset/file.size*100),"Qua CloudBox")
  }
  await storageApi(path+"/complete",post)
  if(session.key)await cache(session.key,null)
  return true
}
