// Notes panel (notebooks sidebar, filtered/sorted note list, editor), Passage Lists panel, and the highlight-style
// manager shown in Settings. All writes bump `marks` so Bible panels repaint.
import type { IDockviewPanelProps } from 'dockview-react'
import { BookOpen, ChevronLeft, ChevronRight, ListOrdered, NotebookPen, Pencil, Play, Plus, Search, StickyNote, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { bumpMarks, fmtRef, loadNotebooks, loadStyles, useStore } from '../store'
import type { HighlightKind, HighlightStyle, Note, Notebook, PanelParams, PassageList, PassageListMeta, Ref } from '../types'
import { HoldButton } from '../ui/controls'
import { currentRef, navigateFrom } from '../workspace'
import { Markdown, NoteEditor, Swatch } from './annotations'
import { usePanelParams } from './hooks'
import { usePassageText } from './sections'

const SORTS = { updated: 'Recently edited', created: 'Newest first', oldest: 'Oldest first', title: 'Title' } as const
type Sort = keyof typeof SORTS

export function NotesPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const notebooks = useStore((s) => s.notebooks)
  const marks = useStore((s) => s.marks)
  const books = useStore((s) => s.books)
  const [book, setBook] = useState<number | null>(null) // notebook filter
  const [q, setQ] = useState('')
  const [refQ, setRefQ] = useState('')
  const [sort, setSort] = useState<Sort>('updated')
  const [notes, setNotes] = useState<Note[]>([])
  const [selected, setSelected] = useState<Note | 'new' | null>(null)
  const [badRef, setBadRef] = useState(false)

  useEffect(() => { loadNotebooks() }, [])
  useEffect(() => {
    let live = true
    const t = setTimeout(async () => {
      let ref: string | undefined
      if (refQ.trim()) {
        const r = await api.parse(refQ).catch(() => null)
        setBadRef(!r?.ok)
        if (!r?.ok) return
        ref = fmtRef(r.ref, books, true, '-')
      } else setBadRef(false)
      api.notes({ notebook: book ?? undefined, q: q.trim(), ref }).then((n) => live && setNotes(n)).catch(() => {})
    }, 150)
    return () => { live = false; clearTimeout(t) }
  }, [book, q, refQ, marks, books])

  // opened on a given note (Passage Guide "Your Notes", Factbook)
  useEffect(() => {
    if (!p.note) return
    setBook(null); setQ(''); setRefQ('')
    api.note(p.note).then(setSelected).catch(() => {})
  }, [p.note])
  // keep the open note in step with the list after saves
  useEffect(() => {
    if (selected && selected !== 'new') { const fresh = notes.find((n) => n.id === selected.id); if (fresh && fresh.updated !== selected.updated) setSelected(fresh) }
  }, [notes])

  const sorted = [...notes].sort((a, b) =>
    sort === 'title' ? (a.title || '').localeCompare(b.title || '')
      : sort === 'created' ? b.created.localeCompare(a.created)
        : sort === 'oldest' ? a.created.localeCompare(b.created) : 0)
  const nbName = (id: number | null) => notebooks.find((n) => n.id === id)?.name

  return (
    <div className="panel notes-panel">
      <div className="notes-layout">
        <aside className="nb-side">
          <div className="menu-title">Notebooks</div>
          <button className="list-row" aria-pressed={book === null} onClick={() => setBook(null)}><StickyNote size={15} strokeWidth={1.75} /><span>All notes</span></button>
          {notebooks.map((n) => <NotebookRow key={n.id} n={n} active={book === n.id} onPick={() => setBook(n.id)} />)}
          <NewNotebook />
        </aside>
        <section className="notes-list">
          <div className="notes-filters">
            <div className="search-row"><Search size={14} strokeWidth={1.75} /><input placeholder="Find in notes" value={q} aria-label="Find in notes" onChange={(e) => setQ(e.target.value)} /></div>
            <div className="row-gap">
              <input className="input" data-bad={badRef} placeholder="On passage, e.g. John 3" value={refQ} aria-label="Filter by passage" onChange={(e) => setRefQ(e.target.value)} />
              <select className="input select" value={sort} aria-label="Sort notes" onChange={(e) => setSort(e.target.value as Sort)}>
                {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </div>
          </div>
          <button className="btn primary new-note" onClick={() => setSelected('new')}><Plus size={14} strokeWidth={1.75} />New note</button>
          <div className="notes-rows">
            {sorted.map((n) => (
              <button key={n.id} className="note-row" aria-pressed={selected !== 'new' && selected?.id === n.id} onClick={() => setSelected(n)}>
                <strong>{n.title || 'Untitled note'}</strong>
                {n.body && <span className="muted small clamp-2">{n.body}</span>}
                <span className="small note-row-meta">
                  <span className="accent">{n.anchors.map((a) => a.display).join(' · ')}</span>
                  {n.notebook && <span className="chip plain">{nbName(n.notebook)}</span>}
                  <span className="muted push">{new Date(n.updated).toLocaleDateString()}</span>
                </span>
              </button>
            ))}
            {!sorted.length && <p className="muted pad">{q || refQ || book ? 'No notes match.' : 'No notes yet. Select text in a Bible and press N.'}</p>}
          </div>
        </section>
        <section className="notes-editor">
          {selected ? (
            <NoteEditor key={selected === 'new' ? `new/${marks}` : selected.id} note={selected === 'new' ? undefined : selected}
              anchors={selected === 'new' ? [{ bible: null, ref: currentRef(), display: fmtRef(currentRef(), books) }] : undefined}
              onDone={(n) => setSelected(n)} />
          ) : sorted[0] ? (
            <div className="note-read">
              <p className="muted">Choose a note to edit it.</p>
              <h3 className="guide-title">{sorted[0].title || 'Untitled note'}</h3>
              <Markdown text={sorted[0].body} />
            </div>
          ) : <div className="empty"><NotebookPen size={20} strokeWidth={1.5} /><p>Notes you write appear here, anchored to their passages.</p></div>}
        </section>
      </div>
    </div>
  )
}

function NotebookRow({ n, active, onPick }: { n: Notebook; active: boolean; onPick: () => void }) {
  const styles = useStore((s) => s.styles)
  const [edit, setEdit] = useState(false)
  const [name, setName] = useState(n.name)
  const palettes = [...new Set(styles.map((s) => s.palette))]
  const save = (patch: Partial<Notebook>) => api.putNotebook(n.id, patch).then(loadNotebooks).catch(() => {})
  if (edit) return (
    <div className="nb-edit">
      <input className="input" autoFocus value={name} aria-label="Notebook name" onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && name.trim()) { save({ name: name.trim() }); setEdit(false) } if (e.key === 'Escape') setEdit(false) }} />
      <label className="muted small">Files highlights from palette
        <select className="input select" value={n.palette ?? ''} onChange={(e) => save({ palette: e.target.value || null })}>
          <option value="">None</option>
          {palettes.map((pl) => <option key={pl} value={pl}>{pl}</option>)}
        </select>
      </label>
      <div className="row-gap">
        <button className="btn small-btn" onClick={() => { if (name.trim()) save({ name: name.trim() }); setEdit(false) }}>Done</button>
        <span className="spacer" />
        <HoldButton label="Delete notebook (its notes are kept)" onConfirm={() => api.deleteNotebook(n.id).then(() => { loadNotebooks(); bumpMarks() })}><Trash2 size={14} strokeWidth={1.75} /></HoldButton>
      </div>
    </div>
  )
  return (
    <div className="nb-row" data-active={active}>
      <button className="list-row" aria-pressed={active} onClick={onPick}>
        <NotebookPen size={15} strokeWidth={1.75} /><span>{n.name}</span>
        {n.palette && <span className="chip plain push" title="Highlights in this palette are filed here">{n.palette}</span>}
      </button>
      <button className="icon-btn small" aria-label={`Edit ${n.name}`} title="Rename, palette, delete" onClick={() => setEdit(true)}><Pencil size={13} strokeWidth={1.75} /></button>
    </div>
  )
}

