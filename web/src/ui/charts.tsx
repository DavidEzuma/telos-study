// Small hand-written SVG charts. One accent hue for data, neutrals for everything else; text wears text
// tokens. Thin marks with 4px rounded data ends and 2px gaps; every mark has a hover tooltip.
import { useLayoutEffect, useRef, useState } from 'react'
import type { Book } from '../types'
import { Popover } from './Popover'

function useWidth<T extends Element>() {
  const ref = useRef<T>(null)
  const [w, setW] = useState(0)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(() => setW(el.clientWidth))
    ro.observe(el)
    setW(el.clientWidth)
    return () => ro.disconnect()
  }, [])
  return [ref, w] as const
}

/** Horizontal bar, data end (right) rounded. */
const hbar = (x: number, y: number, w: number, h: number, r = 4) => {
  r = Math.min(r, h / 2, w)
  return `M${x},${y}h${w - r}a${r},${r} 0 0 1 ${r},${r}v${h - 2 * r}a${r},${r} 0 0 1 ${-r},${r}h${-(w - r)}z`
}
/** Vertical bar standing on `base`, data end (top) rounded. */
const vbar = (x: number, base: number, w: number, h: number, r = 4) => {
  r = Math.min(r, w / 2, h)
  return `M${x},${base}v${-(h - r)}a${r},${r} 0 0 1 ${r},${-r}h${w - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${h - r}z`
}
const clip = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + '…' : s)

type Tip = { el: Element; text: string } | null
function ChartTip({ tip }: { tip: Tip }) {
  return (
    <Popover open={!!tip} anchor={(tip?.el as HTMLElement) ?? null} side="top" align="center" hover>
      {tip && <div className="chart-tip">{tip.text}</div>}
    </Popover>
  )
}

/** Subtle progress ring (reading plans): neutral track, accent arc with a round end, the percent in the middle. */
export function Ring({ percent, size = 36, label }: { percent: number; size?: number; label?: string }) {
  const r = size / 2 - 3, c = 2 * Math.PI * r
  const p = Math.max(0, Math.min(100, percent))
  return (
    <svg className="ring" width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={label ?? `${p}% done`}>
      <circle cx={size / 2} cy={size / 2} r={r} className="ring-track" />
      {p > 0 && (
        <circle cx={size / 2} cy={size / 2} r={r} className="ring-arc" strokeDasharray={`${(c * p) / 100} ${c}`}
          transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      )}
      {size >= 32 && <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" className="ring-text">{p}</text>}
    </svg>
  )
}

/** Ranked magnitudes, one row each: label · bar · count. `muted` rows (e.g. "other") are drawn neutral. */
export function BarList({ rows, total, label }: { rows: { label: string; value: number; muted?: boolean }[]; total: number; label: string }) {
  const [box, W] = useWidth<HTMLDivElement>()
  const [tip, setTip] = useState<Tip>(null)
  const [hot, setHot] = useState(-1)
  const rowH = 26, barH = 12
  const labelW = Math.min(180, Math.max(96, W * 0.38))
  const plotW = Math.max(0, W - labelW - 44)
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <div ref={box} className="chart">
      {W > 0 && (
        <svg width={W} height={rows.length * rowH} role="img" aria-label={label}>
          {rows.map((r, i) => {
            const y = i * rowH, w = Math.max(2, (r.value / max) * plotW)
            return (
              <g key={r.label} data-hot={hot === i}
                onPointerEnter={(e) => { setHot(i); setTip({ el: e.currentTarget, text: `${r.label} — ${r.value} (${Math.round((100 * r.value) / total)}%)` }) }}
                onPointerLeave={() => { setHot(-1); setTip(null) }}>
                <rect className="chart-hit" x={0} y={y} width={W} height={rowH} rx={4} />
                <text className="chart-label" x={labelW - 10} y={y + rowH / 2} textAnchor="end" dominantBaseline="central">{clip(r.label, 26)}</text>
                <path className={r.muted ? 'chart-bar muted' : 'chart-bar'} d={hbar(labelW, y + (rowH - barH) / 2, w, barH)} />
                <text className="chart-value" x={labelW + w + 6} y={y + rowH / 2} dominantBaseline="central">{r.value}</text>
              </g>
            )
          })}
        </svg>
      )}
      <ChartTip tip={tip} />
    </div>
  )
}

/** Counts across the 66 books in canon order; empty books keep a baseline tick so the shape of the canon shows. */
export function CanonBars({ counts, books, onPick }: { counts: Map<number, number>; books: Book[]; onPick?: (book: number) => void }) {
  const [box, W] = useWidth<HTMLDivElement>()
  const [tip, setTip] = useState<Tip>(null)
  const [hot, setHot] = useState(0)
  const H = 112, base = H - 18, slot = W / 66, bw = Math.max(1, slot - 2)
  const max = Math.max(1, ...counts.values())
  return (
    <div ref={box} className="chart">
      {W > 0 && (
        <svg width={W} height={H} role="img" aria-label="Occurrences by book, canon order">
          <line className="chart-axis" x1={0} x2={W} y1={base + 0.5} y2={base + 0.5} />
          <line className="chart-divider" x1={39 * slot - 1} x2={39 * slot - 1} y1={4} y2={base} />
          <text className="chart-label small" x={(39 * slot) / 2} y={H - 4} textAnchor="middle">Old Testament</text>
          <text className="chart-label small" x={39 * slot + (27 * slot) / 2} y={H - 4} textAnchor="middle">New Testament</text>
          <text className="chart-label small" x={2} y={10}>{max}</text>
          {Array.from({ length: 66 }, (_, i) => {
            const n = counts.get(i + 1) ?? 0, x = i * slot + 1
            const h = n ? Math.max(3, (n / max) * (base - 16)) : 0
            const name = books[i]?.name ?? `Book ${i + 1}`
            return (
              <g key={i} data-hot={hot === i + 1} style={{ cursor: n && onPick ? 'pointer' : undefined }}
                onPointerEnter={(e) => { setHot(i + 1); setTip({ el: e.currentTarget, text: `${name} — ${n}` }) }}
                onPointerLeave={() => { setHot(0); setTip(null) }}
                onClick={() => n && onPick?.(i + 1)}>
                <rect className="chart-hit" x={i * slot} y={0} width={slot} height={base} />
                {n ? <path className="chart-bar" d={vbar(x, base, bw, h)} /> : <rect className="chart-zero" x={x} y={base - 1} width={bw} height={1} />}
              </g>
            )
          })}
        </svg>
      )}
      <ChartTip tip={tip} />
    </div>
  )
}
