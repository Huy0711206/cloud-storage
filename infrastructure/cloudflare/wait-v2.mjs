const page = `<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Đang kết nối · CloudBox</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#0b3066;background:radial-gradient(ellipse at 50% 38%,#fff 5%,#f3f9ff 53%,#e1efff);font:16px/1.6 "Segoe UI",system-ui,sans-serif;min-height:100svh;display:grid;grid-template-rows:auto 1fr auto;isolation:isolate}
header,footer{display:flex;align-items:center;justify-content:space-between;padding:clamp(18px,3vw,40px) 5vw;gap:16px}
header{font-size:23px;letter-spacing:-1px;font-weight:750}header div{display:flex;align-items:center}header b{color:#1460ed}header svg{margin-right:9px}
main{align-self:center;text-align:center;padding:12px 20px 32px;animation:enter .65s ease-out}
h1{font-size:clamp(30px,4vw,52px);font-weight:730;letter-spacing:-.043em;line-height:1.18;margin:12px auto 16px;text-wrap:balance}
p{color:#496689;font-size:clamp(15px,1.4vw,18px);margin:0 auto 28px;max-width:47ch;text-wrap:balance}
button{display:inline-flex;align-items:center;justify-content:center;gap:10px;border:1px solid #1459cd;border-radius:15px;background:linear-gradient(#2676f6,#0c54d5);color:white;box-shadow:0 8px 20px -7px #155fc990,inset 0 1px #ffffff5c;line-height:1.3;font-family:inherit;font-size:16px;font-weight:600;min-height:52px;padding:0 24px;cursor:pointer;transition:transform .24s,box-shadow .24s}
button:hover{transform:translateY(-2px);box-shadow:0 12px 25px -6px #155fc995}button:focus-visible{outline:3px solid #08429a;outline-offset:5px}button:disabled{opacity:.8;cursor:progress}button:disabled svg{animation:spin 1s linear infinite}
small{display:block;font-size:14px;color:#476489;margin-top:18px;font-variant-numeric:tabular-nums}
footer{font-size:13px;color:#48698d;justify-content:center}
.scene{width:min(450px,97%,67vh);display:block;margin:auto;overflow:visible}
.folder,.file,.sat{transform-box:fill-box;transform-origin:center;animation:float 5s ease-in-out infinite}.file{animation-duration:6s;animation-delay:-2s}.sat{animation-duration:4s;animation-delay:-1s}
.track{animation:travel 18s linear infinite}.wave{position:fixed;bottom:0;left:0;width:100%;height:32vh;z-index:-1;pointer-events:none}
@keyframes travel{to{stroke-dashoffset:-176}}@keyframes spin{to{transform:rotate(1turn)}}@keyframes float{50%{transform:translateY(-9px) rotate(1deg)}}@keyframes enter{from{opacity:0;transform:translateY(9px)}}
@media(max-height:660px){header,footer{padding-block:12px}.scene{max-height:32vh}h1{font-size:32px}main{padding-block:4px}p{margin-bottom:16px}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style></head>
<body>
<header><div><svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true"><rect width="36" height="36" fill="#115de7" rx="11"/><path d="M12 25a5.6 5.6 0 0 1-1-11 7.5 7.5 0 0 1 14 2 4.6 4.6 0 0 1-1 9Z" fill="none" stroke="white" stroke-width="2.2"/></svg>CloudBox<b>.</b></div></header>
<svg class="wave" viewBox="0 0 1440 270" preserveAspectRatio="none" aria-hidden="true">
<path fill="#cbe4ff" opacity=".48" d="M0 16Q190 95 430 194T1010 190T1440 55V270H0Z"/>
<path fill="#b5daff" opacity=".35" d="M0 170Q300 92 625 225T1440 120V270H0Z"/>
<path d="M0 120Q300 58 625 211T1440 85" stroke="white" stroke-width="2" fill="none"/></svg>
<main>
<svg class="scene" viewBox="0 0 460 270" aria-hidden="true">
<defs>
<linearGradient id="front" x2=".22" y2="1"><stop stop-color="#89dcff"/><stop offset=".48" stop-color="#409aff"/><stop offset="1" stop-color="#1160ee"/></linearGradient>
<linearGradient id="back" x2=".2" y2="1"><stop stop-color="#3d9bff"/><stop offset=".7" stop-color="#094ed6"/></linearGradient>
<linearGradient id="sky" x2="0" y2="1"><stop stop-color="#8ad8ff"/><stop offset="1" stop-color="#ffefcc"/></linearGradient>
<filter id="shadow" x="-60%" y="-60%" width="220%" height="245%"><feDropShadow dx="0" dy="10" stdDeviation="10" flood-color="#1656c8" flood-opacity=".18"/></filter>
<radialGradient id="shade"><stop stop-color="#377beb" stop-opacity=".27"/><stop offset="1" stop-color="#377beb" stop-opacity="0"/></radialGradient>
</defs>
<ellipse cx="230" cy="245" rx="148" ry="19" fill="url(#shade)"/>
<ellipse class="track" cx="230" cy="138" rx="200" ry="83" transform="rotate(-10 230 138)" fill="none" stroke="#a0c5fa" stroke-width="1.5" stroke-dasharray="4 7"/>
<g filter="url(#shadow)">
<g class="sat"><g transform="translate(48 98) rotate(-14)"><rect width="48" height="54" rx="12" fill="white"/><rect x="10" y="10" width="28" height="12" rx="4" fill="#90c7ff"/><path d="M11 31h25M11 40h15" stroke="#528deb" stroke-width="4" stroke-linecap="round"/></g></g>
<g class="file"><g transform="translate(364 135) rotate(16)"><rect width="48" height="48" rx="14" fill="white"/><circle cx="24" cy="24" r="16" fill="#467cf4"/><path fill="white" d="M20 16v16l12-8z"/></g></g>
<g class="folder">
<path d="M126 99Q126 82 144 82H192Q201 82 208 91L217 101H314Q334 101 334 120V210Q334 230 311 230H149Q126 230 126 207Z" fill="url(#back)"/>
<g class="file"><g transform="translate(160 72) rotate(-9)"><rect width="108" height="118" rx="12" fill="#eff8ff"/><path d="M19 18H77M19 31H85M19 44H62" stroke="#a9cdff" stroke-width="6" stroke-linecap="round"/></g>
<g transform="translate(214 30) rotate(10)"><rect width="108" height="123" rx="13" fill="white" stroke="#d9e8ff"/><rect x="7" y="7" width="94" height="97" rx="8" fill="url(#sky)"/><circle cx="70" cy="32" r="13" fill="#fff6ce"/><path d="M7 78L35 42L58 70L78 52L101 73V100H7Z" fill="#78abe0"/><path d="M7 82L33 65L60 76L101 57V103H7Z" fill="#3677c6"/><path d="M7 85Q50 67 101 91V104H7Z" fill="#154e9b"/></g></g>
<path d="M120 143Q118 126 138 126H322Q342 126 340 143L332 212Q330 232 310 232H150Q130 232 128 212Z" fill="url(#front)" stroke="#bcf0ff" stroke-width="2"/>
<path d="M138 130H322" stroke="white" opacity=".55" stroke-width="2" stroke-linecap="round"/>
<path d="M212 202a16 16 0 0 1-2-32 22 22 0 0 1 42 6 13 13 0 0 1-2 26Z" fill="white"/>
<g fill="#317ff5"><circle cx="218" cy="186" r="3.5"/><circle cx="230" cy="186" r="3.5"/><circle cx="242" cy="186" r="3.5"/></g>
</g></g>
<path fill="#479cff" d="M109 43q1 11 11 12-10 1-11 12-1-11-11-12 10-1 11-12M374 50q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9"/>
<circle cx="99" cy="222" r="5" fill="#70b3ff"/><circle cx="410" cy="74" r="5" fill="#79b2ff"/>
</svg>
<h1>Đang kết nối với CloudBox</h1>
<p>Dịch vụ tạm thời chưa sẵn sàng. Trang này sẽ tự mở lại khi kết nối được khôi phục.</p>
<button><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2 6M20 4v7h-7"/></svg>Thử lại ngay</button>
<small role="status">Tự kiểm tra sau 5 giây</small>
<noscript>Bật JavaScript hoặc tải lại trang để thử lại.</noscript></main>
<footer>Bạn có thể giữ nguyên tab này.</footer>
<script>
const btn=document.querySelector('button'),statusLine=document.querySelector('small');
let timer,attempt=0;
async function check(){
  if(btn.disabled)return;
  clearTimeout(timer);btn.disabled=true;statusLine.textContent='Đang kiểm tra kết nối…';
  const controller=new AbortController(),limit=setTimeout(()=>controller.abort(),6000);
  try{
    const r=await fetch('/readyz',{cache:'no-store',credentials:'omit',redirect:'error',signal:controller.signal});
    if(r.status===200&&(await r.json()).status==='ok'){location.reload();return}
  }catch{}finally{clearTimeout(limit)}
  btn.disabled=false;
  const seconds=++attempt<36?5:15;
  statusLine.textContent='Tự kiểm tra lại sau '+seconds+' giây';
  timer=setTimeout(check,seconds*1000)
}
btn.onclick=check;timer=setTimeout(check,5000)
</script></body></html>`;

export default {
  async fetch(request) {
    const url=new URL(request.url);
    if(url.hostname!=='cloudbox.rachiba.top'||request.method!=='GET'||
       !['/','/login','/dashboard'].includes(url.pathname)||
       !request.headers.get('accept')?.includes('text/html')||
       (request.headers.has('sec-fetch-dest')&&request.headers.get('sec-fetch-dest')!=='document'))
      return fetch(request);
    let code=503;
    try {
      const response=await fetch(request);
      if(![502,503,504,520,521,522,523,524,530].includes(response.status))return response;
      code=response.status;
    } catch {}
    return new Response(page,{status:code,headers:{
      'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
      'X-CloudBox-Wait':'1','Retry-After':'5','X-Robots-Tag':'noindex',
      'Referrer-Policy':'no-referrer',
      'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    }});
  }
};
