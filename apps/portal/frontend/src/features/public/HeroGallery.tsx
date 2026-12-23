import { useEffect, useRef, useState } from "react"
import { Cloud, Folder, Star, Users, Trash2, Search, FileText, FileImage, Share2, Pause, Play, RotateCcw, MousePointer2 } from "lucide-react"
import { searchSample } from "./sampleSearch"
import "@/styles/hero-gallery.css"

const word = "Đà Lạt"
const cycle = 12000

export function HeroGallery() {
  const stage = useRef<HTMLDivElement>(null)
  const [paused, pause] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches)
  const [visible, show] = useState(false)
  const [run, restart] = useState(0)
  useEffect(() => {
    const node = stage.current!
    const observer = new IntersectionObserver(([entry]) => show(entry.isIntersecting))
    observer.observe(node)
    const media = matchMedia("(prefers-reduced-motion: reduce)")
    const change = () => pause(media.matches)
    media.addEventListener("change", change)
    return () => { observer.disconnect(); media.removeEventListener("change", change) }
  }, [])
  const playing = visible && !paused
  return <div className="hg" ref={stage} data-running={playing}>
    <div className="hg-stage" key={run}>
      <Drive playing={playing} />
    </div>
    <div className="hg-tools" role="group" aria-label="Điều khiển minh họa">
        <button aria-label={paused ? "Tiếp tục" : "Tạm dừng"} onClick={() => pause(!paused)}>
          {paused ? <Play/> : <Pause/>}
        </button>
        <button aria-label="Phát lại" onClick={() => { restart(n => n + 1); pause(false) }}><RotateCcw/></button>
    </div>
  </div>
}

function Drive({playing}:{playing:boolean}) {
  const [time, setTime] = useState(0)
  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    const timer = window.setInterval(() => {
      const now = performance.now()
      const delta = Math.min(now-last,200)
      last = now
      setTime(t => (t + delta) % cycle)
    }, 80)
    return () => clearInterval(timer)
  }, [playing])
  const active = time >= 2300 && time < 10900
  const query = active ? word.slice(0, Math.max(0,Math.floor((time-2850)/270))) : ""
  const files = searchSample(query,"Tất cả").results
  const found = query === word
  const opened = time >= 6600 && active
  const cursor = time < 1300 ? "start" : time < 5350 ? "search" : "result"
  return <div className="hg-drive" role="img" aria-label="Minh họa tìm Đà Lạt trong kho mẫu và xem trước ảnh">
    <div className="hg-rail">
      <span><Cloud/>Trang chủ</span>
      <span><Folder/>Thư mục</span>
      <span><Users/>Chia sẻ</span>
      <span><Star/>Gắn sao</span>
      <span><Trash2/>Thùng rác</span>
    </div>
    <div className="hg-bar"><strong>Kho lưu trữ</strong>
      <div data-active={active}><Search/>{active ? query : "Tìm kiếm tệp…"}{active && !opened && <i/>}</div>
    </div>
    <div className="hg-files">
      <small>{found ? "2 kết quả" : query ? "Kết quả" : "Gần đây"}</small>
      {files.map((file,i)=><div key={file.name} data-selected={i===0 && (opened || !active)}>
        {file.name==="Đà Lạt.jpg" ? <i/> : file.kind==="PDF" ? <FileText color="#c36a54"/> : <FileImage color="#7366aa"/>}
        <span>{file.name}</span>
      </div>)}
    </div>
    <div className="hg-preview" key={opened ? "open" : "default"}>
      {active && !opened ? <div className="hg-match"><Search/>{found ? "2 tệp" : "Tìm kiếm"}</div> :
        <><div className="hg-picture"/><strong>Đà Lạt.jpg <Share2/></strong><small>4,8 MB</small></>}
    </div>
    <MousePointer2 className="hg-pointer" data-place={cursor} data-hide={time<750 || time>7450}
      data-click={(time>=2200 && time<2450)||(time>=6500 && time<6750)} />
  </div>
}
