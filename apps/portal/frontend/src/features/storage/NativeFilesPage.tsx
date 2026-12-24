import {createPortal} from "react-dom"
import {FileImage,FileText,FileSpreadsheet,SlidersHorizontal} from "lucide-react"
import "./storage-workspace.css"
import {directUpload,openSession} from "./directUpload"
import {useCallback,useEffect,useRef,useState,type FormEvent} from "react"
import {ArrowLeft,Check,ChevronRight,Copy,Download,Eye,File,Folder,FolderPlus,FolderUp,Info,Link2,Loader2,MoreHorizontal,Pencil,RefreshCw,Search,Share2,Star,Trash2,Undo2,Upload,X} from "lucide-react"
import {Button} from "@/components/ui/button"
import {Input} from "@/components/ui/input"
import {Field,FieldGroup,FieldLabel} from "@/components/ui/field"
import {Dialog,DialogContent,DialogDescription,DialogFooter,DialogHeader,DialogTitle} from "@/components/ui/dialog"
import {DropdownMenu,DropdownMenuContent,DropdownMenuGroup,DropdownMenuItem,DropdownMenuSeparator,DropdownMenuTrigger} from "@/components/ui/dropdown-menu"
import {Table,TableBody,TableCell,TableHead,TableHeader,TableRow} from "@/components/ui/table"
import {Progress} from "@/components/ui/progress"
import {Skeleton} from "@/components/ui/skeleton"
import {EmptyState,Notice,PageHeading,bytes,date} from "@/shared/ui"
import type {PageData} from "@/shared/types"
import {usePlanBenefits} from "@/features/billing/benefits"
import {storageApi,jsonBody,publishUsage,type CreatedShare,type FileItem,type FileList,type ShareItem,type StorageUsage} from "./api"
import {canOfferFilePreview,FilePreviewDialog,PreviewContent} from "./FilePreviewDialog"
import {isTransientUploadError,transferPersonalUpload} from "./uploadRetry"

type Mode="storage"|"favorites"|"shared"|"trash"
const emptyFilters={kind:"all",modifiedDays:"",minSize:""}

function folderFromHash() {
  const [section, params] = window.location.hash.slice(1).split("?", 2)
  const folder = section==="storage" ? new URLSearchParams(params).get("folder") : null
  return folder && /^[0-9a-f]{32}$/.test(folder) ? folder : null
}
type Action="new"|"rename"|"move"|"share"|"details"|"trash"|"purge"|"replace"|"version_restore"|"batch-move"|"batch-trash"
type BatchResult={id:string;status:"applied"|"covered"|"failed";message?:string}
type BatchFailure={id:string;name:string;message:string}
type VersionItem={id:string;name:string;size:number;created_at:string;available:boolean;restorable?:boolean;source?:string;expires_at?:string|null}
type UploadState={details?:string;direct?:boolean;name:string;percent:number;index:number;count:number}
type PreviewSelection={file:FileItem;triggerId:string}
const when=(value:string)=>new Intl.DateTimeFormat("vi-VN",{dateStyle:"short",timeStyle:"short"}).format(new Date(value))
const message=(error:unknown)=>error instanceof Error?error.message:"Chưa thể hoàn tất thao tác. Hãy thử lại."
const batchLimit=500

