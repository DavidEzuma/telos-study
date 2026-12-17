// Text Comparison (Logos "Text Comparison", research §8): the passage in several Bibles, each diffed word by word
// against a base text, with a difference % per verse and on average. Follows link set A.
import type { IDockviewPanelProps } from 'dockview-react'
import { Plus, X } from 'lucide-react'
import { Fragment, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { fmtRef, refKey, useStore } from '../store'
import type { CompareText, Comparison, PanelParams } from '../types'
import { Handoff, SkeletonLines } from '../ui/effects'
import { Popover } from '../ui/Popover'
import { effectiveRef, getDock, openBible, setLocation } from '../workspace'
import { usePanelParams } from './hooks'

const IGNORES = [{ id: 'case', label: 'Case' }, { id: 'punct', label: 'Punctuation' }, { id: 'marks', label: 'Marks' }]

export function ComparePanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const bibles = useStore((s) => s.bibles)
  const books = useStore((s) => s.books)
  const ref = effectiveRef(p)
  const plain = bibles.filter((b) => !b.hasTokens).map((b) => b.id)
  const cmp = p.cmp ?? { bibles: plain.slice(0, 3), ignore: [] }
  const setCmp = (next: Partial<typeof cmp>) => panel.updateParameters({ ...p, cmp: { ...cmp, ...next } })
  const base = cmp.base && cmp.bibles.includes(cmp.base) ? cmp.base : cmp.bibles[0]

  const [data, setData] = useState<Comparison | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const key = books.length ? refKey(ref) : ''
  useEffect(() => {
    if (!key || !cmp.bibles.length) return setData(null)
    const ctl = new AbortController()
    setLoading(true)
    setError('')
    api.compare(key, cmp.bibles, base, cmp.ignore, ctl.signal)
      .then(setData, (e) => { if (!ctl.signal.aborted) { setData(null); setError((e as Error).message) } })
      .finally(() => !ctl.signal.aborted && setLoading(false))
    return () => ctl.abort()
  }, [key, cmp.bibles.join(), base, cmp.ignore.join()])
  useEffect(() => panel.setTitle(`Compare · ${fmtRef(ref, books)}`), [panel, key])

  const [text, setText] = useState<string | null>(null) // reference box while editing
  const [bad, setBad] = useState(false)
  const go = async () => {
    const r = text?.trim() ? await api.parse(text) : null
    if (r && !r.ok) return setBad(true)
    setText(null)
    const self = getDock()?.getPanel(panel.id)
    if (r?.ok && self) setLocation(self, { ref: r.ref }) // leads its set like a Bible would
  }
  const [adding, setAdding] = useState(false)
  const addBtn = useRef<HTMLButtonElement>(null)
  const avail = bibles.filter((b) => !cmp.bibles.includes(b.id))

  return (
    <div className="panel compare">
      <header className="panel-header wrap">
        <input className="input ref-input" data-bad={bad} aria-label="Reference" value={text ?? fmtRef(ref, books)} spellCheck={false}
          onFocus={(e) => { setText(fmtRef(ref, books)); e.currentTarget.select() }} onBlur={() => { setText(null); setBad(false) }}
          onChange={(e) => { setText(e.target.value); setBad(false) }}
          onKeyDown={(e) => { if (e.key === 'Enter') go().then(() => e.currentTarget?.blur()); if (e.key === 'Escape') e.currentTarget.blur() }} />
        <div className="chips" role="group" aria-label="Bibles">
          {cmp.bibles.map((id) => (
            <span key={id} className="chip bible-chip" data-base={id === base}>
              <button className="chip-label" title={id === base ? 'Base text' : 'Make this the base text'} onClick={() => setCmp({ base: id })}>{id}</button>
              {cmp.bibles.length > 1 && (
                <button className="chip-x" aria-label={`Remove ${id}`} onClick={() => setCmp({ bibles: cmp.bibles.filter((x) => x !== id) })}><X size={11} strokeWidth={2} /></button>
              )}
            </span>
          ))}
          <button ref={addBtn} className="icon-btn small" aria-label="Add a Bible" title="Add a Bible" disabled={!avail.length} onClick={() => setAdding(!adding)}>
            <Plus size={14} strokeWidth={1.75} />
          </button>
        </div>
        <span className="spacer" />
        <div className="chips" role="group" aria-label="Ignore">
          <span className="muted small">Ignore</span>
          {IGNORES.map((g) => (
            <button key={g.id} className="chip action" aria-pressed={cmp.ignore.includes(g.id)}
              onClick={() => setCmp({ ignore: cmp.ignore.includes(g.id) ? cmp.ignore.filter((x) => x !== g.id) : [...cmp.ignore, g.id] })}>{g.label}</button>
          ))}
        </div>
      </header>
      <Popover open={adding} anchor={addBtn.current} onClose={() => setAdding(false)}>
        <div className="menu" role="menu">
          {avail.map((b) => (
            <button key={b.id} role="menuitem" className="menu-item" onClick={() => { setCmp({ bibles: [...cmp.bibles, b.id] }); setAdding(false) }}>
              <span className="menu-key">{b.id}</span><span className="muted">{b.name}</span>
            </button>
          ))}
        </div>
      </Popover>

      {data && (
        <div className="cmp-summary" aria-label="Average difference from the base text">
          <span className="muted small">Different from <strong>{data.base}</strong></span>
          {data.bibles.filter((b) => b !== data.base).map((b) => (
            <span key={b} className="cmp-avg" title={`${b}: on average ${data.average[b] ?? '–'}% of words differ from ${data.base}`}>
              <span className="mono">{b}</span>
              <span className="cmp-bar"><span style={{ width: `${data.average[b] ?? 0}%` }} /></span>
              <span className="mono small">{data.average[b] == null ? '–' : `${data.average[b]}%`}</span>
            </span>
          ))}
          <span className="spacer" />
          <span className="cmp-legend small"><span className="d-ins">added</span><span className="d-rep">changed</span><span className="d-del-mark" />omitted</span>
        </div>
      )}
      <div className="panel-body">
        <div className="cmp-body">
          {error && <p className="muted pad">{error}</p>}
          <Handoff loading={loading} skeleton={<SkeletonLines widths={[30, 96, 90, 94, 30, 92, 88]} />}>
            {data?.verses.map((v) => (
              <section key={`${v.chapter}:${v.verse}`} className="cmp-verse">
                <div className="cmp-ref">{v.verse ? v.display : `${v.display} (title)`}</div>
                <div className="cmp-rows">
                  {data.bibles.map((b) => (
                    <Fragment key={b}>
                      <button className="cmp-bible mono" title={`Open ${b} here`} onClick={() => openBible(b, { book: data.ref.book, chapter: v.chapter, verse: v.verse || undefined })}>{b}</button>
                      <DiffText t={v.texts[b]} baseWords={v.texts[data.base]?.words ?? []} isBase={b === data.base} />
                      <span className="cmp-pct" data-zero={v.texts[b]?.percent === 0}>{b === data.base ? 'base' : v.texts[b]?.percent == null ? '–' : `${v.texts[b].percent}%`}</span>
                    </Fragment>
                  ))}
                </div>
              </section>
            ))}
          </Handoff>
        </div>
      </div>
    </div>
  )
}

/** One Bible's verse: inserted / replaced words coloured, base words it omits shown as a small marker with a tooltip. */
function DiffText({ t, baseWords, isBase }: { t?: CompareText; baseWords: string[]; isBase: boolean }) {
  if (!t || t.text == null) return <p className="cmp-text muted">Not in this Bible.</p>
  if (isBase || !t.ops) return <p className="cmp-text">{t.text}</p>
  const out: React.ReactNode[] = []
  t.ops.forEach((o, i) => {
    const words = t.words.slice(o.words[0], o.words[1]).join(' ')
    const was = baseWords.slice(o.base[0], o.base[1]).join(' ')
    if (o.op === 'equal') out.push(<span key={i}>{words} </span>)
    else if (o.op === 'insert') out.push(<span key={i} className="d-ins" title="Not in the base text">{words}</span>, ' ')
    else if (o.op === 'replace') out.push(<span key={i} className="d-rep" title={`Base: ${was}`}>{words}</span>, ' ')
    else out.push(<span key={i} className="d-del-mark" title={`Omits: ${was}`} aria-label={`omits ${was}`} />, ' ')
  })
  return <p className="cmp-text">{out}</p>
}
