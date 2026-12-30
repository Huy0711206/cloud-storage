import {useState} from "react"
import {ArrowRight, CheckCircle2, Info, Sparkles} from "lucide-react"
import {Button} from "@/components/ui/button"
import {Badge} from "@/components/ui/badge"
import {Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter} from "@/components/ui/card"
import {Alert, AlertTitle, AlertDescription} from "@/components/ui/alert"
import {ToggleGroup, ToggleGroupItem} from "@/components/ui/toggle-group"
import {Separator} from "@/components/ui/separator"
import {PageHeading, money, date, quota} from "@/shared/ui"
import type {PageData} from "@/shared/types"

import {usePlanBenefits,benefitsFor,planDescription,PlanFeatureList,PlanComparison} from "./benefits"
import { CheckoutDialog } from "@/features/payments/CheckoutDialog"
export function CurrentPlan({data}:{data:PageData}) {
 const {plans:benefits}=usePlanBenefits()
 const user=data.user!,plan=user.plan!
 return <Card className="current-plan"><CardHeader><div className="flex items-center gap-2"><span className="plan-icon"><Sparkles aria-hidden/></span><Badge variant="outline">Gói hiện tại</Badge></div><CardTitle>{plan.name}</CardTitle><CardDescription>Thêm không gian khi bạn cần.</CardDescription></CardHeader><CardContent className="flex flex-col gap-5"><p className="plan-capacity">{quota(plan.quota_gb)}<span>cho dữ liệu của bạn</span></p><div className="flex flex-col gap-3"><PlanFeatureList code={plan.code} benefits={benefitsFor(benefits,plan.code)}/><p className="feature-line"><CheckCircle2 aria-hidden/>{user.plan_expires_at?"Hết hạn "+date(user.plan_expires_at):"Không giới hạn thời gian"}</p></div></CardContent><CardFooter><Button className="w-full" asChild><a href="#plans">{plan.price_vnd===0?"Nâng cấp dung lượng":"Quản lý gói dịch vụ"}<ArrowRight data-icon="inline-end" aria-hidden/></a></Button></CardFooter></Card>
}

import {Form as BillingForm} from "@/shared/ui"
import {Button as ActivateButton} from "@/components/ui/button"

export function PlansPage({data}:{data:PageData}) {
 const [months,setMonths]=useState("1")
 const {plans:benefits}=usePlanBenefits()
 const period=Number(months)
 const scheduled=data.orders.find(order=>order.scheduled_at)
 return <div className="flex min-w-0 flex-col gap-7"><PageHeading title="Không gian cho mọi nhu cầu" description="Chọn dung lượng và công cụ phù hợp cho cách bạn làm việc."/>{scheduled?.scheduled_at && <Card><CardHeader>
 <CardTitle>{scheduled.plan.name} · Đã thanh toán</CardTitle>
 <CardDescription>Kích hoạt {new Date(scheduled.scheduled_at).toLocaleString("vi-VN")} · {scheduled.months} tháng</CardDescription>
 </CardHeader>{scheduled.plan.quota_gb>(data.user?.plan?.quota_gb??0) && <CardContent>
 <BillingForm method="post" action={"/billing/activate/"+scheduled.id}>
 <label className="block mb-3"><input type="checkbox" required name="consent" value="early-1"/> Tôi đồng ý kết thúc gói hiện tại ngay, bỏ thời gian còn lại và bắt đầu đủ {scheduled.months} tháng đã mua. Không thu thêm tiền.</label>
 <ActivateButton type="submit">Kích hoạt ngay</ActivateButton>
 </BillingForm></CardContent>}</Card>}<div className="plan-period"><ToggleGroup type="single" value={months} onValueChange={value=>value&&setMonths(value)} variant="outline" aria-label="Thời hạn gói"><ToggleGroupItem value="1">1 tháng</ToggleGroupItem><ToggleGroupItem value="3">3 tháng</ToggleGroupItem><ToggleGroupItem value="12">12 tháng</ToggleGroupItem></ToggleGroup><Badge variant="secondary">12 tháng chỉ trả 10 tháng</Badge></div><div className="pricing-grid">{data.plans.map(plan=><Card key={plan.id} className="pricing-card plan-border" data-featured={plan.code === "standard" || undefined}><CardHeader><div className="flex flex-wrap items-center justify-between gap-2"><CardTitle>{plan.name}</CardTitle>{<>{plan.id===data.user!.plan_id&&<Badge variant="outline">Đang sử dụng</Badge>}{plan.code==="standard"&&<Badge>Đề xuất</Badge>}</>}</div><CardDescription>{planDescription(plan.code,benefitsFor(benefits,plan.code))}</CardDescription></CardHeader><CardContent className="flex flex-col gap-6"><p className="pricing-capacity">{quota(plan.quota_gb)}</p><div><p className="pricing-price">{plan.price_vnd===0?"Miễn phí":money(plan.period_amounts[String(period)])}{plan.price_vnd>0&&<span>/ {period} tháng</span>}</p><p className="pricing-total">{plan.price_vnd>0?"Tổng "+money(plan.period_amounts[String(period)])+" cho "+period+" tháng":"Không giới hạn thời gian"}</p></div><Separator/><PlanFeatureList code={plan.code} benefits={benefitsFor(benefits,plan.code)}/></CardContent><CardFooter>{plan.price_vnd===0?<Button variant="outline" className="w-full" disabled>{plan.id===data.user!.plan_id?"Gói hiện tại":"Gói miễn phí"}</Button>:<CheckoutDialog plan={plan} data={data} months={period} amount={plan.period_amounts[String(period)]}/>}</CardFooter></Card>)}</div><PlanComparison plans={data.plans} benefits={benefits}/><Alert><Info aria-hidden/><AlertTitle>Dữ liệu và quyền lợi khi đổi gói</AlertTitle><AlertDescription>{data.quota_enforced?"Khi vượt hạn mức, bạn có 30 ngày để dọn tệp hoặc nâng cấp. Nếu hệ thống chuyển tệp cá nhân vào thùng rác, bạn có thêm 30 ngày để khôi phục. Khi đủ chỗ, hệ thống tự khôi phục các tệp này. Nếu chưa đủ, hãy chọn từng tệp trong thùng rác.":"Khi dung lượng vượt hạn mức, bạn vẫn có thể xem và tải xuống tệp. Hãy dọn bớt tệp hoặc nâng cấp trước khi tải thêm dữ liệu."} Liên kết đã đặt mật khẩu/hạn dùng vẫn giữ điều kiện bảo vệ; tạo liên kết nâng cao mới cần gói phù hợp. Thời hạn phiên bản mới được xác định khi tạo, hết hạn không tự xóa nội dung đã lưu. Nếu cần giải phóng dung lượng, chủ nhóm nên dọn thùng rác nhóm trước khi hạ gói. Khi hết quyền lợi nhóm, kho chuyển sang chỉ đọc và chủ nhóm vẫn có thể thu hồi quyền truy cập.</AlertDescription></Alert><Alert><Info aria-hidden/><AlertTitle>Thông tin khi đổi gói</AlertTitle><AlertDescription>Gia hạn cùng gói sẽ nối tiếp thời hạn hiện tại. Khi nâng cấp, bạn có thể bắt đầu ngay hoặc chờ hết hạn. Gói thấp hơn sẽ bắt đầu khi gói hiện tại kết thúc.</AlertDescription></Alert></div>
}
