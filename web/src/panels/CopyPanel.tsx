// Copy Bible Verses (formats from /api/copy, live preview, clipboard) and Visual Copy (verse → styled slide → PNG).
// Research §8: Logos "Copy Bible Verses" tool and Selection → Visual Copy (Media tool slide styles + resolution).
import type { IDockviewPanelProps } from 'dockview-react'
import { Download, Image as ImageIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { setSettings, useStore } from '../store'
import type { CopyOpts, CopyResult, PanelParams } from '../types'
import { ProgressButton, Segmented, Toggle } from '../ui/controls'
import { defaultBible } from '../workspace'
import { usePanelParams } from './hooks'

const DEFAULTS: CopyOpts = { format: 'plain', refPosition: 'after', numbers: true, quotes: false, abbr: true, layout: 'paragraph' }

export function CopyPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const bibles = useStore((s) => s.bibles).filter((b) => !b.hasTokens)
  const c = p.copy ?? { ref: 'John 3:16' }
  const bible = c.bible ?? defaultBible()
  const setC = (patch: Partial<NonNullable<PanelParams['copy']>>) => panel.updateParameters({ ...p, copy: { ...c, ...patch } })
  useEffect(() => panel.setTitle(c.image ? 'Visual Copy' : 'Copy Verses'), [panel, c.image])
  const [refText, setRefText] = useState(c.ref)
  useEffect(() => setRefText(c.ref), [c.ref])

  return (
    <div className="panel copy-panel">
      <header className="panel-header wrap">
        <Segmented label="Copy as" value={c.image ? 'image' : 'text'} onChange={(v) => setC({ image: v === 'image' })}
          options={[{ value: 'text', label: 'Text' }, { value: 'image', label: 'Image' }]} />
        <input className="input ref-input grow" value={refText} aria-label="References" placeholder="John 3:16-18; Rom 8:28, 31" spellCheck={false}
          onChange={(e) => setRefText(e.target.value)}
          onBlur={() => refText.trim() && refText !== c.ref && setC({ ref: refText.trim(), text: undefined })}
          onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
        <select className="input select" aria-label="Bible" value={bible} onChange={(e) => setC({ bible: e.target.value })}>
          {bibles.map((b) => <option key={b.id} value={b.id}>{b.id}</option>)}
        </select>
      </header>
      <div className="panel-body">
        {c.image ? <VisualCopy refs={c.ref} bible={bible} given={c.text} /> : <TextCopy refs={c.ref} bible={bible} />}
      </div>
    </div>
  )
}

function useCopy(refs: string, bible: string, o: CopyOpts) {
  const [res, setRes] = useState<CopyResult | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const ctl = new AbortController()
    const t = setTimeout(() => api.copy(refs, bible, o, ctl.signal).then((r) => { setRes(r); setError('') },
      (e) => !ctl.signal.aborted && (setRes(null), setError((e as Error).message))), 150)
    return () => { clearTimeout(t); ctl.abort() }
  }, [refs, bible, JSON.stringify(o)])
  return [res, error] as const
}

