// Micro-interaction 4 — tab pill glide: one shared indicator whose leading edge moves first
// and whose trailing edge catches up (two springs of different stiffness).
import { animate, motion, useMotionValue, useTransform } from 'motion/react'
import { useCallback, useEffect, useLayoutEffect, useRef } from 'react'
import { useReducedMotion } from '../store'

const LEAD = { type: 'spring', stiffness: 620, damping: 38 } as const
const TRAIL = { type: 'spring', stiffness: 260, damping: 30 } as const

type Props = {
  /** element to sit on; measured relative to the indicator's offsetParent */
  getTarget: () => Element | null | undefined
  /** change this value to re-measure and glide (e.g. the active id) */
  watch: unknown
  axis?: 'x' | 'y'
  className?: string
}

export function GlideIndicator({ getTarget, watch, axis = 'x', className }: Props) {
  const ref = useRef<HTMLSpanElement>(null)
  const rm = useReducedMotion()
  const a = useMotionValue(0)
  const b = useMotionValue(0)
  const opacity = useMotionValue(0)
  const size = useTransform(() => Math.max(0, b.get() - a.get()))
  const placed = useRef(false)
  const goal = useRef([0, 0])
  const ro = useRef<ResizeObserver | null>(null)
  const seen = useRef<Element | null>(null)
  const target = useRef(getTarget)
  target.current = getTarget

  const move = useCallback((jump: boolean) => {
    const host = ref.current?.offsetParent
    const t = target.current() ?? null
    if (t !== seen.current) { // also track the target's own size (e.g. a tab whose title changes)
      if (seen.current) ro.current?.unobserve(seen.current)
      if (t) ro.current?.observe(t)
      seen.current = t
    }
    if (!host || !t) {
      opacity.set(0)
      placed.current = false
      return
    }
    const h = host.getBoundingClientRect(), r = t.getBoundingClientRect()
    // clamp to the host so a target scrolled out of a clipped strip does not draw outside it
    const max = axis === 'x' ? h.width : h.height
    const na = Math.min(max, Math.max(0, axis === 'x' ? r.left - h.left : r.top - h.top))
    const nb = Math.min(max, Math.max(0, axis === 'x' ? r.right - h.left : r.bottom - h.top))
    // resize callbacks only matter when the geometry really changed; otherwise let the glide finish
    if (jump && placed.current && Math.abs(na - goal.current[0]) < 0.5 && Math.abs(nb - goal.current[1]) < 0.5) return
    goal.current = [na, nb]
    opacity.set(1)
    if (jump || rm || !placed.current) {
      a.stop(); b.stop()
      a.set(na); b.set(nb)
    } else {
      const forward = na > a.get()
      animate(forward ? b : a, forward ? nb : na, LEAD)
      animate(forward ? a : b, forward ? na : nb, TRAIL)
    }
    placed.current = true
  }, [axis, rm, a, b, opacity])

  useLayoutEffect(() => move(false), [watch, move])
  useEffect(() => {
    const host = ref.current?.offsetParent
    if (!host) return
    const o = (ro.current = new ResizeObserver(() => move(true)))
    o.observe(host)
    if (seen.current) o.observe(seen.current)
    return () => o.disconnect()
  }, [move])

  return (
    <motion.span
      ref={ref}
      aria-hidden
      className={className}
      style={axis === 'x' ? { left: a, width: size, opacity } : { top: a, height: size, opacity }}
    />
  )
}
