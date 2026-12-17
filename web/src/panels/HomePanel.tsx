// Home dashboard (Logos "Dashboard", research §5): draggable, removable cards in 3/4/5/Auto columns, from /api/home.
import {
  ArrowDown, ArrowUp, BarChart3, BookOpen, CalendarCheck, Check, Compass, Ellipsis, GripVertical, Image as ImageIcon, LayoutGrid, Plus,
  RotateCcw, Search, Sparkles, StickyNote, Sun, Copy, Languages, X,
} from 'lucide-react'
import { motion, useDragControls, useMotionValue } from 'motion/react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { bumpMarks, fmtRef, openGo, setFlyout, setSettings, useStore } from '../store'
import type { HomeData, Plan, PlanSession, Ref } from '../types'
import { Ring } from '../ui/charts'
import { MagneticButton, Segmented } from '../ui/controls'
import { useVelocityTilt } from '../ui/effects'
import { Popover } from '../ui/Popover'
import {
  currentRef, defaultBible, loadLayout, navigate, openAssistant, openBible, openCopy, openGuide, openPlans, openTool, resolveWord, restoreLast,
} from '../workspace'

const ic = (I: typeof Sun) => <I size={16} strokeWidth={1.75} />
const CARDS: Record<string, { title: string; icon: ReactNode }> = {
  continue: { title: 'Continue reading', icon: ic(BookOpen) },
  plan: { title: 'Today’s reading', icon: ic(CalendarCheck) },
  votd: { title: 'Verse of the day', icon: ic(Sun) },
  guide: { title: 'Quick guide', icon: ic(Compass) },
  notes: { title: 'Recent notes', icon: ic(StickyNote) },
  layouts: { title: 'Layouts', icon: ic(LayoutGrid) },
  stats: { title: 'Your library', icon: ic(BarChart3) },
}
const IDS = Object.keys(CARDS)
type Cols = '3' | '4' | '5' | 'auto'

