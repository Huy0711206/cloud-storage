import {useEffect, useRef, useState} from "react"
import {csrfToken} from "@/shared/csrf"
import type {PageData} from "@/shared/types"
import {Button} from "@/components/ui/button"
import {Input} from "@/components/ui/input"

type GoogleAPI = {
 initialize(options:{client_id:string; nonce:string; callback:(result:{credential:string})=>void}):void
 renderButton(target:HTMLElement,options:Record<string,string|number>):void
}
let loading:Promise<GoogleAPI>|undefined
function googleClient(){
 return loading??=new Promise<GoogleAPI>((resolve,reject)=>{
  const script=document.createElement("script")
  script.src="https://accounts.google.com/gsi/client"
  script.async=true
  script.onload=()=>resolve((window as unknown as {google:{accounts:{id:GoogleAPI}}}).google.accounts.id)
  script.onerror=reject
  document.head.appendChild(script)
 })
}

export function GoogleLogin({data}:{data:PageData}){
 const host=useRef<HTMLDivElement>(null)
 const [pending,setPending]=useState("")
 const [error,setError]=useState("")
 const [busy,setBusy]=useState(false)
 const {google_client_id:client,google_nonce:nonce}=data
 async function submit(credential:string,password=""){
  setBusy(true)
  setError("")
  try{
   const response=await fetch("/auth/google",{method:"POST",headers:{"X-CSRF-Token":csrfToken()},body:new URLSearchParams({credential,password})})
   const result=await response.json()
   if(response.ok&&result.redirect==="/dashboard"){location.assign("/dashboard");return}
   setPending(response.status===409?credential:"")
   setError(typeof result.detail==="string"?result.detail:"Vui lòng đăng nhập lại.")
  }catch{setError("Chưa thể kết nối. Bạn có thể đăng nhập bằng email.")}
  finally{setBusy(false)}
 }
 useEffect(()=>{
  if(!client||!nonce)return
  let active=true
  googleClient().then(api=>{
   if(!active||!host.current)return
   api.initialize({client_id:client,nonce,callback:({credential})=>{if(active)void submit(credential)}})
   api.renderButton(host.current,{type:"standard",theme:"outline",shape:"pill",text:"continue_with",locale:"vi",width:Math.min(400,host.current.clientWidth)})
  }).catch(()=>{if(active)setError("Chưa tải được Google. Vui lòng tải lại trang.")})
  return ()=>{active=false}
 },[client,nonce])
 if(!client&&!data.google_preview)return null
 return <div className="google-login">
  {client?<div ref={host} hidden={!!pending||busy}/>:<><Button type="button" variant="outline" disabled>Tiếp tục với Google</Button><small>Bản thử đang chờ cấu hình Google Client ID.</small></>}
  {busy&&<p role="status">Đang xác nhận…</p>}
  {error&&<p role="alert">{error}</p>}
  {pending&&<form onSubmit={e=>{e.preventDefault();void submit(pending,String(new FormData(e.currentTarget).get("password")))}}>
   <label>Mật khẩu CloudBox hiện tại<Input name="password" type="password" required autoComplete="current-password"/></label>
   <Button type="submit" disabled={busy}>Liên kết và đăng nhập</Button>
   <Button type="button" variant="ghost" onClick={()=>{setPending("");setError("")}}>Hủy</Button>
  </form>}
  <span>hoặc dùng email</span>
 </div>
}