function NewNotebook() {
  const [name, setName] = useState('')
  const add = () => name.trim() && api.addNotebook({ name: name.trim() }).then(() => { setName(''); loadNotebooks() }).catch(() => {})
  return (
    <div className="search-row nb-new">
      <Plus size={14} strokeWidth={1.75} />
      <input placeholder="New notebook" value={name} aria-label="New notebook name" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && add()} />
    </div>
  )
}

// ---- highlight styles (Settings) ---------------------------------------------------------

const KINDS: { value: HighlightKind; label: string }[] = [{ value: 'background', label: 'Background' }, { value: 'underline', label: 'Underline' }, { value: 'text', label: 'Text colour' }]

/** CRUD over the highlight palette: name, colour, kind, one-key shortcut. Deleting a style deletes its highlights. */
export function StyleManager() {
  const styles = useStore((s) => s.styles)
  const save = (id: number, patch: Partial<HighlightStyle>) => api.putStyle(id, patch).then(() => { loadStyles(); bumpMarks() }).catch(() => {})
  const add = () => api.addStyle({ name: 'New style', color: '#B08D3E', kind: 'background', shortcut: '', palette: styles[0]?.palette ?? 'Default' })
    .then(loadStyles).catch(() => {})
  return (
    <div className="style-manager">
      {styles.map((s) => (
        <div key={s.id} className="style-row">
          <label className="color-pick" title="Colour">
            <Swatch s={s} size={20} />
            <input type="color" value={s.color} aria-label={`${s.name} colour`} onChange={(e) => save(s.id, { color: e.target.value })} />
          </label>
          <input className="input" defaultValue={s.name} aria-label="Style name" onBlur={(e) => e.target.value.trim() && e.target.value !== s.name && save(s.id, { name: e.target.value.trim() })} />
          <select className="input select" value={s.kind} aria-label="Kind" onChange={(e) => save(s.id, { kind: e.target.value as HighlightKind })}>
            {KINDS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
          </select>
          <input className="input key-input" maxLength={1} defaultValue={s.shortcut} aria-label="Shortcut key" title="Shortcut key while text is selected"
            onBlur={(e) => e.target.value !== s.shortcut && save(s.id, { shortcut: e.target.value })} />
          <HoldButton label={`Delete ${s.name} and its highlights`} onConfirm={() => api.deleteStyle(s.id).then(() => { loadStyles(); bumpMarks() })}><X size={13} strokeWidth={1.75} /></HoldButton>
        </div>
      ))}
      <button className="btn ghost small-btn" onClick={add}><Plus size={14} strokeWidth={1.75} />Add style</button>
    </div>
  )
}

// ---- passage lists ---------------------------------------------------------------------

export function PassageListPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const books = useStore((s) => s.books)
  const [lists, setLists] = useState<PassageListMeta[]>([])
  const [list, setList] = useState<PassageList | null>(null)
  const [name, setName] = useState('')
  const [adding, setAdding] = useState('')
  const [bad, setBad] = useState(false)
  const [step, setStep] = useState<number | null>(null)
  const [renaming, setRenaming] = useState(false)
  const refresh = () => api.passageLists().then(setLists).catch(() => {})
  useEffect(() => { refresh() }, [])
  useEffect(() => {
    setStep(null)
    if (p.list) api.passageList(p.list).then(setList).catch(() => setList(null))
    else setList(null)
  }, [p.list])
  useEffect(() => panel.setTitle(list ? `Passage List · ${list.name}` : 'Passage Lists'), [panel, list?.name])

  const pick = (id: number) => panel.updateParameters({ ...p, list: id })
  const put = async (items: { ref: Ref; note?: string }[], patch: { name?: string } = {}) => {
    if (!list) return
    setList(await api.putPassageList(list.id, { ...patch, items: items as PassageList['items'] }))
    refresh()
  }
  const create = async () => {
    if (!name.trim()) return
    const l = await api.createPassageList({ name: name.trim(), items: [] })
    setName('')
    await refresh()
    pick(l.id)
  }
  const addRef = async (ref?: Ref) => {
    if (!list) return
    if (!ref) {
      const r = await api.parse(adding).catch(() => null)
      if (!r?.ok) return setBad(true)
      ref = r.ref
      setAdding('')
    }
    put([...list.items, { ref }])
  }
  const goStep = (i: number) => { if (!list?.items[i]) return; setStep(i); navigateFrom(panel.id, list.items[i].ref) }

  return (
    <div className="panel notes-panel">
      <div className="notes-layout two">
        <aside className="nb-side">
          <div className="menu-title">Passage lists</div>
          {lists.map((l) => (
            <button key={l.id} className="list-row" aria-pressed={list?.id === l.id} onClick={() => pick(l.id)}>
              <ListOrdered size={15} strokeWidth={1.75} /><span>{l.name}</span><span className="muted small push">{l.count}</span>
            </button>
          ))}
          <div className="search-row nb-new">
            <Plus size={14} strokeWidth={1.75} />
            <input placeholder="New list" value={name} aria-label="New list name" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && create()} />
          </div>
        </aside>
        <section className="pl-main">
          {!list ? (
            <div className="empty"><ListOrdered size={20} strokeWidth={1.5} /><p>Collect verses into lists: create one here, or save a search as a list.</p></div>
          ) : (
            <>
              <header className="pl-head">
                {renaming ? (
                  <input className="input" autoFocus defaultValue={list.name} aria-label="List name" onBlur={() => setRenaming(false)}
                    onKeyDown={(e) => { if (e.key === 'Enter' && e.currentTarget.value.trim()) { put(list.items, { name: e.currentTarget.value.trim() }); setRenaming(false) } if (e.key === 'Escape') setRenaming(false) }} />
                ) : <h3 className="guide-title small-title">{list.name}</h3>}
                <button className="icon-btn small" aria-label="Rename list" title="Rename" onClick={() => setRenaming(true)}><Pencil size={13} strokeWidth={1.75} /></button>
                <span className="spacer" />
                {step === null ? (
                  <button className="btn small-btn" disabled={!list.items.length} title="Open the items one after another in the linked Bible" onClick={() => goStep(0)}>
                    <Play size={13} strokeWidth={1.75} />Open all
                  </button>
                ) : (
                  <span className="row-gap stepper">
                    <button className="icon-btn small" aria-label="Previous item" disabled={step === 0} onClick={() => goStep(step - 1)}><ChevronLeft size={15} strokeWidth={1.75} /></button>
                    <span className="small">{step + 1} / {list.items.length}</span>
                    <button className="icon-btn small" aria-label="Next item" disabled={step >= list.items.length - 1} onClick={() => goStep(step + 1)}><ChevronRight size={15} strokeWidth={1.75} /></button>
                    <button className="icon-btn small" aria-label="Stop" onClick={() => setStep(null)}><X size={14} strokeWidth={1.75} /></button>
                  </span>
                )}
                <HoldButton label="Delete list" onConfirm={() => api.deletePassageList(list.id).then(() => { panel.updateParameters({ ...p, list: undefined }); refresh() })}>
                  <Trash2 size={14} strokeWidth={1.75} />
                </HoldButton>
              </header>
              <div className="row-gap pl-add">
                <button className="btn small-btn" onClick={() => addRef(currentRef())}><BookOpen size={13} strokeWidth={1.75} />Add {fmtRef(currentRef(), books)}</button>
                <span className="search-row grow" data-bad={bad}>
                  <Plus size={14} strokeWidth={1.75} />
                  <input placeholder="Add a reference" value={adding} aria-label="Add a reference" onChange={(e) => { setAdding(e.target.value); setBad(false) }}
                    onKeyDown={(e) => e.key === 'Enter' && adding.trim() && addRef()} />
                </span>
              </div>
              <div className="g-verses pl-items">
                {list.items.map((it, i) => (
                  <PlItem key={i} it={it} current={step === i} panelId={panel.id} onRemove={() => put(list.items.filter((_, j) => j !== i))} />
                ))}
                {!list.items.length && <p className="muted pad">This list is empty.</p>}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  )
}

function PlItem({ it, current, panelId, onRemove }: { it: PassageList['items'][number]; current: boolean; panelId: string; onRemove: () => void }) {
  const text = usePassageText(it.ref)
  return (
    <div className="g-verse pl-item" data-current={current}>
      <div className="g-verse-head">
        <button className="ref-link" onClick={() => navigateFrom(panelId, it.ref)}>{it.display}</button>
        {it.note && <span className="muted small">{it.note}</span>}
        <button className="icon-btn small push pl-x" aria-label={`Remove ${it.display}`} onClick={onRemove}><X size={13} strokeWidth={1.75} /></button>
      </div>
      <p className="g-verse-text clamp-3">{text || '…'}</p>
    </div>
  )
}