function greeting() {
  const h = new Date().getHours()
  return h < 5 ? 'Good evening' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

export function HomePanel() {
  const settings = useStore((s) => s.settings)
  const marks = useStore((s) => s.marks)
  const bibles = useStore((s) => s.bibles)
  const [data, setData] = useState<HomeData | null>(null)
  const [failed, setFailed] = useState(false)
  const load = useCallback(() => {
    api.home(defaultBible()).then((d) => { setData(d); setFailed(false) }, () => setFailed(true))
  }, [])
  useEffect(load, [load, marks, bibles.length])

  const hidden = settings.homeHidden ?? []
  const saved = [...new Set([...(settings.homeCards ?? []), ...IDS])].filter((id) => CARDS[id] && !hidden.includes(id))
  const [live, setLive] = useState<string[] | null>(null) // order while a card is being dragged
  const order = live ?? saved
  const cols: Cols = settings.homeCols ?? 'auto'
  const dragging = useRef<string | null>(null)

  const save = (ids: string[]) => setSettings({ homeCards: [...ids, ...hidden] })
  const remove = (id: string) => setSettings({ homeHidden: [...hidden, id] })
  const add = (id: string) => setSettings({ homeHidden: hidden.filter((x) => x !== id), homeCards: [...saved, id] })
  const move = (id: string, by: number) => {
    const i = saved.indexOf(id), j = i + by
    if (j < 0 || j >= saved.length) return
    const next = [...saved]
    next.splice(i, 1)
    next.splice(j, 0, id)
    save(next)
  }
  // Drag: the card under the pointer (another one) swaps places live; layout animation moves the rest.
  const onDrag = (id: string, e: PointerEvent | MouseEvent | TouchEvent) => {
    dragging.current = id
    const pt = 'clientX' in e ? e : e.touches[0]
    if (!pt) return
    const over = document.elementsFromPoint(pt.clientX, pt.clientY)
      .map((el) => el.closest<HTMLElement>('[data-card]')?.dataset.card).find((c) => c && c !== id)
    if (!over) return
    const cur = live ?? saved
    const next = cur.filter((x) => x !== id)
    next.splice(cur.indexOf(over), 0, id)
    if (next.join() !== cur.join()) setLive(next)
  }
  const onDragEnd = () => {
    if (live) save(live)
    setLive(null)
    dragging.current = null
  }

  const [adding, setAdding] = useState(false)
  const addBtn = useRef<HTMLButtonElement>(null)
  const grid = cols === 'auto' ? 'repeat(auto-fill, minmax(250px, 1fr))' : `repeat(auto-fill, minmax(max(220px, calc((100% - ${(+cols - 1) * 14}px) / ${cols})), 1fr))` // at most N; fewer when narrow

  return (
    <div className="panel">
      <div className="panel-body">
        <div className="dash">
          <div className="dash-top">
            <div>
              <p className="eyebrow">{new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</p>
              <h1 className="home-title">{greeting()}.</h1>
            </div>
            <span className="spacer" />
            <div className="dash-tools">
              <Segmented label="Columns" value={cols} onChange={(homeCols) => setSettings({ homeCols })}
                options={[{ value: '3', label: '3' }, { value: '4', label: '4' }, { value: '5', label: '5' }, { value: 'auto', label: 'Auto' }]} />
              <button ref={addBtn} className="btn" disabled={!hidden.length} aria-haspopup="menu" aria-expanded={adding}
                title={hidden.length ? 'Add a card' : 'Every card is on the page'} onClick={() => setAdding(!adding)}>
                <Plus size={14} strokeWidth={1.75} />Add card
              </button>
            </div>
          </div>
          <Popover open={adding && hidden.length > 0} anchor={addBtn.current} align="end" onClose={() => setAdding(false)}>
            <div className="menu" role="menu">
              {hidden.filter((id) => CARDS[id]).map((id) => (
                <button key={id} role="menuitem" className="menu-item" onClick={() => { add(id); setAdding(false) }}>{CARDS[id].icon}<span>{CARDS[id].title}</span></button>
              ))}
            </div>
          </Popover>

          <div className="home-actions">
            <MagneticButton primary onClick={() => openBible()}><BookOpen size={16} strokeWidth={1.75} />Open Bible</MagneticButton>
            <MagneticButton onClick={() => openGuide('passage', { ref: currentRef() })}><Compass size={16} strokeWidth={1.75} />Passage Guide</MagneticButton>
            <MagneticButton onClick={() => openGo()}><Search size={16} strokeWidth={1.75} />Go to…</MagneticButton>
            <MagneticButton onClick={() => openAssistant()}><Sparkles size={16} strokeWidth={1.75} />Ask</MagneticButton>
          </div>

          {failed && <p className="muted pad">The dashboard could not be loaded. <button className="link-btn" onClick={load}>Try again</button></p>}
          <div className="dash-grid" style={{ gridTemplateColumns: grid }}>
            {order.map((id, i) => (
              <Card key={id} id={id} first={i === 0} last={i === order.length - 1} onRemove={() => remove(id)} onMove={(by) => move(id, by)}
                onDrag={(e) => onDrag(id, e)} onDragEnd={onDragEnd}>
                <CardBody id={id} data={data} reload={load} />
              </Card>
            ))}
          </div>
          {!order.length && <p className="muted pad">All cards are removed. Use “Add card” to bring them back.</p>}
        </div>
      </div>
    </div>
  )
}

function Card({ id, first, last, children, onRemove, onMove, onDrag, onDragEnd }: {
  id: string; first: boolean; last: boolean; children: ReactNode
  onRemove: () => void; onMove: (by: number) => void; onDrag: (e: PointerEvent | MouseEvent | TouchEvent) => void; onDragEnd: () => void
}) {
  const controls = useDragControls()
  const x = useMotionValue(0)
  const rotate = useVelocityTilt(x)
  const [menu, setMenu] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  const c = CARDS[id]
  const act = (fn: () => void) => () => { setMenu(false); fn() }
  return (
    <motion.section layout="position" data-card={id} className="card dash-card" aria-label={c.title}
      drag dragListener={false} dragControls={controls} dragSnapToOrigin dragElastic={1} dragMomentum={false}
      style={{ x, rotate }} whileDrag={{ scale: 1.02, zIndex: 5, boxShadow: 'var(--shadow-2)' }}
      onDrag={(e) => onDrag(e)} onDragEnd={onDragEnd} transition={{ type: 'spring', stiffness: 500, damping: 40 }}>
      <header className="dash-head">
        <span className="dash-icon">{c.icon}</span>
        <h3>{c.title}</h3>
        <span className="spacer" />
        <button ref={btn} className="icon-btn small" aria-label={`${c.title} options`} aria-haspopup="menu" onClick={() => setMenu(!menu)}>
          <Ellipsis size={14} strokeWidth={1.75} />
        </button>
        <button className="icon-btn small grip-btn" aria-label={`Drag ${c.title}`} title="Drag to reorder" onPointerDown={(e) => controls.start(e)}>
          <GripVertical size={14} strokeWidth={1.75} />
        </button>
      </header>
      <Popover open={menu} anchor={btn.current} align="end" onClose={() => setMenu(false)}>
        <div className="menu" role="menu">
          <button role="menuitem" className="menu-item" disabled={first} onClick={act(() => onMove(-1))}><ArrowUp size={15} strokeWidth={1.75} /><span>Move earlier</span></button>
          <button role="menuitem" className="menu-item" disabled={last} onClick={act(() => onMove(1))}><ArrowDown size={15} strokeWidth={1.75} /><span>Move later</span></button>
          <button role="menuitem" className="menu-item" onClick={act(onRemove)}><X size={15} strokeWidth={1.75} /><span>Remove card</span></button>
        </div>
      </Popover>
      <div className="dash-body">{children}</div>
    </motion.section>
  )
}

function CardBody({ id, data, reload }: { id: string; data: HomeData | null; reload: () => void }) {
  if (!data) return <div className="skeleton" aria-hidden><span className="skeleton-line" style={{ width: '70%' }} /><span className="skeleton-line" style={{ width: '45%' }} /></div>
  switch (id) {
    case 'continue': return <ContinueCard data={data} />
    case 'plan': return <PlanCard plans={data.plans} reload={reload} />
    case 'votd': return <VotdCard v={data.verseOfDay} />
    case 'guide': return <GuideCard />
    case 'notes': return <NotesCard data={data} />
    case 'layouts': return <LayoutsCard />
    case 'stats': return <StatsCard stats={data.stats} />
  }
  return null
}

function ContinueCard({ data }: { data: HomeData }) {
  const books = useStore((s) => s.books)
  useStore((s) => s.settings.lastRef) // follows link set A while Home is open
  const cr = data.continueReading
  const ref = useStore.getState().settings.lastRef ?? cr?.ref ?? currentRef()
  return (
    <>
      <button className="continue-big" onClick={() => navigate(ref)}>
        <span className="continue-ref">{fmtRef(ref, books)}</span>
        <span className="muted small">{cr?.bible ?? defaultBible()} · pick up where you left off</span>
      </button>
      <div className="dash-foot">
        <button className="link-btn" onClick={() => openGuide('passage', { ref })}>Passage Guide</button>
        <button className="link-btn" onClick={() => openCopy({ ref: fmtRef(ref, books, true, '-') })}>Copy</button>
      </div>
    </>
  )
}

/** Inline checkbox: marks one plan session read (Logos card: today's reading + progress). */
export function SessionCheck({ plan, s, onDone }: { plan: Plan | number; s: PlanSession; onDone: (s: PlanSession) => void }) {
  const [busy, setBusy] = useState(false)
  const id = typeof plan === 'number' ? plan : plan.id
  return (
    <button role="checkbox" aria-checked={s.done} className="check-box" disabled={busy} aria-label={`Day ${s.day} read`}
      onClick={() => { setBusy(true); api.planDay(id, s.day, !s.done).then((r) => { onDone(r); bumpMarks() }).catch(() => {}).finally(() => setBusy(false)) }}>
      <Check size={12} strokeWidth={2.5} />
    </button>
  )
}

export const SessionRefs = ({ s }: { s: PlanSession }) => (
  <span className="session-refs">
    {s.refs.map((r, i) => <button key={i} className="ref-link" onClick={() => navigate(r.ref as Ref)}>{r.display}</button>)}
  </span>
)

function PlanCard({ plans, reload }: { plans: Plan[]; reload: () => void }) {
  if (!plans.length)
    return (
      <div className="dash-empty">
        <p className="muted">No reading plan for today.</p>
        <button className="btn" onClick={() => openPlans('new')}><Plus size={14} strokeWidth={1.75} />Start a plan</button>
      </div>
    )
  return (
    <>
      <div className="dash-list">
        {plans.slice(0, 3).map((p) => {
          const sessions = (p.due.length ? p.due : p.next ? [p.next] : []).slice(0, 3)
          return (
            <div key={p.id} className="dash-plan">
              <button className="dash-plan-head" onClick={() => openPlans(p.id)}>
                <Ring percent={p.percent} size={28} />
                <span className="stack"><strong className="clamp-1">{p.name}</strong>
                  <span className="muted small">{p.behind ? `${p.behind} behind` : p.group === 'anytime' ? 'Anytime' : `${p.done} of ${p.total}`}</span></span>
              </button>
              {sessions.map((s) => (
                <div key={s.day} className="session-row compact" data-done={s.done}>
                  <SessionCheck plan={p} s={s} onDone={reload} />
                  <span className="muted small">Day {s.day}</span>
                  <SessionRefs s={s} />
                </div>
              ))}
            </div>
          )
        })}
      </div>
      <div className="dash-foot"><button className="link-btn" onClick={() => openPlans()}>All plans</button></div>
    </>
  )
}

function VotdCard({ v }: { v: HomeData['verseOfDay'] }) {
  const ref = fmtRef(v.ref, undefined, true, '-')
  return (
    <>
      <blockquote className="votd">{v.text || 'No text in this Bible.'}</blockquote>
      <div className="dash-foot">
        <button className="ref-link" onClick={() => navigate(v.ref)}>{v.display} {v.bible}</button>
        <span className="spacer" />
        <button className="icon-btn small" aria-label="Copy verse" title="Copy verse" onClick={() => openCopy({ ref, bible: v.bible })}><Copy size={14} strokeWidth={1.75} /></button>
        <button className="icon-btn small" aria-label="Visual Copy" title="Make an image" onClick={() => openCopy({ ref, bible: v.bible, image: true })}><ImageIcon size={14} strokeWidth={1.75} /></button>
      </div>
    </>
  )
}

function GuideCard() {
  const [q, setQ] = useState('')
  const [bad, setBad] = useState(false)
  const passage = async () => {
    const p = q.trim() ? await api.parse(q) : { ok: true as const, ref: currentRef() }
    if (p.ok) openGuide('passage', { ref: p.ref }); else setBad(true)
  }
  const word = async () => {
    const w = await resolveWord(q)
    if (w) openGuide('word', { word: w }); else setBad(true)
  }
  return (
    <>
      <input className="input" value={q} data-bad={bad} placeholder="Rom 8:28, or a word: love, G26" aria-label="Passage or word"
        onChange={(e) => { setQ(e.target.value); setBad(false) }}
        onKeyDown={(e) => { if (e.key === 'Enter') api.parse(q).then((p) => (p.ok ? passage() : word())) }} />
      <div className="row-gap dash-guide-btns">
        <button className="btn" onClick={passage}><Compass size={14} strokeWidth={1.75} />Passage Guide</button>
        <button className="btn" disabled={!q.trim()} onClick={word}><Languages size={14} strokeWidth={1.75} />Word Study</button>
      </div>
      {bad && <p className="muted small">Nothing found for “{q}”.</p>}
    </>
  )
}

function NotesCard({ data }: { data: HomeData }) {
  if (!data.recentNotes.length) return <p className="muted">Notes you write on passages show up here.</p>
  return (
    <>
      <div className="dash-list">
        {data.recentNotes.map((n) => (
          <button key={n.id} className="dash-note" onClick={() => openTool('notes', { note: n.id })}>
            <strong className="clamp-1">{n.title || 'Untitled note'}</strong>
            <span className="muted small clamp-1">{n.anchors.map((a) => a.display).join(' · ') || n.body.slice(0, 60)}</span>
          </button>
        ))}
      </div>
      <div className="dash-foot"><button className="link-btn" onClick={() => openTool('notes')}>All notes</button></div>
    </>
  )
}

function LayoutsCard() {
  const layouts = useStore((s) => s.layouts)
  const pinned = layouts.filter((l) => l.pinned)
  return (
    <>
      <div className="dash-list">
        <button className="list-row" onClick={() => restoreLast()}><RotateCcw size={16} strokeWidth={1.75} /><span>Restore last session</span></button>
        {pinned.map((l) => (
          <button key={l.name} className="list-row" onClick={() => loadLayout(l.name)}><LayoutGrid size={16} strokeWidth={1.75} /><span>{l.name}</span></button>
        ))}
      </div>
      {!pinned.length && <p className="muted small">Pin layouts in the Layouts menu to keep them here.</p>}
      <div className="dash-foot"><button className="link-btn" onClick={() => setFlyout('layouts')}>All layouts</button></div>
    </>
  )
}

function StatsCard({ stats }: { stats: HomeData['stats'] }) {
  const tiles: [keyof HomeData['stats'], string, () => void][] = [
    ['bibles', 'Bibles', () => setFlyout('bibles')], ['commentaries', 'Commentaries', () => openTool('library')], ['pdfs', 'PDF books', () => openTool('library')],
    ['notes', 'Notes', () => openTool('notes')], ['highlights', 'Highlights', () => openTool('notes')], ['plans', 'Reading plans', () => openPlans()],
  ]
  return (
    <div className="stat-grid">
      {tiles.map(([k, label, go]) => (
        <button key={k} className="stat" onClick={go}><span className="stat-n">{stats[k].toLocaleString()}</span><span className="muted small">{label}</span></button>
      ))}
    </div>
  )
}
