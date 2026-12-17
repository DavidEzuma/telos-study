// Left rail (narrow / wide) and its origin-aware flyouts: Bibles, Layouts, Settings.
import {
  BookMarked, BookOpen, CalendarCheck, Compass, Copy, GitCompareArrows, Home, Info, KeyRound, Languages, LayoutGrid, Library, ListOrdered,
  PanelLeftClose, PanelLeftOpen, Pencil, PowerOff, RotateCcw, Search, Settings as SettingsIcon, Sparkles, StickyNote, TextSearch, Trash2,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, usingMock } from '../api/client'
import { StyleManager } from '../panels/NotesPanel'
import { bumpMarks, fmtRef, loadNotebooks, loadStyles, openGo, set, setFlyout, setSettings, useStore, type Flyout } from '../store'
import type { LayoutMeta, PanelKind, SyncStatus } from '../types'
import { HoldButton, ProgressButton, Segmented, Toggle } from '../ui/controls'
import { LiquidHeart } from '../ui/effects'
import { GlideIndicator } from '../ui/GlideIndicator'
import { Popover } from '../ui/Popover'
import {
  currentRef, deleteLayout, loadLayout, openAssistant, openBible, openCompare, openCopy, openGuide, openHome, openTool, refreshLayouts, renameLayout,
  restoreLast, saveLayout, togglePin,
} from '../workspace'

const ITEMS = [
  { id: 'home', icon: Home, label: 'Home' },
  { id: 'go', icon: Search, label: 'Go', hint: 'Ctrl+K' },
  { id: 'bibles', icon: BookOpen, label: 'Bibles' },
  { id: 'layouts', icon: LayoutGrid, label: 'Layouts' },
  { id: 'guides', icon: Compass, label: 'Guides', hint: 'Ctrl+G' },
  { id: 'search', icon: TextSearch, label: 'Search', hint: 'Ctrl+Shift+F' },
  { id: 'factbook', icon: BookMarked, label: 'Factbook' },
  { id: 'info', icon: Info, label: 'Information' },
  { id: 'notes', icon: StickyNote, label: 'Notes' },
  { id: 'passageList', icon: ListOrdered, label: 'Passage Lists' },
  { id: 'library', icon: Library, label: 'Library' },
  { id: 'plans', icon: CalendarCheck, label: 'Reading Plans', hint: 'Ctrl+Shift+L' },
  { id: 'compare', icon: GitCompareArrows, label: 'Compare', hint: 'Ctrl+Shift+E' },
  { id: 'copy', icon: Copy, label: 'Copy Verses', hint: 'Ctrl+Shift+C' },
  { id: 'assistant', icon: Sparkles, label: 'Assistant', hint: 'Ctrl+Shift+A' },
]
// rail item lit for the active panel kind
const KIND_ITEM: Record<string, string> = {
  home: 'home', bible: 'bibles', passageGuide: 'guides', wordStudy: 'guides', search: 'search', factbook: 'factbook', info: 'info',
  notes: 'notes', passageList: 'passageList', library: 'library', book: 'library', plans: 'plans', compare: 'compare', copy: 'copy',
  assistant: 'assistant',
}
const TOOLS = new Set(['search', 'factbook', 'info', 'notes', 'passageList', 'library', 'plans'])
const OPENERS: Record<string, () => void> = { compare: () => openCompare(), copy: () => openCopy(), assistant: () => openAssistant() }

