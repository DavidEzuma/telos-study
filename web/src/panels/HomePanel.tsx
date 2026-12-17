import { BookOpen, CalendarDays, Compass, GripVertical, LayoutGrid, ListChecks, NotebookPen, RotateCcw, Search } from 'lucide-react'
import { Reorder, useMotionValue } from 'motion/react'
import type { ReactNode } from 'react'
import { fmtRef, openGo, setFlyout, setSettings, useStore } from '../store'
import { MagneticButton } from '../ui/controls'
import { useVelocityTilt } from '../ui/effects'
import { currentRef, loadLayout, navigate, openBible, openGuide, restoreLast } from '../workspace'

// Placeholders until the Phase 4 dashboard; order is draggable and remembered.
const CARDS: Record<string, { icon: ReactNode; title: string; body: string; phase: string }> = {
  plan: { icon: <CalendarDays size={18} strokeWidth={1.75} />, title: 'Reading plan', body: 'Today’s reading and your progress will appear here.', phase: 'Phase 4' },
  notes: { icon: <NotebookPen size={18} strokeWidth={1.75} />, title: 'Recent notes', body: 'Notes and highlights anchored to the passages you study.', phase: 'Phase 3' },
  lists: { icon: <ListChecks size={18} strokeWidth={1.75} />, title: 'Passage lists', body: 'Collect verses from searches and selections.', phase: 'Phase 4' },
}

function greeting() {
  const h = new Date().getHours()
  return h < 5 ? 'Good evening' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

export function HomePanel() {
  const books = useStore((s) => s.books)
  const settings = useStore((s) => s.settings)
  const layouts = useStore((s) => s.layouts)
  useStore((s) => s.settings.lastRef) // re-render when the reading position moves
  const ref = currentRef()
  const order = [...new Set([...(settings.homeCards ?? []), ...Object.keys(CARDS)])].filter((id) => CARDS[id])
  const sorted = [...layouts].sort((a, b) => +b.pinned - +a.pinned)

  return (
    <div className="panel">
      <div className="panel-body">
        <div className="home">
          <p className="eyebrow">{new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</p>
          <h1 className="home-title">{greeting()}.</h1>

          <button className="continue card" onClick={() => navigate(ref)}>
            <span className="eyebrow">Continue reading</span>
            <span className="continue-ref">{fmtRef(ref, books)}</span>
            <span className="muted">Pick up where you left off</span>
          </button>

          <div className="home-actions">
            <MagneticButton primary onClick={() => openBible()}><BookOpen size={16} strokeWidth={1.75} />Open Bible</MagneticButton>
            <MagneticButton onClick={() => openGuide('passage', { ref })}><Compass size={16} strokeWidth={1.75} />Passage Guide</MagneticButton>
            <MagneticButton onClick={() => openGo()}><Search size={16} strokeWidth={1.75} />Go to…</MagneticButton>
            <MagneticButton onClick={() => setFlyout('layouts')}><LayoutGrid size={16} strokeWidth={1.75} />Layouts</MagneticButton>
          </div>

          <h3 className="section-title">Layouts</h3>
          <div className="home-layouts">
            <button className="list-row" onClick={() => restoreLast()}>
              <RotateCcw size={16} strokeWidth={1.75} /><span>Restore last session</span>
            </button>
            {sorted.map((l) => (
              <button key={l.name} className="list-row" onClick={() => loadLayout(l.name)}>
                <LayoutGrid size={16} strokeWidth={1.75} /><span>{l.name}</span>
                <span className="muted small">{l.pinned ? 'Pinned' : l.builtin ? 'Built-in' : ''}</span>
              </button>
            ))}
          </div>

          <h3 className="section-title">Coming up <span className="muted small">— drag to reorder</span></h3>
          <Reorder.Group as="div" axis="x" className="home-cards" values={order} onReorder={(v) => setSettings({ homeCards: v as string[] })}>
            {order.map((id) => <HomeCard key={id} id={id} />)}
          </Reorder.Group>
        </div>
      </div>
    </div>
  )
}

function HomeCard({ id }: { id: string }) {
  const x = useMotionValue(0)
  const rotate = useVelocityTilt(x)
  const c = CARDS[id]
  return (
    <Reorder.Item as="div" value={id} className="card home-card" style={{ x, rotate }} whileDrag={{ scale: 1.03, zIndex: 2 }}>
      <div className="home-card-head">{c.icon}<GripVertical className="grip" size={14} strokeWidth={1.75} /></div>
      <strong>{c.title}</strong>
      <p className="muted">{c.body}</p>
      <span className="chip plain">{c.phase}</span>
    </Reorder.Item>
  )
}
