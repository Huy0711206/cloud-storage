import { ArrowRight, ArrowUpRight, Check, CheckCircle2, CircleAlert, CreditCard, FolderOpen, HardDrive, Star, Share2, RefreshCw, ShieldCheck, Sparkles } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { DashboardPage } from "@/features/dashboard/DashboardPage"
import { EmptyState, PageHeading, Notice, bytes, date, money, quota } from "@/shared/ui"
import {PaymentStatus} from "@/features/payments/PaymentStatus"
import type { PageData } from "@/shared/types"

export function OverviewPage({data,section}:{data:PageData;section:string}) {
 if(data.user?.role==="admin"||!data.user?.plan)return <DashboardPage data={data} section={["storage","shared","trash","requests","teams"].includes(section)?section:"storage"}/>
 if(section!=="overview")return <div className="preview-detail-page"><DashboardPage data={data} section={section}/></div>
 const user=data.user!,plan=user.plan!,usage=data.usage
 const firstName=user.full_name.split(" ").filter(Boolean).at(-1)||user.full_name
 return <div className="preview-overview">
  <PageHeading title={"Không gian của "+firstName} description="Theo dõi dung lượng và quản lý gói lưu trữ." action={data.payment_demo?<Button asChild><a href="#plans">Chọn gói khác<ArrowRight data-icon="inline-end" aria-hidden/></a></Button>:<Button asChild><a href="/dashboard#storage"><FolderOpen data-icon="inline-start" aria-hidden/>Mở kho lưu trữ<ArrowUpRight data-icon="inline-end" aria-hidden/></a></Button>}/>
  {!user.quota_synced&&<Notice title="Đang chờ đồng bộ hạn mức">Kho lưu trữ sẽ cập nhật dung lượng mới. Hãy tải lại sau ít phút.</Notice>}
  <div className="preview-overview-grid">
   <div className="preview-main-column">
    <Card className="preview-vault">
     <CardHeader><div className="preview-card-label"><span className="preview-icon-tile"><HardDrive aria-hidden/></span><div><CardTitle>Dung lượng lưu trữ</CardTitle><CardDescription>Kho cá nhân</CardDescription></div><Badge variant="outline">{plan.name}</Badge></div></CardHeader>
     <CardContent>
      {usage?<><div className="preview-capacity-row"><div><span className="preview-small-label">Đã sử dụng</span><p className="preview-capacity-number">{bytes(usage.used)}<span>/ {bytes(usage.total)}</span></p></div><span className="preview-percent">
<svg aria-hidden="true" viewBox="0 0 110 110" className="quota-dial">
<circle cx="55" cy="55" r="48" stroke="var(--border)"/>
<circle cx="55" cy="55" r="48" stroke={usage.percent>=90?"var(--destructive)":"var(--primary)"} pathLength="100" strokeDasharray={Math.min(100,Math.max(0,usage.percent))+" 100"} transform="rotate(-90 55 55)"/>
</svg>{usage.percent}%</span></div><div className="preview-capacity-meter" data-warning={usage.percent>=90||undefined}><Progress value={Math.min(100,Math.max(0,usage.percent))} aria-label={"Dung lượng đã sử dụng: "+bytes(usage.used)+" trên "+bytes(usage.total)}/></div><div className="preview-usage-legend"><span><i aria-hidden/>Đã dùng <strong>{bytes(usage.used)}</strong></span><span><i aria-hidden/>Còn trống <strong>{bytes(Math.max(usage.available ?? usage.total-usage.used,0))}</strong></span></div><div className="preview-vault-bottom"><div><ShieldCheck aria-hidden/><span>Kho cá nhân của bạn</span></div><Button variant="ghost" size="sm" onClick={()=>window.location.reload()}><RefreshCw data-icon="inline-start" aria-hidden/>Cập nhật</Button></div>{usage.percent>=90&&<Notice title="Kho lưu trữ sắp đầy">Bạn có thể xóa tệp không cần thiết trong kho hoặc nâng cấp gói để có thêm dung lượng.</Notice>}</>:<div className="preview-usage-error"><CircleAlert aria-hidden/><h3>Chưa đọc được dung lượng</h3><p>Kho lưu trữ đang phản hồi chậm. Thử tải lại sau ít phút.</p><Button variant="outline" onClick={()=>window.location.reload()}><RefreshCw data-icon="inline-start" aria-hidden/>Thử lại</Button></div>}
     </CardContent>
     {!data.payment_demo && <CardFooter className="preview-vault-footer"><div><FolderOpen aria-hidden/><p>Quản lý tệp trong CloudBox<span>Tải lên, sắp xếp và chia sẻ ngay tại đây.</span></p></div><Button variant="outline" asChild><a href="#storage">Mở kho lưu trữ<ArrowRight data-icon="inline-end" aria-hidden/></a></Button></CardFooter>}
    </Card>
    {!data.payment_demo && <section className="preview-quick-section" aria-labelledby="preview-quick-title"><h2 id="preview-quick-title">Truy cập nhanh</h2><div className="preview-quick-grid"><a className="preview-quick-action" href="#favorites"><Star aria-hidden/><div><h3>Đã đánh dấu</h3><p>Mở lại tệp và thư mục quan trọng.</p></div><ArrowUpRight aria-hidden/></a><a className="preview-quick-action" href="#shared"><Share2 aria-hidden/><div><h3>Đã chia sẻ</h3><p>Kiểm tra các liên kết đã tạo.</p></div><ArrowRight aria-hidden/></a></div></section>}
    <Card className="preview-orders"><CardHeader><div className="preview-section-heading"><div><CardTitle>Đơn hàng gần đây</CardTitle><CardDescription>Gói dịch vụ và trạng thái thanh toán.</CardDescription></div><Button variant="ghost" size="sm" asChild><a href="#orders">Xem tất cả<ArrowRight data-icon="inline-end" aria-hidden/></a></Button></div></CardHeader><CardContent>{data.orders.length?<Table><TableCaption className="sr-only">Các đơn hàng CloudBox gần nhất</TableCaption><TableHeader><TableRow><TableHead>Gói dịch vụ</TableHead><TableHead>Ngày tạo</TableHead><TableHead>Trạng thái</TableHead><TableHead className="text-right">Số tiền</TableHead></TableRow></TableHeader><TableBody>{data.orders.slice(0,4).map(order=><TableRow key={order.id}><TableCell><strong>{order.plan.name}</strong><p className="preview-order-term">{order.months} tháng</p></TableCell><TableCell>{date(order.created_at)}</TableCell><TableCell><PaymentStatus order={order}/></TableCell><TableCell className="text-right tabular-nums">{money(order.amount_vnd)}</TableCell></TableRow>)}</TableBody></Table>:<EmptyState title="Mọi thứ đã sẵn sàng để bắt đầu" description="Gói miễn phí đang hoạt động. Đơn hàng sẽ xuất hiện khi bạn chọn thêm dung lượng."><Button variant="outline" asChild><a href="#plans">Khám phá các gói</a></Button></EmptyState>}</CardContent></Card>
   </div>
   <aside className="preview-side-column" aria-label="Gói dịch vụ và tài khoản">
    <Card className="preview-plan"><CardHeader><div className="preview-card-label"><span className="preview-icon-tile"><Sparkles aria-hidden/></span><CardTitle>Gói của bạn</CardTitle></div></CardHeader><CardContent><p className="preview-plan-name">{plan.name}</p><p className="preview-plan-quota">{quota(plan.quota_gb)}</p><p className="preview-plan-price">{plan.price_vnd?money(plan.price_vnd)+" / tháng":"Miễn phí, không giới hạn thời gian"}</p><div className="preview-plan-features"><p><Check aria-hidden/>Chia sẻ tệp qua liên kết</p><p><Check aria-hidden/>Truy cập trên nhiều thiết bị</p><p><Check aria-hidden/>{user.plan_expires_at?"Hết hạn "+date(user.plan_expires_at):"Sẵn sàng sử dụng mỗi ngày"}</p></div></CardContent><CardFooter><Button className="w-full" asChild><a href="#plans">{plan.price_vnd?"Gia hạn hoặc đổi gói":"Thêm không gian lưu trữ"}<ArrowRight data-icon="inline-end" aria-hidden/></a></Button></CardFooter></Card>
    {!data.payment_demo && <Card className="preview-account-status"><CardHeader><CardTitle>Tài khoản của bạn</CardTitle><CardDescription>Các thông tin cần thiết để bắt đầu.</CardDescription></CardHeader><CardContent><div className="preview-account-row"><ShieldCheck aria-hidden/><div><strong>{user.is_verified?"Email đã xác thực":"Chưa xác thực email"}</strong><span>{user.email}</span></div>{user.is_verified&&<CheckCircle2 aria-label="Hoàn tất"/>}</div><div className="preview-account-row"><HardDrive aria-hidden/><div><strong>{user.quota_synced?"Hạn mức đã đồng bộ":"Hạn mức chờ đồng bộ"}</strong><span>{quota(plan.quota_gb)} cho kho lưu trữ</span></div>{user.quota_synced&&<CheckCircle2 aria-label="Hoàn tất"/>}</div></CardContent><CardFooter><Button variant="ghost" asChild><a href="#settings">Thiết lập tài khoản<ArrowRight data-icon="inline-end" aria-hidden/></a></Button></CardFooter></Card>}
    <div className="preview-plan-hint"><CreditCard aria-hidden/><p>Thanh toán rõ ràng<span>Kiểm tra gói, thời hạn và tổng tiền trước khi xác nhận.</span></p></div>
   </aside>
  </div>
 </div>
}
