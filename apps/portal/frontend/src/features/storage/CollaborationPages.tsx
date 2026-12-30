import {directUpload,openSession} from "./directUpload"
import {canOfferFilePreview,FilePreviewDialog} from "./FilePreviewDialog"
import {TeamActivityDialog} from "./TeamActivityDialog"
import {useCallback,useEffect,useRef,useState,type FormEvent} from "react"
import {ArrowLeft,ChevronRight,Download,File,Folder,FolderPlus,RefreshCw,Trash2,Upload,Users} from "lucide-react"
import {Button} from "@/components/ui/button"
import {Input} from "@/components/ui/input"
import {Field,FieldGroup,FieldLabel} from "@/components/ui/field"
import {Dialog,DialogContent,DialogDescription,DialogFooter,DialogHeader,DialogTitle} from "@/components/ui/dialog"
import {AlertDialog,AlertDialogCancel,AlertDialogContent,AlertDialogDescription,AlertDialogFooter,AlertDialogHeader,AlertDialogTitle} from "@/components/ui/alert-dialog"
import {Card,CardContent,CardDescription,CardFooter,CardHeader,CardTitle} from "@/components/ui/card"
import {Table,TableBody,TableCell,TableHead,TableHeader,TableRow} from "@/components/ui/table"
import {Skeleton} from "@/components/ui/skeleton"
import {ToggleGroup,ToggleGroupItem} from "@/components/ui/toggle-group"
import {Progress} from "@/components/ui/progress"
import {EmptyState,Notice,PageHeading,bytes,date} from "@/shared/ui"
import {usePlanBenefits} from "@/features/billing/benefits"
import {storageApi,jsonBody,publishUsage,type FileList,type FileItem,type StorageUsage} from "./api"

const err=(cause:unknown)=>cause instanceof Error?cause.message:"Chưa thể hoàn tất thao tác."
type RequestItem={id:string;title:string;parent_id:string;expires_at:string;closed:boolean;max_file_size:number;max_total_size:number;used_bytes:number;reserved_bytes:number;upload_count:number}
type Team={id:string;name:string;root_id:string;owner_id:number;role:string;writable:boolean;usage:StorageUsage;member_count:number}
type Invitation={id:string;team_id:string;team_name:string;role:string}
type TeamVersion={id:string;name:string;size:number;created_at:string;available:boolean;restorable?:boolean;source?:string;expires_at?:string|null}
type Member={id:string;user_id:number;email:string;full_name:string;role:string;status:string}

