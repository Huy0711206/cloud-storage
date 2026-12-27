import {useEffect, useState} from "react"
import {StatusBadge} from "@/shared/ui"
import type {Order} from "@/shared/types"
import {paymentDeadline} from "./paymentDeadline"

export function PaymentStatus({order, details=false}:{order:Order; details?:boolean}) {
 const deadline=paymentDeadline(order)
 const [,refresh]=useState(0)
 useEffect(()=>{
  if(deadline===null || deadline<=Date.now()) return
  const timer=window.setTimeout(()=>refresh(n=>n+1),deadline-Date.now()+1)
  return ()=>window.clearTimeout(timer)
 },[deadline])

 if(deadline===null) return <StatusBadge status={order.status}/>
 const expired=deadline<=Date.now()
 return <>
  <StatusBadge status={expired?"expiredLink":order.status}/>
  {details && <p className="mt-1 max-w-64 whitespace-normal text-xs text-muted-foreground">
   {expired
    ? "Đang chờ đối soát. Nếu chưa thanh toán, bạn có thể tạo đơn mới."
    : "Hạn thanh toán "+new Date(deadline).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh"})+" (giờ Việt Nam)"}
  </p>}
 </>
}
