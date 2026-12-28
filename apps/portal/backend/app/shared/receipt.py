"""CloudBox transactional email. Keep both representations independent of SMTP."""
from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class Receipt:
    name: str
    reference: str
    plan: str
    quota_gb: int
    months: int
    amount: int
    paid_at: str
    effective_date: str
    scheduled: bool
    sandbox: bool


def render_receipt(receipt: Receipt, base_url: str) -> tuple[str, str]:
    r = receipt
    amount = f"{r.amount:,}".replace(",", ".") + " ₫"
    plan = f"{r.plan} · {r.quota_gb} GB"
    timing = "Dự kiến kích hoạt" if r.scheduled else "Có hiệu lực đến"
    message = ("CloudBox đã ghi nhận thanh toán. Gói mới sẽ bắt đầu theo lịch bên dưới."
               if r.scheduled else "Gói lưu trữ của bạn đã có hiệu lực. Cảm ơn bạn đã chọn CloudBox.")
    gateway = "VNPay Sandbox" if r.sandbox else "VNPay"
    note = "Đây là giao dịch thử nghiệm. Bạn không bị trừ tiền." if r.sandbox else ""
    url = base_url.rstrip("/") + "/dashboard#orders"
    text = (
        f"CloudBox · Biên nhận thanh toán\n\nXin chào {r.name},\n{message}\n\n"
        f"Mã đơn hàng: {r.reference}\nThanh toán lúc: {r.paid_at} (giờ Việt Nam)\n"
        f"Gói {plan} · {r.months} tháng\n{timing}: {r.effective_date} (giờ Việt Nam)\n"
        f"Cổng thanh toán: {gateway}\nTổng đã thanh toán: {amount}\n{note}\n\n"
        f"Xem lịch sử đơn hàng: {url}"
    )

    def row(label: str, value: str) -> str:
        return f"""<tr>
        <th scope="row" style="text-align:left;font-weight:400;color:#52637a;padding:6px 8px 6px 0">{label}</th>
        <td align="right" style="padding:6px 0;overflow-wrap:anywhere;word-break:break-word">{escape(value)}</td></tr>"""

    html = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Biên nhận thanh toán · CloudBox</title>
<style>@media only screen and (max-width:520px){{
.pad{{padding:24px 18px!important}} .outer{{padding:8px!important}}
.detail{{font-size:13px!important}} h1{{font-size:24px!important}}
}}</style></head>
<body style="margin:0;background:#f2f6fc;color:#142640;font:15px/1.55 Arial,sans-serif">
<div class="outer" style="padding:32px 12px">
<div style="max-width:568px;margin:0 auto;background:#fff;border:1px solid #dee6f1;border-radius:18px">
<div class="pad" style="padding:32px 38px">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr>
<td style="font:bold 22px Arial,sans-serif;letter-spacing:-.8px;color:#10294e">Cloud<span style="color:#155edb">Box</span></td>
<td align="right"><span style="display:inline-block;color:#086449;background:#e4f7ee;border-radius:20px;
padding:5px 10px;font:bold 12px Arial,sans-serif">✓ Đã thanh toán</span></td>
</tr></table>
<h1 style="font-size:28px;line-height:1.25;letter-spacing:-.8px;margin:30px 0 14px">Biên nhận thanh toán</h1>
<p style="margin:0 0 20px;color:#40516a;overflow-wrap:anywhere">Xin chào {escape(r.name)},<br>{message}</p>
<div style="border:1px solid #dce6f4;border-radius:12px;background:#f5f9ff;padding:17px 16px">
<table class="detail" width="100%" cellspacing="0" cellpadding="0" style="font:15px/1.45 Arial,sans-serif;color:#142640">
<tr style="color:#52637a;font-size:13px"><th align="left" style="font-weight:400">Gói lưu trữ</th>
<th align="right" style="font-weight:400">Thành tiền</th></tr>
<tr><td style="padding:7px 6px 14px 0;overflow-wrap:anywhere"><strong>{escape(plan)}</strong><br>
<span style="font-size:13px;color:#52637a">{r.months} tháng</span></td>
<td align="right" valign="top" style="padding-top:7px;white-space:nowrap">{amount}</td></tr>
<tr><td style="border-top:1px solid #d2dfef;padding-top:13px;font-weight:bold">Tổng đã thanh toán</td>
<td align="right" style="border-top:1px solid #d2dfef;padding-top:13px;font-size:19px;color:#114fb8;white-space:nowrap">
<strong>{amount}</strong></td></tr></table></div>
<table class="detail" width="100%" cellspacing="0" cellpadding="0"
style="margin:18px 0 4px;font:14px/1.45 Arial,sans-serif;color:#142640;table-layout:fixed">
{row("Mã đơn hàng", r.reference)}
{row("Thời gian thanh toán", r.paid_at)}
{row(timing, r.effective_date)}
{row("Cổng thanh toán", gateway)}
</table>
<div style="font-size:12px;color:#61728b;text-align:right">Giờ Việt Nam (UTC+7)</div>
<div style="text-align:center;margin:24px 0 0">
<a href="{escape(url)}" style="display:inline-block;background:#155edb;color:white;text-decoration:none;
font:bold 15px Arial,sans-serif;padding:14px 24px;border-radius:9px">Xem lịch sử đơn hàng</a></div>
</div>
<div style="padding:18px 20px;border-top:1px solid #e3eaf4;text-align:center;color:#566880;font-size:13px">
{note or "Vui lòng giữ biên nhận này để đối chiếu khi cần."}</div>
</div></div></body></html>"""
    return text, html
