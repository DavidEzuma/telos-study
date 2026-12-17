// Passage Guide and Bible Word Study (docs/SPEC.md "Guide engine"; lifecycle per logos-architecture-notes §2):
// a key change rebuilds every section (no cross-key cache) and aborts in-flight requests; a section runs only
// on its first expand; arrangement (order, removed, expanded) is per guide and persisted in /api/settings.
import type { IDockviewPanelProps } from 'dockview-react'
import { ChevronRight, GripVertical, Plus, Search, X } from 'lucide-react'
import { AnimatePresence, motion, Reorder, useDragControls } from 'motion/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { Location } from '../linking'
import { fmtRef, get, refKey, setSettings, useReducedMotion, useStore } from '../store'
import type { GuideDesc, GuideKind, GuidePrefs, PanelParams, Ref, SectionData } from '../types'
import { Handoff, SkeletonLines } from '../ui/effects'
import { LinkBadge } from '../ui/LinkBadge'
import { Popover } from '../ui/Popover'
import { currentRef, getDock, resolveWord, setLocation } from '../workspace'
import { usePanelParams } from './hooks'
import { MoreButton, RENDERERS, type SectionProps } from './sections'

const NAME: Record<GuideKind, string> = { passage: 'Passage Guide', word: 'Bible Word Study' }
// collapsed until the user opens them (and so never fetched until then)
const CLOSED_BY_DEFAULT = new Set(['forms', 'related', 'notes', 'library'])

type Word = { strongs: string; lemma: string; translit: string; gloss: string }
/** Accent/breathing/case-insensitive form, so typed ἀγαπη, ἀγάπη (either acute) or agape all match. */
const fold = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
// suggestions only (not guide content): the key words of a passage, kept per passage for the session
const wordCache = new Map<string, Promise<Word[]>>()
function usePassageWords(ref: Ref | null) {
  const [words, setWords] = useState<Word[]>([])
  const key = ref ? refKey(ref) : ''
  useEffect(() => {
    if (!key) return
    let live = true
    let p = wordCache.get(key)
    if (!p) {
      p = api.section('passage', 'keywords', key).then((d) => d.items as Word[])
      p.catch(() => wordCache.delete(key))
      wordCache.set(key, p)
    }
    p.then((w) => live && setWords(w)).catch(() => {})
    return () => { live = false }
  }, [key])
  return words
}

export function GuidePanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const kind: GuideKind = panel.component === 'wordStudy' ? 'word' : 'passage'
  const p = usePanelParams(panel, params)
  const books = useStore((s) => s.books)
  const key = kind === 'passage' ? (p.ref && books.length ? refKey(p.ref) : '') : p.word?.strongs ?? ''

  const [desc, setDesc] = useState<GuideDesc | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    setError('')
    if (!key) return void setDesc(null)
    const ac = new AbortController()
    setLoading(true)
    api.guide(kind, key, ac.signal)
      .then(setDesc)
      .catch(() => { if (!ac.signal.aborted) { setDesc(null); setError(key) } })
      .finally(() => { if (!ac.signal.aborted) setLoading(false) })
    return () => ac.abort()
  }, [kind, key])

  const short = kind === 'passage' ? 'Passage Guide' : 'Word Study'
  useEffect(() => panel.setTitle(desc ? `${short} · ${desc.title}` : short), [panel, desc, short])

  const self = () => getDock()?.getPanel(panel.id)
  const go = (loc: Location) => { const s = self(); if (s) setLocation(s, loc) }
  const display = kind === 'passage' ? fmtRef(p.ref, books) : desc?.key === key ? desc.title : p.word?.lemma ?? key

  // arrangement
  const prefs: GuidePrefs = useStore((s) => s.settings.guides?.[kind]) ?? {}
  // always merged against the latest store state, so quick successive changes don't overwrite each other
  const savePrefs = (patch: (cur: GuidePrefs) => Partial<GuidePrefs>) => {
    const all = get().settings.guides ?? {}
    const cur = all[kind] ?? {}
    setSettings({ guides: { ...all, [kind]: { ...cur, ...patch(cur) } } })
  }
  const removed = new Set(prefs.removed ?? [])
  const sections = desc?.sections ?? []
  const rank = (id: string) => {
    const i = prefs.order?.indexOf(id) ?? -1
    return i < 0 ? 1000 + sections.findIndex((s) => s.id === id) : i
  }
  const shown = sections.filter((s) => !removed.has(s.id)).sort((a, b) => rank(a.id) - rank(b.id))
  const hidden = sections.filter((s) => removed.has(s.id))

  return (
    <div className="panel guide-panel">
      <header className="panel-header guide-header">
        <LinkBadge api={panel} mode={p.linkSet} />
        <KeyField kind={kind} display={display} onSubmit={go} />
        <span className="spacer" />
        <AddSection hidden={hidden} onAdd={(id) => savePrefs((c) => ({ removed: (c.removed ?? []).filter((x) => x !== id) }))} />
      </header>
      <div className="panel-body">
        <div className="guide">
          <div className="guide-hero">
            <span className="eyebrow">{NAME[kind]}</span>
            <h2 className="guide-title">{desc?.title ?? (key ? display : kind === 'passage' ? 'Choose a passage' : 'Choose a word')}</h2>
          </div>
          {error ? (
            <div className="empty"><p>Telos has no {short.toLowerCase()} for “{error}”.</p></div>
          ) : !key ? (
            kind === 'word' ? <WordPicker onPick={go} /> : <div className="empty"><p>Type a passage above, or navigate a linked Bible.</p></div>
          ) : (
            <Handoff loading={loading && desc?.key !== key} skeleton={<SkeletonLines widths={[40, 100, 100, 100]} />}>
              {desc && (
                <SectionStack key={`${kind}:${desc.key}`} gkey={desc.key} shown={shown} panelId={panel.id} renderers={RENDERERS}
                  load={(id, offset, signal) => api.section(kind, id, desc.key, offset, signal)}
                  isOpen={(id) => prefs.open?.[id] ?? !CLOSED_BY_DEFAULT.has(id)}
                  setOpen={(id, v) => savePrefs((c) => ({ open: { ...c.open, [id]: v } }))}
                  remove={(id) => savePrefs((c) => ({ removed: [...(c.removed ?? []), id] }))}
                  reorder={(ids) => savePrefs(() => ({ order: ids }))} />
              )}
            </Handoff>
          )}
        </div>
      </div>
    </div>
  )
}

