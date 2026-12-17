// Guide section renderers, one per backend section id (docs/SPEC.md "Guide engine" table).
import { BookMarked, CalendarDays, FileText, MapPin, StickyNote, User } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { refKey, useStore } from '../store'
import type { Note, Ref, RefItem, SectionData } from '../types'
import { BarList, CanonBars } from '../ui/charts'
import { Popover } from '../ui/Popover'
import { defaultBible, navigateFrom, openBook, openFactbook, openGuide, openTool } from '../workspace'

export type SectionProps = { data: SectionData; panelId: string }

// ---- shared pieces -----------------------------------------------------------

/** Plain text of a passage in the default Bible (chapter requests are cached by the client). */
async function passageText(ref: Ref): Promise<string> {
  const c = await api.chapter(defaultBible(), ref.book, ref.chapter)
  const lo = ref.verse ?? 1
  const hi = ref.endChapter && ref.endChapter !== ref.chapter ? Infinity : ref.endVerse ?? ref.verse ?? Infinity
  return c.verses.filter((v) => v.v >= lo && v.v <= hi).map((v) => v.text).join(' ')
}

export function usePassageText(ref: Ref, given?: string, enabled = true) {
  const [text, setText] = useState(given ?? '')
  useEffect(() => {
    if (given || !enabled) return
    let live = true
    passageText(ref).then((t) => live && setText(t)).catch(() => {})
    return () => { live = false }
  }, [refKey(ref), given, enabled])
  return text
}

/** A reference: hover previews the verse text, click opens it in the Bible linked to this guide. */
export function RefLink({ item, panelId, children, preview = true }: { item: RefItem; panelId: string; children?: ReactNode; preview?: boolean }) {
  const [el, setEl] = useState<HTMLElement | null>(null)
  const timer = useRef(0)
  const text = usePassageText(item.ref, item.text, !!el)
  useEffect(() => () => clearTimeout(timer.current), [])
  return (
    <>
      <button className="ref-link" onClick={() => navigateFrom(panelId, item.ref)}
        onPointerEnter={(e) => { const t = e.currentTarget; if (preview) timer.current = window.setTimeout(() => setEl(t), 220) }}
        onPointerLeave={() => { clearTimeout(timer.current); setEl(null) }}>
        {children ?? item.display}
      </button>
      <Popover open={!!el && !!text} anchor={el} side="top" hover>
        <div className="verse-tip"><strong>{item.display}</strong><p>{text}</p></div>
      </Popover>
    </>
  )
}

/** Long text clamped to a few lines with a Show more toggle. */
function Clamp({ text, lines = 6, long = 600 }: { text: string; lines?: number; long?: number }) {
  const [open, setOpen] = useState(false)
  const clamp = text.length > long && !open
  return (
    <>
      <div className="g-text" style={clamp ? { WebkitLineClamp: lines } : undefined} data-clamped={clamp}>{text}</div>
      {text.length > long && <button className="link-btn" onClick={() => setOpen(!open)}>{open ? 'Show less' : 'Show more'}</button>}
    </>
  )
}

const hebrewKey = (strongs: string) => /^H/i.test(strongs)
const Lemma = ({ strongs, lemma }: { strongs: string; lemma: string }) => (
  <span className={hebrewKey(strongs) ? 'g-lemma script hebrew' : 'g-lemma script'} dir={hebrewKey(strongs) ? 'rtl' : undefined}>{lemma}</span>
)

/** STEPBible lexicon markup → plain text with line breaks. */
const plain = (html: string) => html
  .replace(/<br\s*\/?>/gi, '\n')
  .replace(/<[^>]+>/g, '')
  .replace(/__/g, '')
  .replace(/[ \t]*\n[ \t]*/g, '\n')
  .replace(/\n{2,}/g, '\n')
  .trim()

// ---- passage guide -------------------------------------------------------------

