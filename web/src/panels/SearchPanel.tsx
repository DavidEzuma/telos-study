// Search (docs/SPEC.md "Search"): kind tabs (Bible / Morph / Books), query + syntax help, refinement bar
// (bibles, range, count), result views (Verses, Aligned, Grid/Analysis, Charts), paging, save as passage list.
// The search lives in panel params, so layouts restore it.
import type { IDockviewPanelProps } from 'dockview-react'
import { ArrowDown, ArrowUp, ChevronDown, CircleHelp, FileText, ListPlus, Search } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { useStore } from '../store'
import type { PanelParams, SearchHit, SearchKind, SearchResult, SearchState, SearchView } from '../types'
import { BarList, CanonBars } from '../ui/charts'
import { ProgressButton, Segmented } from '../ui/controls'
import { Handoff, SkeletonLines } from '../ui/effects'
import { Popover } from '../ui/Popover'
import { currentRef, navigateFrom, openBook } from '../workspace'
import { usePanelParams } from './hooks'
import { MoreButton } from './sections'

const KINDS: { value: SearchKind; label: string }[] = [{ value: 'bible', label: 'Bible' }, { value: 'morph', label: 'Morph' }, { value: 'books', label: 'Books' }]
const VIEWS: { value: SearchView; label: string }[] = [
  { value: 'verses', label: 'Verses' }, { value: 'aligned', label: 'Aligned' }, { value: 'grid', label: 'Analysis' }, { value: 'charts', label: 'Charts' },
]
const HELP: Record<SearchKind, [string, string][]> = {
  bible: [
    ['love God', 'all words, anywhere in the verse'],
    ['"only Son"', 'exact phrase'],
    ['faith AND works', 'AND / OR / NOT (upper case)'],
    ['(grace OR mercy) NOT law', 'group with brackets'],
    ['bapti*', 'prefix wildcard'],
  ],
  morph: [
    ['G26 · H2617A', 'Strong’s number (bare number covers variants)'],
    ['lemma:ἀγάπη', 'lemma (any non-Latin word works too)'],
    ['morph:V-AAI-*', 'morphology code, * wildcard'],
    ['gloss:love', 'English gloss'],
    ['aorist imperative passive', 'decoded parsing words, all must hold for one word'],
  ],
  books: [
    ['covenant', 'words in your imported PDFs'],
    ['"new covenant"', 'exact phrase; AND / OR / NOT, prefix*'],
  ],
}

/** Text with [start, end] spans marked. */
export function Marked({ text, spans }: { text: string; spans?: [number, number][] }) {
  if (!spans?.length) return <>{text}</>
  // spans separated only by spaces (a phrase hit) read as one mark
  const merged: [number, number][] = []
  for (const s of [...spans].sort((x, y) => x[0] - y[0])) {
    const last = merged[merged.length - 1]
    if (last && !text.slice(last[1], s[0]).trim()) last[1] = Math.max(last[1], s[1])
    else merged.push([...s])
  }
  const out: ReactNode[] = []
  let at = 0
  for (const [a, b] of merged) {
    if (a < at) continue
    out.push(text.slice(at, a), <mark key={a}>{text.slice(a, b)}</mark>)
    at = b
  }
  out.push(text.slice(at))
  return <>{out}</>
}