type Desc = GuideDesc['sections'][number]
type Loader = (id: string, offset: number, signal: AbortSignal) => Promise<SectionData>
type Renderers = Record<string, (p: SectionProps) => ReactNode>
/**
 * Keyed by guide key: a new key remounts every section (fresh state, in-flight requests aborted).
 * Shared by the guides and the Factbook: `load` fetches one page of a section, `initial` holds first pages
 * that came with the descriptor (Factbook), `renderers` maps section id → renderer.
 */
export function SectionStack({ gkey, shown, panelId, isOpen, setOpen, remove, reorder, load, initial, renderers }: {
  gkey: string; shown: Desc[]; panelId: string; load: Loader; initial?: Record<string, SectionData>; renderers: Renderers
  isOpen: (id: string) => boolean; setOpen: (id: string, v: boolean) => void; remove?: (id: string) => void; reorder?: (ids: string[]) => void
}) {
  // sections that came back empty for this key are hidden (SPEC); collapsed ones stay until opened
  const [empty, setEmpty] = useState<Set<string>>(new Set())
  const visible = shown.filter((s) => !empty.has(s.id))
  return (
    <Reorder.Group as="div" axis="y" className="g-sections" values={visible.map((s) => s.id)}
      onReorder={(ids) => reorder?.([...(ids as string[]), ...shown.filter((s) => empty.has(s.id)).map((s) => s.id)])}>
      {visible.map((s) => (
        <Section key={s.id} s={s} panelId={panelId} open={isOpen(s.id)} load={load} initial={initial?.[s.id]} Render={renderers[s.id]}
          onToggle={() => setOpen(s.id, !isOpen(s.id))} onRemove={remove && (() => remove(s.id))} draggable={!!reorder}
          onEmpty={() => setEmpty((e) => new Set(e).add(s.id))} />
      ))}
      {!visible.length && <div className="empty"><p>Nothing in the library for {gkey}.</p></div>}
    </Reorder.Group>
  )
}

const SKELETON = [92, 100, 84, 96, 58]

