export interface Plan { id:number; code:string; name:string; quota_gb:number; price_vnd:number; period_amounts:Record<string,number>; is_active:boolean; sort:number }
export interface User { id:number; email:string; full_name:string; role:string; is_verified:boolean; is_active:boolean; plan_id:number|null; plan:Plan|null; plan_expires_at:string|null; quota_synced:boolean; created_at:string|null }
export interface Order { payment_expires_at?:string|null; scheduled_at?:string|null; id:number; months:number; amount_vnd:number; status:string; txn_ref:string; gateway_txn_no:string|null; created_at:string|null; paid_at:string|null; plan:Plan; user:User|null }
interface Stats { users:number; verified:number; paid_users:number; orders_paid:number; revenue:number; unsynced:number }
export interface AdminAuditEntry {
  id: number
  created_at: string
  actor_id: number
  action: string
  subject: string
  before: string
  after: string
}
export interface AdminAuditData { entries: AdminAuditEntry[]; page: number; pages: number }
export interface PageData { quota_enforced?:boolean; payment_demo?:boolean; payment_sandbox?:boolean; google_client_id?:string; google_nonce?:string; google_preview?:boolean; csrf_token?:string; cooldown_seconds?:number; sent?:boolean; reset_token?:string; page:string; user:User|null; plans:Plan[]; orders:Order[]; users:User[]; recent:Order[]; stats:Stats; audit?:AdminAuditData|null; q:string; form:Record<string,string>; error:string|null; unverified:boolean; flashes:[string,string][]; usage:{recovery_bytes?:number;used:number;total:number;percent:number;available?:number}|null; settings:{nc_public_url:string}; title:string; text:string; kind:string; link:[string,string]|null }