export function FileRequestsPage(){
 const {current:benefits}=usePlanBenefits()
 const [items,setItems]=useState<RequestItem[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState(""),[busy,setBusy]=useState(false)
 const [creating,setCreating]=useState(false),[closing,setClosing]=useState<RequestItem|null>(null),[title,setTitle]=useState(""),[days,setDays]=useState("7"),[maxFile,setMaxFile]=useState("100"),[maxTotal,setMaxTotal]=useState("1024")
 const [parent,setParent]=useState<string|null>(null),[folderName,setFolderName]=useState(""),[url,setUrl]=useState("")
 const load=useCallback(async()=>{setLoading(true);try{setItems((await storageApi<{items:RequestItem[]}>("/api/file-requests")).items);setError("")}catch(cause){setError(err(cause))}finally{setLoading(false)}},[])
 useEffect(()=>{void load()},[load])
 async function create(event:FormEvent){event.preventDefault();if(!parent)return;setBusy(true);setError("");try{const result=await storageApi<RequestItem&{url:string}>("/api/file-requests",{method:"POST",body:jsonBody({title:title.trim(),parent_id:parent,expires_days:Number(days),max_file_size:Math.round(Number(maxFile)*1024**2),max_total_size:Math.round(Number(maxTotal)*1024**2)})});setCreating(false);setUrl(result.url);await load()}catch(cause){setError(err(cause))}finally{setBusy(false)}}
 return <section className="native-files"><PageHeading title="Yêu cầu nhận tệp" description="Nhận tài liệu vào thư mục riêng. Người gửi không xem được những tệp khác trong kho." action={<Button disabled={!benefits?.file_requests} onClick={()=>{setCreating(true);setTitle("");setParent(null);setFolderName("");setError("")}}>Tạo yêu cầu</Button>}/>{error&&<Notice kind="error" title="Cần kiểm tra lại">{error}</Notice>}{!benefits?.file_requests&&<Notice title="Quyền lợi gói Tiêu chuẩn và Cao cấp">Nâng cấp để tạo yêu cầu mới. Các yêu cầu cũ vẫn được giữ để bạn quản lý; việc tiếp nhận sẽ tạm dừng nếu gói không còn phù hợp.</Notice>}{url&&<Notice kind="ok" title="Đã tạo liên kết nhận tệp"><p>Hãy sao chép trước khi rời trang. Người có liên kết chỉ có thể gửi tệp.</p><Input aria-label="Liên kết nhận tệp mới" value={url} readOnly onFocus={event=>event.currentTarget.select()}/></Notice>}{loading?<Skeleton className="h-48"/>:items.length?<div className="collaboration-grid">{items.map(item=><Card key={item.id}><CardHeader><CardTitle>{item.title}</CardTitle><CardDescription>{item.closed?"Đã đóng":new Date(item.expires_at).getTime()<=Date.now()?"Đã hết hạn":"Đang mở"} · Hết hạn {date(item.expires_at)}</CardDescription></CardHeader><CardContent><p>{item.upload_count} tệp đã nhận · {bytes(item.used_bytes)} / {bytes(item.max_total_size)}</p><p className="files-policy">Tối đa {bytes(item.max_file_size)} mỗi tệp. Tệp nhận được tính vào dung lượng kho.</p></CardContent><CardFooter><Button variant="outline" disabled={item.closed||busy} onClick={()=>setClosing(item)}>Đóng yêu cầu</Button></CardFooter></Card>)}</div>:<EmptyState title="Chưa có yêu cầu nhận tệp" description="Tạo một liên kết để khách hàng hoặc bạn học gửi tài liệu vào thư mục bạn chọn.">{benefits&&!benefits.file_requests&&<Button asChild variant="outline"><a href="#plans">So sánh các gói</a></Button>}</EmptyState>}
 <Dialog open={creating} onOpenChange={value=>{if(!busy)setCreating(value)}}><DialogContent><DialogHeader><DialogTitle>Tạo yêu cầu nhận tệp</DialogTitle><DialogDescription>Chỉ gửi liên kết cho người bạn tin tưởng. Bạn có thể đóng yêu cầu bất cứ lúc nào.</DialogDescription></DialogHeader><form onSubmit={event=>void create(event)}><FieldGroup><Field><FieldLabel htmlFor="request-title">Tên yêu cầu</FieldLabel><Input id="request-title" required maxLength={120} value={title} onChange={event=>setTitle(event.target.value)}/></Field><Field><FieldLabel>Thư mục nhận: {folderName||"Chưa chọn"}</FieldLabel><FolderPicker onChoose={(id,name)=>{setParent(id);setFolderName(name)}}/></Field><div className="collaboration-fields"><Field><FieldLabel htmlFor="request-days">Hạn dùng (ngày)</FieldLabel><Input id="request-days" type="number" min="1" max="30" required value={days} onChange={event=>setDays(event.target.value)}/></Field><Field><FieldLabel htmlFor="request-file-size">Mỗi tệp tối đa (MiB)</FieldLabel><Input id="request-file-size" type="number" min="1" max="2048" required value={maxFile} onChange={event=>setMaxFile(event.target.value)}/></Field><Field><FieldLabel htmlFor="request-total-size">Tổng tối đa (MiB)</FieldLabel><Input id="request-total-size" type="number" min="1" max="10240" required value={maxTotal} onChange={event=>setMaxTotal(event.target.value)}/></Field></div></FieldGroup>{error&&<p role="alert" className="files-policy">{error}</p>}<DialogFooter><Button type="button" variant="outline" disabled={busy} onClick={()=>setCreating(false)}>Hủy</Button><Button type="submit" disabled={busy||!parent}>Tạo liên kết</Button></DialogFooter></form></DialogContent></Dialog>
 <Dialog open={!!closing} onOpenChange={value=>{if(!value&&!busy)setClosing(null)}}><DialogContent><DialogHeader><DialogTitle>Đóng yêu cầu nhận tệp?</DialogTitle><DialogDescription>Người có liên kết sẽ không thể gửi thêm. Những tệp đã nhận vẫn được giữ trong kho.</DialogDescription></DialogHeader><DialogFooter><Button variant="outline" disabled={busy} onClick={()=>setClosing(null)}>Quay lại</Button><Button disabled={busy} onClick={()=>{if(!closing)return;setBusy(true);void storageApi(`/api/file-requests/${closing.id}`,{method:"DELETE"}).then(()=>{setClosing(null);return load()}).catch(cause=>setError(err(cause))).finally(()=>setBusy(false))}}>Đóng yêu cầu</Button></DialogFooter></DialogContent></Dialog></section>
}
function FolderPicker({onChoose}:{onChoose:(id:string,name:string)=>void}){
 const [parent,setParent]=useState<string|null>(null),[listing,setListing]=useState<FileList|null>(null),[error,setError]=useState("")
 useEffect(()=>{let active=true;setListing(null);void storageApi<FileList>("/api/files"+(parent?"?parent="+parent:"")).then(value=>{if(active){setListing(value);setError("")}}).catch(cause=>{if(active)setError(err(cause))});return()=>{active=false}},[parent])
 return <div className="folder-request-picker">{error&&<p role="alert">{error}</p>}<nav aria-label="Chọn thư mục nhận"><Button type="button" variant="ghost" size="sm" onClick={()=>setParent(null)}>Tệp của tôi</Button>{listing?.ancestors.map(part=><Button key={part.id} type="button" variant="ghost" size="sm" onClick={()=>setParent(part.id)}>{part.name}</Button>)}</nav>{parent&&listing&&<Button type="button" variant="outline" onClick={()=>onChoose(parent,listing.ancestors.at(-1)?.name??"Thư mục")}>Chọn thư mục hiện tại</Button>}{!listing?<Skeleton className="h-12"/>:listing.items.filter(item=>item.is_folder).map(item=><Button type="button" key={item.id} variant="ghost" onClick={()=>setParent(item.id)}><Folder data-icon="inline-start" aria-hidden/>{item.name}<ChevronRight data-icon="inline-end" aria-hidden/></Button>)}{listing?.has_more&&<Button type="button" variant="outline" onClick={()=>{void storageApi<FileList>(`/api/files?offset=${listing.next_offset}${parent?"&parent="+parent:""}`).then(next=>setListing({...next,items:[...listing.items,...next.items]})).catch(cause=>setError(err(cause)))}}>Tải thêm thư mục</Button>}</div>
}

export function TeamsPage(){
 const {current:benefits}=usePlanBenefits()
 const [teams,setTeams]=useState<Team[]>([]),[invitations,setInvitations]=useState<Invitation[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState(""),[busy,setBusy]=useState(false)
 const [selected,setSelected]=useState<Team|null>(null),[creating,setCreating]=useState(false),[name,setName]=useState("")
 const load=useCallback(async()=>{setLoading(true);try{const result=await storageApi<{items:Team[];invitations:Invitation[]}>("/api/teams");setTeams(result.items);setInvitations(result.invitations);setError("")}catch(cause){setError(err(cause))}finally{setLoading(false)}},[])
 useEffect(()=>{void load()},[load])
 async function create(event:FormEvent){event.preventDefault();setBusy(true);try{await storageApi("/api/teams",{method:"POST",body:jsonBody({name:name.trim()})});setCreating(false);await load()}catch(cause){setError(err(cause))}finally{setBusy(false)}}
 if(selected)return <TeamFiles team={selected} onBack={()=>{setSelected(null);void load()}}/>
 return <section className="native-files"><PageHeading title="Không gian nhóm" description="Tài khoản riêng cho từng người, một kho chung với quyền truy cập rõ ràng." action={<Button disabled={!benefits?.team_space} onClick={()=>{setCreating(true);setName("")}}><Users data-icon="inline-start" aria-hidden/>Tạo nhóm</Button>}/>{error&&<Notice kind="error" title="Cần kiểm tra lại">{error}</Notice>}<p className="files-policy">Gói Cao cấp cho phép tối đa 5 thành viên, tính cả chủ nhóm. Dung lượng được dùng chung với kho cá nhân của chủ gói, không nhân lên theo số thành viên. Khi gói hết hạn, dữ liệu được giữ; nhóm chuyển sang chế độ chỉ đọc.</p>{invitations.map(invitation=><Notice key={invitation.id} title={`Lời mời vào ${invitation.team_name}`}><p>Quyền: {invitation.role==="editor"?"Chỉnh sửa":"Chỉ xem"}</p><Button disabled={busy} onClick={()=>{setBusy(true);void storageApi(`/api/team-invitations/${invitation.id}/accept`,{method:"POST"}).then(load).catch(cause=>setError(err(cause))).finally(()=>setBusy(false))}}>Chấp nhận lời mời</Button></Notice>)}{loading?<Skeleton className="h-48"/>:teams.length?<div className="collaboration-grid">{teams.map(team=><Card key={team.id}><CardHeader><CardTitle>{team.name}</CardTitle><CardDescription>{team.role==="owner"?"Chủ nhóm":team.role==="editor"?"Được chỉnh sửa":"Chỉ xem"} · {team.member_count} thành viên</CardDescription></CardHeader><CardContent><p>{bytes(team.usage.used)} / {bytes(team.usage.total)} trong kho của chủ nhóm</p>{!team.writable&&<p className="files-policy">Không gian hiện chỉ đọc.</p>}</CardContent><CardFooter><Button variant="outline" onClick={()=>setSelected(team)}>Mở không gian</Button></CardFooter></Card>)}</div>:<EmptyState title="Chưa có không gian nhóm" description="Chủ gói Cao cấp có thể tạo nhóm. Mọi tài khoản CloudBox đã xác minh đều có thể nhận lời mời tham gia.">{benefits&&!benefits.team_space&&<Button asChild variant="outline"><a href="#plans">So sánh các gói</a></Button>}</EmptyState>}
 <Dialog open={creating} onOpenChange={value=>{if(!busy)setCreating(value)}}><DialogContent><DialogHeader><DialogTitle>Tạo không gian nhóm</DialogTitle><DialogDescription>Tạo kho mới, tách khỏi tệp cá nhân. Không tự di chuyển dữ liệu của bạn.</DialogDescription></DialogHeader><form onSubmit={event=>void create(event)}><FieldGroup><Field><FieldLabel htmlFor="team-name">Tên nhóm</FieldLabel><Input id="team-name" required maxLength={120} value={name} onChange={event=>setName(event.target.value)}/></Field></FieldGroup>{error&&<p role="alert">{error}</p>}<DialogFooter><Button type="button" variant="outline" disabled={busy} onClick={()=>setCreating(false)}>Hủy</Button><Button type="submit" disabled={busy}>Tạo nhóm</Button></DialogFooter></form></DialogContent></Dialog></section>
}

function TeamTrash({team,items,busy,onRestore,onPurge}:{
  team:Team; items:FileItem[]; busy:boolean
  onRestore:(item:FileItem)=>void; onPurge:(item:FileItem)=>void
}){
  if(!items.length)return <EmptyState title="Thùng rác nhóm đang trống" description="Các mục đã chuyển vào thùng rác sẽ xuất hiện ở đây."/>
  const owner=team.role==="owner"
  return <>
    <p className="files-policy p-4">Tệp và phiên bản trong thùng rác vẫn tính vào dung lượng. {owner&&!team.writable
      ?"Gói Cao cấp đã hết hiệu lực. Kho nhóm chỉ cho phép xem."
      :"Chỉ chủ nhóm có thể xóa vĩnh viễn."}</p>
    <ul className="divide-y border-t">
      {items.map(item=><li key={item.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1">
          <div className="file-name">{item.is_folder?<Folder aria-hidden/>:<File aria-hidden/>}<span title={item.name}>{item.name}</span></div>
          <p className="text-sm text-muted-foreground">{item.is_folder?"Thư mục":bytes(item.size)} · Đã chuyển vào thùng rác ngày {date(item.deleted_at)}</p>
        </div>
        {team.writable&&<div className="files-version-actions">
          <Button variant="outline" disabled={busy} onClick={()=>onRestore(item)}>Khôi phục</Button>
          {owner&&<Button variant="destructive" disabled={busy} onClick={()=>onPurge(item)}>Xóa vĩnh viễn</Button>}
        </div>}
      </li>)}
    </ul>
  </>
}

function TeamFiles({team,onBack}:{team:Team;onBack:()=>void}){
 const [trash,setTrash]=useState(false)
 const [purging,setPurging]=useState<FileItem|null>(null)
 const [parent,setParent]=useState(team.root_id),[listing,setListing]=useState<FileList|null>(null),[error,setError]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false),[progress,setProgress]=useState<number|null>(null)
 const [dialog,setDialog]=useState<"folder"|"members"|"rename"|"trash"|"versions"|"replace"|"version_restore"|null>(null),[name,setName]=useState(""),[selected,setSelected]=useState<FileItem|null>(null),[members,setMembers]=useState<Member[]>([]),[email,setEmail]=useState(""),[role,setRole]=useState("viewer"),[removing,setRemoving]=useState<Member|null>(null)
 const [versions,setVersions]=useState<TeamVersion[]>([]),[versionBusy,setVersionBusy]=useState(false),[restoring,setRestoring]=useState<TeamVersion|null>(null),[replacement,setReplacement]=useState<File|null>(null)
 const input=useRef<HTMLInputElement>(null),abort=useRef<AbortController|null>(null),sequence=useRef(0)
 const base=`/api/teams/${team.id}`
 const [preview,setPreview]=useState<{file:FileItem;trigger:HTMLButtonElement}|null>(null)
 const load=useCallback(async()=>{
   const seq=++sequence.current
   try{
     const result=await storageApi<FileList>(base+"/files?parent="+parent+"&trash="+trash)
     if(seq===sequence.current){
       setListing(result)
       setError("")
       if(team.role==="owner")publishUsage(result.usage)
     }
   }catch(cause){if(seq===sequence.current)setError(err(cause))}
 },[base,parent,trash,team.role])
 useEffect(()=>{setListing(null);void load();return()=>{sequence.current++}},[load]);useEffect(()=>()=>abort.current?.abort(),[])
 async function memberLoad(){try{setMembers((await storageApi<{items:Member[]}>(base+"/members")).items)}catch(cause){setError(err(cause))}}
 async function mutate(url:string,method:string,body?:unknown,message="Đã cập nhật không gian nhóm."){
   setBusy(true)
   setNotice("")
   setError("")
   try{
     const result=await storageApi<{cleanup_pending?:boolean}|undefined>(url,{method,...(body===undefined?{}:{body:jsonBody(body)})})
     setDialog(null)
     setPurging(null)
     setNotice(result?.cleanup_pending?"Đã xóa khỏi kho. Hệ thống sẽ tiếp tục dọn dữ liệu còn lại.":message)
     await load()
   }catch(cause){setError(err(cause))}finally{setBusy(false)}
 }
 async function upload(files:File[],replaceItem:FileItem|null=null){if(!files.length||abort.current)return;const controller=new AbortController();abort.current=controller;setBusy(true);setError("");let activeId:string|null=null;try{for(const file of files){setProgress(0);const session=await openSession(base+"/uploads",file,jsonBody({name:replaceItem?.name??file.name,parent_id:replaceItem?.parent_id??parent,size:file.size,...(replaceItem?{replace_node_id:replaceItem.id}:{})}),controller.signal);activeId=session.id;if(!await directUpload(base+"/uploads",file,session,controller.signal,setProgress)){let offset=session.received;while(offset<file.size){const result=await storageApi<{received:number}>(base+"/uploads/"+session.id,{method:"PUT",body:file.slice(offset,offset+Math.min(session.chunk_size,8*1024**2)),headers:{"Content-Type":"application/octet-stream","Upload-Offset":String(offset)},signal:controller.signal});if(result.received<=offset||result.received>file.size)throw new Error("Tiến trình tải lên không hợp lệ.");offset=result.received;setProgress(Math.round(offset/Math.max(1,file.size)*100))}await storageApi(base+"/uploads/"+session.id+"/complete",{method:"POST",signal:controller.signal})}activeId=null}setNotice("Đã tải tệp vào kho nhóm.")}catch(cause){setError(controller.signal.aborted?"Đã dừng tải lên. Những tệp đã hoàn tất vẫn được giữ.":err(cause))}finally{if(activeId)await storageApi(base+"/uploads/"+activeId,{method:"DELETE"}).catch(()=>{});abort.current=null;setBusy(false);setProgress(null);if(input.current)input.current.value="";await load()}}
 function open(action:"folder"|"rename"|"trash"|"versions"|"replace",item:FileItem|null=null){setSelected(item);setName(action==="rename"?item?.name??"":"");setDialog(action);setError("");setReplacement(null);if(action==="versions"&&item){setVersions([]);setVersionBusy(true);void storageApi<{items:TeamVersion[]}>(`${base}/files/${item.id}/versions`).then(result=>setVersions(result.items)).catch(cause=>setError(err(cause))).finally(()=>setVersionBusy(false))}}
 return <section className="native-files"><Button variant="ghost" className="self-start" onClick={onBack}><ArrowLeft data-icon="inline-start" aria-hidden/>Các không gian nhóm</Button><PageHeading title={team.name} description={team.writable?"Tệp trong không gian nhóm.":"Không gian chỉ đọc. Tệp được giữ nguyên."} action={<div className="files-primary-actions">{team.role==="owner"&&<Button variant="outline" onClick={()=>{setDialog("members");void memberLoad()}}><Users data-icon="inline-start" aria-hidden/>Thành viên</Button>}{team.writable&&!trash&&<><Button variant="outline" disabled={busy} onClick={()=>open("folder")}><FolderPlus data-icon="inline-start" aria-hidden/>Thư mục</Button><Button disabled={busy} onClick={()=>input.current?.click()}><Upload data-icon="inline-start" aria-hidden/>Tải lên</Button></>}</div>}/>{error&&<Notice kind="error" title="Cần kiểm tra lại">{error}</Notice>}{notice&&<Notice kind="ok" title={notice}/>}<input ref={input} type="file" multiple className="sr-only" tabIndex={-1} aria-label="Chọn tệp cho nhóm" onChange={event=>void upload(Array.from(event.target.files??[]))}/>{progress!==null&&<div className="files-upload-status" role="status"><p>Đang tải lên · {progress}%</p><Progress value={progress}/><Button variant="outline" onClick={()=>abort.current?.abort()}>Dừng tải lên</Button></div>}
 <div className="flex flex-wrap items-center gap-2"><ToggleGroup type="single" variant="outline" value={trash?"trash":"files"} onValueChange={value=>{if(value){setTrash(value==="trash");setParent(team.root_id)}}} aria-label="Tệp và thùng rác nhóm"><ToggleGroupItem value="files">Tệp của nhóm</ToggleGroupItem><ToggleGroupItem value="trash">Thùng rác nhóm</ToggleGroupItem></ToggleGroup><TeamActivityDialog teamId={team.id}/></div>
 <nav className="files-breadcrumb" aria-label="Thư mục nhóm"><Button variant="ghost" onClick={()=>setParent(team.root_id)}>{team.name}</Button>{listing?.ancestors.filter(part=>part.id!==team.root_id).map(part=><Button key={part.id} variant="ghost" onClick={()=>setParent(part.id)}>{part.name}</Button>)}<Button variant="ghost" size="icon" aria-label="Cập nhật tệp nhóm" onClick={()=>void load()}><RefreshCw aria-hidden/></Button></nav>
 <div className="files-surface">
   {!listing?<Skeleton className="h-48"/>:trash?
     <TeamTrash team={team} items={listing.items} busy={busy}
       onRestore={item=>void mutate(`${base}/files/${item.id}/restore`,"POST",undefined,"Đã khôi phục mục trong nhóm.")}
       onPurge={item=>{setError("");setNotice("");setPurging(item)}}/>
     :listing.items.length?<Table><TableHeader><TableRow><TableHead>Tên</TableHead><TableHead>Kích thước</TableHead><TableHead>Thao tác</TableHead></TableRow></TableHeader><TableBody>{listing.items.map(item=><TableRow key={item.id}><TableCell><button className="file-name" onClick={event=>item.is_folder?setParent(item.id):canOfferFilePreview(item)?setPreview({file:item,trigger:event.currentTarget}):window.location.assign(`${base}/files/${item.id}/download`)}>{item.is_folder?<Folder aria-hidden/>:<File aria-hidden/>}<span>{item.name}</span></button></TableCell><TableCell>{item.is_folder?"—":bytes(item.size)}</TableCell><TableCell><div className="files-version-actions">{!item.is_folder&&<Button variant="outline" size="sm" asChild><a href={`${base}/files/${item.id}/download`} aria-label={`Tải xuống ${item.name}`}><Download aria-hidden/></a></Button>}{!item.is_folder&&<Button variant="outline" size="sm" disabled={busy} onClick={()=>open("versions",item)}>Phiên bản</Button>}{team.writable&&!item.is_folder&&<Button variant="outline" size="sm" disabled={busy} onClick={()=>open("replace",item)}>Cập nhật</Button>}{team.writable&&<><Button variant="outline" size="sm" disabled={busy} onClick={()=>open("rename",item)}>Đổi tên</Button><Button variant="ghost" size="icon" disabled={busy} aria-label={`Chuyển ${item.name} vào thùng rác`} onClick={()=>open("trash",item)}><Trash2 aria-hidden/></Button></>}</div></TableCell></TableRow>)}</TableBody></Table>:<EmptyState title="Thư mục nhóm đang trống" description="Thành viên có quyền chỉnh sửa có thể tải tài liệu lên đây."/>}
 </div>
 {listing?.has_more&&<Button variant="outline" disabled={busy} onClick={()=>{void storageApi<FileList>(`${base}/files?parent=${parent}&offset=${listing.next_offset}&trash=${trash}`).then(next=>setListing({...next,items:[...listing.items,...next.items]})).catch(cause=>setError(err(cause)))}}>Tải thêm tệp</Button>}
 <AlertDialog open={!!purging} onOpenChange={open=>{if(!open&&!busy)setPurging(null)}}>
   <AlertDialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
     <AlertDialogHeader>
       <AlertDialogTitle>Xóa vĩnh viễn?</AlertDialogTitle>
       <AlertDialogDescription className="[overflow-wrap:anywhere]">
         <strong>{purging?.name}</strong>{purging?.is_folder?" cùng toàn bộ nội dung trong thư mục và các phiên bản đã lưu":" và tất cả phiên bản đã lưu"} sẽ bị xóa. Bạn không thể khôi phục sau khi xóa.
       </AlertDialogDescription>
     </AlertDialogHeader>
     {error&&<p role="alert" className="text-sm text-destructive">{error}</p>}
     <AlertDialogFooter>
       <AlertDialogCancel disabled={busy}>Hủy</AlertDialogCancel>
       <Button variant="destructive" disabled={busy||!purging}
         onClick={()=>{if(purging)void mutate(`${base}/files/${purging.id}`,"DELETE",{confirm_id:purging.id},"Đã xóa vĩnh viễn.")}}>
         Xóa vĩnh viễn
       </Button>
     </AlertDialogFooter>
   </AlertDialogContent>
 </AlertDialog>
 {preview&&<FilePreviewDialog file={preview.file} teamId={team.id}
   onClose={()=>setPreview(null)} onRestoreFocus={()=>preview.trigger.focus()}/>}
 <Dialog open={dialog!==null} onOpenChange={value=>{if(!value&&!busy)setDialog(null)}}><DialogContent><DialogHeader><DialogTitle>{dialog==="members"?"Thành viên nhóm":dialog==="folder"?"Tạo thư mục nhóm":dialog==="rename"?"Đổi tên":dialog==="versions"?"Phiên bản trước":dialog==="replace"?"Cập nhật nội dung tệp":dialog==="version_restore"?"Khôi phục phiên bản":"Chuyển vào thùng rác?"}</DialogTitle><DialogDescription>{dialog==="members"?"Mời tài khoản CloudBox đã xác minh. Lời mời chờ cũng chiếm một vị trí trong giới hạn 5 người.":selected?.name??"Tạo thư mục trong vị trí hiện tại."}</DialogDescription></DialogHeader>{error&&<p role="alert">{error}</p>}{(dialog==="folder"||dialog==="rename")&&<form onSubmit={event=>{event.preventDefault();void mutate(dialog==="folder"?base+"/folders":`${base}/files/${selected?.id}`,dialog==="folder"?"POST":"PATCH",dialog==="folder"?{name:name.trim(),parent_id:parent}:{name:name.trim()})}}><FieldGroup><Field><FieldLabel htmlFor="team-item-name">Tên</FieldLabel><Input id="team-item-name" required maxLength={255} value={name} onChange={event=>setName(event.target.value)}/></Field></FieldGroup><DialogFooter><Button type="submit" disabled={busy}>Lưu</Button></DialogFooter></form>}{dialog==="trash"&&selected&&<><p className="files-policy">Tệp vẫn tính vào dung lượng. Thành viên có quyền chỉnh sửa có thể khôi phục trong thùng rác của kho nhóm.</p><DialogFooter><Button variant="outline" disabled={busy} onClick={()=>setDialog(null)}>Hủy</Button><Button disabled={busy} onClick={()=>void mutate(`${base}/files/${selected.id}/trash`,"POST")}>Chuyển vào thùng rác</Button></DialogFooter></>}
 {dialog==="versions"&&selected&&<div className="files-versions"><p className="files-policy">Phiên bản được lưu vẫn tính vào dung lượng dùng chung.</p>{versionBusy?<Skeleton className="h-16"/>:!versions.length?<p>Chưa có phiên bản được lưu.</p>:versions.map(version=><div key={version.id}><span>{date(version.created_at)}<small>{bytes(version.size)}{version.expires_at?` · Khả dụng đến ${date(version.expires_at)}`:""}</small></span><div className="files-version-actions">{version.available?<Button variant="outline" size="sm" asChild><a href={`${base}/files/${selected.id}/versions/${version.id}/download`}>Tải xuống</a></Button>:<span>Không khả dụng</span>}{team.writable&&version.restorable&&<Button variant="outline" size="sm" onClick={()=>{setRestoring(version);setDialog("version_restore")}}>Khôi phục</Button>}</div></div>)}</div>}
 {dialog==="replace"&&selected&&<><p className="files-policy">Nội dung hiện tại sẽ được giữ thành phiên bản trước. Tệp mới và các phiên bản đều tính vào dung lượng của chủ nhóm.</p><FieldGroup><Field><FieldLabel htmlFor="team-replacement">Tệp mới</FieldLabel><Input id="team-replacement" type="file" onChange={event=>setReplacement(event.target.files?.[0]??null)}/></Field></FieldGroup><DialogFooter><Button variant="outline" onClick={()=>setDialog(null)}>Hủy</Button><Button disabled={!replacement||busy} onClick={()=>{if(replacement){setDialog(null);void upload([replacement],selected)}}}>Cập nhật và lưu phiên bản</Button></DialogFooter></>}
 {dialog==="version_restore"&&selected&&restoring&&<><p className="files-policy">Khôi phục về bản ngày {date(restoring.created_at)}? Bản hiện tại sẽ được giữ trong lịch sử để có thể quay lại.</p><DialogFooter><Button variant="outline" disabled={busy} onClick={()=>open("versions",selected)}>Quay lại</Button><Button disabled={busy} onClick={()=>void mutate(`${base}/files/${selected.id}/versions/${restoring.id}/restore`,"POST")}>Khôi phục phiên bản</Button></DialogFooter></>}
 {dialog==="members"&&<><div className="team-member-list">{members.map(member=><div key={member.id} className="files-share-row"><span>{member.full_name||member.email}<small>{member.email} · {member.status==="pending"?"Đang chờ chấp nhận":member.role==="owner"?"Chủ nhóm":member.role==="editor"?"Chỉnh sửa":"Chỉ xem"}</small></span>{member.role!=="owner"&&<div className="files-version-actions"><Button variant="outline" size="sm" disabled={busy} onClick={()=>{setBusy(true);void storageApi(`${base}/members/${member.user_id}`,{method:"PATCH",body:jsonBody({role:member.role==="editor"?"viewer":"editor"})}).then(memberLoad).catch(cause=>setError(err(cause))).finally(()=>setBusy(false))}}>{member.role==="editor"?"Chỉ xem":"Cho sửa"}</Button><Button variant="outline" size="sm" disabled={busy} onClick={()=>setRemoving(member)}>Xóa</Button></div>}</div>)}</div><form onSubmit={event=>{event.preventDefault();setBusy(true);void storageApi(base+"/members",{method:"POST",body:jsonBody({email:email.trim(),role})}).then(()=>{setEmail("");return memberLoad()}).catch(cause=>setError(err(cause))).finally(()=>setBusy(false))}}><FieldGroup><Field><FieldLabel htmlFor="team-invite-email">Email tài khoản đã xác minh</FieldLabel><Input id="team-invite-email" type="email" required value={email} onChange={event=>setEmail(event.target.value)}/></Field><Field><FieldLabel htmlFor="team-invite-role">Quyền</FieldLabel><select id="team-invite-role" className="files-sort" value={role} onChange={event=>setRole(event.target.value)}><option value="viewer">Chỉ xem</option><option value="editor">Được chỉnh sửa</option></select></Field></FieldGroup><DialogFooter><Button type="submit" disabled={busy||!team.writable}>Gửi lời mời</Button></DialogFooter></form></>}
 </DialogContent></Dialog>
 <Dialog open={!!removing} onOpenChange={value=>{if(!value&&!busy)setRemoving(null)}}><DialogContent><DialogHeader><DialogTitle>Xóa thành viên khỏi nhóm?</DialogTitle><DialogDescription>Người này không còn truy cập kho nhóm. Các tệp đã đóng góp vẫn thuộc không gian nhóm và được giữ nguyên.</DialogDescription></DialogHeader><DialogFooter><Button variant="outline" disabled={busy} onClick={()=>setRemoving(null)}>Hủy</Button><Button disabled={busy} onClick={()=>{if(!removing)return;setBusy(true);void storageApi(`${base}/members/${removing.user_id}`,{method:"DELETE"}).then(()=>{setRemoving(null);return memberLoad()}).catch(cause=>setError(err(cause))).finally(()=>setBusy(false))}}>Xóa thành viên</Button></DialogFooter></DialogContent></Dialog></section>
}