function Section({ s, panelId, open, onToggle, onRemove, onEmpty, load: fetchPage, initial, Render, draggable }: {
  s: Desc; panelId: string; open: boolean; load: Loader; initial?: SectionData; Render?: Renderers[string]; draggable: boolean
  onToggle: () => void; onRemove?: () => void; onEmpty: () => void
}) {
  const controls = useDragControls()
  const rm = useReducedMotion()
  const [data, setData] = useState<SectionData | null>(initial ?? null)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const ac = useRef<AbortController | null>(null)
  const load = (offset: number) => {
    ac.current?.abort()
    const c = (ac.current = new AbortController())
    setBusy(true)
    setFailed(false)
    fetchPage(s.id, offset, c.signal)
      .then((d) => {
        if (!offset && !d.items.length) return onEmpty()
        setData((prev) => (offset && prev ? { ...d, items: [...prev.items, ...d.items] } : d))
      })
      .catch(() => { if (!c.signal.aborted) setFailed(true) })
      .finally(() => { if (!c.signal.aborted) setBusy(false) })
  }
  // lazy run: only on the first expand
  useEffect(() => { if (open && !data && !busy) load(0) }, [open])
  useEffect(() => () => ac.current?.abort(), [])

  return (
    <Reorder.Item as="section" value={s.id} dragListener={false} dragControls={controls} className="g-section" data-open={open}
      whileDrag={{ scale: 1.01, boxShadow: 'var(--shadow-2)', zIndex: 2 }}>
      <header className="g-section-head">
        {draggable ? (
          <button className="g-grip" aria-label={`Drag ${s.title} to reorder`} title="Drag to reorder" onPointerDown={(e) => controls.start(e)}>
            <GripVertical size={14} strokeWidth={1.75} />
          </button>
        ) : <span className="g-grip-gap" />}
        <button className="g-toggle" aria-expanded={open} onClick={onToggle}>
          <ChevronRight className="g-chev" size={15} strokeWidth={1.75} />
          <span>{s.title}</span>
          {data && <span className="g-count">{data.total}</span>}
        </button>
        {onRemove && (
          <button className="icon-btn small g-remove" aria-label={`Remove ${s.title}`} title="Remove section" onClick={onRemove}>
            <X size={14} strokeWidth={1.75} />
          </button>
        )}
      </header>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div className="g-section-clip" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }} transition={{ duration: rm ? 0 : 0.22, ease: [0.2, 0.8, 0.2, 1] }}>
            <div className="g-section-body">
              <Handoff loading={busy && !data} skeleton={<SkeletonLines widths={SKELETON} />}>
                {failed ? (
                  <p className="muted">This section could not be loaded. <button className="link-btn" onClick={() => load(data?.items.length ?? 0)}>Try again</button></p>
                ) : data && Render ? (
                  <>
                    <Render data={data} panelId={panelId} />
                    {data.more && <MoreButton busy={busy} onClick={() => load(data.items.length)} />}
                  </>
                ) : null}
              </Handoff>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </Reorder.Item>
  )
}

function AddSection({ hidden, onAdd }: { hidden: Desc[]; onAdd: (id: string) => void }) {
  const [open, setOpen] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  return (
    <>
      <button ref={btn} className="icon-btn" aria-label="Add section" title={hidden.length ? 'Add section' : 'All sections are shown'}
        disabled={!hidden.length} onClick={() => setOpen(!open)}>
        <Plus size={16} strokeWidth={1.75} />
      </button>
      <Popover open={open && hidden.length > 0} anchor={btn.current} align="end" onClose={() => setOpen(false)}>
        <div className="menu" role="menu">
          <div className="menu-title">Add section</div>
          {hidden.map((s) => (
            <button key={s.id} role="menuitem" className="menu-item" onClick={() => { onAdd(s.id); setOpen(false) }}>{s.title}</button>
          ))}
        </div>
      </Popover>
    </>
  )
}

type Option = { label: string; detail: string; loc: Location; script?: string }