export function Rail() {
  const wide = useStore((s) => s.settings.railWide)
  const flyout = useStore((s) => s.flyout)
  const goOpen = useStore((s) => s.go.open)
  const activeKind = useStore((s) => s.activeKind)
  const refs = useRef<Record<string, HTMLButtonElement | null>>({})
  const active = flyout ?? (goOpen ? 'go' : KIND_ITEM[activeKind ?? ''] ?? null)
  const click = (id: string) => {
    if (id === 'home') { setFlyout(null); openHome() }
    else if (id === 'go') openGo()
    else if (TOOLS.has(id)) { setFlyout(null); openTool(id as PanelKind) }
    else if (OPENERS[id]) { setFlyout(null); OPENERS[id]() }
    else setFlyout(flyout === id ? null : (id as Flyout))
  }
  const item = (it: { id: string; icon: typeof Home; label: string; hint?: string }) => (
    <button
      key={it.id}
      ref={(el) => { refs.current[it.id] = el }}
      className="rail-item"
      data-active={active === it.id}
      aria-label={it.label}
      title={it.hint ? `${it.label} (${it.hint})` : it.label}
      onClick={() => click(it.id)}
    >
      <it.icon size={18} strokeWidth={1.75} />
      <span className="rail-label">{it.label}</span>
    </button>
  )
  const close = () => setFlyout(null)
  return (
    <nav className="rail" data-wide={wide} aria-label="Main">
      <div className="brand"><span className="brand-mark">τ</span><span className="brand-name">Telos</span></div>
      <div className="rail-items">
        {ITEMS.map(item)}
        <span className="spacer" />
        {item({ id: 'settings', icon: SettingsIcon, label: 'Settings' })}
        <button className="rail-item" aria-label={wide ? 'Collapse rail' : 'Expand rail'} title={wide ? 'Collapse rail' : 'Expand rail'}
          onClick={() => setSettings({ railWide: !wide })}>
          {wide ? <PanelLeftClose size={18} strokeWidth={1.75} /> : <PanelLeftOpen size={18} strokeWidth={1.75} />}
          <span className="rail-label">Collapse</span>
        </button>
        {/* after the items: its layout effect must run once their refs are attached */}
        <GlideIndicator axis="y" className="rail-indicator" watch={active} getTarget={() => (active ? refs.current[active] : null)} />
      </div>
      <Popover open={flyout === 'bibles'} anchor={refs.current.bibles ?? null} side="right" onClose={close}><BiblesFlyout /></Popover>
      <Popover open={flyout === 'layouts'} anchor={refs.current.layouts ?? null} side="right" onClose={close}><LayoutsFlyout /></Popover>
      <Popover open={flyout === 'guides'} anchor={refs.current.guides ?? null} side="right" onClose={close}><GuidesFlyout /></Popover>
      <Popover open={flyout === 'settings'} anchor={refs.current.settings ?? null} side="right" align="end" onClose={close}><SettingsFlyout /></Popover>
    </nav>
  )
}

