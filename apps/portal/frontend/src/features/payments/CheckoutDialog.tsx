import {useState} from "react"
import {ArrowRight, CreditCard} from "lucide-react"
import {Button} from "@/components/ui/button"
import {Dialog, DialogTrigger, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose} from "@/components/ui/dialog"
import {Separator} from "@/components/ui/separator"
import {Form, money, quota} from "@/shared/ui"
import {usePlanBenefits,benefitsFor,PlanFeatureList} from "@/features/billing/benefits"
import type {PageData, Plan} from "@/shared/types"


export function CheckoutDialog({plan,data,months,amount}:{plan:Plan;data:PageData;months:number;amount:number}) {
 const {plans:benefits}=usePlanBenefits()
 const same=plan.id===data.user!.plan_id
 const current=data.user?.plan
 const expiry=data.user?.plan_expires_at
 const changing=Boolean(!same && current && expiry && Date.parse(expiry)>Date.now())
 const downgrade=changing && (current?.quota_gb??0)>plan.quota_gb
 const [timing,setTiming]=useState("expiry")
 const [accepted,setAccepted]=useState(false)
 if(data.orders.some(order=>order.status==="review")) {
  return <Button variant="plan-outline" className="w-full" asChild><a href="#orders">Xem đơn cần đối soát</a></Button>
 }
 if(data.orders.some(order=>order.scheduled_at)) {
  return <Button variant="plan-outline" className="w-full" asChild><a href="#orders">Xem lịch kích hoạt</a></Button>
 }
 return <Dialog onOpenChange={()=>{setTiming("expiry");setAccepted(false)}}><DialogTrigger asChild><Button className="w-full" variant="plan-outline">{same?"Gia hạn gói":"Chọn gói"}<ArrowRight data-icon="inline-end" aria-hidden/></Button></DialogTrigger><DialogContent><DialogHeader><DialogTitle>{same?"Gia hạn":changing?"Chuyển sang":"Đăng ký"} gói {plan.name}</DialogTitle><DialogDescription>{data.payment_demo||data.payment_sandbox?"Giao dịch này không trừ tiền. Không nhập thông tin thẻ thật.":"Kiểm tra thông tin trước khi chuyển đến VNPay."} Liên kết thanh toán có hiệu lực trong 15 phút.</DialogDescription></DialogHeader><div className="checkout-summary"><div><span>Gói dịch vụ</span><strong>{plan.name} · {quota(plan.quota_gb)}</strong></div><div><span>Thời hạn</span><strong>{months} tháng</strong></div>{months===12&&<p className="text-sm text-success">Đã áp dụng ưu đãi tặng 2 tháng.</p>}<Separator/><div><span>Tổng thanh toán</span><strong className="text-xl">{money(amount)}</strong></div></div><PlanFeatureList code={plan.code} benefits={benefitsFor(benefits,plan.code)}/><p className="text-sm text-muted-foreground">Quyền lợi không thay đổi theo kỳ thanh toán. Tệp và phiên bản đang lưu tiếp tục tính vào dung lượng.</p><Form method="post" action="/billing/checkout"><input type="hidden" name="plan_code" value={plan.code}/><input type="hidden" name="months" value={months}/>{changing && expiry && <fieldset className="mb-4 grid gap-3 text-sm">
   <legend className="mb-2 font-semibold">{current?.name} còn {Math.ceil((Date.parse(expiry)-Date.now())/86400000)} ngày</legend>
   {(["expiry","now"] as const).map(option=>downgrade && option==="now"?null:
    <label key={option}>
     <input type="radio" name="timing" value={option} checked={timing===option}
       onChange={()=>{setTiming(option);setAccepted(false)}}/> {option==="expiry"?
      "Thanh toán hôm nay, kích hoạt khi hết hạn vào "+new Date(expiry).toLocaleString("vi-VN"):
      "Kích hoạt ngay sau khi thanh toán"}
    </label>)}
   {timing==="now" && <p role="alert">Thời gian còn lại sẽ kết thúc ngay, không cộng dồn, quy đổi hoặc hoàn tiền. Gói mới bắt đầu đủ {months} tháng.</p>}
   <label><input type="checkbox" name="consent" value="switch-1" required checked={accepted}
      onChange={event=>setAccepted(event.target.checked)}/> Tôi đồng ý với thời điểm và điều khoản chuyển gói đã chọn.</label>
 </fieldset>}
 <DialogFooter><DialogClose asChild><Button type="button" variant="outline">Quay lại</Button></DialogClose><Button type="submit" disabled={changing&&!accepted}><CreditCard data-icon="inline-start" aria-hidden/>{data.payment_demo?"Tiếp tục":"Tiếp tục với VNPay"}</Button></DialogFooter></Form></DialogContent></Dialog>
}