/** Key field: Go-box style parsing with suggestions (references for a passage; passage words or Strong's for a word). */
function KeyField({ kind, display, onSubmit }: { kind: GuideKind; display: string; onSubmit: (loc: Location) => void }) {
  const [q, setQ] = useState<string | null>(null) // null = not editing
  const [items, setItems] = useState<Option[]>([])
  const [index, setIndex] = useState(0)
  const [bad, setBad] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const words = usePassageWords(kind === 'word' && q !== null ? currentRef() : null)

  useEffect(() => {
    setBad(false)
    setIndex(0)
    if (q === null) return setItems([])
    const text = q.trim()
    if (kind === 'word') {
      const t = fold(text)
      const strongs = /^[GH]\d{1,4}[A-Z]?$/i.test(text) ? [{ label: text.toUpperCase(), detail: 'Strong’s number', loc: { word: { strongs: text.toUpperCase() } } }] : []
      const fits = words.filter((w) => !t || text === display || [w.lemma, w.translit, w.gloss, w.strongs].some((x) => x && fold(x).includes(t)))
      const opt = (w: { strongs: string; lemma: string; gloss: string }, extra = '') =>
        ({ label: w.lemma, script: w.strongs, detail: `${w.gloss} · ${w.strongs}${extra}`, loc: { word: { strongs: w.strongs, lemma: w.lemma } } })
      const local = fits.map((w) => opt(w))
      setItems([...strongs, ...local])
      if (!t || text === display || strongs.length) return
      // Bible-wide matches (English gloss, lemma, transliteration) after the passage's own words
      const ac = new AbortController()
      const timer = setTimeout(() => api.lexiconSearch(text, 10, ac.signal).then((hits) => {
        const seen = new Set(local.map((o) => o.script))
        setItems([...local, ...hits.filter((h) => !seen.has(h.strongs)).map((h) => opt(h, ` · ${h.count.toLocaleString()}×`))])
      }).catch(() => {}), 120)
      return () => { clearTimeout(timer); ac.abort() }
    }
    if (!text || text === display) return setItems([])
    let live = true
    const timer = setTimeout(() => {
      api.suggest(text).then((list) => live && setItems(list.filter((s) => s.kind === 'reference' && s.action?.ref)
        .map((s) => ({ label: s.label, detail: s.detail, loc: { ref: s.action!.ref! } })))).catch(() => {})
    }, 90)
    return () => { live = false; clearTimeout(timer) }
  }, [q, kind, words, display])

  const finish = (loc: Location) => { onSubmit(loc); setQ(null); input.current?.blur() }
  const submit = async () => {
    if (q === null) return
    const pick = items[index]
    if (pick && (kind === 'word' || q.trim() !== display)) return finish(pick.loc)
    if (q.trim() === display) return setQ(null)
    if (kind === 'passage') {
      const r = await api.parse(q).catch(() => null)
      return r?.ok ? finish({ ref: r.ref }) : setBad(true)
    }
    const word = await resolveWord(q).catch(() => null)
    return word ? finish({ word }) : setBad(true)
  }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { setQ(null); input.current?.blur() }
    else if (e.key === 'Enter') submit()
    else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && items.length) {
      e.preventDefault()
      setIndex((i) => (i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length)
    }
  }
  const editing = q !== null
  return (
    <div className="key-field" ref={box} data-bad={bad} data-editing={editing}>
      <Search size={14} strokeWidth={1.75} />
      <input ref={input} value={q ?? display} spellCheck={false} aria-label={kind === 'passage' ? 'Passage' : 'Word (Strong’s number, lemma or English)'}
        placeholder={kind === 'passage' ? 'Passage, e.g. John 3:16' : 'G26, H2617 or a word'}
        onFocus={(e) => { setQ(display); e.currentTarget.select() }}
        onBlur={() => setQ(null)}
        onChange={(e) => setQ(e.target.value)} onKeyDown={onKey} />
      <Popover open={editing && (items.length > 0 || bad)} anchor={box.current} className="key-suggest">
        <div className="menu" role="listbox">
          {bad && <p className="muted pad">{kind === 'passage' ? 'Not a passage Telos can read.' : 'No such word in the lexicon — try a Strong’s number (G26, H2617).'}</p>}
          {kind === 'word' && items.length > 0 && <div className="menu-title">{q?.trim() && q !== display ? 'Matches' : `Words in ${fmtRef(currentRef())}`}</div>}
          {items.map((o, i) => (
            <button key={o.label + o.detail} role="option" aria-selected={i === index} className="menu-item go-item"
              onPointerDown={(e) => e.preventDefault()} onPointerMove={() => i !== index && setIndex(i)} onClick={() => finish(o.loc)}>
              <span className={o.script ? (/^H/i.test(o.script) ? 'script hebrew key-lemma' : 'script key-lemma') : undefined}>{o.label}</span>
              <span className="muted push">{o.detail}</span>
            </button>
          ))}
        </div>
      </Popover>
    </div>
  )
}

/** Word Study with no word yet: offer the key words of the current passage. */
function WordPicker({ onPick }: { onPick: (loc: Location) => void }) {
  const ref = currentRef()
  const words = usePassageWords(ref)
  return (
    <div className="empty">
      <p>Select a word in an original-language Bible, click a key word in a Passage Guide, or pick one from {fmtRef(ref)}:</p>
      <div className="chips flat">
        {words.map((w) => (
          <button key={w.strongs} className="chip action" onClick={() => onPick({ word: { strongs: w.strongs, lemma: w.lemma } })}>
            <span className={/^H/i.test(w.strongs) ? 'script hebrew' : 'script'}>{w.lemma}</span><span className="muted">{w.gloss}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