export function SearchPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const s: SearchState = { kind: 'bible', q: '', view: 'verses', ...p.search }
  const view: SearchView = s.kind === 'books' && (s.view === 'aligned' || s.view === 'grid') ? 'verses' : s.view ?? 'verses'
  const update = (patch: Partial<SearchState>) => panel.updateParameters({ ...p, search: { ...s, ...patch } })
  const bibles = useStore((st) => st.bibles)
  const books = useStore((st) => st.books)

  const [draft, setDraft] = useState(s.q)
  useEffect(() => setDraft(s.q), [s.q])
  const [res, setRes] = useState<SearchResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const [more, setMore] = useState(false)
  const aligned = view === 'aligned'
  const parallel = s.parallel ?? bibles.filter((b) => !b.hasTokens && !(s.bibles ?? []).includes(b.id)).map((b) => b.id).slice(0, 2)
  const query: SearchState = { ...s, view, parallel }
  const sig = JSON.stringify([s.kind, s.q, s.bibles, s.range, aligned && parallel])
  useEffect(() => {
    setError(false)
    if (!s.q.trim()) return void setRes(null)
    const ac = new AbortController()
    setLoading(true)
    api.search(query, 0, ac.signal)
      .then(setRes)
      .catch(() => { if (!ac.signal.aborted) { setRes(null); setError(true) } })
      .finally(() => { if (!ac.signal.aborted) setLoading(false) })
    return () => ac.abort()
  }, [sig])
  useEffect(() => panel.setTitle(s.q ? `Search · ${s.q}` : 'Search'), [panel, s.q])
  const loadMore = () => {
    if (!res) return
    setMore(true)
    api.search(query, res.items.length)
      .then((d) => setRes((r) => r && { ...d, items: [...r.items, ...d.items] }))
      .catch(() => {})
      .finally(() => setMore(false))
  }

  const helpBtn = useRef<HTMLButtonElement>(null)
  const [help, setHelp] = useState(false)
  const open = (h: SearchHit) => {
    if (h.ref) navigateFrom(panel.id, h.ref)
    else if (h.book != null && h.page != null) openBook(h.book, h.page)
  }
  const cur = currentRef()
  const byBook = new Map((res?.facets.byBook ?? []).map((b) => [b.book, b.count]))

  return (
    <div className="panel search-panel">
      <header className="panel-header search-head">
        <Segmented label="Search kind" value={s.kind} options={KINDS} onChange={(kind) => update({ kind, bibles: undefined })} />
        <form className="key-field search-field" data-editing onSubmit={(e) => { e.preventDefault(); update({ q: draft.trim() }) }}>
          <Search size={14} strokeWidth={1.75} />
          <input value={draft} spellCheck={false} aria-label="Search query" autoFocus={!s.q}
            placeholder={s.kind === 'morph' ? 'G26, lemma:ἀγάπη, aorist imperative…' : s.kind === 'books' ? 'Search your PDFs' : 'Search the Bible'}
            onChange={(e) => setDraft(e.target.value)} />
        </form>
        <button ref={helpBtn} className="icon-btn" aria-label="Search syntax" title="Search syntax" onClick={() => setHelp(!help)}><CircleHelp size={16} strokeWidth={1.75} /></button>
      </header>
      <Popover open={help} anchor={helpBtn.current} align="end" onClose={() => setHelp(false)}>
        <div className="flyout search-help">
          <div className="flyout-title">{KINDS.find((k) => k.value === s.kind)?.label} search syntax</div>
          {HELP[s.kind].map(([ex, what]) => (
            <button key={ex} className="help-row" onClick={() => { setDraft(ex.split(' · ')[0]); setHelp(false) }}>
              <code>{ex}</code><span className="muted small">{what}</span>
            </button>
          ))}
        </div>
      </Popover>
      <div className="search-refine">
        {s.kind !== 'books' && (
          <>
            <BiblePicker label="In" value={s.bibles ?? []} options={bibles.filter((b) => (s.kind === 'morph') === b.hasTokens).map((b) => b.id)}
              onChange={(v) => update({ bibles: v.length ? v : undefined })} empty={s.kind === 'morph' ? 'Hebrew + Greek' : 'All bibles'} />
            <RangeField value={s.range ?? ''} onChange={(range) => update({ range: range || undefined })}
              presets={['OT', 'NT', books[cur.book - 1]?.name].filter(Boolean) as string[]} />
          </>
        )}
        <span className="spacer" />
        {res && <span className="muted small search-count">{res.total.toLocaleString()} {s.kind === 'books' ? 'pages' : s.kind === 'morph' ? 'words' : 'verses'}</span>}
        {s.kind !== 'books' && res && res.total > 0 && <SaveList s={s} />}
      </div>
      <div className="search-views">
        <Segmented label="View" value={view} onChange={(v) => update({ view: v })}
          options={s.kind === 'books' ? VIEWS.filter((v) => v.value === 'verses' || v.value === 'charts').map((v) => v.value === 'verses' ? { ...v, label: 'Pages' } : v) : VIEWS} />
        {aligned && (
          <BiblePicker label="Compare" value={parallel} options={bibles.filter((b) => !b.hasTokens).map((b) => b.id)}
            onChange={(v) => update({ parallel: v })} empty="none" />
        )}
      </div>
      <div className="panel-body">
        <div className="search-results">
          {!s.q ? (
            <div className="empty">
              <p>Search the Bible text, the original-language words (Morph), or your imported books.</p>
              <div className="chips flat">
                {['love one another', '"born again"', 'grace OR mercy'].map((x) => <button key={x} className="chip action" onClick={() => update({ kind: 'bible', q: x })}>{x}</button>)}
                {['G26', 'aorist imperative'].map((x) => <button key={x} className="chip action" onClick={() => update({ kind: 'morph', q: x })}>{x}</button>)}
              </div>
            </div>
          ) : error ? (
            <div className="empty"><p>Telos could not read that search. Check the syntax (?).</p></div>
          ) : (
            <Handoff loading={loading} skeleton={<SkeletonLines widths={[30, 100, 90, 30, 100, 84, 30, 96]} />}>
              {res && !res.items.length && <div className="empty"><p>No results for “{s.q}”{s.range ? ` in ${s.range}` : ''}.</p></div>}
              {res && res.items.length > 0 && (
                <>
                  {view === 'verses' && <VerseList hits={res.items} open={open} multi={(s.bibles?.length ?? 0) !== 1} />}
                  {view === 'aligned' && <AlignedList hits={res.items} open={open} parallel={parallel} />}
                  {view === 'grid' && <Grid hits={res.items} morph={s.kind === 'morph'} open={open} />}
                  {view === 'charts' && (
                    <div className="g-stack">
                      {s.kind !== 'books' && (
                        <section className="chart-block">
                          <h4 className="section-title">By book <span className="muted small">click a bar to narrow the range</span></h4>
                          <CanonBars counts={byBook} books={books} onPick={(b) => update({ range: books[b - 1]?.name })} />
                        </section>
                      )}
                      {(res.facets.byBible?.length ?? 0) > 1 && (
                        <section className="chart-block">
                          <h4 className="section-title">By Bible</h4>
                          <BarList label="Results by Bible" total={res.total} rows={res.facets.byBible!.map((b) => ({ label: b.bible, value: b.count }))} />
                        </section>
                      )}
                      {s.kind === 'books' && (
                        <section className="chart-block">
                          <h4 className="section-title">By book</h4>
                          <BarList label="Results by imported book" total={res.total} rows={(res.facets.byResource ?? []).map((b) => ({ label: b.title, value: b.count }))} />
                        </section>
                      )}
                    </div>
                  )}
                  {res.more && view !== 'charts' && <MoreButton busy={more} onClick={loadMore} />}
                </>
              )}
            </Handoff>
          )}
        </div>
      </div>
    </div>
  )
}

