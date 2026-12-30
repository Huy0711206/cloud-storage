import "@/styles/workspace-ocean.css"
import "@/styles/portal-shell.css"
import { Notifications } from "@/features/accounts/Notifications"
import { lazy, Suspense, useEffect, useState, type CSSProperties, type ReactNode, type ComponentType } from "react"
import { ArrowUpRight, ChevronDown, CircleHelp, ClipboardList, CreditCard, FolderOpen, HardDrive, LayoutDashboard, LogOut, PanelLeftClose, Settings2, ShieldCheck, SlidersHorizontal, Sparkles, Users, WifiOff, ReceiptText, Share2, Star, Trash2, Upload } from "lucide-react"
import { Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupContent, SidebarGroupLabel, SidebarHeader, SidebarInset, SidebarMenu, SidebarMenuButton, SidebarMenuItem, SidebarProvider, SidebarTrigger, useSidebar } from "@/components/ui/sidebar"
import { Button } from "@/components/ui/button"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Separator } from "@/components/ui/separator"
import { Progress } from "@/components/ui/progress"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert"
import { Brand, Form, Notice, ThemeMenu, bytes } from "@/shared/ui"
import { Skeleton } from "@/components/ui/skeleton"
const DashboardPage=lazy(()=>import("@/features/dashboard/DashboardPage").then(module=>({default:module.DashboardPage})))
const AdminPage=lazy(()=>import("@/features/administration/AdminPages").then(module=>({default:module.AdminPage})))
const PublicPage=lazy(()=>import("@/features/public/PublicPage").then(module=>({default:module.PublicPage})))
import type { PageData } from "@/shared/types"

const sections=[{id:"overview",label:"Tổng quan",icon:LayoutDashboard},{id:"storage",label:"Kho lưu trữ",icon:FolderOpen},{id:"favorites",label:"Đã đánh dấu",icon:Star},{id:"shared",label:"Đã chia sẻ",icon:Share2},{id:"trash",label:"Thùng rác",icon:Trash2},{id:"requests",label:"Yêu cầu nhận tệp",icon:Upload},{id:"teams",label:"Không gian nhóm",icon:Users},{id:"plans",label:"Gói dịch vụ",icon:Sparkles},{id:"orders",label:"Đơn hàng",icon:ReceiptText},{id:"settings",label:"Tài khoản & bảo mật",icon:Settings2}]
const adminSections=[{id:"admin_overview",href:"/admin",label:"Tổng quan",icon:LayoutDashboard},{id:"admin_users",href:"/admin/users",label:"Người dùng",icon:Users},{id:"admin_orders",href:"/admin/orders",label:"Đơn hàng",icon:CreditCard},{id:"admin_plans",href:"/admin/plans",label:"Gói dịch vụ",icon:SlidersHorizontal},{id:"admin_audit",href:"/admin/audit",label:"Nhật ký quản trị",icon:ClipboardList}]