function BiblesFlyout() {
  const bibles = useStore((s) => s.bibles)
  return (
    <div className="flyout">
      <div className="flyout-title">Bibles</div>
      <div className="menu">
        {bibles.map((b) => (
          <button key={b.id} className="menu-item tall" onClick={() => { openBible(b.id); setFlyout(null) }}>
            <span className="menu-key">{b.id}</span>
            <span className="stack"><span>{b.name}</span>{b.hasTokens && <span className="muted small">Original language · word data</span>}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

function GuidesFlyout() {
  useStore((s) => s.settings.lastRef)
  const open = (fn: () => void) => { fn(); setFlyout(null) }
  return (
    <div className="flyout">
      <div className="flyout-title">Guides</div>
      <div className="menu">
        <button className="menu-item tall" onClick={() => open(() => openGuide('passage', { ref: currentRef() }))}>
          <Compass size={16} strokeWidth={1.75} />
          <span className="stack"><span>Passage Guide</span><span className="muted small">Commentaries, cross references, key words · {fmtRef(currentRef())}</span></span>
        </button>
        <button className="menu-item tall" onClick={() => open(() => openGuide('word'))}>
          <Languages size={16} strokeWidth={1.75} />
          <span className="stack"><span>Bible Word Study</span><span className="muted small">Definition, translations, usage of a Hebrew or Greek word</span></span>
        </button>
      </div>
    </div>
  )
}

function LayoutsFlyout() {
  const layouts = useStore((s) => s.layouts)
  const current = useStore((s) => s.layoutName)
  const [query, setQuery] = useState('')
  const [name, setName] = useState(() => (layouts.find((l) => l.name === current && !l.builtin) ? current! : ''))
  const [renaming, setRenaming] = useState<string | null>(null)
  const shown = layouts.filter((l) => l.name.toLowerCase().includes(query.trim().toLowerCase()))
  const pinned = shown.filter((l) => l.pinned)
  const taken = layouts.some((l) => l.builtin && l.name.toLowerCase() === name.trim().toLowerCase())
  const load = (n: string) => { loadLayout(n); setFlyout(null) }

  const row = (l: LayoutMeta) => (
    <div key={l.name} className="layout-row" data-current={l.name === current}>
      {renaming === l.name ? (
        <input className="input" autoFocus defaultValue={l.name} aria-label="Layout name" onBlur={() => setRenaming(null)}
          onKeyDown={(e) => {
            const to = e.currentTarget.value.trim()
            if (e.key === 'Escape') { e.stopPropagation(); setRenaming(null) }
            if (e.key === 'Enter' && to && to !== l.name) renameLayout(l.name, to).finally(() => setRenaming(null))
          }} />
      ) : (
        <button className="layout-name" onClick={() => load(l.name)}>
          <LayoutGrid size={16} strokeWidth={1.75} /><span>{l.name}</span>
        </button>
      )}
      <button className="icon-btn small" aria-pressed={l.pinned} aria-label={`Pin ${l.name}`} title="Pin to top" onClick={() => togglePin(l.name)}>
        <LiquidHeart on={l.pinned} />
      </button>
      {!l.builtin && (
        <>
          <button className="icon-btn small" aria-label={`Rename ${l.name}`} title="Rename" onClick={() => setRenaming(l.name)}><Pencil size={14} strokeWidth={1.75} /></button>
          <HoldButton label="Delete layout" onConfirm={() => deleteLayout(l.name)}><Trash2 size={14} strokeWidth={1.75} /></HoldButton>
        </>
      )}
    </div>
  )

  return (
    <div className="flyout layouts-flyout">
      <div className="flyout-title">Layouts</div>
      <div className="save-row">
        <input className="input" placeholder="Save current layout as…" value={name} aria-label="New layout name" onChange={(e) => setName(e.target.value)} />
        <ProgressButton disabled={!name.trim() || taken} onClick={() => saveLayout(name.trim())}>Save</ProgressButton>
      </div>
      <div className="search-row">
        <Search size={14} strokeWidth={1.75} />
        <input placeholder="Find a layout" value={query} aria-label="Find a layout" onChange={(e) => setQuery(e.target.value)} />
      </div>
      <div className="flyout-scroll">
        {pinned.length > 0 && <><div className="menu-title">Pinned</div>{pinned.map(row)}</>}
        <div className="menu-title">All layouts</div>
        {shown.filter((l) => !l.pinned).map(row)}
        {!shown.length && <p className="muted pad">No layouts match.</p>}
      </div>
      <button className="list-row foot" onClick={() => { restoreLast(); setFlyout(null) }}>
        <RotateCcw size={16} strokeWidth={1.75} /><span>Restore last session</span>
      </button>
    </div>
  )
}

function SettingsFlyout() {
  const s = useStore((st) => st.settings)
  const plain = useStore((st) => st.bibles).filter((b) => !b.hasTokens)
  return (
    <div className="flyout settings-flyout">
      <div className="flyout-title">Settings</div>
      <div className="setting">
        <span>Default Bible<small>New Bible panels, Home and Copy</small></span>
        <select className="input select" aria-label="Default Bible" value={s.defaultBible ?? plain[0]?.id ?? ''}
          onChange={(e) => setSettings({ defaultBible: e.target.value })}>
          {plain.map((b) => <option key={b.id} value={b.id}>{b.id} · {b.name}</option>)}
        </select>
      </div>
      <div className="setting">
        <span>Theme</span>
        <Segmented label="Theme" value={s.theme} onChange={(theme) => setSettings({ theme })}
          options={[{ value: 'system', label: 'System' }, { value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }]} />
      </div>
      <div className="setting">
        <span>Wide rail<small>Show labels beside the icons</small></span>
        <Toggle label="Wide rail" checked={s.railWide} onChange={(railWide) => setSettings({ railWide })} />
      </div>
      <div className="setting">
        <span>Reduce motion<small>{s.reducedMotion === 'on' ? 'Animations are off' : 'Follows your system setting'}</small></span>
        <Toggle label="Reduce motion" checked={s.reducedMotion === 'on'} onChange={(on) => setSettings({ reducedMotion: on ? 'on' : 'system' })} />
      </div>
      <SyncSection />
      <div className="menu-title">Highlight styles</div>
      <StyleManager />
      <p className="muted small pad">Telos Study · Phase 5{usingMock ? ' · mock data' : ''}</p>
    </div>
  )
}

/** End-to-end-encrypted sync (telos/sync.py). The phrase is shown only right after turning sync on, or on request. */
function SyncSection() {
  const [st, setSt] = useState<SyncStatus | null>(null)
  const [phrase, setPhrase] = useState('')
  const [copied, setCopied] = useState(false)
  const [joinOpen, setJoinOpen] = useState(false)
  const [input, setInput] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { api.syncStatus().then(setSt, () => {}) }, [])
  const act = async <T,>(fn: () => Promise<T>) => {
    setError('')
    try { return await fn() } catch (e) { setError((e as Error).message); throw e }
  }
  const synced = (s: SyncStatus) => {
    setSt(s)
    if (!s.changed) return
    loadStyles(); loadNotebooks(); bumpMarks(); refreshLayouts().catch(() => {})
    api.settings().then((x) => set((p) => ({ settings: { ...p.settings, ...x } })), () => {})
  }
  if (!st) return null
  const when = st.running ? 'Syncing…' : st.lastSync ? `Last synced ${new Date(st.lastSync).toLocaleString()}` : 'Not synced yet'
  return (
    <>
      <div className="menu-title">Sync</div>
      {st.on ? (
        <>
          <div className="setting">
            <span>Sync between devices<small>{when}</small></span>
            <ProgressButton onClick={() => act(api.syncNow).then(synced)}>Sync now</ProgressButton>
          </div>
          <div className="setting">
            <span>Sync phrase<small>Enter it on your other devices</small></span>
            <button className="btn" onClick={() => (phrase ? setPhrase('') : act(api.syncPhrase).then((r) => setPhrase(r.phrase), () => {}))}>
              <KeyRound size={14} strokeWidth={1.75} />{phrase ? 'Hide phrase' : 'Show phrase'}
            </button>
          </div>
          <div className="setting">
            <span>Turn off<small>Forgets the phrase on this device; your data stays</small></span>
            <HoldButton label="Turn off sync" onConfirm={() => act(api.syncOff).then(() => { setPhrase(''); setSt({ ...st, on: false, lastSync: null, error: null }) }, () => {})}>
              <PowerOff size={14} strokeWidth={1.75} />
            </HoldButton>
          </div>
        </>
      ) : (
        <>
          <div className="setting">
            <span>Sync between devices<small>Notes, highlights, plans, lists, layouts and settings, end-to-end encrypted</small></span>
            <ProgressButton onClick={() => act(api.syncEnable).then((r) => {
              setPhrase(r.phrase)
              setSt({ ...st, on: true })
              setTimeout(() => api.syncStatus().then(setSt, () => {}), 3000) // the first upload runs in the background
            })}>Turn on sync</ProgressButton>
          </div>
          <div className="pad">
            <button className="link-btn" aria-expanded={joinOpen} onClick={() => setJoinOpen(!joinOpen)}><KeyRound size={14} strokeWidth={1.75} />Join with a phrase</button>
          </div>
          {joinOpen && (
            <div className="key-form pad">
              <input className="input" autoComplete="off" spellCheck={false} placeholder="XXXX-XXXX-…" aria-label="Sync phrase"
                value={input} onChange={(e) => setInput(e.target.value)} />
              <ProgressButton disabled={!input.trim()} onClick={() => act(() => api.syncJoin(input)).then((s) => { setInput(''); setJoinOpen(false); synced(s) })}>Join</ProgressButton>
              <p className="muted small">The phrase shown on the device where you turned sync on.</p>
            </div>
          )}
        </>
      )}
      {phrase && (
        <div className="key-form pad">
          <code className="mono">{phrase}</code>
          <button className="btn" onClick={() => navigator.clipboard.writeText(phrase).then(() => setCopied(true), () => {})}>
            <Copy size={14} strokeWidth={1.75} />{copied ? 'Copied' : 'Copy'}
          </button>
          <p className="muted small">Keep this phrase safe and private: anyone who has it can read your synced data. If you lose it, the synced copy cannot be recovered (the data on this device is not affected).</p>
        </div>
      )}
      {(error || (st.on && st.error)) && <p className="danger small pad">{error || st.error}</p>}
    </>
  )
}