function HitHead({ h, open, bible }: { h: SearchHit; open: (h: SearchHit) => void; bible?: boolean }) {
  return (
    <div className="g-verse-head">
      <button className="ref-link" onClick={() => open(h)}>{h.display ?? (h.title ? `${h.title} · p. ${h.page}` : '')}</button>
      {bible && h.bible && <span className="chip plain">{h.bible}</span>}
      {h.strongs && <span className="muted small">{h.surface} · {h.strongs} · {h.label}</span>}
    </div>
  )
}

const tokenScript = (h: SearchHit) => (h.bible === 'TAHOT' ? 'script hebrew' : h.bible === 'TAGNT' ? 'script' : '')

function VerseList({ hits, open, multi }: { hits: SearchHit[]; open: (h: SearchHit) => void; multi: boolean }) {
  return (
    <div className="g-verses">
      {hits.map((h, i) => (
        <div key={i} className="g-verse">
          <HitHead h={h} open={open} bible={multi} />
          {h.book != null && !h.ref ? (
            <p className="g-verse-text"><FileText size={13} strokeWidth={1.75} className="inline-icon" /> <Marked text={h.snippet ?? ''} spans={h.spans} /></p>
          ) : (
            <p className={`g-verse-text ${tokenScript(h)}`} dir={h.bible === 'TAHOT' ? 'rtl' : undefined}><Marked text={h.text ?? ''} spans={h.spans} /></p>
          )}
        </div>
      ))}
    </div>
  )
}

