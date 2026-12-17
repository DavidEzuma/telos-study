// Highlights and notes inside Bible panels (docs/SPEC.md "Notes, highlights, notebooks"; Phase 3 frontend notes).
// Word positions: every verse is rendered as word spans `[data-w=i]` (i = 0-based whitespace word, or token index in
// original-language bibles) inside `[data-v=n]`. A selection of whole verses becomes a canonical anchor (bible null,
// painted in every bible); a partial one is tied to this bible with startWord/endWord.
import { Eye, PenLine, Plus, StickyNote, Trash2, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { api, type NoteBody } from '../api/client'
import { bumpMarks, fmtRef, recentStyles, touchStyle, useStore } from '../store'
import type { Anchor, Highlight, HighlightStyle, Note, Ref } from '../types'
import { HoldButton, ProgressButton } from '../ui/controls'
import { navigate } from '../workspace'

export const wordsOf = (text: string) => text.match(/\S+\s*/g) ?? []

export type Point = { v: number; w: number }
export type Sel = { start: Point; end: Point; whole: boolean; text: string }

const BIG = 100000
const key = (p: Point) => p.v * BIG + p.w

/** [first, last] word keys a highlight covers inside chapter `c` (open ends clamp to the chapter). */
function cover(h: Highlight, c: number): [number, number] {
  const r = h.ref
  const sc = r.chapter, ec = r.endChapter ?? r.chapter
  const start = sc < c ? 0 : key({ v: r.verse ?? 0, w: h.startWord ?? 0 })
  const ev = r.endChapter && r.endChapter !== r.chapter ? r.endVerse : r.endVerse ?? r.verse
  const end = ec > c || ev == null ? Infinity : key({ v: ev, w: h.endWord ?? BIG - 1 })
  return [start, end]
}

/** Paint for every word of verse `v`: the newest highlight covering it (or undefined). */
export function paintVerse(hls: Highlight[], c: number, v: number, n: number): (Highlight | undefined)[] {
  const out: (Highlight | undefined)[] = Array(n).fill(undefined)
  for (const h of hls) {
    const [s, e] = cover(h, c)
    for (let w = 0; w < n; w++) { const k = key({ v, w }); if (k >= s && k <= e) out[w] = h }
  }
  return out
}

export const overlapping = (hls: Highlight[], c: number, sel: Sel) =>
  hls.filter((h) => { const [s, e] = cover(h, c); return s <= key(sel.end) && e >= key(sel.start) })

/** Inline style for a painted word. */
export const paintStyle = (h?: Highlight) => (h ? ({ '--hl': h.color } as React.CSSProperties) : undefined)

/** The word under a DOM boundary point; outside a word (verse number, margin) snaps to the verse start/end. */
function locate(node: Node, offset: number, end: boolean, root: HTMLElement): Point | null {
  let el: Element | null = node.nodeType === Node.ELEMENT_NODE
    ? ((node as Element).childNodes[end ? Math.max(0, offset - 1) : offset] as Element) ?? (node as Element)
    : node.parentElement
  if (el && el.nodeType !== Node.ELEMENT_NODE) el = el.parentElement
  const verse = el?.closest<HTMLElement>('[data-v]')
  if (!verse || !root.contains(verse)) return null
  const v = Number(verse.dataset.v)
  const word = el?.closest<HTMLElement>('[data-w]')
  if (word && verse.contains(word)) return { v, w: Number(word.dataset.w) }
  const all = verse.querySelectorAll<HTMLElement>('[data-w]')
  return { v, w: end ? Number(all[all.length - 1]?.dataset.w ?? 0) : 0 }
}

/** The current selection inside `root`, as word points; null when collapsed or elsewhere. */
export function readSelection(root: HTMLElement): (Sel & { rect: DOMRect }) | null {
  const s = getSelection()
  if (!s || s.isCollapsed || !s.rangeCount) return null
  const r = s.getRangeAt(0)
  if (!root.contains(r.commonAncestorContainer)) return null
  const start = locate(r.startContainer, r.startOffset, false, root)
  const end = locate(r.endContainer, r.endOffset, true, root)
  if (!start || !end || key(end) < key(start) || start.v < 1) return null
  const last = root.querySelectorAll<HTMLElement>(`[data-v="${end.v}"] [data-w]`)
  const whole = start.w === 0 && end.w >= Number(last[last.length - 1]?.dataset.w ?? 0)
  return { start, end, whole, text: s.toString(), rect: r.getBoundingClientRect() }
}

export const verseRef = (book: number, chapter: number, sel: Pick<Sel, 'start' | 'end'>): Ref =>
  ({ book, chapter, verse: sel.start.v, ...(sel.end.v !== sel.start.v ? { endVerse: sel.end.v } : {}) })

/** Whole verses → canonical anchor; part of a verse → this bible + word offsets. */
export function highlightBody(style: number, bible: string, book: number, chapter: number, sel: Sel) {
  const ref = verseRef(book, chapter, sel)
  return sel.whole ? { style, ref, bible: null } : { style, ref, bible, startWord: sel.start.w, endWord: sel.end.w }
}

export async function applyStyle(st: HighlightStyle, bible: string, book: number, chapter: number, sel: Sel) {
  await api.addHighlight(highlightBody(st.id, bible, book, chapter, sel))
  touchStyle(st.id)
  bumpMarks()
}

export async function removeHighlights(hs: Highlight[]) {
  await Promise.all(hs.map((h) => api.deleteHighlight(h.id)))
  bumpMarks()
}

/** A zero-size stand-in for Popover anchors that are not elements (a text selection, a pointer position). */
export const virtualAnchor = (rect: DOMRect) =>
  ({ getBoundingClientRect: () => rect, contains: () => false }) as unknown as HTMLElement

export function Swatch({ s, size = 18 }: { s: HighlightStyle; size?: number }) {
  return (
    <span className="swatch" data-kind={s.kind} style={{ '--hl': s.color, width: size, height: size } as React.CSSProperties}>
      {s.kind === 'background' ? '' : 'A'}
    </span>
  )
}

/** Floating mini-toolbar over a selection: 6 most recent styles, note, remove. Keys H / N / R / style shortcuts. */
export function SelectionToolbar({ onStyle, onNote, onRemove, canRemove }: {
  onStyle: (s: HighlightStyle) => void; onNote: () => void; onRemove: () => void; canRemove: boolean
}) {
  useStore((s) => s.styles)
  useStore((s) => s.settings.recentStyles)
  const recent = recentStyles()
  const keep = (e: React.MouseEvent) => e.preventDefault() // keep the text selection alive
  return (
    <div className="sel-toolbar" role="toolbar" aria-label="Highlight selection" onMouseDown={keep}>
      {recent.map((s, i) => (
        <button key={s.id} className="sel-style" title={`${s.name}${i === 0 ? ' (H)' : ''}${s.shortcut ? ` · ${s.shortcut}` : ''}`}
          aria-label={`Highlight ${s.name}`} onClick={() => onStyle(s)}>
          <Swatch s={s} />
        </button>
      ))}
      <span className="sel-sep" />
      <button className="icon-btn small" title="New note (N)" aria-label="New note" onClick={onNote}><StickyNote size={15} strokeWidth={1.75} /></button>
      {canRemove && (
        <HoldButton label="Remove highlight (R)" ms={900} onConfirm={onRemove}><Trash2 size={14} strokeWidth={1.75} /></HoldButton>
      )}
    </div>
  )
}

// ---- markdown (notes) ------------------------------------------------------------------

const escape = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!)
const inline = (s: string) => escape(s)
  .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  .replace(/(^|[^*])\*(?!\s)(.+?)\*/g, '$1<em>$2</em>')
  .replace(/`(.+?)`/g, '<code>$1</code>')
