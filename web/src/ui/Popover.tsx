// Micro-interaction 7 — origin-aware menu: the panel scales 0.96→1 out of its trigger, not its own centre.
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { useReducedMotion } from '../store'

type Props = {
  open: boolean
  anchor: HTMLElement | null
  onClose?: () => void
  side?: 'bottom' | 'top' | 'right'
  align?: 'start' | 'center' | 'end'
  /** tooltip-style: no pointer events, no outside-click handling */
  hover?: boolean
  className?: string
  children: ReactNode
}

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), Math.max(lo, hi))

export function Popover(p: Props) {
  return createPortal(
    <AnimatePresence>{p.open && p.anchor && <Panel key="popover" {...p} anchor={p.anchor} />}</AnimatePresence>,
    document.body,
  )
}

function Panel({ anchor, onClose, side = 'bottom', align = 'start', hover, className, children }: Props & { anchor: HTMLElement }) {
  const ref = useRef<HTMLDivElement>(null)
  const rm = useReducedMotion()
  const [pos, setPos] = useState<{ left: number; top: number; origin: string } | null>(null)

  useLayoutEffect(() => {
    const el = ref.current!
    const place = () => {
      const a = anchor.getBoundingClientRect()
      const w = el.offsetWidth, h = el.offsetHeight, gap = 6, m = 8
      let s = side
      if (s === 'bottom' && a.bottom + gap + h > innerHeight - m && a.top - gap - h > m) s = 'top'
      else if (s === 'top' && a.top - gap - h < m) s = 'bottom'
      else if (s === 'right' && a.right + gap + w > innerWidth - m) s = 'bottom'
      const along = (start: number, size: number, len: number) =>
        align === 'start' ? start : align === 'end' ? start + size - len : start + size / 2 - len / 2
      const left = clamp(s === 'right' ? a.right + gap : along(a.left, a.width, w), m, innerWidth - w - m)
      const top = clamp(s === 'bottom' ? a.bottom + gap : s === 'top' ? a.top - gap - h : along(a.top, a.height, h), m, innerHeight - h - m)
      // transform-origin = the trigger's centre, expressed in the panel's own box
      const origin = `${clamp(a.left + a.width / 2 - left, 0, w)}px ${clamp(a.top + a.height / 2 - top, 0, h)}px`
      setPos({ left, top, origin })
    }
    place()
    const ro = new ResizeObserver(place)
    ro.observe(el)
    return () => ro.disconnect()
  }, [anchor, side, align])

  useEffect(() => {
    if (hover || !onClose) return
    const down = (e: PointerEvent) => {
      const t = e.target as Node
      if (!ref.current?.contains(t) && !anchor.contains(t)) onClose()
    }
    const key = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('pointerdown', down, true)
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('pointerdown', down, true)
      document.removeEventListener('keydown', key)
    }
  }, [anchor, hover, onClose])

  return (
    <motion.div
      ref={ref}
      role={hover ? 'tooltip' : 'dialog'}
      className={`popover ${className ?? ''}`}
      style={{
        left: pos?.left ?? 0,
        top: pos?.top ?? 0,
        transformOrigin: pos?.origin,
        visibility: pos ? 'visible' : 'hidden',
        pointerEvents: hover ? 'none' : undefined,
      }}
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.97, transition: { duration: rm ? 0 : 0.1 } }}
      transition={{ duration: rm ? 0 : 0.16, ease: [0.2, 0.8, 0.2, 1] }}
    >
      {children}
    </motion.div>
  )
}