type Entry = { ref: Ref; display: string; intro: boolean; text: string }
function Commentaries({ data, panelId }: SectionProps) {
  return (
    <div className="g-stack">
      {data.items.map((r: { resource: string; name: string; entries: Entry[] }) => (
        <div key={r.resource} className="g-resource">
          <div className="g-resource-name">{r.name}</div>
          {r.entries.map((e, i) => (
            <div key={i} className="g-entry">
              <RefLink item={e} panelId={panelId}>{e.intro ? `${e.display} · Introduction` : e.display}</RefLink>
              <Clamp text={e.text} />
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

type XrefGroup = { ref: Ref; display: string; items: RefItem[]; total: number; more: boolean }
function CrossRefGroup({ g, panelId }: { g: XrefGroup; panelId: string }) {
  const [items, setItems] = useState(g.items)
  const [more, setMore] = useState(g.more)
  const [busy, setBusy] = useState(false)
  const loadMore = () => {
    setBusy(true)
    api.xrefs(refKey(g.ref), items.length)
      .then((d) => { setItems([...items, ...d.items]); setMore(d.more) })
      .catch(() => {})
      .finally(() => setBusy(false))
  }
  return (
    <div className="g-xref">
      <div className="g-xref-source">{g.display}<span className="muted small">{g.total} references</span></div>
      <div className="g-reflist">
        {items.map((it) => <RefLink key={refKey(it.ref)} item={it} panelId={panelId} />)}
        {more && <MoreButton busy={busy} onClick={loadMore} inline />}
      </div>
    </div>
  )
}
const CrossRefs = ({ data, panelId }: SectionProps) => (
  <div className="g-stack">{data.items.map((g: XrefGroup) => <CrossRefGroup key={refKey(g.ref)} g={g} panelId={panelId} />)}</div>
)

type Passage = { ref: Ref; display: string; inKey: boolean }
function ParallelColumn({ p, panelId }: { p: Passage; panelId: string }) {
  const text = usePassageText(p.ref)
  return (
    <div className="g-parallel-col" data-inkey={p.inKey}>
      <RefLink item={p} panelId={panelId} preview={false} />
      <p className="g-parallel-text" title={text}>{text || '…'}</p>
    </div>
  )
}
const Parallels = ({ data, panelId }: SectionProps) => (
  <div className="g-stack">
    {data.items.map((s: { label: string; resource: string; passages: Passage[] }, i: number) => (
      <div key={i} className="g-parallel">
        <div className="g-resource-name">{s.label}</div>
        <div className="g-parallel-cols" style={{ gridTemplateColumns: `repeat(${s.passages.length}, minmax(140px, 1fr))` }}>
          {s.passages.map((p) => <ParallelColumn key={refKey(p.ref)} p={p} panelId={panelId} />)}
        </div>
      </div>
    ))}
  </div>
)

type Word = { strongs: string; lemma: string; translit: string; gloss: string; count?: number; bibleCount?: number; relation?: string }
const WordRows = ({ data }: SectionProps) => (
  <div className="g-words" role="list">
    {data.items.map((w: Word) => (
      <button key={w.strongs} role="listitem" className="g-word" title={`Word Study: ${w.lemma} (${w.strongs})`}
        onClick={() => openGuide('word', { word: { strongs: w.strongs, lemma: w.lemma } })}>
        <Lemma strongs={w.strongs} lemma={w.lemma} />
        <span className="g-word-gloss"><em className="muted">{w.translit}</em> {w.gloss}</span>
        <span className="g-word-count muted small">
          {w.relation ?? (w.count != null ? `${w.count}× here · ${w.bibleCount}× in Bible` : '')}
        </span>
      </button>
    ))}
  </div>
)

type Entity = { id: string; kind: 'person' | 'place' | 'event'; name: string; slug?: string; count: number; verseCount: number }
const KIND = { person: { icon: User, label: 'People' }, place: { icon: MapPin, label: 'Places' }, event: { icon: CalendarDays, label: 'Events' } }
function Entities({ data }: SectionProps) {
  const [open, setOpen] = useState<{ el: HTMLElement; e: Entity } | null>(null)
  return (
    <div className="g-stack tight">
      {(['person', 'place', 'event'] as const).map((k) => {
        const list = data.items.filter((e: Entity) => e.kind === k)
        if (!list.length) return null
        const { icon: Icon, label } = KIND[k]
        return (
          <div key={k} className="g-entity-row">
            <span className="muted small g-entity-kind">{label}</span>
            <div className="chips flat">
              {list.map((e: Entity) => (
                <button key={e.id} className="chip action" onClick={(ev) => setOpen({ el: ev.currentTarget, e })}>
                  <Icon size={12} strokeWidth={1.75} />{e.name}
                </button>
              ))}
            </div>
          </div>
        )
      })}
      <Popover open={!!open} anchor={open?.el ?? null} onClose={() => setOpen(null)}>
        {open && (
          <div className="entity-card">
            <span className="eyebrow">{open.e.kind}</span>
            <strong>{open.e.name}</strong>
            <span className="muted small">Mentioned in {open.e.verseCount.toLocaleString()} verses · {open.e.count} here</span>
            <button className="btn primary small-btn" onClick={() => { openFactbook(`${open.e.kind}:${open.e.slug ?? open.e.id}`); setOpen(null) }}>
              <BookMarked size={14} strokeWidth={1.75} />Open in Factbook
            </button>
          </div>
        )}
      </Popover>
    </div>
  )
}

// ---- word study ------------------------------------------------------------------

type Lex = { strongs: string; lemma: string; translit: string; gloss: string; definition: string; excerpt?: string }
const Definition = ({ data }: SectionProps) => (
  <div className="g-stack">
    {data.items.map((l: Lex, i: number) => (
      <div key={l.strongs} className="g-def">
        <div className="g-def-head">
          <Lemma strongs={l.strongs} lemma={l.lemma} />
          <em className="muted">{l.translit}</em>
          <span className="chip plain">{l.strongs}</span>
          <strong className="push">{l.gloss}</strong>
        </div>
        <Clamp text={plain(i === 0 ? l.excerpt ?? l.definition : l.definition)} lines={i === 0 ? 8 : 2} long={i === 0 ? 700 : 160} />
      </div>
    ))}
  </div>
)

function Translation({ data }: SectionProps) {
  const chart: { rendering: string; count: number }[] = data.chart ?? data.items
  const total = data.occurrences ?? chart.reduce((n, r) => n + r.count, 0)
  const rest = data.items.slice(data.limit)
  return (
    <div className="g-stack tight">
      <p className="muted small">{total.toLocaleString()} occurrences in the BSB · {data.total} renderings</p>
      <BarList label="BSB renderings" total={total}
        rows={chart.map((r) => ({ label: r.rendering, value: r.count, muted: r.rendering === 'other' }))} />
      {rest.length > 0 && (
        <div className="g-table compact">
          {rest.map((r: { rendering: string; count: number }) => (
            <div key={r.rendering} className="g-tr"><span>{r.rendering}</span><span className="num">{r.count}</span></div>
          ))}
        </div>
      )}
    </div>
  )
}

function Books({ data }: SectionProps) {
  const books = useStore((s) => s.books)
  const [table, setTable] = useState(false)
  const counts = new Map<number, number>(data.items.map((b: { book: number; count: number }) => [b.book, b.count]))
  return (
    <div className="g-stack tight">
      <p className="muted small">
        {(data.occurrences ?? 0).toLocaleString()} occurrences in {data.total} books ·{' '}
        <button className="link-btn" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'Show table'}</button>
      </p>
      {table ? (
        <div className="g-table compact cols">
          {data.items.map((b: { book: number; name: string; count: number }) => (
            <div key={b.book} className="g-tr"><span>{b.name}</span><span className="num">{b.count}</span></div>
          ))}
        </div>
      ) : <CanonBars counts={counts} books={books} />}
    </div>
  )
}

const Forms = ({ data }: SectionProps) => (
  <div className="g-table">
    <div className="g-tr head"><span>Form</span><span>Parsing</span><span className="num">Count</span></div>
    {data.items.map((f: { morph: string; label: string; count: number }) => (
      <div key={f.morph} className="g-tr"><span className="mono">{f.morph}</span><span>{f.label}</span><span className="num">{f.count}</span></div>
    ))}
  </div>
)

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
/** BSB text with the word's renderings marked. */
function Marked({ text, words }: { text: string; words: string[] }) {
  const ws = words.filter(Boolean).sort((a, b) => b.length - a.length)
  if (!ws.length) return <>{text}</>
  const parts = text.split(new RegExp(`(\\b(?:${ws.map(esc).join('|')})\\b)`, 'gi'))
  return <>{parts.map((p, i) => (i % 2 ? <mark key={i}>{p}</mark> : p))}</>
}

type VerseHit = { ref: Ref; display: string; surface: string; text: string; english: string[] }
const Verses = ({ data, panelId }: SectionProps) => (
  <div className="g-verses">
    {data.items.map((v: VerseHit) => (
      <div key={refKey(v.ref)} className="g-verse">
        <div className="g-verse-head">
          <RefLink item={v} panelId={panelId} />
          <span className={/[֐-׿]/.test(v.surface) ? 'script hebrew g-surface' : 'script g-surface'}>{v.surface}</span>
        </div>
        <p className="g-verse-text"><Marked text={v.text} words={v.english} /></p>
      </div>
    ))}
  </div>
)

// ---- your library (user notes, imported PDFs) ---------------------------------------

/** User notes on the key: title, a line of the body, anchors. Click opens the note in the Notes panel. */
export const NoteRows = ({ data }: SectionProps) => (
  <div className="g-notes">
    {data.items.map((n: Note) => (
      <button key={n.id} className="g-note" onClick={() => openTool('notes', { note: n.id })}>
        <StickyNote size={14} strokeWidth={1.75} />
        <span className="stack">
          <strong>{n.title || 'Untitled note'}</strong>
          {n.body && <span className="muted small clamp-1">{n.body}</span>}
          <span className="small accent">{n.anchors.map((a) => a.display).join(' · ')}</span>
        </span>
      </button>
    ))}
  </div>
)

/** Imported PDF pages: title · page, excerpt (citation or name match). Click opens the page in the reader. */
export const PageRows = ({ data }: SectionProps) => (
  <div className="g-notes">
    {data.items.map((p: { book: number; title: string; page: number; count?: number; excerpt?: string; snippet?: string }) => (
      <button key={`${p.book}/${p.page}`} className="g-note" onClick={() => openBook(p.book, p.page)}>
        <FileText size={14} strokeWidth={1.75} />
        <span className="stack">
          <strong>{p.title} <span className="muted">· p. {p.page}</span>{p.count ? <span className="muted small"> · {p.count}×</span> : null}</strong>
          <span className="muted small clamp-2">{p.excerpt ?? p.snippet}</span>
        </span>
      </button>
    ))}
  </div>
)

export function MoreButton({ busy, onClick, inline }: { busy: boolean; onClick: () => void; inline?: boolean }) {
  return (
    <button className={inline ? 'link-btn more' : 'btn ghost more-btn'} disabled={busy} onClick={onClick}>
      {busy ? <span className="spinner" /> : 'More'}
    </button>
  )
}

/** Nave's topics citing the passage; a chip opens the topic in the Factbook. */
const Topics = ({ data }: SectionProps) => (
  <div className="chips flat">
    {data.items.map((t: { key: string; name: string; count: number }) => (
      <button key={t.key} className="chip action" title={`${t.count} reference${t.count === 1 ? '' : 's'} here`} onClick={() => openFactbook(t.key)}>
        <BookMarked size={12} strokeWidth={1.75} />{t.name}
      </button>
    ))}
  </div>
)

export const RENDERERS: Record<string, (p: SectionProps) => ReactNode> = {
  commentaries: Commentaries,
  crossrefs: CrossRefs,
  parallels: Parallels,
  keywords: WordRows,
  entities: Entities,
  topics: Topics,
  definition: Definition,
  translation: Translation,
  books: Books,
  forms: Forms,
  related: WordRows,
  verses: Verses,
  notes: NoteRows,
  library: PageRows,
}