/** Small markdown subset for note previews: headings, lists, quotes, paragraphs, **bold**, *italic*, `code`. Escaped first. */
export function md(src: string): string {
  return src.split(/\n{2,}/).map((block) => {
    const lines = block.split('\n')
    const h = /^(#{1,3})\s+(.*)$/.exec(block)
    if (h && lines.length === 1) return `<h${h[1].length + 3}>${inline(h[2])}</h${h[1].length + 3}>`
    if (lines.every((l) => /^\s*[-*]\s+/.test(l))) return `<ul>${lines.map((l) => `<li>${inline(l.replace(/^\s*[-*]\s+/, ''))}</li>`).join('')}</ul>`
    if (lines.every((l) => /^\s*\d+[.)]\s+/.test(l))) return `<ol>${lines.map((l) => `<li>${inline(l.replace(/^\s*\d+[.)]\s+/, ''))}</li>`).join('')}</ol>`
    if (lines.every((l) => l.startsWith('>'))) return `<blockquote>${lines.map((l) => inline(l.replace(/^>\s?/, ''))).join('<br>')}</blockquote>`
    return `<p>${lines.map(inline).join('<br>')}</p>`
  }).join('')
}
export const Markdown = ({ text }: { text: string }) => <div className="md" dangerouslySetInnerHTML={{ __html: md(text) }} />

// ---- note editor -------------------------------------------------------------------------

type Draft = { bible: string | null; ref: Ref; display: string }

/**
 * Title, markdown body (edit/preview), notebook, anchors (add by reference, remove, click to navigate).
 * Key it by note id in the parent: state is taken from props once.
 */
