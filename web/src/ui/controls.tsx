// Small controls: Toggle (1), HoldButton (2), MagneticButton (3), ProgressButton (6), Segmented (4).
import { Check } from 'lucide-react'
import { AnimatePresence, motion, useSpring } from 'motion/react'
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { useReducedMotion } from '../store'
import { GlideIndicator } from './GlideIndicator'

/** 1 — Toggle squash: the knob stretches (scaleX 1.3) toward its direction of travel, then lands round. */
export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  const rm = useReducedMotion()
  const touched = useRef(false)
  return (
    <button
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className="toggle"
      onClick={() => { touched.current = true; onChange(!checked) }}
    >
      <motion.span
        className="toggle-slide"
        initial={false}
        animate={{ x: checked ? 16 : 0 }}
        transition={rm ? { duration: 0 } : { type: 'spring', stiffness: 560, damping: 34 }}
      >
        {/* re-keyed per state so the CSS squash keyframes replay on every flip */}
        <span key={String(checked)} className={`toggle-knob ${touched.current ? 'squash' : ''}`}
          style={{ transformOrigin: checked ? 'right' : 'left' }} />
      </motion.span>
    </button>
  )
}

/** 2 — Hold to confirm: fill sweeps while pressed; releasing early drains it in 200 ms. Works with Enter/Space held. */
export function HoldButton({ onConfirm, children, label, ms = 1600 }: { onConfirm: () => void; children: ReactNode; label: string; ms?: number }) {
  const [held, setHeld] = useState(false)
  const timer = useRef(0)
  const stop = () => { clearTimeout(timer.current); setHeld(false) }
  const start = () => {
    setHeld(true)
    timer.current = window.setTimeout(() => { setHeld(false); onConfirm() }, ms)
  }
  useEffect(() => () => clearTimeout(timer.current), [])
  return (
    <button
      className="hold"
      data-held={held}
      aria-label={`${label} (press and hold)`}
      title={`${label} — press and hold`}
      style={{ '--hold-ms': `${ms}ms` } as CSSProperties}
      onPointerDown={(e) => e.button === 0 && start()}
      onPointerUp={stop}
      onPointerLeave={stop}
      onPointerCancel={stop}
      onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && !e.repeat && start()}
      onKeyUp={stop}
      onBlur={stop}
    >
      <span className="hold-fill" />
      <span className="hold-label">{children}</span>
    </button>
  )
}

const pull = (d: number, strength: number, max: number) => Math.max(-max, Math.min(max, d * strength))
const SPRING = { stiffness: 240, damping: 16, mass: 0.5 }

/** 3 — Magnetic button: ≤6px toward the cursor inside a ~60px halo; the label leans a further ≤4px (≤10px total). */
export function MagneticButton({ children, onClick, primary }: { children: ReactNode; onClick: () => void; primary?: boolean }) {
  const ref = useRef<HTMLButtonElement>(null)
  const rm = useReducedMotion()
  const x = useSpring(0, SPRING), y = useSpring(0, SPRING)
  const lx = useSpring(0, SPRING), ly = useSpring(0, SPRING)
  useEffect(() => {
    if (rm) return
    const move = (e: PointerEvent) => {
      const r = ref.current?.getBoundingClientRect()
      if (!r) return
      const dx = e.clientX - (r.left + r.width / 2 - x.get())
      const dy = e.clientY - (r.top + r.height / 2 - y.get())
      const near = Math.abs(dx) < r.width / 2 + 60 && Math.abs(dy) < r.height / 2 + 60
      x.set(near ? pull(dx, 0.12, 6) : 0); y.set(near ? pull(dy, 0.2, 6) : 0)
      lx.set(near ? pull(dx, 0.08, 4) : 0); ly.set(near ? pull(dy, 0.12, 4) : 0)
    }
    window.addEventListener('pointermove', move)
    return () => {
      window.removeEventListener('pointermove', move)
      for (const v of [x, y, lx, ly]) v.jump(0)
    }
  }, [rm, x, y, lx, ly])
  return (
    <motion.button ref={ref} className={`magnetic ${primary ? 'primary' : ''}`} style={{ x, y }} onClick={onClick}>
      <motion.span className="magnetic-label" style={{ x: lx, y: ly }}>{children}</motion.span>
    </motion.button>
  )
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
const fade = { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 } }

/** 6 — Button to progress: label fades, the button narrows into a spinner, then returns to the label with a check. */
export function ProgressButton({ onClick, children, disabled }: { onClick: () => Promise<unknown>; children: ReactNode; disabled?: boolean }) {
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'failed'>('idle')
  const rm = useReducedMotion()
  const run = async () => {
    if (state !== 'idle') return
    setState('busy')
    try {
      await Promise.all([onClick(), sleep(rm ? 0 : 550)]) // long enough to read as progress, not a flicker
      setState('done')
    } catch {
      setState('failed')
    }
    await sleep(1200)
    setState('idle')
  }
  const t = { duration: rm ? 0 : 0.12 }
  return (
    <motion.button
      className="btn primary progress-btn"
      data-state={state}
      disabled={disabled}
      onClick={run}
      initial={false}
      animate={{ width: state === 'busy' ? 30 : 'auto', borderRadius: state === 'busy' ? 15 : 6 }}
      transition={rm ? { duration: 0 } : { type: 'spring', stiffness: 380, damping: 30 }}
    >
      <AnimatePresence mode="wait" initial={false}>
        {state === 'idle' && <motion.span key="idle" {...fade} transition={t}>{children}</motion.span>}
        {state === 'busy' && <motion.span key="busy" {...fade} transition={t} className="spinner" />}
        {state === 'done' && <motion.span key="done" {...fade} transition={t} className="row-gap"><Check size={14} strokeWidth={2.25} />{children}</motion.span>}
        {state === 'failed' && <motion.span key="failed" {...fade} transition={t}>Failed</motion.span>}
      </AnimatePresence>
      <span className="sr-only" role="status">{state === 'busy' ? 'Working…' : state === 'done' ? 'Done' : ''}</span>
    </motion.button>
  )
}

/** Segmented control; its active pill is a GlideIndicator (4). */
export function Segmented<T extends string>({ value, options, onChange, label }: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
  label: string
}) {
  const ref = useRef<HTMLDivElement>(null)
  return (
    <div className="segmented" role="radiogroup" aria-label={label} ref={ref}>
      <GlideIndicator className="segmented-pill" watch={value} getTarget={() => ref.current?.querySelector('[aria-checked="true"]')} />
      {options.map((o) => (
        <button key={o.value} role="radio" aria-checked={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  )
}