function TextCopy({ refs, bible }: { refs: string; bible: string }) {
  const o = { ...DEFAULTS, ...useStore((s) => s.settings.copyOpts) }
  const set = (patch: Partial<CopyOpts>) => setSettings({ copyOpts: { ...o, ...patch } })
  const [res, error] = useCopy(refs, bible, o)
  const copy = async () => {
    if (!res) throw new Error('nothing to copy')
    if (res.format === 'html' && typeof ClipboardItem !== 'undefined')
      await navigator.clipboard.write([new ClipboardItem({
        'text/html': new Blob([res.text], { type: 'text/html' }),
        'text/plain': new Blob([res.plain ?? res.text], { type: 'text/plain' }),
      })])
    else await navigator.clipboard.writeText(res.text)
  }
  return (
    <div className="copy-grid">
      <div className="copy-opts">
        <div className="setting"><span>Format</span>
          <Segmented label="Format" value={o.format} onChange={(format) => set({ format })}
            options={[{ value: 'plain', label: 'Plain' }, { value: 'markdown', label: 'Markdown' }, { value: 'html', label: 'HTML' }]} /></div>
        <div className="setting"><span>Reference</span>
          <Segmented label="Reference position" value={o.refPosition} onChange={(refPosition) => set({ refPosition })}
            options={[{ value: 'before', label: 'Before' }, { value: 'after', label: 'After' }]} /></div>
        <div className="setting"><span>Layout</span>
          <Segmented label="Layout" value={o.layout} onChange={(layout) => set({ layout })}
            options={[{ value: 'paragraph', label: 'Paragraph' }, { value: 'lines', label: 'Verse per line' }]} /></div>
        <div className="setting"><span>Verse numbers</span><Toggle label="Verse numbers" checked={o.numbers} onChange={(numbers) => set({ numbers })} /></div>
        <div className="setting"><span>Quotation marks</span><Toggle label="Quotation marks" checked={o.quotes} onChange={(quotes) => set({ quotes })} /></div>
        <div className="setting"><span>Bible abbreviation<small>“John 3:16 {bible}”</small></span><Toggle label="Bible abbreviation" checked={o.abbr} onChange={(abbr) => set({ abbr })} /></div>
      </div>
      <div className="copy-preview">
        <div className="menu-title">Preview</div>
        {error ? <p className="danger small pad">{error}</p> : res?.format === 'html' ? (
          // rendered in a sandbox: no scripts, no access to the app
          <iframe className="copy-html" sandbox="" title="HTML preview"
            srcDoc={`<style>body{font:15px/1.6 Georgia,serif;color:#1F1D1A;margin:12px}blockquote{margin:0;padding-left:12px;border-left:3px solid #B08D3E}cite{display:block;font-size:13px;color:#6B655A;margin:6px 0}</style>${res.text}`} />
        ) : <pre className="copy-text">{res?.text ?? ' '}</pre>}
        <div className="row-gap copy-foot">
          <span className="muted small">{res ? res.refs.join('; ') : ''}</span>
          <span className="spacer" />
          <ProgressButton disabled={!res} onClick={copy}>Copy</ProgressButton>
        </div>
      </div>
    </div>
  )
}

// ---- Visual Copy ------------------------------------------------------------------------------------------

const ASPECTS: Record<string, [number, number]> = { '16:9': [1600, 900], '1:1': [1080, 1080], '9:16': [1080, 1920] }
// SPEC "Visual design" tokens, fixed here: a slide does not change with the app theme
const PALETTE = {
  light: { bg: '#FAF8F4', surface: '#FFFFFF', soft: '#F3EAD3', text: '#1F1D1A', muted: '#6B655A', accent: '#B08D3E', accentText: '#7D6224' },
  dark: { bg: '#151412', surface: '#1D1B18', soft: '#3A3222', text: '#ECE8E0', muted: '#A39C8E', accent: '#C9A75A', accentText: '#D9BC7A' },
}
type Pal = typeof PALETTE.light
type Slide = { ctx: CanvasRenderingContext2D; w: number; h: number; text: string; label: string; c: Pal }

function wrap(ctx: CanvasRenderingContext2D, text: string, max: number): string[] {
  const lines: string[] = []
  let line = ''
  for (const word of text.split(/\s+/)) {
    const next = line ? `${line} ${word}` : word
    if (ctx.measureText(next).width > max && line) { lines.push(line); line = word } else line = next
  }
  if (line) lines.push(line)
  return lines
}
/** Largest font size (≤ max) whose wrapped lines fit the box. */
function fit(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, w: number, h: number, max: number, lh = 1.42) {
  let size = max
  for (; size > 14; size -= 2) {
    ctx.font = font(size)
    const lines = wrap(ctx, text, w)
    if (lines.length * size * lh <= h) return { size, lines, lh: size * lh }
  }
  ctx.font = font(size)
  return { size, lines: wrap(ctx, text, w), lh: size * lh }
}
const serif = (px: number, style = '') => `${style} 400 ${px}px Literata, Georgia, serif`
const ui = (px: number, weight = 600) => `${weight} ${px}px "Segoe UI Variable", "Segoe UI", system-ui, sans-serif`

