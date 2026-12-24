import { HeroGallery } from "./HeroGallery"
import { pricingMotion } from "./pricingMotion"
import { filters, searchSample, type SampleFilter } from "./sampleSearch"
import { useEffect, useState } from "react"
import {
  ArrowDown, Search, FileText, Star, X,
  Check,
  Cloud,
  FileImage,
  FolderOpen,
  HardDrive,
  Link2,
} from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { PublicPage } from "@/features/public/PublicPage"
import { EmptyState, money, quota } from "@/shared/ui"
import type { PageData, Plan } from "@/shared/types"
import "@/styles/landing.css"
import "@/styles/landing-home.css"
import {usePlanBenefits,benefitsFor,planDescription,PlanFeatureList,PlanComparison,PlanCapacityNotice} from "@/features/billing/benefits"

export function LandingPage({ data }: { data: PageData }) {
  const {plans:benefits}=usePlanBenefits()
  const [months,setMonths]=useState(1)
  useEffect(() => {
    if (data.page !== "home") return
    const section = document.getElementById("plans")
    const grid = section?.querySelector<HTMLElement>(".preview-public-plans")
    if (!section || !grid) return

    // Anchor the price cards, excluding the longer feature comparison below.
    const header = document.querySelector<HTMLElement>(".public-header")
    function alignPricing() {
      if (!section || !grid) return
      const pinned = header && ["fixed", "sticky"].includes(getComputedStyle(header).position)
      const inset = pinned && header ? header.offsetHeight : 0
      const available = document.documentElement.clientHeight - inset
      const gridTop = grid.getBoundingClientRect().top - section.getBoundingClientRect().top
      const center = (available - grid.offsetHeight) / 2
      // On stacked layouts start at the heading so the first plan stays reachable.
      const top = center >= 16 ? center : gridTop - parseFloat(getComputedStyle(section).paddingTop) + 16
      section.style.scrollMarginTop = (inset + top - gridTop) + "px"
    }
    alignPricing()
    const disposeMotion = pricingMotion(section, alignPricing)
    const observer = new ResizeObserver(alignPricing)
    observer.observe(section)
    observer.observe(grid)
    if (header) observer.observe(header)
    window.addEventListener("resize", alignPricing)
    return () => {
      disposeMotion()
      observer.disconnect()
      window.removeEventListener("resize", alignPricing)
      section.style.removeProperty("scroll-margin-top")
    }
  }, [data.page])

  useEffect(() => {
    if (data.page !== "home" || !("IntersectionObserver" in window)) return
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)")
    if (motion.matches) return
    const cards = document.querySelectorAll<HTMLElement>(
      ".landing-home #plans .preview-public-section-heading, .landing-home .preview-public-plan"
    )
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (entry.isIntersecting) entry.target.classList.add("pricing-enter")
        else entry.target.classList.remove("pricing-enter")
      }
    }, { rootMargin: "0px 0px -4% 0px" })
    cards.forEach(card => observer.observe(card))
    return () => {
      observer.disconnect()
      cards.forEach(card => card.classList.remove("pricing-enter"))
    }
  }, [data.page])

  // Preserve the existing native authentication forms and verification flows.
  if (data.page !== "home") {
    return (
      <div className="preview-legacy-public">
        <PublicPage data={data} />
      </div>
    )
  }

  const free = data.plans.find((plan) => plan.price_vnd === 0)
  const destination = data.user
    ? data.user.role === "admin" ? "/admin" : "/dashboard"
    : "/register"

  return (
    <div className="preview-public-home landing-home">
      <section className="preview-public-hero" aria-labelledby="preview-home-title">
        <div className="preview-public-hero-copy">
          <h1 id="preview-home-title">Mọi tệp của bạn<br /><span>trong tầm tay.</span></h1>
          <p>
            Gom ảnh, tài liệu và dự án vào một kho riêng. Xem trước từng tệp và chọn người cùng làm việc.
          </p>
          <div className="preview-public-hero-actions">
            <Button size="lg" asChild>
              <a href={destination}>
                {data.user ? "Mở không gian của tôi" : "Dùng thử ngay"}
              </a>
            </Button>
            <Button size="lg" variant="outline" asChild>
              <a href="#plans">Bảng giá <ArrowDown aria-hidden /></a>
            </Button>
          </div>
          {free && (
            <p className="preview-public-free-note">
              <Check aria-hidden />
              {quota(free.quota_gb)} miễn phí để bắt đầu. Nâng cấp khi bạn cần.
            </p>
          )}
        </div>

        <HeroGallery />
      </section>

      <SearchExample />
      <section className="preview-public-capabilities" aria-labelledby="preview-tools-title">
        <h2 id="preview-tools-title" className="sr-only">Một không gian, những công cụ bạn cần</h2>
        <Capability icon={FolderOpen} title="Mọi tệp, gọn một nơi">
          Tìm theo tên, lọc theo loại tệp, ngày sửa hay kích thước. Đánh dấu tệp bạn thường dùng.
        </Capability>
        <Capability icon={Link2} title="Chia sẻ theo cách của bạn">
          Gửi liên kết đến một tệp hoặc cả thư mục. Thu hồi quyền chia sẻ khi cần.
        </Capability>
        <Capability icon={HardDrive} title="Dung lượng luôn rõ ràng">
          Theo dõi mức sử dụng, chọn gói và quản lý thanh toán trong CloudBox.
        </Capability>
      </section>

      <section id="plans" tabIndex={-1} className="preview-public-pricing" aria-labelledby="preview-pricing-title">
        <div className="preview-public-section-heading">
          <div>
            <h2 id="preview-pricing-title">So sánh gói lưu trữ</h2>
            <p>Xem dung lượng, lịch sử phiên bản và quyền chia sẻ của từng gói.</p>
          </div>
          <Badge variant="outline">12 tháng, thanh toán 10 tháng</Badge>
        </div>

        <PlanCapacityNotice/>
        <div className="period-select" role="group" aria-label="Kỳ thanh toán">
          {[1,3,12].map(period=><button type="button" key={period} aria-pressed={months===period} onClick={()=>setMonths(period)}>{period} tháng</button>)}
        </div>
        <p className="period-summary" aria-live="polite">Tổng tiền cho {months} tháng{months===12?" · Tiết kiệm 2 tháng so với trả từng tháng":""}</p>
        {data.plans.length ? (
          <div className="preview-public-plans">
            {data.plans.map((plan) => (
              <PublicPlan months={months} key={plan.id} plan={plan} data={data} />
            ))}
          </div>
        ) : (
          <EmptyState
            title="Bảng giá chưa sẵn sàng"
            description="Hãy tải lại trang sau ít phút để xem các gói đang mở bán."
          >
            <Button variant="outline" onClick={() => window.location.reload()}>Tải lại bảng giá</Button>
          </EmptyState>
        )}
        <PlanComparison plans={data.plans} benefits={benefits}/>
        <p className="preview-public-pricing-note">
          Giá hiển thị theo kỳ đã chọn. Tạo tài khoản miễn phí trước khi nâng cấp gói.
        </p>
      </section>

      <section className="preview-public-next-step" aria-labelledby="preview-next-title">
        <span className="preview-public-next-icon"><Cloud aria-hidden /></span>
        <div>
          <h2 id="preview-next-title">Bắt đầu từ một không gian gọn gàng.</h2>
          <p>Một tài khoản để quản lý tệp, dung lượng và gói dịch vụ.</p>
        </div>
        <Button variant="outline" asChild>
          <a href={destination}>{data.user ? "Vào không gian của tôi" : "Tạo tài khoản"}</a>
        </Button>
      </section>
    </div>
  )
}