export function NativeFilesPage({data:_data,mode="storage"}:{data:PageData;mode?:Mode}) {
  const {current:benefits}=usePlanBenefits()
  const [shareExpiry,setShareExpiry]=useState(""),[sharePassword,setSharePassword]=useState("")
  const [replacement,setReplacement]=useState<File|null>(null),[restoreVersion,setRestoreVersion]=useState<VersionItem|null>(null)
  const [parent,setParent]=useState<string|null>(folderFromHash),[query,setQuery]=useState(""),[term,setTerm]=useState(""),[sort,setSort]=useState("name")
  const [filters,setFilters]=useState(emptyFilters)
  const [listing,setListing]=useState<FileList|null>(null),[shares,setShares]=useState<ShareItem[]>([]),[loading,setLoading]=useState(true),[loadingMore,setLoadingMore]=useState(false)
  const [error,setError]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false),[upload,setUpload]=useState<UploadState|null>(null)
  const [dialog,setDialog]=useState<Action|null>(null),[selected,setSelected]=useState<FileItem|null>(null),[name,setName]=useState("")
  const [dialogError,setDialogError]=useState(""),[fileShares,setFileShares]=useState<ShareItem[]>([]),[newLink,setNewLink]=useState("")
  const [copied,setCopied]=useState(false),[sharesLoading,setSharesLoading]=useState(false),[versions,setVersions]=useState<VersionItem[]>([]),[versionsLoading,setVersionsLoading]=useState(false)
  const [moveParent,setMoveParent]=useState<string|null>(null),[moveList,setMoveList]=useState<FileList|null>(null),[moveLoadingMore,setMoveLoadingMore]=useState(false)
  const [dragging,setDragging]=useState(false)
  const [preview,setPreview]=useState<PreviewSelection|null>(null)
  const [batchSelection,setBatchSelection]=useState<Map<string,FileItem>>(()=>new Map())
  const [batchFailures,setBatchFailures]=useState<BatchFailure[]>([])
  const pauseFlag=useRef(false)
  const [paused,setPaused]=useState(false)
  const fileInput=useRef<HTMLInputElement>(null),folderInput=useRef<HTMLInputElement>(null),uploadControl=useRef<AbortController|null>(null),loadSequence=useRef(0)
  const moveSequence=useRef(0),detailSequence=useRef(0)
  const latestRefresh=useRef<()=>Promise<void>>(async()=>{})
  const writable=mode==="storage",trash=mode==="trash",favorites=mode==="favorites"
  const browsable=writable||favorites
  const filtered=filters.kind!=="all"||Boolean(filters.modifiedDays||filters.minSize)
  const title=favorites?"Đã đánh dấu":trash?"Thùng rác":mode==="shared"?"Đã chia sẻ":"Kho lưu trữ"
  const batchMoving=dialog==="batch-move"
  const moveTargets=moveList?.items.filter(item=>item.is_folder&&
    (batchMoving?!batchSelection.has(item.id):item.id!==selected?.id))
  useEffect(()=>{const timer=window.setTimeout(()=>setTerm(query.trim()),250);return()=>window.clearTimeout(timer)},[query])
  useEffect(()=>{
    setParent(mode==="storage"?folderFromHash():null)
    setQuery("");setTerm("");setFilters(emptyFilters);setError("");setNotice("")
  },[mode])
  useEffect(()=>{
    if (mode!=="storage") return
    function openLinkedFolder() {
      if (window.location.hash.startsWith("#storage?")) setParent(folderFromHash())
    }
    window.addEventListener("hashchange",openLinkedFolder)
    return ()=>window.removeEventListener("hashchange",openLinkedFolder)
  },[mode])
  useEffect(()=>{setBatchSelection(new Map());setBatchFailures([]);setPreview(null)},[mode,parent,term,filters])

  const listingParams=useCallback((offset=0)=>{
    const params=new URLSearchParams({sort,trash:String(trash),offset:String(offset)})
    if(parent!==null)params.set("parent",parent)
    if(term)params.set("q",term)
    if(favorites)params.set("favorites","true")
    if(browsable&&filtered){
      params.set("kind",filters.kind)
      if(filters.modifiedDays)params.set("modified_days",filters.modifiedDays)
      if(filters.minSize)params.set("min_size",String(Number(filters.minSize)*1024**2))
    }
    return params
  },[sort,trash,parent,term,favorites,browsable,filtered,filters])

  const refresh=useCallback(async()=>{
    const sequence=++loadSequence.current
    setLoading(true)
    try {
      if(mode==="shared") {
        const result=await storageApi<{items:ShareItem[]}>("/api/shares")
        if(sequence===loadSequence.current)setShares(result.items.filter(item=>!item.revoked))
      } else {
        const result=await storageApi<FileList>("/api/files?"+listingParams())
        if(sequence===loadSequence.current){setListing(result);publishUsage(result.usage)}
      }
      if(sequence===loadSequence.current)setError("")
    }catch(cause){if(sequence===loadSequence.current)setError(message(cause))}
    finally{if(sequence===loadSequence.current)setLoading(false)}
  },[mode,listingParams])
  latestRefresh.current=refresh
  async function loadMore() {
    if(!listing?.has_more||listing.next_offset==null||loadingMore)return
    setLoadingMore(true)
    const sequence=loadSequence.current
    const params=listingParams(listing.next_offset)
    try{const next=await storageApi<FileList>("/api/files?"+params);if(sequence===loadSequence.current)setListing(current=>({...next,items:[...(current?.items??[]),...next.items]}))}catch(cause){setError(message(cause))}finally{setLoadingMore(false)}
  }
  useEffect(()=>{void refresh();return()=>{loadSequence.current++}},[refresh])
  useEffect(()=>()=>uploadControl.current?.abort(),[])

  function closeDialog(){detailSequence.current++;moveSequence.current++;setDialog(null)}
  function open(action:Action,item:FileItem|null=null) {
    const detail=++detailSequence.current
    setSharesLoading(false);setVersionsLoading(false)
    setShareExpiry("");setSharePassword("");setReplacement(null);setRestoreVersion(null)
    setSelected(item);setName(action==="rename"?item?.name??"":"");setDialogError("");setNewLink("");setCopied(false);setDialog(action)
    if(action==="share"&&item) {
      setFileShares([]);setSharesLoading(true)
      storageApi<{items:ShareItem[]}>(`/api/files/${item.id}/shares`).then(result=>{if(detail===detailSequence.current)setFileShares(result.items)}).catch(cause=>{if(detail===detailSequence.current)setDialogError(message(cause))}).finally(()=>{if(detail===detailSequence.current)setSharesLoading(false)})
    }
    if(action==="details") {
      setVersions([])
      if(item&&!item.is_folder&&!item.deleted_at){setVersionsLoading(true);storageApi<{items:VersionItem[]}>(`/api/files/${item.id}/versions`).then(result=>{if(detail===detailSequence.current)setVersions(result.items)}).catch(cause=>{if(detail===detailSequence.current)setDialogError(message(cause))}).finally(()=>{if(detail===detailSequence.current)setVersionsLoading(false)})}
    }
    if(action==="move"||action==="batch-move"){setMoveParent(null);setMoveList(null);void loadMove(null)}
  }
  async function loadMove(id:string|null) {
    const sequence=++moveSequence.current
    setMoveParent(id);setMoveList(null);setMoveLoadingMore(false)
    try{const result=await storageApi<FileList>("/api/files"+(id!==null?"?parent="+id:""));if(sequence===moveSequence.current)setMoveList(result)}catch(cause){if(sequence===moveSequence.current)setDialogError(message(cause))}
  }
  async function moreMoveFolders() {
    if(!moveList?.has_more||moveList.next_offset==null||moveLoadingMore)return
    const sequence=moveSequence.current
    setMoveLoadingMore(true)
    try{const params=new URLSearchParams({offset:String(moveList.next_offset)});if(moveParent!==null)params.set("parent",moveParent);const next=await storageApi<FileList>("/api/files?"+params);if(sequence===moveSequence.current)setMoveList(current=>({...next,items:[...(current?.items??[]),...next.items]}))}catch(cause){if(sequence===moveSequence.current)setDialogError(message(cause))}finally{if(sequence===moveSequence.current)setMoveLoadingMore(false)}
  }
  async function mutate(url:string,options:RequestInit,success:string) {
    setBusy(true);setDialogError("")
    try{await storageApi(url,options);closeDialog();setNotice(success);await latestRefresh.current();await updateUsage()}
    catch(cause){if(dialog)setDialogError(message(cause));else setError(message(cause))}
    finally{setBusy(false)}
  }
  async function updateUsage(){try{const usage=await storageApi<StorageUsage>("/api/storage/usage");publishUsage(usage)}catch{/* The next listing refresh also updates usage. */}}

  function toggleBatchItem(item:FileItem) {
    setBatchSelection(current=>{
      const next=new Map(current)
      if(!next.delete(item.id)&&next.size<batchLimit)next.set(item.id,item)
      return next
    })
  }

  async function submitBatch(action:"move"|"trash") {
    if(!batchSelection.size||busy)return
    const selection=batchSelection
    setBusy(true);setDialogError("");setNotice("");setBatchFailures([])
    try {
      const result=await storageApi<{items:BatchResult[]}>("/api/files/batch",{
        method:"POST",
        body:jsonBody({action,ids:[...selection.keys()],parent_id:action==="move"?moveParent:null}),
      })
      const failed=result.items.filter(item=>item.status==="failed")
      setBatchSelection(new Map(failed.map(({id})=>[id,selection.get(id)!])))
      setBatchFailures(failed.map(({id,message:reason})=>({
        id,name:selection.get(id)!.name,message:reason??"Hãy kiểm tra và thử lại.",
      })))
      const succeeded=selection.size-failed.length
      if(succeeded)setNotice(action==="move"?`Đã di chuyển ${succeeded} mục.`:`Đã chuyển ${succeeded} mục vào thùng rác.`)
      closeDialog()
      await latestRefresh.current()
      await updateUsage()
    } catch(cause) {
      setDialogError(message(cause))
    } finally {
      setBusy(false)
    }
  }

  function submitName(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(!name.trim())return
    if(dialog==="new")void mutate("/api/files/folders",{method:"POST",body:jsonBody({name:name.trim(),parent_id:parent})},"Đã tạo thư mục.")
    else if(selected)void mutate(`/api/files/${selected.id}`,{method:"PATCH",body:jsonBody({name:name.trim()})},"Đã đổi tên.")
  }
  async function createShare() {
    if(!selected)return
    setBusy(true);setDialogError("")
    if(shareExpiry&&(!Number.isFinite(new Date(shareExpiry).getTime())||new Date(shareExpiry).getTime()<=Date.now())){setDialogError("Hãy chọn thời điểm hết hạn trong tương lai.");setBusy(false);return}
    if(sharePassword&&sharePassword.length<8){setDialogError("Mật khẩu liên kết cần ít nhất 8 ký tự.");setBusy(false);return}
    try{const result=await storageApi<CreatedShare>(`/api/files/${selected.id}/shares`,{method:"POST",body:jsonBody({expires_at:shareExpiry?new Date(shareExpiry).toISOString():null,password:sharePassword||null})});setNewLink(result.url);setFileShares((await storageApi<{items:ShareItem[]}>(`/api/files/${selected.id}/shares`)).items)}catch(cause){setDialogError(message(cause))}finally{setBusy(false)}
  }
  async function revokeShare(id:string,inDialog=false) {
    setBusy(true)
    try{await storageApi(`/api/shares/${id}`,{method:"DELETE"});setFileShares(current=>current.filter(item=>item.id!==id));setShares(current=>current.filter(item=>item.id!==id));setNewLink("");setNotice("Đã thu hồi liên kết chia sẻ.")}
    catch(cause){inDialog?setDialogError(message(cause)):setError(message(cause))}finally{setBusy(false)}
  }
  async function copyLink(){try{await navigator.clipboard.writeText(newLink);setCopied(true)}catch{setDialogError("Chưa sao chép được. Bạn có thể chọn và sao chép liên kết bên dưới.")}}

  async function uploadFiles(files:File[],replaceItem:FileItem|null=null) {
    if(!files.length||uploadControl.current||upload||!writable)return
    if(demo){
      setLocalSelection(files.map(file=>({name:file.webkitRelativePath||file.name,size:file.size})))
      if(fileInput.current)fileInput.current.value=""
      if(folderInput.current)folderInput.current.value=""
      if(replaceItem)closeDialog()
      return
    }
    const controller=new AbortController();uploadControl.current=controller
    setError("");setNotice("")
    let activeId:string|number|null=null,completed=0,uploadError="",keepPending=false
    const createdFolders=new Map<string,string|null>([["",parent]])
    try {
      for(let index=0;index<files.length;index++) {
        if(controller.signal.aborted)throw new DOMException("Đã hủy tải lên","AbortError")
        const file=files[index]
        setUpload({name:file.name,percent:0,index:index+1,count:files.length})
        let destination=replaceItem?.parent_id??parent
        const relative=file.webkitRelativePath
        if(relative&&!replaceItem) {
          const parts=relative.split("/").slice(0,-1)
          for(let depth=0;depth<parts.length;depth++) {
            const key=parts.slice(0,depth+1).join("/")
            if(!createdFolders.has(key)) {
              const node=await storageApi<FileItem>("/api/files/folders",{method:"POST",body:jsonBody({name:parts[depth],parent_id:destination}),signal:controller.signal})
              createdFolders.set(key,node.id)
            }
            destination=createdFolders.get(key)??null
          }
        }
        const session=await openSession("/api/uploads",file,jsonBody({name:replaceItem?.name??file.name,parent_id:destination,size:file.size,...(replaceItem?{replace_node_id:replaceItem.id}:{})}),controller.signal)
        activeId=session.id
        pauseFlag.current=false
        setPaused(false)
        setUpload({name:file.name,percent:0,index:index+1,count:files.length,direct:!!session.direct_part_size})
        if(!await directUpload("/api/uploads",file,session,controller.signal,
          (percent,details)=>setUpload({name:file.name,percent,index:index+1,count:files.length,details,direct:true}),
          ()=>pauseFlag.current))await transferPersonalUpload(file,session,{
          signal:controller.signal,
          request:storageApi,
          onProgress:percent=>setUpload({name:file.name,percent,index:index+1,count:files.length}),
        })
        activeId=null
        completed++
      }
      setNotice(replaceItem?"Đã cập nhật tệp và lưu phiên bản trước.":`Đã tải lên ${completed} tệp.`)
    }catch(cause){
      keepPending=activeId!==null&&!controller.signal.aborted&&isTransientUploadError(cause)
      uploadError=controller.signal.aborted
        ? `Đã dừng tải lên. ${completed?`${completed} tệp đã hoàn tất được giữ lại.`:"Bạn có thể chọn tệp để tải lại."}`
        : keepPending
          ? "Kết nối vẫn gián đoạn sau khi thử lại. CloudBox giữ phiên tải đến khi hết hạn. Hãy kiểm tra danh sách tệp khi có mạng trước khi tải lại."
          : message(cause)
      setError(uploadError)
    }
    finally {
      if(activeId!==null&&!keepPending)await storageApi(`/api/uploads/${activeId}`,{method:"DELETE"}).catch(()=>{})
      uploadControl.current=null;setUpload(null)
      if(fileInput.current)fileInput.current.value=""
      if(folderInput.current)folderInput.current.value=""
      await latestRefresh.current();await updateUsage()
      if(uploadError)setError(uploadError)
    }
  }
  function openFolder(id:string|null) {
    if(favorites){
      window.location.hash=id?"storage?folder="+id:"storage"
      return
    }
    setParent(id);setQuery("");setTerm("");setFilters(emptyFilters)
  }

  async function toggleFavorite(item:FileItem) {
    setBusy(true)
    try {
      await storageApi("/api/files/"+item.id+"/favorite",{method:item.starred?"DELETE":"PUT"})
      await latestRefresh.current()
    } catch(cause) {
      setError(message(cause))
    } finally {
      setBusy(false)
    }
  }

  const demo=writable&&(("demo" in _data&&_data.demo===true)||(window.location.hostname==="127.0.0.1"&&_data.user?.email==="demo@example.test"))
  const [localSelection,setLocalSelection]=useState<{name:string;size:number}[]>([])
  const [inspectId,inspect]=useState<string|null|undefined>()
  const [filterOpen,showFilters]=useState(false)
  const [searchSlot,setSearchSlot]=useState<HTMLElement|null>(null)
  useEffect(()=>{setSearchSlot(writable?document.getElementById("shell-search"):null)},[writable])
  const [wide,setWide]=useState(()=>window.innerWidth>=1120)
  useEffect(()=>{
    const media=window.matchMedia("(min-width:1120px)")
    const update=()=>setWide(media.matches)
    media.addEventListener("change",update)
    return ()=>media.removeEventListener("change",update)
  },[])
  const inlineMedia=wide&&writable&&!demo&&(preview?.file.mime_type?.startsWith("image/")||preview?.file.mime_type==="application/pdf")
  const currentMedia=inlineMedia?listing?.items.find(item=>item.id===preview?.file.id):undefined
  function closeInspector(){
    if(demo)inspect(null)
    else {
      setPreview(null)
      if(preview)document.getElementById(preview.triggerId)?.focus()
    }
  }
  const detail=demo?listing?.items.find(item=>inspectId===undefined?wide&&item.id==="5"&&item.mime_type==="image/jpeg":item.id===inspectId):currentMedia
  function glyph(item:FileItem){
    if(item.is_folder)return <Folder aria-hidden/>
    if(/\.(jpg|jpeg|png|webp)$/i.test(item.name))return <FileImage aria-hidden style={{color:"#9161d4"}}/>
    if(/\.pdf$/i.test(item.name))return <FileText aria-hidden style={{color:"#df5744"}}/>
    if(/\.(xlsx|csv)$/i.test(item.name))return <FileSpreadsheet aria-hidden style={{color:"#149572"}}/>
    return <File aria-hidden/>
  }
  const inspector=detail&&<>
    {canOfferFilePreview(detail)?<MediaPanel key={detail.id} name={detail.name} url={"/api/files/"+encodeURIComponent(detail.id)+"/preview"} sample={demo&&detail.id==="4"}/>:
      <div className="cb-document">{glyph(detail)}<span>Định dạng này chưa hỗ trợ xem trước</span></div>}
    <h3>{detail.name}</h3>
    <dl>
      <div><dt>Loại tệp</dt><dd>{detail.mime_type==="image/jpeg"?"Ảnh JPEG":detail.name.includes(".")?detail.name.split(".").pop()?.toUpperCase():detail.mime_type||"Tệp"}</dd></div>
      <div><dt>Kích cỡ</dt><dd>{bytes(detail.size)}</dd></div>
      <div><dt>Ngày sửa</dt><dd>{date(detail.modified_at)}</dd></div>
      <div><dt>Chủ sở hữu</dt><dd>{_data.user?.full_name}</dd></div>
    </dl>
    <Button variant="outline" asChild><a href={`/api/files/${detail.id}/download`}><Download aria-hidden/>Tải xuống</a></Button>
    <div className="cb-actions">
      <Button variant="ghost" onClick={()=>open("rename",detail)}><Pencil/>Đổi tên</Button>
      <Button variant="ghost" disabled={busy} onClick={()=>void toggleFavorite(detail)}><Star fill={detail.starred?"currentColor":"none"}/>{detail.starred?"Bỏ đánh dấu":"Đánh dấu"}</Button>
      <Button variant="ghost" onClick={()=>open("share",detail)}><Share2/>Chia sẻ</Button>
      <Button variant="ghost" onClick={()=>open("trash",detail)}><Trash2/>Xóa</Button>
    </div>
  </>
  function openFile(item:FileItem,triggerId:string) {
    if(browsable&&item.is_folder){
      openFolder(item.id)
    }else if(demo){inspect(item.id)
    }else if(browsable&&canOfferFilePreview(item)){
      setPreview({file:item,triggerId})
    }else{
      open("details",item)
    }
  }

  const actions=(item:FileItem)=><DropdownMenu><DropdownMenuTrigger asChild><Button id={`file-actions-${item.id}`} variant="ghost" size="icon" aria-label={`Thao tác với ${item.name}`} disabled={busy}><MoreHorizontal aria-hidden/></Button></DropdownMenuTrigger><DropdownMenuContent align="end"><DropdownMenuGroup>
    {!trash&&canOfferFilePreview(item)&&<DropdownMenuItem onSelect={()=>demo?inspect(item.id):setPreview({file:item,triggerId:`file-actions-${item.id}`})}><Eye aria-hidden/>Xem trước</DropdownMenuItem>}
    {!trash&&!item.is_folder&&<DropdownMenuItem asChild><a href={`/api/files/${item.id}/download`}><Download aria-hidden/>Tải xuống</a></DropdownMenuItem>}
    {!trash&&!item.is_folder&&benefits?.version_days? <DropdownMenuItem onSelect={()=>open("replace",item)}><Upload aria-hidden/>Tải phiên bản mới</DropdownMenuItem>:null}
    {trash?<DropdownMenuItem onSelect={()=>void mutate(`/api/files/${item.id}/restore`,{method:"POST"},"Đã khôi phục tệp hoặc thư mục.")}><Undo2 aria-hidden/>Khôi phục</DropdownMenuItem>:<><DropdownMenuItem onSelect={()=>open("rename",item)}><Pencil aria-hidden/>Đổi tên</DropdownMenuItem><DropdownMenuItem onSelect={()=>open("move",item)}><FolderUp aria-hidden/>Di chuyển</DropdownMenuItem><DropdownMenuItem onSelect={()=>open("share",item)}><Share2 aria-hidden/>Chia sẻ</DropdownMenuItem></>}
    <DropdownMenuItem onSelect={()=>open("details",item)}><Info aria-hidden/>Thông tin</DropdownMenuItem>{trash&&<><DropdownMenuSeparator/><DropdownMenuItem onSelect={()=>open("purge",item)}><Trash2 aria-hidden/>Xóa vĩnh viễn</DropdownMenuItem></>}
    {!trash&&<><DropdownMenuSeparator/><DropdownMenuItem onSelect={()=>open("trash",item)}><Trash2 aria-hidden/>Chuyển vào thùng rác</DropdownMenuItem></>}
  </DropdownMenuGroup></DropdownMenuContent></DropdownMenu>

  const searchField=<div className="files-search"><Search aria-hidden/><Input type="search" aria-label="Tìm tệp hoặc thư mục" placeholder="Tìm tệp hoặc thư mục" value={query} onChange={event=>setQuery(event.target.value)}/></div>
  return <div className={writable?"storage-workspace":"contents"}><section className="native-files" aria-label={title}>
    <PageHeading title={title} description={trash?"Khôi phục những tệp và thư mục đã xóa.":mode==="shared"?"Quản lý các liên kết bạn đã chia sẻ.":favorites?"Mở nhanh tệp và thư mục quan trọng.":"Sắp xếp, lưu trữ và chia sẻ ngay trong CloudBox."} action={writable?<div className="files-primary-actions"><Button aria-label="Thư mục mới" title="Thư mục mới" variant="outline" onClick={()=>open("new")} disabled={!!upload}><FolderPlus data-icon="inline-start" aria-hidden/>Thư mục mới</Button><Button aria-label="Tải tệp lên" onClick={()=>fileInput.current?.click()} disabled={!!upload}><Upload data-icon="inline-start" aria-hidden/>Tải lên</Button></div>:undefined}/>
    {demo&&<Dialog open={localSelection.length>0} onOpenChange={open=>{if(!open)setLocalSelection([])}}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Đã chọn {localSelection.length} tệp</DialogTitle>
          <DialogDescription>Đây là bản mẫu. Tệp chỉ được chọn trên thiết bị của bạn và chưa được gửi lên CloudBox.</DialogDescription>
        </DialogHeader>
        <ul className="max-h-56 overflow-y-auto divide-y">
          {localSelection.map(({name,size},index)=><li key={index} className="flex items-center gap-3 py-3 text-sm">
            <File className="size-4 shrink-0" aria-hidden/><span className="min-w-0 flex-1 truncate" title={name}>{name}</span><span>{bytes(size)}</span>
          </li>)}
        </ul>
        <DialogFooter><Button onClick={()=>setLocalSelection([])}>Đóng</Button></DialogFooter>
      </DialogContent>
    </Dialog>}
    <input ref={fileInput} type="file" multiple className="sr-only" tabIndex={-1} aria-label="Chọn tệp tải lên" onChange={event=>void uploadFiles(Array.from(event.target.files??[]))}/>
    <input ref={element=>{folderInput.current=element;if(element)element.setAttribute("webkitdirectory","")}} type="file" multiple className="sr-only" tabIndex={-1} aria-label="Chọn thư mục tải lên" onChange={event=>void uploadFiles(Array.from(event.target.files??[]))}/>
    {error&&<Notice kind="error" title="Cần kiểm tra lại">{error}</Notice>}{notice&&<Notice kind="ok" title={notice}/>}
    {writable&&batchFailures.length>0&&<Notice kind="error" title={`${batchFailures.length} mục chưa xử lý được`}>
      <ul className="max-h-40 list-disc space-y-1 overflow-y-auto ps-5">
        {batchFailures.map(failure=><li key={failure.id}><strong>{failure.name}</strong> · {failure.message}</li>)}
      </ul>
    </Notice>}
    {upload&&<div className="files-upload-status" role="status" aria-live="polite"><div><Upload aria-hidden/><strong>Đang tải {upload.name}</strong><span>{upload.index}/{upload.count} tệp · {upload.percent}% {upload.details}</span>{upload.direct&&<Button variant="ghost" onClick={()=>{pauseFlag.current=!paused;setPaused(!paused)}}>{paused?"Tiếp tục":"Tạm dừng"}</Button>}<Button variant="ghost" size="icon" aria-label="Dừng tải lên" onClick={()=>uploadControl.current?.abort()}><X aria-hidden/></Button></div><Progress value={upload.percent} aria-label={`Đang tải ${upload.name}: ${upload.percent}%`}/></div>}
    {trash&&<p className="files-policy">Tệp trong thùng rác vẫn được tính vào dung lượng. Xóa vĩnh viễn để giải phóng dung lượng; thao tác này không thể hoàn tác.</p>}
    {mode!=="shared"&&<div className="files-toolbar"><nav className="files-breadcrumb" aria-label="Đường dẫn thư mục"><Button variant="ghost" size="sm" onClick={()=>openFolder(null)}><Folder data-icon="inline-start" aria-hidden/>{trash?"Thùng rác":"Tệp của tôi"}</Button>{listing?.ancestors.map(part=><span key={part.id}><ChevronRight aria-hidden/><Button variant="ghost" size="sm" onClick={()=>openFolder(part.id)}>{part.name}</Button></span>)}</nav><div className="files-tools">{searchSlot?createPortal(searchField,searchSlot):searchField}
      {writable&&<Button variant="outline" size="icon" aria-label="Tải thư mục lên" title="Tải thư mục lên" disabled={!!upload} onClick={()=>folderInput.current?.click()}><FolderUp aria-hidden/></Button>}
      {browsable&&<Button variant="outline" size="icon" title="Bộ lọc" aria-label="Bộ lọc" data-active={filtered||undefined} aria-expanded={filterOpen} onClick={()=>showFilters(!filterOpen)}><SlidersHorizontal/></Button>}<label className="sr-only" htmlFor="file-sort">Sắp xếp tệp</label><select id="file-sort" className="files-sort" value={sort} onChange={event=>setSort(event.target.value)}><option value="name">Tên A–Z</option><option value="name_desc">Tên Z–A</option><option value="modified">Mới sửa đổi</option><option value="size">Kích thước</option></select><Button variant="ghost" size="icon" onClick={()=>void refresh()} aria-label="Cập nhật danh sách" disabled={loading}><RefreshCw aria-hidden/></Button></div></div>}
    {(term||filtered)&&mode!=="shared"&&<div className="cb-reset">
      <span>{term?"Tìm kiếm: "+term:""}{term&&filtered?" · ":""}{filtered?"Đang lọc tệp":""}</span>
      <Button variant="ghost" size="sm" onClick={()=>{setQuery("");setTerm("");setFilters(emptyFilters);showFilters(false)}}><X aria-hidden/>Đặt lại</Button>
    </div>}
    {browsable&&filterOpen&&<div className="files-tools mb-3">
      <select className="files-sort" aria-label="Loại tệp" value={filters.kind} onChange={event=>setFilters({...filters,kind:event.target.value})}>
        <option value="all">Mọi loại tệp</option><option value="folder">Thư mục</option><option value="image">Hình ảnh</option>
        <option value="pdf">PDF</option><option value="document">Văn bản</option><option value="video">Video</option><option value="audio">Âm thanh</option>
      </select>
      <select className="files-sort" aria-label="Thời gian sửa đổi" value={filters.modifiedDays} onChange={event=>setFilters({...filters,modifiedDays:event.target.value})}>
        <option value="">Mọi thời điểm</option><option value="7">7 ngày qua</option><option value="30">30 ngày qua</option><option value="90">90 ngày qua</option>
      </select>
      <select className="files-sort" aria-label="Kích thước tối thiểu" value={filters.minSize} onChange={event=>setFilters({...filters,minSize:event.target.value})}>
        <option value="">Mọi kích thước</option><option value="1">Từ 1 MB</option><option value="10">Từ 10 MB</option><option value="100">Từ 100 MB</option>
      </select>
      {(term||filtered)&&<Button variant="ghost" size="sm" onClick={()=>{setQuery("");setTerm("");setFilters(emptyFilters)}}>Xóa bộ lọc</Button>}
    </div>}
    {writable&&batchSelection.size>0&&<div className="mb-3 flex flex-wrap items-center gap-2 rounded-lg border bg-card p-2">
      <span className="px-2 font-medium" role="status">
        Đã chọn {batchSelection.size} mục{batchSelection.size===batchLimit&&" (tối đa)"}
      </span>
      <Button variant="outline" size="sm" disabled={busy||!!upload} onClick={()=>open("batch-move")}><FolderUp data-icon="inline-start" aria-hidden/>Di chuyển</Button>
      <Button variant="outline" size="sm" disabled={busy||!!upload} onClick={()=>open("batch-trash")}><Trash2 data-icon="inline-start" aria-hidden/>Chuyển vào thùng rác</Button>
      <Button variant="ghost" size="sm" disabled={busy} onClick={()=>{setBatchSelection(new Map());setBatchFailures([])}}>Bỏ chọn</Button>
    </div>}
    <div className="files-surface" data-dragging={dragging||undefined} onDragOver={event=>{if(writable&&!upload){event.preventDefault();setDragging(true)}}} onDragLeave={event=>{if(!event.currentTarget.contains(event.relatedTarget as Node))setDragging(false)}} onDrop={event=>{event.preventDefault();setDragging(false);if(writable&&!upload)void uploadFiles(Array.from(event.dataTransfer.files))}}>
      {dragging&&<div className="files-drop-overlay"><Upload aria-hidden/><strong>Thả tệp để tải lên thư mục này</strong></div>}
      {loading?<div className="files-loading" role="status"><span className="sr-only">Đang tải danh sách…</span>{[0,1,2,3].map(key=><Skeleton key={key} className="h-14 w-full"/>)}</div>:error&&((mode==="shared"&&shares.length===0)||(mode!=="shared"&&!listing))?<EmptyState title="Chưa tải được danh sách" description="Kiểm tra kết nối rồi thử cập nhật lại."><Button variant="outline" onClick={()=>void refresh()}><RefreshCw data-icon="inline-start" aria-hidden/>Thử lại</Button></EmptyState>:mode==="shared"?<SharedList shares={shares} busy={busy} revoke={id=>void revokeShare(id)}/>:listing?.items.length?(
        <Table>
          <TableHeader><TableRow>
            {writable&&<TableHead className="files-select-column"><span className="sr-only">Chọn mục</span></TableHead>}
            <TableHead>Tên</TableHead>
            <TableHead className="files-date-column">{trash?"Ngày xóa":"Sửa đổi"}</TableHead>
            <TableHead className="files-size-column">Kích thước</TableHead>
            <TableHead><span className="sr-only">Thao tác</span></TableHead>
          </TableRow></TableHeader>
          <TableBody>{listing.items.map(item=><TableRow key={item.id} data-inspected={detail?.id===item.id||undefined} data-state={batchSelection.has(item.id)?"selected":undefined}>
            {writable&&<TableCell className="files-select-column">
              <input type="checkbox"
                className="size-4 accent-primary align-middle focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                aria-label={`Chọn ${item.name}`}
                checked={batchSelection.has(item.id)}
                disabled={busy||(!batchSelection.has(item.id)&&batchSelection.size>=batchLimit)}
                onChange={()=>toggleBatchItem(item)}
              />
            </TableCell>}
            <TableCell className="files-name-column">
              <button id={`file-name-${item.id}`} className="file-name" title={item.name}
                onClick={event=>openFile(item,event.currentTarget.id)}>
                {glyph(item)}
                <span>{item.name}</span>
              </button>
              {item.location&&<button type="button"
                className="max-w-full truncate rounded-sm text-xs text-muted-foreground hover:text-primary focus-visible:outline-2"
                onClick={()=>openFolder(item.parent_id)}>
                {["Tệp của tôi",...item.location.map(folder=>folder.name)].join(" / ")}
              </button>}
            </TableCell>
            <TableCell className="files-date-column">{date(trash?item.deleted_at:item.modified_at)}{trash && item.restore_until && <small className="block">Vượt hạn mức · Khôi phục trước {date(item.restore_until)}</small>}</TableCell>
            <TableCell className="files-size-column">{item.is_folder?"—":bytes(item.size)}</TableCell>
            <TableCell className="files-row-actions">
              {browsable&&<Button variant="ghost" size="icon" disabled={busy} aria-pressed={Boolean(item.starred)}
                aria-label={item.starred?"Bỏ đánh dấu "+item.name:"Đánh dấu "+item.name} onClick={()=>void toggleFavorite(item)}>
                <Star aria-hidden className={item.starred?"fill-primary text-primary":undefined}/>
              </Button>}{actions(item)}
            </TableCell>
          </TableRow>)}</TableBody>
        </Table>
      ):<EmptyState title={term||filtered?"Chưa tìm thấy tệp phù hợp":favorites?"Chưa có mục đánh dấu":trash?"Thùng rác đang trống":"Thư mục đang trống"} description={term||filtered?"Thử tên khác hoặc xóa bộ lọc.":favorites?"Bấm ngôi sao cạnh tệp hoặc thư mục trong kho để mở nhanh tại đây.":trash?"Các tệp bạn chuyển vào thùng rác sẽ xuất hiện ở đây.":"Tải tệp đầu tiên lên hoặc tạo thư mục để bắt đầu."}>{!term&&!filtered&&(favorites||trash)&&<Button variant="outline" asChild><a href="#storage">Về kho lưu trữ</a></Button>}
      {writable&&!term&&!filtered&&<Button onClick={()=>fileInput.current?.click()} disabled={!!upload}><Upload data-icon="inline-start" aria-hidden/>Tải tệp lên</Button>}</EmptyState>}
    </div>
    {mode!=="shared"&&listing&&listing.items.length>0&&(!writable||listing.has_more)&&<div className="files-pagination"><span>{listing.items.length} / {listing.total_count??listing.items.length} mục</span>{listing.has_more&&<Button variant="outline" disabled={loadingMore} onClick={()=>void loadMore()}>{loadingMore?<Loader2 data-icon="inline-start" className="animate-spin" aria-hidden/>:null}{loadingMore?"Đang tải…":"Tải thêm"}</Button>}</div>}
    {writable&&listing?.usage&&<div className="cb-space"><span>Dung lượng</span>
      <Progress value={listing.usage.percent} aria-label="Dung lượng đã sử dụng"/>
      <span><strong>{bytes(listing.usage.used)}</strong> / {bytes(listing.usage.total)} · {Math.round(listing.usage.percent)}%</span>
    </div>}
    {browsable&&preview&&!currentMedia&&<FilePreviewDialog file={preview.file} onClose={()=>setPreview(null)}
      onRestoreFocus={()=>document.getElementById(preview.triggerId)?.focus()}/>}
    <Dialog open={dialog!==null} onOpenChange={isOpen=>{if(!isOpen&&!busy)closeDialog()}}><DialogContent><DialogHeader><DialogTitle>{dialog==="new"?"Tạo thư mục":dialog==="rename"?"Đổi tên":dialog==="move"||batchMoving?"Di chuyển":dialog==="share"?"Chia sẻ bằng liên kết":dialog==="trash"||dialog==="batch-trash"?"Chuyển vào thùng rác?":dialog==="purge"?"Xóa vĩnh viễn?":dialog==="replace"?"Tải phiên bản mới":dialog==="version_restore"?"Khôi phục phiên bản":"Thông tin tệp"}</DialogTitle><DialogDescription>{dialog==="share"?"Người có liên kết cần đáp ứng điều kiện bạn đặt để xem và tải xuống. Bạn có thể thu hồi bất cứ lúc nào.":batchMoving||dialog==="batch-trash"?`${batchSelection.size} mục đã chọn`:selected?.name??"Sắp xếp tệp của bạn trong một thư mục mới."}</DialogDescription></DialogHeader>
      {dialogError&&<Notice kind="error" title="Chưa thể hoàn tất">{dialogError}</Notice>}
      {(dialog==="new"||dialog==="rename")&&<form onSubmit={submitName}><FieldGroup><Field><FieldLabel htmlFor="file-name">{dialog==="new"?"Tên thư mục":"Tên mới"}</FieldLabel><Input id="file-name" value={name} onChange={event=>setName(event.target.value)} maxLength={255} required autoFocus disabled={busy}/></Field></FieldGroup><DialogFooter className="mt-6"><Button type="button" variant="outline" onClick={()=>closeDialog()} disabled={busy}>Hủy</Button><Button type="submit" disabled={busy||!name.trim()}>{busy&&<Loader2 data-icon="inline-start" className="animate-spin" aria-hidden/>}{dialog==="new"?"Tạo thư mục":"Lưu tên"}</Button></DialogFooter></form>}
      {(dialog==="move"||batchMoving)&&<>
        <div className="files-move-picker">
          <nav aria-label="Thư mục đích">
            <Button variant="ghost" size="sm" disabled={busy} onClick={()=>void loadMove(null)}><Folder data-icon="inline-start" aria-hidden/>Tệp của tôi</Button>
            {moveList?.ancestors.map(part=><Button key={part.id} variant="ghost" size="sm" disabled={busy} onClick={()=>void loadMove(part.id)}><ChevronRight data-icon="inline-start" aria-hidden/>{part.name}</Button>)}
          </nav>
          {moveTargets?moveTargets.map(item=><Button key={item.id} variant="ghost" disabled={busy} onClick={()=>void loadMove(item.id)}><Folder data-icon="inline-start" aria-hidden/>{item.name}<ChevronRight data-icon="inline-end" aria-hidden/></Button>):<Skeleton className="h-12"/>}
          {moveTargets?.length===0&&<p>Không có thư mục con. Có thể chọn vị trí hiện tại.</p>}
          {moveList?.has_more&&<Button variant="outline" disabled={moveLoadingMore||busy} onClick={()=>void moreMoveFolders()}>{moveLoadingMore?"Đang tải…":"Tải thêm thư mục"}</Button>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={closeDialog} disabled={busy}>Hủy</Button>
          <Button disabled={busy||!moveList||(!batchMoving&&moveParent===selected?.parent_id)} onClick={()=>{
            if(batchMoving)void submitBatch("move")
            else if(selected)void mutate(`/api/files/${selected.id}`,{method:"PATCH",body:jsonBody({parent_id:moveParent})},"Đã di chuyển.")
          }}>Di chuyển đến đây</Button>
        </DialogFooter>
      </>}
      {dialog==="batch-trash"&&<>
        <p>Bạn có thể khôi phục các mục từ Thùng rác. Dung lượng vẫn được tính trong hạn mức.</p>
        <DialogFooter>
          <Button variant="outline" disabled={busy} onClick={closeDialog}>Hủy</Button>
          <Button disabled={busy} onClick={()=>void submitBatch("trash")}><Trash2 data-icon="inline-start" aria-hidden/>Chuyển vào thùng rác</Button>
        </DialogFooter>
      </>}
      {dialog==="share"&&<div className="files-share-content"><FieldGroup>{benefits?.expiring_links&&<Field><FieldLabel htmlFor="share-expiry">Hết hạn vào (giờ trên thiết bị)</FieldLabel><Input id="share-expiry" type="datetime-local" value={shareExpiry} onChange={event=>setShareExpiry(event.target.value)}/><p className="files-policy">Để trống nếu không đặt thời hạn. Hết hạn áp dụng cả xem và tải xuống.</p></Field>}{benefits?.password_links&&<Field><FieldLabel htmlFor="share-password">Mật khẩu liên kết (không bắt buộc)</FieldLabel><Input id="share-password" type="password" autoComplete="new-password" minLength={8} maxLength={128} value={sharePassword} onChange={event=>setSharePassword(event.target.value)}/><p className="files-policy">Ít nhất 8 ký tự. Gửi mật khẩu cho người nhận qua kênh riêng.</p></Field>}</FieldGroup>{newLink&&<FieldGroup><Field><FieldLabel htmlFor="share-url">Liên kết chỉ đọc</FieldLabel><Input id="share-url" value={newLink} readOnly onFocus={event=>event.currentTarget.select()}/><Button variant="outline" onClick={()=>void copyLink()}>{copied?<Check data-icon="inline-start" aria-hidden/>:<Copy data-icon="inline-start" aria-hidden/>}{copied?"Đã sao chép":"Sao chép liên kết"}</Button></Field></FieldGroup>}<Button onClick={()=>void createShare()} disabled={busy||sharesLoading}><Link2 data-icon="inline-start" aria-hidden/>{newLink?"Tạo liên kết khác":"Tạo liên kết chia sẻ"}</Button>{sharesLoading?<Skeleton className="h-12"/>:fileShares.filter(item=>!item.revoked).map((item,index)=><div className="files-share-row" key={item.id}><span>Liên kết {index+1}<small>Tạo ngày {date(item.created_at)} · Chỉ đọc{item.password_protected?" · Có mật khẩu":""}{item.expires_at?` · Hết hạn ${when(item.expires_at)}`:""}</small>{item.views!==undefined&&<small>{item.views} lượt xem · {item.downloads??0} lượt tải · từ {date(item.stats_since??null)}</small>}</span><Button variant="outline" size="sm" disabled={busy} onClick={()=>void revokeShare(item.id,true)}>Thu hồi</Button></div>)}<p className="files-policy">Liên kết mới chỉ được hiển thị khi tạo. Hãy sao chép trước khi đóng cửa sổ.</p></div>}
      {dialog==="details"&&selected&&<dl className="files-details"><div><dt>Loại</dt><dd>{selected.is_folder?"Thư mục":selected.mime_type||"Tệp"}</dd></div>{!selected.is_folder&&<div><dt>Kích thước</dt><dd>{bytes(selected.size)}</dd></div>}<div><dt>Sửa đổi</dt><dd>{date(selected.modified_at)}</dd></div>{selected.deleted_at&&<div><dt>Ngày xóa</dt><dd>{date(selected.deleted_at)}</dd></div>}{!trash&&!selected.is_folder&&<Button asChild><a href={`/api/files/${selected.id}/download`}><Download data-icon="inline-start" aria-hidden/>Tải xuống</a></Button>}{versionsLoading&&<Skeleton className="h-12"/>}{versions.length>0&&<div className="files-versions"><h3>Phiên bản trước</h3><p className="files-policy">Phiên bản được lưu vẫn tính vào dung lượng. Các bản lịch sử cũ được giữ theo chính sách chuyển đổi.</p>{versions.map(version=><div key={version.id}><span>{date(version.created_at)}<small>{bytes(version.size)}{version.source==="native"?" · Tự động":" · Lịch sử được giữ"}{version.expires_at?` · Khả dụng đến ${date(version.expires_at)}`:""}</small></span>{version.available?<div className="files-version-actions"><Button variant="outline" size="sm" asChild><a href={`/api/files/${selected.id}/versions/${version.id}/download`}><Download data-icon="inline-start" aria-hidden/>Tải xuống</a></Button>{version.restorable&&<Button variant="outline" size="sm" disabled={busy} onClick={()=>{setRestoreVersion(version);setDialog("version_restore");setDialogError("")}}><Undo2 data-icon="inline-start" aria-hidden/>Khôi phục</Button>}</div>:<span>Không khả dụng</span>}</div>)}</div>}</dl>}
      {dialog==="replace"&&selected&&<><p className="files-policy">Cập nhật “{selected.name}” bằng tệp mới. Nội dung hiện tại được giữ trong lịch sử phiên bản. Tệp và các phiên bản đều tính vào dung lượng; không tự xóa dữ liệu cũ để lấy chỗ.</p><FieldGroup><Field><FieldLabel htmlFor="replacement-file">Chọn nội dung mới</FieldLabel><Input id="replacement-file" type="file" onChange={event=>setReplacement(event.target.files?.[0]??null)}/></Field></FieldGroup><DialogFooter><Button variant="outline" disabled={!!upload} onClick={()=>closeDialog()}>Hủy</Button><Button disabled={!replacement||!!upload} onClick={()=>{if(replacement){closeDialog();void uploadFiles([replacement],selected)}}}>Cập nhật và lưu phiên bản</Button></DialogFooter></>}
      {dialog==="version_restore"&&selected&&restoreVersion&&<><p className="files-policy">Khôi phục “{selected.name}” về bản ngày {date(restoreVersion.created_at)}? Nội dung hiện tại sẽ được giữ thành một phiên bản để bạn có thể quay lại. Thao tác cần đủ dung lượng.</p><DialogFooter><Button variant="outline" disabled={busy} onClick={()=>open("details",selected)}>Quay lại</Button><Button disabled={busy} onClick={()=>void mutate(`/api/files/${selected.id}/versions/${restoreVersion.id}/restore`,{method:"POST"},"Đã khôi phục phiên bản và giữ bản trước đó.")}>Khôi phục phiên bản</Button></DialogFooter></>}
      {dialog==="trash"&&selected&&<><p className="files-policy">Bạn có thể khôi phục sau trong Thùng rác. Dung lượng vẫn được tính trong hạn mức.</p><DialogFooter><Button variant="outline" disabled={busy} onClick={()=>closeDialog()}>Hủy</Button><Button disabled={busy} onClick={()=>void mutate(`/api/files/${selected.id}/trash`,{method:"POST"},"Đã chuyển vào thùng rác.")}><Trash2 data-icon="inline-start" aria-hidden/>Chuyển vào thùng rác</Button></DialogFooter></>}
      {dialog==="purge"&&selected&&<><Notice kind="error" title="Không thể khôi phục sau khi xóa">Tệp hoặc thư mục này cùng nội dung bên trong và các phiên bản được lưu sẽ bị xóa vĩnh viễn. Các liên kết chia sẻ liên quan sẽ không còn truy cập được.</Notice><DialogFooter><Button variant="outline" disabled={busy} onClick={()=>closeDialog()}>Hủy</Button><Button variant="destructive" disabled={busy} onClick={()=>void mutate(`/api/files/${selected.id}`,{method:"DELETE",body:jsonBody({confirm_id:selected.id})},"Đã xóa vĩnh viễn và cập nhật dung lượng.")}><Trash2 data-icon="inline-start" aria-hidden/>Xóa vĩnh viễn</Button></DialogFooter></>}
    </DialogContent></Dialog>
  </section>
  {detail&&(wide?<aside className="cb-inspector" aria-label="Xem trước">
    <header><h2>Xem trước</h2><Button variant="ghost" size="icon" aria-label="Đóng xem trước" onClick={closeInspector}><X/></Button></header>
    {inspector}
  </aside>:<Dialog open onOpenChange={value=>{if(!value)inspect(null)}}><DialogContent className="cb-inspector">
    <DialogTitle>Xem trước</DialogTitle>{inspector}
  </DialogContent></Dialog>)}
  </div>
}

