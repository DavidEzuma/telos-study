// Link-set badge + chooser (A/B/C, Follow, none). Used on tabs and in guide headers.
import type { DockviewPanelApi } from 'dockview-react'
import { Crosshair, Unlink } from 'lucide-react'
import { useRef, useState } from 'react'
import { followSource } from '../linking'
import { fmtRef } from '../store'
import type { LinkMode } from '../types'
import { getDock, setPanelLink, setRef } from '../workspace'
import { Popover } from './Popover'

const MODES: LinkMode[] = ['A', 'B', 'C', 'follow', null]
const label = (m: LinkMode) => (m === 'follow' ? 'Follow' : m ? `Set ${m}` : 'Not linked')

export function LinkMark({ mode }: { mode: LinkMode }) {
  return (
    <span className="link-badge" data-set={mode ?? 'none'}>
      {mode === 'follow' ? <Crosshair size={10} strokeWidth={2.25} /> : mode ?? <Unlink size={10} strokeWidth={2} />}
    </span>
  )
}

export function LinkBadge({ api, mode }: { api: DockviewPanelApi; mode: LinkMode }) {
  const [open, setOpen] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  const choose = (m: LinkMode) => {
    const panel = getDock()?.getPanel(api.id)
    if (panel) setPanelLink(panel, m)
    setOpen(false)
  }
  const src = mode === 'follow' ? followSource(api.id) : undefined
  const title = mode === 'follow' ? `Follow${src ? ` — ${src.api.title}` : ''}` : mode ? `Link set ${mode}` : 'Not linked'
  return (
    <>
      <button ref={btn} className="link-badge" data-set={mode ?? 'none'} aria-haspopup="menu" aria-label={title} title={title}
        onClick={(e) => { e.stopPropagation(); setOpen(!open) }}>
        {mode === 'follow' ? <Crosshair size={10} strokeWidth={2.25} /> : mode ?? <Unlink size={10} strokeWidth={2} />}
      </button>
      <Popover open={open} anchor={btn.current} onClose={() => setOpen(false)} align="center">
        <div className="menu" role="menu">
          <div className="menu-title">Link set</div>
          {MODES.map((m) => (
            <button key={m ?? 'none'} role="menuitemradio" aria-checked={mode === m} className="menu-item" onClick={() => choose(m)}>
              <LinkMark mode={m} />
              <span>{label(m)}</span>
              <span className="muted push">
                {m === 'follow' ? 'last active panel' : m ? fmtRef(setRef(m)) || 'empty' : ''}
              </span>
            </button>
          ))}
        </div>
      </Popover>
    </>
  )
}
