// Factbook (docs/SPEC.md "Factbook"; logos-architecture-notes §5): one entry box with a disambiguation dropdown,
// a lens bar (hidden with one lens), an entity header built from the summary section, and the other sections in
// the guide section stack (collapsible, "More" pages of 50). Follows word selections of its link set (lemma:G26).
import type { IDockviewPanelProps } from 'dockview-react'
import { ArrowLeft, BookMarked, BookOpen, CalendarDays, Compass, ExternalLink, Hash, Languages, MapPin, Search, Tag, User } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { get, refKey, setSettings, useStore } from '../store'
import type { EntityCard, FactbookReport, FactbookSuggestion, PanelParams, RefItem } from '../types'
import { Segmented } from '../ui/controls'
import { Handoff, SkeletonLines } from '../ui/effects'
import { LinkBadge } from '../ui/LinkBadge'
import { Popover } from '../ui/Popover'
import { getDock, openBible, openGuide } from '../workspace'
import { SectionStack } from './GuidePanel'
import { usePanelParams } from './hooks'
import { NoteRows, PageRows, RefLink, type SectionProps } from './sections'

const ICON = { person: User, place: MapPin, event: CalendarDays, lemma: Languages, book: BookOpen, topic: Tag } as Record<string, typeof User>
const LENS = { biblical: 'Biblical', library: 'Your library' } as Record<string, string>

/** Go to another Factbook entry inside the panel that rendered the link. */
function fbGo(panelId: string, fb: string) {
  const p = getDock()?.getPanel(panelId)
  if (p) p.api.updateParameters({ ...(p.params as PanelParams), fb })
}

export function FactbookPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const key = p.fb ?? ''
  const [lens, setLens] = useState<string | undefined>()
  const [rep, setRep] = useState<FactbookReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  // back stack of keys visited in this panel
  const trail = useRef<string[]>([])
  const last = useRef(key)
  useEffect(() => {
    if (last.current && last.current !== key && trail.current[trail.current.length - 1] !== key) trail.current.push(last.current)
    last.current = key
    setLens(undefined)
  }, [key])

  useEffect(() => {
    setError('')
    if (!key) return void setRep(null)
    const ac = new AbortController()
    setLoading(true)
    api.factbook(key, lens, ac.signal)
      .then(setRep)
      .catch(() => { if (!ac.signal.aborted) { setRep(null); setError(key) } })
      .finally(() => { if (!ac.signal.aborted) setLoading(false) })
    return () => ac.abort()
  }, [key, lens])

  useEffect(() => panel.setTitle(rep ? `Factbook · ${rep.name}` : 'Factbook'), [panel, rep])

  const go = (fb: string) => panel.updateParameters({ ...p, fb })
  const back = () => {
    const prev = trail.current.pop()
    if (prev) { last.current = prev; panel.updateParameters({ ...p, fb: prev }) }
  }

  const prefs = useStore((s) => s.settings.guides?.factbook) ?? {}
  const setOpen = (id: string, v: boolean) => {
    const all = get().settings.guides ?? {}
    setSettings({ guides: { ...all, factbook: { ...all.factbook, open: { ...all.factbook?.open, [id]: v } } } })
  }
  const summary = rep?.sections.find((s) => s.id === 'summary')
  const rest = rep?.sections.filter((s) => s.id !== 'summary') ?? []

  return (
    <div className="panel guide-panel">
      <header className="panel-header guide-header">
        <LinkBadge api={panel} mode={p.linkSet} />
        <button className="icon-btn" aria-label="Back" title="Back" disabled={!trail.current.length} onClick={back}><ArrowLeft size={16} strokeWidth={1.75} /></button>
        <EntryBox display={rep?.name ?? ''} onPick={go} />
      </header>
      <div className="panel-body">
        <div className="guide">
          {error ? (
            <div className="empty"><p>The Factbook has no entry for “{error.replace(/^\w+:/, '')}”.</p></div>
          ) : !key ? (
            <FactbookHome onPick={go} />
          ) : (
            <Handoff loading={loading && rep?.key !== key} skeleton={<SkeletonLines widths={[30, 60, 100, 100, 90]} />}>
              {rep && (
                <>
                  <Hero rep={rep} facts={summary?.items[0]} panelId={panel.id} />
                  {rep.lenses.length > 1 && (
                    <div className="fb-lenses">
                      <Segmented label="Lens" value={rep.lens} onChange={setLens} options={rep.lenses.map((l) => ({ value: l, label: LENS[l] ?? l }))} />
                    </div>
                  )}
                  <SectionStack key={`${rep.key}/${rep.lens}`} gkey={rep.name} panelId={panel.id} renderers={FB_RENDERERS}
                    shown={rest.map((s) => ({ id: s.id, title: s.title, limit: s.limit }))}
                    initial={Object.fromEntries(rest.map((s) => [s.id, s]))}
                    load={(id, offset, signal) => api.factbookSection(rep.key, id, offset, signal)}
                    isOpen={(id) => prefs.open?.[id] ?? true} setOpen={setOpen} />
                </>
              )}
            </Handoff>
          )}
        </div>
      </div>
    </div>
  )
}

