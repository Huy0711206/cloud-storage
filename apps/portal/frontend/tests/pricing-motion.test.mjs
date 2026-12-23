import {test} from "node:test"
import assert from "node:assert/strict"
import {pricingMotion} from "../src/features/public/pricingMotion.ts"

test("Pricing scroll, centering, interruption and accessibility", () => {
  let next, focused = false, writes = 0
  const motion = Object.assign(new EventTarget(), {matches:false})
  const positions = []
  class Link {
    closest(){return this}
    href = "https://example.org/#plans"
    hasAttribute(){return false}
  }
  Object.assign(globalThis,{
    Element:Link, location:new URL("https://example.org/"),
    history:{pushState(){writes++; location.hash="#plans"}},
    window:Object.assign(new EventTarget(),{scrollY:0,matchMedia:()=>motion,
      scrollTo({top}){positions.push(top);window.scrollY=top}}),
    document:Object.assign(new EventTarget(),{documentElement:{scrollHeight:5000,clientHeight:800}}),
    getComputedStyle:()=>({scrollMarginTop:"100px"}),
    requestAnimationFrame(fn){next=fn;return 1},cancelAnimationFrame(){next=null}
  })
  const dispose=pricingMotion({getBoundingClientRect:()=>({top:2100-window.scrollY}),focus(){focused=true}},()=>{})
  function click(ctrlKey=false){
    const e=Object.assign(new Event("click",{cancelable:true}),{button:0,ctrlKey})
    Object.defineProperty(e,"target",{value:new Link()})
    document.dispatchEvent(e)
    return e.defaultPrevented
  }
  assert.equal(click(true),false)
  assert.equal(click(),true)
  for(let ms=0;next&&ms<1700;ms+=16){const f=next;next=null;f(ms)}
  assert.equal(focused,true)
  assert.equal(positions.at(-1),2000)
  assert.ok(positions.every((p,i)=>!i||p>=positions[i-1]))
  assert.ok(positions[1]<1 && 2000-positions.at(-2)<1)
  window.scrollY=0
  click()
  window.dispatchEvent(new Event("wheel"))
  assert.equal(next,null)
  assert.equal(writes,1)
  motion.matches=true
  assert.equal(click(),false)
  dispose()
  motion.matches=false
  assert.equal(click(),false)
})
