export function pricingMotion(section: HTMLElement, align: () => void) {
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)")
  let frame = 0
  const stop = () => {
    cancelAnimationFrame(frame)
    frame = 0
  }
  function activate(event: MouseEvent) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
        event.altKey || event.shiftKey || !(event.target instanceof Element)) return
    const link = event.target.closest<HTMLAnchorElement>('a[href="#plans"], a[href="/#plans"]')
    if (!link || link.target || link.hasAttribute("download") || reduced.matches) return
    const url = new URL(link.href)
    if (url.pathname !== location.pathname || url.search !== location.search) return
    event.preventDefault()
    if (frame) return
    align()
    const start = window.scrollY
    const margin = parseFloat(getComputedStyle(section).scrollMarginTop) || 0
    const target = start + section.getBoundingClientRect().top - margin
    const limit = document.documentElement.scrollHeight - document.documentElement.clientHeight
    const delta = Math.max(0, Math.min(target, limit)) - start
    if (location.hash !== "#plans") history.pushState(history.state, "", "#plans")
    const finish = () => {
      frame = 0
      section.focus({preventScroll: true})
    }
    if (Math.abs(delta) < 2) return finish()
    const duration = Math.min(1450, 320 + 20 * Math.sqrt(Math.abs(delta)))
    let began: number | undefined
    function step(now: number) {
      began ??= now
      const t = Math.min(1, (now - began) / duration)
      // Quintic easing keeps velocity and acceleration at zero at both ends.
      const progress = t ** 3 * (10 + t * (-15 + 6 * t))
      window.scrollTo({top: start + delta * progress, behavior: "instant"})
      if (t < 1) frame = requestAnimationFrame(step)
      else finish()
    }
    frame = requestAnimationFrame(step)
  }
  const interrupts = ["wheel", "touchstart", "pointerdown", "keydown", "popstate", "resize"] as const
  document.addEventListener("click", activate)
  interrupts.forEach(type => window.addEventListener(type, stop, {passive:true}))
  reduced.addEventListener("change", stop)
  return () => {
    stop()
    document.removeEventListener("click", activate)
    interrupts.forEach(type => window.removeEventListener(type, stop))
    reduced.removeEventListener("change", stop)
  }
}