export function NoteEditor({ note, anchors, onDone, children }: {
  note?: Note; anchors?: Draft[]; onDone?: (n: Note | null) => void; children?: ReactNode
}) {
  const notebooks = useStore((s) => s.notebooks)
  const books = useStore((s) => s.books)
  const [title, setTitle] = useState(note?.title ?? '')
  const [body, setBody] = useState(note?.body ?? '')
  const [notebook, setNotebook] = useState<number | null>(note?.notebook ?? null)
  const [anc, setAnc] = useState<Draft[]>(note?.anchors ?? anchors ?? [])
  const [adding, setAdding] = useState('')
  const [bad, setBad] = useState(false)
  const [preview, setPreview] = useState(false)

  const save = async () => {
    const data: NoteBody = { title: title.trim(), body, notebook, anchors: anc.map((a) => ({ ref: a.ref, bible: a.bible })) }
    const saved = note ? await api.putNote(note.id, data) : await api.addNote(data)
    bumpMarks()
    onDone?.(saved)
  }
  const remove = async () => { if (note) await api.deleteNote(note.id); bumpMarks(); onDone?.(null) }
  const addAnchor = async () => {
    const r = await api.parse(adding).catch(() => null)
    if (!r?.ok) return setBad(true)
    setAnc([...anc, { bible: null, ref: r.ref, display: r.display }])
    setAdding('')
  }
  return (
    <div className="note-editor">
      <input className="input note-title" placeholder="Title" value={title} aria-label="Note title" onChange={(e) => setTitle(e.target.value)} />
      <div className="note-anchors">
        {anc.map((a, i) => (
          <span key={i} className="chip anchor-chip">
            <button className="link-btn" title="Go to this passage" onClick={() => navigate(a.ref)}>{a.display || fmtRef(a.ref, books)}</button>
            {a.bible && <span className="muted">{a.bible}</span>}
            <button className="chip-x" aria-label={`Remove ${a.display}`} onClick={() => setAnc(anc.filter((_, j) => j !== i))}><X size={11} strokeWidth={2} /></button>
          </span>
        ))}
        <span className="anchor-add" data-bad={bad}>
          <Plus size={12} strokeWidth={2} />
          <input placeholder="Add reference" value={adding} aria-label="Add a reference" spellCheck={false}
            onChange={(e) => { setAdding(e.target.value); setBad(false) }} onKeyDown={(e) => e.key === 'Enter' && adding.trim() && addAnchor()} />
        </span>
      </div>
      <div className="note-body">
        <div className="note-tabs">
          <button aria-pressed={!preview} onClick={() => setPreview(false)}><PenLine size={13} strokeWidth={1.75} />Write</button>
          <button aria-pressed={preview} onClick={() => setPreview(true)}><Eye size={13} strokeWidth={1.75} />Preview</button>
          <span className="muted small push">Markdown</span>
        </div>
        {preview ? <div className="note-preview">{body.trim() ? <Markdown text={body} /> : <p className="muted">Nothing to preview.</p>}</div> : (
          <textarea className="note-text" autoFocus={!note} placeholder="Write a note… (**bold**, *italic*, - lists, > quotes)" value={body}
            aria-label="Note text" onChange={(e) => setBody(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); save() } }} />
        )}
      </div>
      <div className="note-foot">
        <select className="input select" value={notebook ?? ''} aria-label="Notebook" onChange={(e) => setNotebook(e.target.value ? Number(e.target.value) : null)}>
          <option value="">No notebook</option>
          {notebooks.map((n) => <option key={n.id} value={n.id}>{n.name}</option>)}
        </select>
        {children}
        <span className="spacer" />
        {note && <HoldButton label="Delete note" onConfirm={remove}><Trash2 size={14} strokeWidth={1.75} /></HoldButton>}
        <ProgressButton disabled={!title.trim() && !body.trim()} onClick={save}>Save</ProgressButton>
      </div>
    </div>
  )
}

/** Notes anchored in this chapter, grouped by the verse whose margin carries the icon. */
export function notesByVerse(notes: Note[], bible: string, book: number, chapter: number): Map<number, Note[]> {
  const out = new Map<number, Note[]>()
  for (const n of notes) {
    const a = n.anchors.find((x: Anchor) => x.ref.book === book && (!x.bible || x.bible === bible)
      && x.ref.chapter <= chapter && (x.ref.endChapter ?? x.ref.chapter) >= chapter)
    if (!a) continue
    const v = a.ref.chapter === chapter ? a.ref.verse || 1 : 1
    out.set(v, [...(out.get(v) ?? []), n])
  }
  return out
}