function SharedList({shares,busy,revoke}:{shares:ShareItem[];busy:boolean;revoke:(id:string)=>void}) {
  return shares.length?<><p className="files-policy">Số liệu ghi nhận lượt mở và yêu cầu tải, không phải số người riêng biệt hoặc xác nhận tải xong. Chỉ ghi nhận trong thời gian chủ liên kết có quyền lợi thống kê.</p><Table><TableHeader><TableRow><TableHead>Tệp hoặc thư mục</TableHead><TableHead>Ngày chia sẻ</TableHead><TableHead>Quyền</TableHead><TableHead><span className="sr-only">Thao tác</span></TableHead></TableRow></TableHeader><TableBody>{shares.map(item=><TableRow key={item.id}><TableCell><span className="file-name">{item.is_folder?<Folder aria-hidden/>:<File aria-hidden/>}<span>{item.name??"Liên kết chia sẻ"}</span></span></TableCell><TableCell>{date(item.created_at)}</TableCell><TableCell>Chỉ đọc{item.password_protected&&<small className="block">Có mật khẩu</small>}{item.expires_at&&<small className="block">Hết hạn {when(item.expires_at)}</small>}{item.views!==undefined&&<small className="block">{item.views} lượt xem · {item.downloads??0} lượt yêu cầu tải{item.stats_since?` · Từ ${when(item.stats_since)}`:" · Chưa có dữ liệu"}</small>}</TableCell><TableCell><Button variant="outline" size="sm" disabled={busy} onClick={()=>revoke(item.id)}>Thu hồi</Button></TableCell></TableRow>)}</TableBody></Table></>:<EmptyState title="Chưa có liên kết chia sẻ" description="Mở menu của một tệp hoặc thư mục trong kho để tạo liên kết chia sẻ."><Button variant="outline" asChild><a href="#storage"><ArrowLeft data-icon="inline-start" aria-hidden/>Về tệp của tôi</a></Button></EmptyState>
}