function SearchExample() {
  const [query, setQuery] = useState("")
  const [filter, setFilter] = useState<SampleFilter>("Tất cả")
  const { results, total, hiddenByFilter, foundSchedule } = searchSample(query, filter)
  return (
    <section className="cb-discovery" aria-labelledby="sample-title">
      <div className="cb-discovery-copy">
        <span>Thử CloudBox</span>
        <h2 id="sample-title">Nhớ tên tệp, quên thư mục?</h2>
        <p>Chọn <button type="button" aria-label="Tìm thử Đà Lạt" onClick={()=>{setQuery("Đà Lạt");setFilter("Tất cả")}}>Đà Lạt</button> rồi lọc theo PDF để tìm lịch trình chuyến đi.</p>
        <small>Bạn đang thử trên tệp mẫu. Không cần đăng nhập.</small>
      </div>
      <div className="cb-sample">
        <label className="cb-sample-search">
          <Search size={18} aria-hidden/>
          <input type="search" autoComplete="off" aria-label="Tìm trong kho mẫu" placeholder="Tìm trong kho mẫu" value={query} maxLength={80} onChange={e=>setQuery(e.target.value)}/>
        </label>
        <div className="cb-sample-filters" role="group" aria-label="Lọc tệp mẫu">
          {filters.map(f=>
            <button type="button" key={f} aria-pressed={filter===f} onClick={()=>setFilter(f)}>{f}</button>)}
        </div>
        <div className="cb-sample-results">
          <span role="status" className="sr-only">{results.length} tệp mẫu</span>
          {results.map(({name,folder,size,starred,kind})=>
            <div key={name} className="cb-sample-row">
              {kind==="PDF"?<FileText size={20} aria-hidden/>:<FileImage size={20} aria-hidden/>}
              <div><strong>{name}</strong><small>{folder}</small></div>
              {starred&&<Star size={14} fill="currentColor" aria-label="Đã đánh dấu"/>}
              <small>{size}</small>
            </div>)}
          {!results.length && <div className="cb-sample-help">
            <Search size={20} aria-hidden/>
            <strong>Chưa tìm thấy tệp phù hợp</strong>
            {hiddenByFilter
              ? <button type="button" onClick={()=>setFilter("Tất cả")}>Tìm trong tất cả loại tệp</button>
              : <span>Thử tìm “Đà Lạt” hoặc “dự án”.</span>}
          </div>}
          {foundSchedule && <div className="cb-sample-help" role="status">
            <Check size={20} aria-hidden/>
            <strong>Đã tìm thấy lịch trình</strong>
            <span>Bạn cũng có thể gõ “da lat” mà không cần dấu.</span>
          </div>}
        </div>
        <div className="cb-sample-bottom">
          <span>{results.length} / {total} tệp mẫu</span>
          <button type="button" disabled={!query&&filter==="Tất cả"} onClick={()=>{setQuery("");setFilter("Tất cả")}}><X size={14} aria-hidden/>Đặt lại</button>
        </div>
      </div>
    </section>
  )
}