const TEMPLATES: { id: string; name: string; draw: (s: Slide) => void }[] = [
  {
    id: 'paper', name: 'Paper', // left-aligned, a short gold rule, label in small caps
    draw: ({ ctx, w, h, text, label, c }) => {
      const m = Math.min(w, h) * 0.11
      ctx.fillStyle = c.bg; ctx.fillRect(0, 0, w, h)
      ctx.fillStyle = c.accent; ctx.fillRect(m, m, Math.min(w, h) * 0.08, 4)
      const t = fit(ctx, text, (px) => serif(px), w - 2 * m, h - 2 * m - 140, Math.min(w, h) * 0.085)
      ctx.fillStyle = c.text; ctx.textBaseline = 'top'
      const top = m + 60 + (h - 2 * m - 140 - t.lines.length * t.lh) / 2
      t.lines.forEach((l, i) => ctx.fillText(l, m, top + i * t.lh))
      ctx.font = ui(Math.max(18, t.size * 0.42)); ctx.fillStyle = c.accentText
      ctx.fillText(label.toUpperCase(), m, h - m - 20)
    },
  },
  {
    id: 'frame', name: 'Frame', // centred text inside a thin gold frame, a large soft quotation mark
    draw: ({ ctx, w, h, text, label, c }) => {
      const m = Math.min(w, h) * 0.06, pad = Math.min(w, h) * 0.12
      ctx.fillStyle = c.surface; ctx.fillRect(0, 0, w, h)
      ctx.strokeStyle = c.accent; ctx.lineWidth = 3; ctx.strokeRect(m, m, w - 2 * m, h - 2 * m)
      ctx.font = serif(Math.min(w, h) * 0.4); ctx.fillStyle = c.soft; ctx.textAlign = 'center'; ctx.textBaseline = 'top'
      ctx.fillText('“', w / 2, m + 4)
      const t = fit(ctx, text, (px) => serif(px), w - 2 * pad, h - 2 * pad - 120, Math.min(w, h) * 0.075)
      ctx.fillStyle = c.text
      const top = (h - t.lines.length * t.lh - 90) / 2
      t.lines.forEach((l, i) => ctx.fillText(l, w / 2, top + i * t.lh))
      ctx.font = serif(Math.max(20, t.size * 0.5), 'italic'); ctx.fillStyle = c.accentText
      ctx.fillText(label, w / 2, top + t.lines.length * t.lh + 40)
      ctx.textAlign = 'left'
    },
  },
  {
    id: 'band', name: 'Band', // bold text over the page colour, the reference on an accent band at the foot
    draw: ({ ctx, w, h, text, label, c }) => {
      const m = Math.min(w, h) * 0.09, band = Math.max(90, h * 0.12)
      ctx.fillStyle = c.bg; ctx.fillRect(0, 0, w, h)
      ctx.fillStyle = c.accent; ctx.fillRect(0, h - band, w, band)
      const t = fit(ctx, text, (px) => `600 ${px}px Literata, Georgia, serif`, w - 2 * m, h - band - 2 * m, Math.min(w, h) * 0.09, 1.3)
      ctx.fillStyle = c.text; ctx.textBaseline = 'top'
      const top = (h - band - t.lines.length * t.lh) / 2
      t.lines.forEach((l, i) => ctx.fillText(l, m, top + i * t.lh))
      ctx.font = ui(Math.max(20, band * 0.3)); ctx.fillStyle = c === PALETTE.dark ? '#1F1A0E' : '#FFFFFF'; ctx.textBaseline = 'middle'
      ctx.fillText(label, m, h - band / 2)
    },
  },
  {
    id: 'quiet', name: 'Quiet', // small italic text with a lot of air, the reference in the muted colour
    draw: ({ ctx, w, h, text, label, c }) => {
      const m = Math.min(w, h) * 0.2
      ctx.fillStyle = c.bg; ctx.fillRect(0, 0, w, h)
      const t = fit(ctx, text, (px) => serif(px, 'italic'), w - 2 * m, h - 2 * m - 80, Math.min(w, h) * 0.055, 1.55)
      ctx.fillStyle = c.text; ctx.textAlign = 'center'; ctx.textBaseline = 'top'
      const top = (h - t.lines.length * t.lh - 70) / 2
      t.lines.forEach((l, i) => ctx.fillText(l, w / 2, top + i * t.lh))
      ctx.fillStyle = c.accent; ctx.fillRect(w / 2 - 20, top + t.lines.length * t.lh + 26, 40, 2)
      ctx.font = ui(Math.max(16, t.size * 0.45), 500); ctx.fillStyle = c.muted
      ctx.fillText(label, w / 2, top + t.lines.length * t.lh + 46)
      ctx.textAlign = 'left'
    },
  },
]

