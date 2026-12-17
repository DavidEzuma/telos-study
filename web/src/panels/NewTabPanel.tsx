import type { IDockviewPanelProps } from 'dockview-react'
import { BookOpen, Home, LayoutGrid, Search } from 'lucide-react'
import { fmtRef, openGo, useStore } from '../store'
import type { PanelParams } from '../types'
import { currentRef, loadLayout, openBible, openHome } from '../workspace'

/** Launcher shown by Ctrl+T / the "+" button. Opening a Bible from here replaces this tab in place. */
export function NewTabPanel({ api }: IDockviewPanelProps<PanelParams>) {
  const bibles = useStore((s) => s.bibles)
  const layouts = useStore((s) => s.layouts)
  const books = useStore((s) => s.books)
  useStore((s) => s.settings.lastRef)
  const open = (fn: () => void) => { api.setActive(); fn() }
  return (
    <div className="panel">
      <div className="panel-body">
        <div className="launcher">
          <h3 className="section-title">Open a Bible <span className="muted small">at {fmtRef(currentRef(), books)}</span></h3>
          <div className="launcher-grid">
            {bibles.map((b) => (
              <button key={b.id} className="card launcher-item" onClick={() => open(() => openBible(b.id))}>
                <BookOpen size={16} strokeWidth={1.75} />
                <strong>{b.id}</strong>
                <span className="muted small">{b.name}</span>
              </button>
            ))}
          </div>
          <h3 className="section-title">Layouts</h3>
          <div className="launcher-list">
            {layouts.map((l) => (
              <button key={l.name} className="list-row" onClick={() => loadLayout(l.name)}>
                <LayoutGrid size={16} strokeWidth={1.75} /><span>{l.name}</span>
              </button>
            ))}
          </div>
          <div className="launcher-foot">
            <button className="btn ghost" onClick={() => openGo()}><Search size={14} strokeWidth={1.75} />Go to a passage<kbd>Ctrl K</kbd></button>
            <button className="btn ghost" onClick={() => { open(openHome); api.close() }}><Home size={14} strokeWidth={1.75} />Home</button>
          </div>
        </div>
      </div>
    </div>
  )
}