function MediaPanel({name,url,sample}:{name:string;url:string;sample:boolean}){
 const [expanded,setExpanded]=useState(false)
 const [zoom,setZoom]=useState(1)
 const image=sample||/\.(png|jpe?g|webp|gif)$/i.test(name)
 const media=sample?<img src={url+"?page=1"} alt={"Trang 1 · "+name}/>:<PreviewContent url={url} fileName={name}/>
 return <div className="sky-media">
   {media}
   <button type="button" className="sky-expand" onClick={()=>setExpanded(true)}><Eye size={16}/>Mở rộng</button>
   <Dialog open={expanded} onOpenChange={setExpanded}>
    <DialogContent className="sky-reader">
     <DialogHeader><DialogTitle>{name}</DialogTitle><DialogDescription>{sample?"Trang 1 / 1 · Báo cáo mẫu":"Xem trước tệp"}</DialogDescription></DialogHeader>
     <div className="sky-scroll"><div style={{width:zoom*100+"%",maxWidth:sample?53*zoom+"dvh":undefined,margin:"auto"}}>{expanded&&media}</div></div>
     <div className="sky-controls">
      {image&&<><Button variant="outline" aria-label="Thu nhỏ" disabled={zoom<=1} onClick={()=>setZoom(zoom-.5)}>−</Button><span>{zoom*100}%</span><Button variant="outline" aria-label="Phóng to" disabled={zoom>=3} onClick={()=>setZoom(zoom+.5)}>+</Button></>}
      <Button asChild><a href={url.replace(/preview$/,"download")}><Download/>Tải xuống</a></Button>
     </div>
    </DialogContent>
   </Dialog>
 </div>
}
