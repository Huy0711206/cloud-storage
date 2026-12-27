import type {Order} from "@/shared/types"

// Expiry belongs to the link. The order can still be confirmed by an authenticated IPN.
export function paymentDeadline(order:Pick<Order,"status"|"created_at"|"payment_expires_at">) {
 if(order.status!=="pending") return null
 const end=order.payment_expires_at
   ? Date.parse(order.payment_expires_at)
   : Date.parse(order.created_at??"")+15*60*1000
 return Number.isFinite(end)?end:null
}