function Capability({ icon: Icon, title, children }: {
  icon: typeof FolderOpen
  title: string
  children: string
}) {
  return (
    <article className="preview-public-capability">
      <Icon aria-hidden />
      <div><h3>{title}</h3><p>{children}</p></div>
    </article>
  )
}

function PublicPlan({ plan, data, months }: { plan: Plan; data: PageData; months:number }) {
  const amount=plan.period_amounts?.[String(months)] ?? (months===1 ? plan.price_vnd : null)
  const {plans:benefits}=usePlanBenefits()
  const benefit=benefitsFor(benefits,plan.code)
  const free = plan.price_vnd === 0
  const featured = plan.code === "standard"
  const active = data.user?.plan_id === plan.id
  const destination = !data.user
    ? "/register"
    : data.user.role === "admin" ? "/admin/plans" : "/dashboard#plans"

  return (
    <Card id={`plan-${plan.id}`} className="preview-public-plan plan-border" data-featured={featured || undefined}>
      <CardHeader>
        <div className="preview-public-plan-heading">
          <CardTitle>{plan.name}</CardTitle>
          <span className="flex flex-wrap gap-2">{active&&<Badge variant="outline">Đang dùng</Badge>}{featured&&<Badge>Đề xuất</Badge>}</span>
        </div>
        <CardDescription>
          {planDescription(plan.code,benefit)}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-6">
        <div className="preview-public-plan-capacity">{quota(plan.quota_gb)}</div>
        <div className="preview-public-plan-price">
          <strong>{free ? "Miễn phí" : amount==null ? "Chưa có giá" : money(amount)}</strong>
          <span>{free ? "Không giới hạn thời gian" : "cho "+months+" tháng"}</span>
        </div>
        <Separator />
        <PlanFeatureList code={plan.code} benefits={benefit}/>
      </CardContent>
      <CardFooter>
        <Button variant="plan-outline" className="w-full" asChild>
          <a href={destination}>{data.user ? "Quản lý gói" : free ? "Dùng thử ngay" : "Tạo tài khoản"}</a>
        </Button>
      </CardFooter>
    </Card>
  )
}
