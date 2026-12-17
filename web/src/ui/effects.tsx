// Skeleton handoff (5), ExpandingSearch (8), useVelocityTilt (9), LiquidHeart (10).
import { Search } from 'lucide-react'
import {
  AnimatePresence, motion, useMotionValue, useSpring, useTransform, useVelocity, type MotionValue,
} from 'motion/react'
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useReducedMotion } from '../store'

export function SkeletonLines({ widths }: { widths: number[] }) {
  return (
    <div className="skeleton" aria-hidden>
      {widths.map((w, i) => <span key={i} className="skeleton-line" style={{ width: `${w}%` }} />)}
    </div>
  )
}

/** Skeleton only appears if loading outlasts 150 ms, then stays ≥300 ms so it never flashes. */
function useSkeleton(loading: boolean) {
  const [show, setShow] = useState(false)
  const since = useRef(0)
  useEffect(() => {
    const t = loading
      ? setTimeout(() => { since.current = Date.now(); setShow(true) }, 150)
      : setTimeout(() => setShow(false), since.current ? Math.max(0, 300 - (Date.now() - since.current)) : 0)
    if (!loading) since.current = 0
    return () => clearTimeout(t)
  }, [loading])
  return show
}

/**
 * 5 — Skeleton handoff. Children (possibly stale) stay up for short loads; for long ones the skeleton
 * shimmers in the same slot and the new content is masked in through it while the skeleton fades.
 */
export function Handoff({ loading, skeleton, children }: { loading: boolean; skeleton: ReactNode; children: ReactNode }) {
  const show = useSkeleton(loading)
  const rm = useReducedMotion()
  const [reveal, setReveal] = useState(false)
  const was = useRef(false)
  useLayoutEffect(() => {
    const prev = was.current
    was.current = show
    if (!prev || show) return
    setReveal(true)
    const t = setTimeout(() => setReveal(false), 500)
    return () => clearTimeout(t)
  }, [show])
  return (
    <div className="handoff" aria-busy={loading}>
      <div className={reveal && !rm ? 'handoff-reveal' : undefined} style={show ? { visibility: 'hidden' } : undefined}>
        {children}
      </div>
      <AnimatePresence>
        {show && (
          <motion.div className="handoff-skeleton" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            transition={{ duration: rm ? 0 : 0.3 }}>
            {skeleton}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

/** 8 — Search expand: the round icon button unrolls into a field (width + radius morph); the icon keeps the left edge. */
export function ExpandingSearch({ open, onOpen, width, label, children }: {
  open: boolean
  onOpen: () => void
  width: number
  label: string
  children: ReactNode
}) {
  const rm = useReducedMotion()
  return (
    <motion.div
      className="xsearch"
      data-open={open}
      initial={false}
      animate={{ width: open ? width : 32, borderRadius: open ? 8 : 16 }}
      transition={rm ? { duration: 0 } : { type: 'spring', stiffness: 420, damping: 36 }}
    >
      <button className="xsearch-icon" aria-label={label} title={label} tabIndex={open ? -1 : 0} onClick={onOpen}>
        <Search size={16} strokeWidth={1.75} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div className="xsearch-field" initial={{ opacity: 0 }} exit={{ opacity: 0, transition: { duration: rm ? 0 : 0.06 } }}
            animate={{ opacity: 1, transition: { duration: rm ? 0 : 0.14, delay: rm ? 0 : 0.06 } }}>
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}

/** 9 — Velocity tilt: rotation follows horizontal drag velocity, clamped to ±8°, springing back to 0. */
export function useVelocityTilt(x: MotionValue<number>): MotionValue<number> {
  const rm = useReducedMotion()
  const flat = useMotionValue(0)
  const tilt = useSpring(useTransform(useVelocity(x), [-1400, 1400], [-8, 8], { clamp: true }), { stiffness: 280, damping: 18 })
  return rm ? flat : tilt
}

const HEART = 'M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z'
// a wavy-topped slab, two wavelengths wider than the icon so it can slosh sideways while rising
const WAVE = 'M-24 1q3-2.6 6 0t6 0t6 0t6 0t6 0t6 0t6 0t6 0t6 0t6 0V27H-24Z'

/** 10 — Liquid heart: the fill rises like liquid with a slosh wave, overshoots a touch, and settles (~600 ms). */
export function LiquidHeart({ on, size = 16 }: { on: boolean; size?: number }) {
  const rm = useReducedMotion()
  const id = useId()
  return (
    <svg className="heart" data-on={on} viewBox="0 0 24 24" width={size} height={size} aria-hidden>
      <defs><clipPath id={id}><path d={HEART} /></clipPath></defs>
      <g clipPath={`url(#${id})`}>
        <motion.g
          initial={false}
          animate={{ y: on ? (rm ? 0 : [24, -1.5, 0.8, 0]) : 24 }}
          transition={rm ? { duration: 0 } : on ? { duration: 0.6, times: [0, 0.6, 0.82, 1], ease: 'easeOut' } : { duration: 0.18 }}
        >
          <motion.path d={WAVE} fill="var(--accent)" initial={false}
            animate={{ x: on && !rm ? [0, 12, 0] : 0 }} transition={{ duration: rm ? 0 : 0.6, ease: 'easeInOut' }} />
        </motion.g>
      </g>
      <path d={HEART} fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinejoin="round" />
    </svg>
  )
}