type DashboardRenderer=ComponentType<{data:PageData;section:string}>
type PublicRenderer=ComponentType<{data:PageData}>
type ToolbarRenderer=ComponentType<{children:ReactNode}>
function DefaultToolbar({children}:{children:ReactNode}){return <div className="flex shrink-0 items-center gap-1">{children}</div>}
export function App({data:initialData,DashboardComponent=DashboardPage,PublicComponent=PublicPage,ToolbarSurface=DefaultToolbar}:{data:PageData;DashboardComponent?:DashboardRenderer;PublicComponent?:PublicRenderer;ToolbarSurface?:ToolbarRenderer}) {
 const [data,setData]=useState(initialData)
 useEffect(()=>{setData(initialData)},[initialData])
 useEffect(()=>{const update=(event:Event)=>{const usage=(event as CustomEvent<PageData["usage"]>).detail;setData(current=>({...current,usage}))};window.addEventListener("cloudbox:usage",update);return()=>window.removeEventListener("cloudbox:usage",update)},[])
 useEffect(()=>{if(data.error||data.flashes.some(([kind])=>kind==="error")){document.querySelector<HTMLElement>("[role=alert]")?.focus()}},[data])
 useEffect(()=>{if(data.page!=="dashboard"&&!data.page.startsWith("admin_")){const titles:Record<string,string>={home:"Lưu trữ đám mây",login:"Đăng nhập",register:"Tạo tài khoản",verify:"Xác minh Gmail",forgot:"Khôi phục tài khoản",reset:"Đặt lại mật khẩu"};document.title=(data.title||titles[data.page]||"CloudBox")+" · CloudBox"}},[data.page,data.title])
 const isWorkspace=data.page==="dashboard"||data.page.startsWith("admin_")
 return <Suspense fallback={<PageSkeleton/>}><a className="skip-link" href="#main-content" onClick={event=>{event.preventDefault();document.getElementById("main-content")?.focus()}}>Chuyển đến nội dung chính</a>{isWorkspace?<Workspace data={data} DashboardComponent={DashboardComponent} ToolbarSurface={ToolbarSurface}/>:<PublicLayout data={data}><PublicComponent data={data}/></PublicLayout>}</Suspense>
}
function OfflineBanner() {
 const [online,setOnline]=useState(navigator.onLine)
 useEffect(()=>{const update=()=>setOnline(navigator.onLine);window.addEventListener("online",update);window.addEventListener("offline",update);return()=>{window.removeEventListener("online",update);window.removeEventListener("offline",update)}},[])
 return online?null:<Alert data-tone="warning"><WifiOff aria-hidden/><AlertTitle>Đang ngoại tuyến</AlertTitle><AlertDescription>Kiểm tra kết nối mạng trước khi thực hiện thay đổi.</AlertDescription></Alert>
}
function Flashes({data}:{data:PageData}) { return <>{data.flashes.map(([kind,message],i)=><Notice key={i} kind={kind} title={message}/>)}</> }
function useSection() {
 const get=()=>{
   const section=window.location.hash.slice(1).split("?",1)[0]
   return sections.some(item=>item.id===section)?section:"overview"
 }
 const [section,setSection]=useState(get)
 useEffect(()=>{const update=()=>{setSection(get());window.scrollTo({top:0,behavior:"instant"})};window.addEventListener("hashchange",update);return()=>window.removeEventListener("hashchange",update)},[])
 return section
}
function Workspace({data,DashboardComponent,ToolbarSurface}:{data:PageData;DashboardComponent:DashboardRenderer;ToolbarSurface:ToolbarRenderer}) {
 const look=new URLSearchParams(location.search).get("look")==="sea" && "demo" in data && data.demo ? "sea" : "sky"
 const requestedSection=useSection()
 const selectedSection=data.payment_demo && !["overview","plans","orders"].includes(requestedSection)?"plans":requestedSection
 const section=data.user!.role==="admin"&&!["storage","favorites","shared","trash","requests","teams"].includes(selectedSection)?"storage":selectedSection,admin=data.page.startsWith("admin_")
 useEffect(()=>{
  const main=document.querySelector(".workspace-main")
  if(!main || look!=="sky" || matchMedia("(prefers-reduced-motion: reduce)").matches)return
  const transition=main.animate([{opacity:.55,translate:"0 8px"},{opacity:1,translate:"0 0"}],
    {duration:310,easing:"cubic-bezier(.2,.75,.25,1)"})
  return ()=>transition.cancel()
 },[look,section])
 const label=admin?adminSections.find(s=>s.id===data.page)?.label:sections.find(s=>s.id===section)?.label
 useEffect(()=>{document.title=(label||"Tổng quan")+" · CloudBox"},[label])
 return <SidebarProvider className="portal-shell" data-look={look} data-section={admin?data.page:section} data-files={!admin&&section==="storage"} style={{"--sidebar-width":"212px"} as CSSProperties}><CloudSidebar data={data} section={section}/><SidebarInset className="workspace-inset"><header className="workspace-header"><div className="flex min-w-0 items-center gap-3"><SidebarTrigger aria-label="Mở hoặc đóng thanh điều hướng"/><div className="mobile-brand"><Brand/></div><div className="breadcrumb"><span>{admin?"Quản trị":"Không gian của tôi"}</span><span aria-hidden>/</span><strong>{label}</strong></div></div><div id="shell-search"/><ToolbarSurface><ThemeMenu/>{!data.payment_demo && <><HelpDialog/><Notifications admin={data.user?.role==="admin"}/><Separator orientation="vertical" className="mx-2 h-6"/><AccountMenu data={data}/></>}</ToolbarSurface></header><main id="main-content" className="workspace-main" tabIndex={-1}>{!data.payment_demo && <OfflineBanner/>}<Flashes data={data}/>
 {!admin && ["orders","plans","overview"].includes(section) && data.orders.some(order=>order.status==="review") &&
   <Notice title="Đã ghi nhận thanh toán">
     <p>Đơn hàng đang được đối soát. Vui lòng không thanh toán lại.
       {section!=="orders" && <> <a className="underline" href="#orders">Xem đơn hàng</a></>}
     </p>
   </Notice>}
 {!admin && data.usage && data.usage.used>data.usage.total && <aside role="alert" className="rounded-lg border p-4">
 Bạn đã vượt hạn mức. Hãy tải xuống, dọn tệp hoặc <a href="#plans" className="underline">nâng cấp gói</a>.{data.quota_enforced && " Sau 30 ngày, tệp có thể được chuyển vào thùng rác để khôi phục trong 30 ngày tiếp theo."}
 </aside>}
 {!admin && Boolean(data.usage?.recovery_bytes) && <aside className="rounded-lg border p-4">
 Có tệp chờ khôi phục do vượt hạn mức. <a href="#trash" className="underline">Chọn tệp trong thùng rác</a>.
 </aside>}{admin?<AdminPage data={data}/>:<DashboardComponent data={data} section={section}/>}<footer className="workspace-footer"><span>CloudBox — Không gian cho dữ liệu của bạn.</span><span className="flex items-center gap-1.5"><ShieldCheck className="size-3.5" aria-hidden/>Kho lưu trữ riêng</span></footer></main></SidebarInset></SidebarProvider>
}
function CloudSidebar({data,section}:{data:PageData;section:string}) {
 const {setOpenMobile,isMobile}=useSidebar(),admin=data.page.startsWith("admin_")
 const items=admin?adminSections:sections
  .filter(item=>!data.payment_demo||["overview","plans","orders"].includes(item.id))
  .filter(item=>data.user!.role!=="admin"||["storage","favorites","shared","trash","requests","teams"].includes(item.id)).map(item=>({...item,href:"#"+item.id}))
 const groups=admin?[{title:"Quản trị",links:items}]:[
  {title:"Cá nhân",ids:["overview","storage","favorites","trash"]},
  {title:"Cộng tác",ids:["shared","requests","teams"]},
  {title:"Tài khoản",ids:["plans","orders","settings"]}
 ].map(({title,ids})=>({title,links:items.filter(item=>ids.includes(item.id))})).filter(group=>group.links.length)
 return <Sidebar collapsible="offcanvas"><SidebarHeader className="sidebar-brand-area"><Brand/>{isMobile&&<Button size="icon" variant="ghost" className="absolute right-2 top-4" aria-label="Đóng menu" onClick={()=>setOpenMobile(false)}><PanelLeftClose aria-hidden/></Button>}</SidebarHeader><SidebarContent className="sky-nav">{groups.map(group=><SidebarGroup key={group.title}><SidebarGroupLabel>{group.title}</SidebarGroupLabel><SidebarGroupContent><SidebarMenu>{group.links.map(item=><SidebarMenuItem key={item.id} data-nav={item.id}><SidebarMenuButton asChild isActive={admin?data.page===item.id:section===item.id} tooltip={item.label}><a href={item.href} aria-current={(admin?data.page===item.id:section===item.id)?"page":undefined} onClick={()=>setOpenMobile(false)}><item.icon aria-hidden/><span>{item.label}</span></a></SidebarMenuButton></SidebarMenuItem>)}</SidebarMenu></SidebarGroupContent></SidebarGroup>)}</SidebarContent><SidebarFooter className="sidebar-bottom">{!admin&&section!=="storage"&&data.user?.plan&&<div className="sidebar-storage"><div className="flex items-center gap-2"><HardDrive className="size-4" aria-hidden/><strong>Dung lượng lưu trữ</strong></div>{data.usage?<><Progress value={data.usage.percent} aria-label="Dung lượng đã sử dụng"/><p>{bytes(data.usage.used)} <span>/ {bytes(data.usage.total)}</span></p></>:<p>Chưa cập nhật dung lượng</p>}<Button variant="outline" className="w-full" asChild><a href="#plans" onClick={()=>setOpenMobile(false)}>Nâng cấp gói<Sparkles data-icon="inline-end" aria-hidden/></a></Button></div>}<Separator/><div className="sidebar-profile"><Avatar><AvatarFallback>{initials(data.user!.full_name)}</AvatarFallback></Avatar><div><strong>{data.user!.full_name}</strong><span title={data.user!.email}>{data.user!.email}</span></div>{!data.payment_demo && <Form action="/logout" method="post"><Button type="submit" variant="ghost" size="icon" aria-label="Đăng xuất"><LogOut aria-hidden/></Button></Form>}</div></SidebarFooter></Sidebar>
}
function initials(name:string) { return name.split(" ").filter(Boolean).map(s=>s[0]).slice(-2).join("").toUpperCase() }
function AccountMenu({data}:{data:PageData}) {
 const user=data.user!
 const admin=user.role==="admin"
 return <>
  <DropdownMenu>
   <DropdownMenuTrigger asChild>
    <Button variant="ghost" className="account-trigger" aria-label="Menu tài khoản">
     <Avatar><AvatarFallback>{initials(user.full_name)}</AvatarFallback></Avatar>
     <span className="hidden sm:inline">{user.full_name}</span><ChevronDown aria-hidden/>
    </Button>
   </DropdownMenuTrigger>
   <DropdownMenuContent align="end" className="w-64">
    <DropdownMenuGroup>
     <DropdownMenuLabel>
      <p className="font-medium">{user.full_name}</p>
      <p className="mt-1 truncate text-xs font-normal text-muted-foreground">{user.email}</p>
     </DropdownMenuLabel>
     <DropdownMenuSeparator/>
     <DropdownMenuItem asChild>
      <a href={admin?"/admin":"/dashboard#settings"}><Settings2 aria-hidden/>{admin?"Trang quản trị":"Tài khoản & bảo mật"}</a>
     </DropdownMenuItem>
     <DropdownMenuItem asChild>
      <a href={admin?"/files#storage":"/dashboard#storage"}><FolderOpen aria-hidden/>Kho lưu trữ</a>
     </DropdownMenuItem>
     <DropdownMenuItem asChild><a href="/#plans"><CreditCard aria-hidden/>Bảng giá CloudBox</a></DropdownMenuItem><DropdownMenuItem onSelect={()=>(document.getElementById("account-logout") as HTMLFormElement)?.requestSubmit()}>
      <LogOut aria-hidden/>Đăng xuất
     </DropdownMenuItem>
    </DropdownMenuGroup>
   </DropdownMenuContent>
  </DropdownMenu>
  <Form id="account-logout" action="/logout" method="post" className="hidden"><button type="submit">Đăng xuất</button></Form>
 </>
}
function HelpDialog() { return <Dialog><DialogTrigger asChild><Button variant="ghost" size="icon" aria-label="Trợ giúp CloudBox"><CircleHelp aria-hidden/></Button></DialogTrigger><DialogContent><DialogHeader><DialogTitle>Sử dụng CloudBox</DialogTitle><DialogDescription>Những điều cần biết để bắt đầu.</DialogDescription></DialogHeader><div className="help-topics"><section><FolderOpen aria-hidden/><div><h2>Mở kho lưu trữ</h2><p>Mở mục “Kho lưu trữ” để tạo thư mục, tải tệp lên và chia sẻ ngay trong CloudBox.</p></div></section><section><CreditCard aria-hidden/><div><h2>Gói dịch vụ & thanh toán</h2><p>Chọn gói và thời hạn, kiểm tra số tiền rồi tiếp tục qua VNPay. Đơn hàng được lưu trong mục Đơn hàng.</p></div></section><section><ShieldCheck aria-hidden/><div><h2>Bảo vệ tài khoản</h2><p>Xác thực email để kích hoạt kho. Bạn có thể đổi mật khẩu trong mục Tài khoản & bảo mật.</p></div></section></div></DialogContent></Dialog> }
function PublicLayout({data,children}:{data:PageData;children:ReactNode}) {
 if(data.payment_demo) return <div className="public-shell"><main id="main-content" tabIndex={-1}>{children}</main></div>
 return <div className="public-shell"><header className="public-header"><Brand/><nav aria-label="Điều hướng chính">{("demo" in data && data.demo===true)&&<a className="tour-link" href="/dashboard#storage">Xem kho lưu trữ</a>}<a href="/#plans" className="public-price-link">Bảng giá</a><ThemeMenu/>{data.user?<Button asChild><a href={data.user.role==="admin"?"/admin":"/dashboard"}>Mở không gian của tôi<ArrowUpRight data-icon="inline-end" aria-hidden/></a></Button>:<><Button variant="ghost" asChild><a href="/login">Đăng nhập</a></Button><Button asChild><a href="/register">Bắt đầu miễn phí</a></Button></>}</nav></header><main id="main-content" className="public-main" tabIndex={-1}><OfflineBanner/><Flashes data={data}/>{("demo" in data && data.demo===true && data.page!=="home")&&<p className="demo-notice">Không nhập thông tin cá nhân. <a href="/dashboard#storage">Mở kho lưu trữ</a></p>}{children}</main><footer className="public-footer"><Brand compact/><p>Không gian cho dữ liệu của bạn.</p><span>Tệp và tài khoản trong cùng một không gian</span></footer></div>
}

function PageSkeleton(){return <main className="mx-auto flex w-full max-w-5xl flex-col gap-6 p-8" role="status" aria-label="Đang tải giao diện"><span className="sr-only">Đang tải giao diện…</span><Skeleton className="h-9 w-64"/><Skeleton className="h-4 w-80 max-w-full"/><div className="grid gap-6 sm:grid-cols-2"><Skeleton className="h-64"/><Skeleton className="h-64"/></div></main>}