function AlignedList({ hits, open, parallel }: { hits: SearchHit[]; open: (h: SearchHit) => void; parallel: string[] }) {
  return (
    <div className="g-verses">
      {hits.map((h, i) => (
        <div key={i} className="g-verse">
          <HitHead h={h} open={open} />
          <div className="aligned" style={{ gridTemplateColumns: `repeat(${1 + parallel.length}, minmax(160px, 1fr))` }}>
            <div className="aligned-col"><span className="chip">{h.bible}</span><p className={`g-verse-text ${tokenScript(h)}`}><Marked text={h.text ?? ''} spans={h.spans} /></p></div>
            {parallel.map((b) => (
              <div key={b} className="aligned-col"><span className="chip plain">{b}</span><p className="g-verse-text">{h.parallel?.[b] ?? '—'}</p></div>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

type Col = { id: keyof SearchHit | 'ref'; label: string; mono?: boolean; script?: boolean }
const BIBLE_COLS: Col[] = [{ id: 'ref', label: 'Reference' }, { id: 'bible', label: 'Bible' }, { id: 'text', label: 'Text' }]
const MORPH_COLS: Col[] = [
  { id: 'ref', label: 'Reference' }, { id: 'surface', label: 'Word', script: true }, { id: 'lemma', label: 'Lemma', script: true },
  { id: 'strongs', label: 'Strong’s', mono: true }, { id: 'morph', label: 'Morph', mono: true }, { id: 'gloss', label: 'Gloss' }, { id: 'english', label: 'BSB' },
]

/** Grid / Analysis: sortable columns over the loaded hits (Reference sorts canonically = result order). */
function Grid({ hits, morph, open }: { hits: SearchHit[]; morph: boolean; open: (h: SearchHit) => void }) {
  const cols = morph ? MORPH_COLS : BIBLE_COLS
  const [sort, setSort] = useState<{ id: Col['id']; dir: 1 | -1 }>({ id: 'ref', dir: 1 })
  const rows = hits.map((h, i) => ({ h, i }))
  if (sort.id !== 'ref') rows.sort((a, b) => String(a.h[sort.id as keyof SearchHit] ?? '').localeCompare(String(b.h[sort.id as keyof SearchHit] ?? '')) * sort.dir || a.i - b.i)
  else if (sort.dir < 0) rows.reverse()
  return (
    <div className="grid-wrap">
      <table className="grid">
        <thead>
          <tr>
            {cols.map((c) => (
              <th key={c.id} aria-sort={sort.id === c.id ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}>
                <button onClick={() => setSort({ id: c.id, dir: sort.id === c.id ? (-sort.dir as 1 | -1) : 1 })}>
                  {c.label}{sort.id === c.id && (sort.dir > 0 ? <ArrowUp size={11} strokeWidth={2} /> : <ArrowDown size={11} strokeWidth={2} />)}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ h, i }) => (
            <tr key={i} onClick={() => open(h)}>
              {cols.map((c) => (
                <td key={c.id} className={[c.mono && 'mono', c.script && tokenScript(h), c.id === 'text' && 'wrap'].filter(Boolean).join(' ')}>
                  {c.id === 'ref' ? h.display : c.id === 'text' ? <Marked text={h.text ?? ''} spans={h.spans} /> : String(h[c.id] ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BiblePicker({ label, value, options, onChange, empty }: { label: string; value: string[]; options: string[]; onChange: (v: string[]) => void; empty: string }) {
  const [open, setOpen] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  return (
    <>
      <button ref={btn} className="btn ghost refine-btn" aria-haspopup="menu" onClick={() => setOpen(!open)}>
        <span className="muted">{label}</span>{value.length ? value.join(', ') : empty}<ChevronDown size={13} strokeWidth={1.75} />
      </button>
      <Popover open={open} anchor={btn.current} onClose={() => setOpen(false)}>
        <div className="menu" role="menu">
          {options.map((id) => (
            <label key={id} className="check-row">
              <input type="checkbox" checked={value.includes(id)} onChange={(e) => onChange(e.target.checked ? [...value, id] : value.filter((x) => x !== id))} />
              {id}
            </label>
          ))}
          {value.length > 0 && <button className="menu-item" onClick={() => { onChange([]); setOpen(false) }}>Clear ({empty})</button>}
        </div>
      </Popover>
    </>
  )
}

function RangeField({ value, onChange, presets }: { value: string; onChange: (v: string) => void; presets: string[] }) {
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])
  return (
    <div className="range-field">
      <span className="muted small">Range</span>
      <input className="input" value={draft} placeholder="Whole Bible" aria-label="Range (OT, NT, Rom, Matt-John, John 3)" spellCheck={false}
        onChange={(e) => setDraft(e.target.value)} onBlur={() => draft !== value && onChange(draft.trim())}
        onKeyDown={(e) => e.key === 'Enter' && onChange(draft.trim())} />
      {presets.map((r) => <button key={r} className="chip action" aria-pressed={value === r} onClick={() => onChange(value === r ? '' : r)}>{r}</button>)}
    </div>
  )
}

function SaveList({ s }: { s: SearchState }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState(s.q)
  const btn = useRef<HTMLButtonElement>(null)
  return (
    <>
      <button ref={btn} className="btn ghost refine-btn" onClick={() => { setName(s.range ? `${s.q} (${s.range})` : s.q); setOpen(!open) }}>
        <ListPlus size={14} strokeWidth={1.75} />Save as Passage List
      </button>
      <Popover open={open} anchor={btn.current} align="end" onClose={() => setOpen(false)}>
        <div className="flyout">
          <div className="flyout-title">New passage list</div>
          <div className="save-row">
            <input className="input" value={name} aria-label="List name" onChange={(e) => setName(e.target.value)} />
            <ProgressButton disabled={!name.trim()} onClick={() => api.createPassageList({
              name: name.trim(), search: { kind: s.kind, q: s.q, bible: s.bibles?.join(','), range: s.range },
            }).then(() => setTimeout(() => setOpen(false), 900))}>Save</ProgressButton>
          </div>
          <p className="muted small pad">Every verse in the results (up to 5,000) is added.</p>
        </div>
      </Popover>
    </>
  )
}