function VisualCopy({ refs, bible, given }: { refs: string; bible: string; given?: string }) {
  const vc = useStore((s) => s.settings.visualCopy) ?? {}
  const template = TEMPLATES.find((t) => t.id === vc.template) ?? TEMPLATES[0]
  const dark = !!vc.dark
  const aspect = vc.aspect && ASPECTS[vc.aspect] ? vc.aspect : '16:9'
  const set = (patch: Partial<typeof vc>) => setSettings({ visualCopy: { ...vc, ...patch } })
  // the verse text without numbers or labels; a partial selection uses its own words
  const [res, error] = useCopy(refs, bible, { ...DEFAULTS, format: 'plain', numbers: false, quotes: false, abbr: false, refPosition: 'after', layout: 'paragraph' })
  const text = given ?? (res ? res.refs.reduce((t, r) => t.split(` (${r})`).join(''), res.text).replace(/\s+/g, ' ').trim() : '')
  const label = `${res?.refs.join('; ') ?? refs} · ${bible}`
  const canvas = useRef<HTMLCanvasElement>(null)
  const [fonts, setFonts] = useState(false)
  useEffect(() => {
    Promise.all(['400 40px Literata', 'italic 400 40px Literata', '600 40px Literata'].map((f) => document.fonts.load(f)))
      .finally(() => setFonts(true))
  }, [])
  useEffect(() => {
    const el = canvas.current
    if (!el || !text) return
    const [w, h] = ASPECTS[aspect]
    el.width = w; el.height = h
    const ctx = el.getContext('2d')!
    template.draw({ ctx, w, h, text, label, c: dark ? PALETTE.dark : PALETTE.light })
  }, [text, label, template, dark, aspect, fonts])

  const blob = () => new Promise<Blob>((ok, fail) => canvas.current!.toBlob((b) => (b ? ok(b) : fail(new Error('render failed'))), 'image/png'))
  const download = async () => {
    const url = URL.createObjectURL(await blob())
    const a = Object.assign(document.createElement('a'), { href: url, download: `${label.replace(/[–—]/g, '-').replace(/[:;]/g, '_').replace(/[^\w., -]+/g, '').replace(/\s+/g, ' ').trim()}.png` })
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const canCopyImage = typeof ClipboardItem !== 'undefined' && !!navigator.clipboard?.write
  return (
    <div className="copy-grid visual">
      <div className="copy-opts">
        <div className="menu-title">Style</div>
        <div className="tpl-row" role="radiogroup" aria-label="Slide style">
          {TEMPLATES.map((t) => (
            <button key={t.id} role="radio" aria-checked={t.id === template.id} className="tpl-chip" onClick={() => set({ template: t.id })}>
              <TemplateThumb id={t.id} dark={dark} />{t.name}
            </button>
          ))}
        </div>
        <div className="setting"><span>Dark slide</span><Toggle label="Dark slide" checked={dark} onChange={(d) => set({ dark: d })} /></div>
        <div className="setting"><span>Shape</span>
          <Segmented label="Aspect ratio" value={aspect} onChange={(a) => set({ aspect: a })}
            options={[{ value: '16:9', label: '16:9' }, { value: '1:1', label: '1:1' }, { value: '9:16', label: '9:16' }]} /></div>
        {given && <p className="muted small">Using your selected words. Edit the reference to use whole verses.</p>}
      </div>
      <div className="copy-preview">
        {error && !given ? <p className="danger small pad">{error}</p> : (
          <div className="slide-wrap" data-aspect={aspect}><canvas ref={canvas} className="slide" aria-label={`Slide: ${label}`} /></div>
        )}
        <div className="row-gap copy-foot">
          <span className="muted small">{ASPECTS[aspect].join(' × ')} PNG</span>
          <span className="spacer" />
          <button className="btn" disabled={!text} onClick={download}><Download size={14} strokeWidth={1.75} />Save PNG</button>
          <span title={canCopyImage ? undefined : 'This browser cannot put images on the clipboard'}>
            <ProgressButton disabled={!text || !canCopyImage} onClick={() => navigator.clipboard.write([new ClipboardItem({ 'image/png': blob() })])}>
              <ImageIcon size={14} strokeWidth={1.75} />Copy image
            </ProgressButton>
          </span>
        </div>
      </div>
    </div>
  )
}

/** Tiny CSS sketch of each style for the picker. */
const TemplateThumb = ({ id, dark }: { id: string; dark: boolean }) => <span className={`tpl-thumb ${id}`} data-dark={dark} aria-hidden><i /><i /><i /></span>