// Easton's text carries U+FFFD where a no-break space was ("2�Samuel")
const clean = (s: string) => s.replace(/�/g, ' ').replace(/\s+/g, ' ').replace(/\(\s+/g, '(').replace(/\s+([),;.])/g, '$1').trim()
const plain = (html: string) => html.replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]+>/g, '').replace(/__/g, '').replace(/\n{2,}/g, '\n').trim()
const coord = (v: number, pos: string, neg: string) => `${Math.abs(v).toFixed(4)}° ${v >= 0 ? pos : neg}`

function Chip({ e, panelId, label }: { e: EntityCard; panelId: string; label?: string }) {
  const Icon = ICON[e.kind] ?? Hash
  return (
    <button className="chip action" title={`${e.name} · ${e.verseCount?.toLocaleString() ?? 0} verses`} onClick={() => fbGo(panelId, e.key)}>
      <Icon size={12} strokeWidth={1.75} />{label && <span className="muted">{label}</span>}{e.name}
    </button>
  )
}

/** Entity header: kind, name, the summary facts (dates, places, aliases, coordinates) and the description. */
function Hero({ rep, facts = {}, panelId }: { rep: FactbookReport; facts?: Record<string, any>; panelId: string }) {
  const Icon = ICON[rep.kind] ?? Hash
  const books = useStore((s) => s.books)
  const [more, setMore] = useState(false)
  const rows: [string, React.ReactNode][] = []
  const add = (label: string, v: unknown) => { if (v != null && v !== '' && !(Array.isArray(v) && !v.length)) rows.push([label, v as React.ReactNode]) }
  const cards = (list?: EntityCard[]) => list?.length ? <span className="chips flat">{list.map((e) => <Chip key={e.key} e={e} panelId={panelId} />)}</span> : null
  const one = (e?: EntityCard | null) => (e ? <Chip e={e} panelId={panelId} /> : null)
  let desc = ''
  // Theographic place aliases can arrive as unresolved Airtable record ids ("recX46u00iXp2HIOW"): drop those
  const aliasList = (Array.isArray(facts.aliases) ? facts.aliases.map(String) : typeof facts.aliases === 'string' ? facts.aliases.split(/\s*,\s*/) : [])
    .filter((a) => a && !/^rec[A-Za-z0-9]{14}$/.test(a))
  const aliases = aliasList.length ? aliasList.join(', ') : undefined
  if (rep.kind === 'person') {
    add('Also called', aliases)
    add('Gender', facts.gender)
    add('Born', [facts.birthYear, one(facts.birthPlace)].filter(Boolean).length ? <span className="row-gap">{facts.birthYear}{one(facts.birthPlace)}</span> : null)
    add('Died', [facts.deathYear, one(facts.deathPlace)].filter(Boolean).length ? <span className="row-gap">{facts.deathYear}{one(facts.deathPlace)}</span> : null)
    desc = facts.description
  } else if (rep.kind === 'place') {
    add('Type', facts.featureType)
    add('Also called', aliases)
    if (facts.latitude != null && facts.longitude != null) {
      const { latitude: la, longitude: lo } = facts
      add('Location', (
        <span className="row-gap">
          <span className="mono">{coord(la, 'N', 'S')}, {coord(lo, 'E', 'W')}</span>
          <a className="link-btn" href={`https://www.openstreetmap.org/?mlat=${la}&mlon=${lo}#map=9/${la}/${lo}`} target="_blank" rel="noreferrer">
            Open in map <ExternalLink size={12} strokeWidth={1.75} />
          </a>
        </span>
      ))
    }
    add('Part of', cards(facts.partOf))
    desc = facts.description
  } else if (rep.kind === 'event') {
    add('Date', facts.date)
    add('Duration', facts.duration)
    add('Part of', cards(facts.partOf))
    add('After', cards(facts.predecessor))
    desc = facts.description
  } else if (rep.kind === 'lemma') {
    add('Transliteration', facts.translit && <em>{facts.translit}</em>)
    add('Gloss', facts.gloss)
    add('Strong’s', facts.strongs && <span className="chip">{facts.strongs}</span>)
    desc = plain(facts.excerpt ?? facts.definition ?? '')
  } else if (rep.kind === 'book') {
    add('Testament', facts.testament)
    add('Chapters', facts.chapters)
    add('Verses', facts.verses?.toLocaleString())
  } else if (rep.kind === 'topic') {
    add('Subheadings', facts.headings?.toLocaleString())
    add('References', facts.references?.toLocaleString())
    add('Source', facts.source)
  }
  const bookNum = rep.kind === 'book' ? Number(rep.key.split(':')[1]) : 0
  const hebrew = rep.kind === 'lemma' && /^H/.test(facts.strongs ?? '')
  desc = clean(desc ?? '')
  return (
    <div className="fb-hero">
      <span className="eyebrow row-gap"><Icon size={12} strokeWidth={2} />{rep.kind === 'lemma' ? 'word' : rep.kind}</span>
      <h2 className={rep.kind === 'lemma' ? `guide-title script${hebrew ? ' hebrew' : ''}` : 'guide-title'}>{rep.name}</h2>
      {facts.verseCount != null && <span className="muted small">Mentioned in {facts.verseCount.toLocaleString()} verses</span>}
      {rows.length > 0 && (
        <dl className="fb-facts">
          {rows.map(([k, v]) => <div key={k} className="fb-fact"><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
      )}
      {desc && (
        <>
          <p className="fb-desc" data-clamped={!more && desc.length > 420}>{desc}</p>
          {desc.length > 420 && <button className="link-btn small" onClick={() => setMore(!more)}>{more ? 'Show less' : 'Show more'}</button>}
        </>
      )}
      <div className="row-gap fb-actions">
        {rep.kind === 'lemma' && facts.strongs && (
          <button className="btn small-btn" onClick={() => openGuide('word', { word: { strongs: facts.strongs, lemma: facts.lemma } })}>
            <Languages size={14} strokeWidth={1.75} />Bible Word Study
          </button>
        )}
        {bookNum > 0 && (
          <>
            <button className="btn small-btn" onClick={() => openBible(undefined, { book: bookNum, chapter: 1 })}><BookOpen size={14} strokeWidth={1.75} />Read {books[bookNum - 1]?.name}</button>
            <button className="btn small-btn" onClick={() => openGuide('passage', { ref: { book: bookNum, chapter: 1 } })}><Compass size={14} strokeWidth={1.75} />Passage Guide</button>
          </>
        )}
      </div>
    </div>
  )
}

// ---- section renderers --------------------------------------------------------------------

const FbVerses = ({ data, panelId }: SectionProps) => (
  <div className="g-verses">
    {data.items.map((v: RefItem, i: number) => (
      <div key={i} className="g-verse">
        <div className="g-verse-head"><RefLink item={v} panelId={panelId} preview={false} /></div>
        {v.text && <p className="g-verse-text">{v.text}</p>}
      </div>
    ))}
  </div>
)

const RELATION_ORDER = ['father', 'mother', 'spouse', 'sibling', 'half-sibling', 'child']
function Family({ data, panelId }: SectionProps) {
  const groups = new Map<string, EntityCard[]>()
  for (const e of data.items as EntityCard[]) groups.set(e.relation ?? 'related', [...(groups.get(e.relation ?? 'related') ?? []), e])
  const order = [...groups.keys()].sort((a, b) => (RELATION_ORDER.indexOf(a) + 99) % 99 - (RELATION_ORDER.indexOf(b) + 99) % 99)
  return (
    <div className="g-stack tight">
      {order.map((rel) => (
        <div key={rel} className="g-entity-row wide">
          <span className="muted small g-entity-kind">{rel === 'child' ? 'children' : rel === 'sibling' ? 'siblings' : rel}</span>
          <div className="chips flat">{groups.get(rel)!.map((e) => <Chip key={e.key} e={e} panelId={panelId} />)}</div>
        </div>
      ))}
    </div>
  )
}

/** Events in timeline order: date column, a rail with dots, name + verse count. */
const Timeline = ({ data, panelId }: SectionProps) => (
  <ol className="fb-timeline">
    {(data.items as EntityCard[]).map((e) => (
      <li key={e.key}>
        <span className="fb-date">{e.date ?? '—'}</span>
        <span className="fb-dot" aria-hidden />
        <button className="fb-event" onClick={() => fbGo(panelId, e.key)}>
          <span>{e.name}</span>
          <span className="muted small">{(e.count ?? e.verseCount)?.toLocaleString()} {e.count != null ? 'here' : 'verses'}</span>
        </button>
      </li>
    ))}
  </ol>
)

const Cards = ({ data, panelId }: SectionProps) => (
  <div className="chips flat">
    {(data.items as EntityCard[]).map((e) => (
      <span key={e.key} className="fb-card-chip">
        <Chip e={e} panelId={panelId} />
        {e.count != null && <span className="muted small">{e.count}</span>}
      </span>
    ))}
  </div>
)

const WordStudyLinks = ({ data }: SectionProps) => (
  <div className="chips flat">
    {data.items.map((s: { key: string; section: string; title: string }) => (
      <button key={s.section} className="chip action" onClick={() => openGuide('word', { word: { strongs: s.key } })}>
        <Languages size={12} strokeWidth={1.75} />{s.title}
      </button>
    ))}
  </div>
)

/** Nave's subheadings: title (indented by level), its references, then the topics it points to. */
type Heading = { title: string; level: number; refs: RefItem[]; see: EntityCard[] }
const Outline = ({ data, panelId }: SectionProps) => (
  <div className="g-stack tight">
    {(data.items as Heading[]).map((h, i) => (
      <div key={i} className="g-xref" style={{ paddingLeft: (h.level - 1) * 14 }}>
        {h.title && <div className="g-xref-source">{h.title}</div>}
        {(h.refs.length > 0 || h.see.length > 0) && (
          <div className="g-reflist">
            {h.refs.map((r) => <RefLink key={refKey(r.ref)} item={r} panelId={panelId} />)}
            {h.see.length > 0 && <span className="row-gap"><span className="muted small">See</span>{h.see.map((e) => <Chip key={e.key} e={e} panelId={panelId} />)}</span>}
          </div>
        )}
      </div>
    ))}
  </div>
)

const FB_RENDERERS: Record<string, (p: SectionProps) => React.ReactNode> = {
  keyverses: FbVerses,
  mentions: FbVerses,
  family: Family,
  events: Timeline,
  bookevents: Timeline,
  places: Cards,
  people: Cards,
  bookpeople: Cards,
  bookplaces: Cards,
  wordstudy: WordStudyLinks,
  outline: Outline,
  related: Cards,
  yournotes: NoteRows,
  yourcitations: PageRows,
  yourmentions: PageRows,
}

// ---- entry box + empty state ---------------------------------------------------------------

function EntryBox({ display, onPick }: { display: string; onPick: (key: string) => void }) {
  const [q, setQ] = useState<string | null>(null)
  const [items, setItems] = useState<FactbookSuggestion[]>([])
  const [index, setIndex] = useState(0)
  const [miss, setMiss] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    setIndex(0)
    setMiss(false)
    const text = q?.trim() ?? ''
    if (!text || text === display) return setItems([])
    const ac = new AbortController()
    const t = setTimeout(() => api.factbookSuggest(text, ac.signal).then(setItems).catch(() => {}), 110)
    return () => { clearTimeout(t); ac.abort() }
  }, [q, display])
  const finish = (key: string) => { onPick(key); setQ(null); input.current?.blur() }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { setQ(null); input.current?.blur() }
    else if (e.key === 'Enter') { if (items[index]) finish(items[index].key); else if (q?.trim() && q.trim() !== display) setMiss(true) }
    else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && items.length) {
      e.preventDefault()
      setIndex((i) => (i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length)
    }
  }
  return (
    <div className="key-field" ref={box} data-editing={q !== null} data-bad={miss}>
      <Search size={14} strokeWidth={1.75} />
      <input ref={input} value={q ?? display} spellCheck={false} aria-label="Factbook entry" placeholder="Person, place, event, topic, book or word"
        onFocus={(e) => { setQ(display); e.currentTarget.select() }} onBlur={() => setQ(null)}
        onChange={(e) => setQ(e.target.value)} onKeyDown={onKey} />
      <Popover open={q !== null && (items.length > 0 || miss)} anchor={box.current} className="key-suggest">
        <div className="menu" role="listbox">
          {miss && <p className="muted pad">Nothing in the Factbook by that name.</p>}
          {items.map((s, i) => {
            const Icon = ICON[s.kind] ?? Hash
            return (
              <button key={s.key} role="option" aria-selected={i === index} className="menu-item tall go-item"
                onPointerDown={(e) => e.preventDefault()} onPointerMove={() => i !== index && setIndex(i)} onClick={() => finish(s.key)}>
                <Icon size={15} strokeWidth={1.75} />
                <span className="stack"><span>{s.name}</span><span className="muted small">{s.detail}</span></span>
              </button>
            )
          })}
        </div>
      </Popover>
    </div>
  )
}

const STARTERS = ['person:Paul', 'person:David', 'place:Jerusalem', 'person:Moses', 'lemma:G26', 'book:45', 'topic:Faith']
function FactbookHome({ onPick }: { onPick: (key: string) => void }) {
  return (
    <div className="guide-hero">
      <span className="eyebrow">Factbook</span>
      <h2 className="guide-title">People, places, events, topics and words</h2>
      <div className="empty">
        <p>Type a name above, select a word in a linked Bible, or start with one of these:</p>
        <div className="chips flat">
          {STARTERS.map((k) => (
            <button key={k} className="chip action" onClick={() => onPick(k)}>
              <BookMarked size={12} strokeWidth={1.75} />{k.replace(/^\w+:/, '').replace(/^G26$/, 'ἀγάπη').replace(/^45$/, 'Romans')}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
