import {test} from "node:test"
import assert from "node:assert/strict"
import {paymentDeadline} from "../src/features/payments/paymentDeadline.ts"

test("The server's payment deadline takes precedence over a legacy 15-minute link",()=>{
 const order={status:"pending",created_at:"2026-12-27T04:59:15Z"}
 assert.equal(paymentDeadline(order),Date.parse("2026-12-27T05:14:15Z"))
 const payment_expires_at="2026-12-27T12:05:45+07:00"
 assert.equal(paymentDeadline({...order,payment_expires_at}),Date.parse("2026-12-27T05:05:45Z"))
 assert.equal(order.status,"pending")
})

test("No expired label masks a final result or an invalid date",()=>{
 for(const status of ["paid","review","failed"]) {
  assert.equal(paymentDeadline({status,payment_expires_at:"2026-01-01T00:00:00Z"}),null)
 }
 assert.equal(paymentDeadline({status:"pending",created_at:null}),null)
 assert.equal(paymentDeadline({status:"pending",payment_expires_at:"invalid"}),null)
})
