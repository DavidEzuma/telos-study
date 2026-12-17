import type { IDockviewPanelProps } from 'dockview-react'
import {
  BookMarked, ChevronDown, ChevronLeft, ChevronRight, ClipboardList, Columns2, Compass, Copy, GitCompareArrows, Image as ImageIcon, Languages, Rows3, Search,
  SquarePlus, StickyNote, Trash2,
} from 'lucide-react'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/client'
import { fmtRef, get, isHebrew, openGo, recentStyles, refKey, set, setSettings, useReducedMotion, useStore } from '../store'
import type { Chapter, Highlight, HighlightStyle, InterWord, Lexicon, Note, PanelParams, Ref, Token } from '../types'
import { HoldButton, Toggle } from '../ui/controls'
import { Handoff, SkeletonLines } from '../ui/effects'
import { Popover } from '../ui/Popover'
import {
  defaultBible, effectiveRef, getDock, navigate, openCompare, openCopy, openFactbook, openGuide, openSearch, openWith, originalFor, setLocation,
} from '../workspace'
import {
  applyStyle, NoteEditor, notesByVerse, overlapping, paintStyle, paintVerse, readSelection, removeHighlights, SelectionToolbar,
  Swatch, verseRef, virtualAnchor, wordsOf, type Sel,
} from './annotations'
import { usePanelParams } from './hooks'

const SKELETON = [34, 96, 100, 92, 97, 78, 100, 94, 88, 99, 61]
const ROWS = [{ id: 'lemma', label: 'Lemma' }, { id: 'strongs', label: 'Strong’s' }, { id: 'morph', label: 'Morphology' }] as const
type Row = (typeof ROWS)[number]['id']

const norm = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')
/**
 * Map each whitespace word of a BSB verse to its interlinear word: the interlinear `english` strings are found in
 * order in the verse's letter stream (punctuation and [supplied] brackets ignored), so "heaven—the" gets "heaven".
 */
export function alignWords(words: string[], inter: InterWord[]): (InterWord | undefined)[] {
  const starts: number[] = []
  let stream = ''
  for (const w of words) { starts.push(stream.length); stream += norm(w) }
  const out: (InterWord | undefined)[] = Array(words.length).fill(undefined)
  let cursor = 0
  for (const iw of inter) {
    const e = norm(iw.english)
    const at = e ? stream.indexOf(e, cursor) : -1
    if (at < 0 || at - cursor > 40) continue
    for (let i = 0; i < words.length; i++) {
      const a = starts[i], b = starts[i + 1] ?? stream.length
      if (b > at && a < at + e.length) out[i] ??= iw
    }
    cursor = at + e.length
  }
  return out
}

type Menu = { anchor: HTMLElement; ref: Ref; v: number; w: number | null; sel: Sel }
type NoteAt = { anchor: HTMLElement; notes?: Note[]; draft?: { bible: string | null; ref: Ref; display: string }[] }

export function BiblePanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const ref = effectiveRef(p)
  const bibles = useStore((s) => s.bibles)
  const books = useStore((s) => s.books)
  const marks = useStore((s) => s.marks)
  const styles = useStore((s) => s.styles)
  const rows: Row[] = useStore((s) => s.settings.interRows) ?? ['lemma', 'strongs', 'morph']
  const rm = useReducedMotion()
  const bibleId = p.bible ?? bibles[0]?.id ?? 'BSB'
  const bible = bibles.find((b) => b.id === bibleId)
  const hebrew = isHebrew(bible)
  const isBSB = bibleId === 'BSB'
  const showInter = isBSB && !!p.interlinear

  const [data, setData] = useState<Chapter | null>(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let live = true
    setLoading(true)
    setFailed(false)
    api.chapter(bibleId, ref.book, ref.chapter)
      .then((c) => live && setData(c))
      .catch(() => {
        if (!live) return
        // an original-language panel follows the testament: Hebrew OT <-> Greek NT
        const alt = bible?.hasTokens ? originalFor(ref.book) : undefined
        if (alt && alt !== bibleId) panel.updateParameters({ ...p, bible: alt })
        else setFailed(true)
      })
      .finally(() => live && setLoading(false))
    return () => { live = false }
  }, [bibleId, ref.book, ref.chapter])

  // highlights + notes of this chapter; `marks` bumps after any change anywhere
  const [hls, setHls] = useState<Highlight[]>([])
  const [notes, setNotes] = useState<Note[]>([])
  useEffect(() => {
    let live = true
    api.highlights(bibleId, ref.book, ref.chapter).then((h) => live && setHls(h)).catch(() => live && setHls([]))
    if (books.length) api.notes({ ref: fmtRef({ book: ref.book, chapter: ref.chapter }, books, false) })
      .then((n) => live && setNotes(n)).catch(() => live && setNotes([]))
    return () => { live = false }
  }, [bibleId, ref.book, ref.chapter, marks, books])
  const noteMap = useMemo(() => notesByVerse(notes, bibleId, ref.book, ref.chapter), [notes, bibleId, ref.book, ref.chapter])

  // BSB: interlinear words (Info panel, word-level menu, reverse interlinear)
  const [inter, setInter] = useState<Map<number, InterWord[]>>(new Map())
  useEffect(() => {
    if (!isBSB) return setInter(new Map())
    let live = true
    api.interlinear(ref.book, ref.chapter)
      .then((d) => live && setInter(new Map(d.verses.map((v) => [v.v, v.words]))))
      .catch(() => live && setInter(new Map()))
    return () => { live = false }
  }, [isBSB, ref.book, ref.chapter])
  const aligned = useMemo(() => {
    const m = new Map<number, (InterWord | undefined)[]>()
    if (isBSB && data) for (const v of data.verses) m.set(v.v, alignWords(wordsOf(v.text), inter.get(v.v) ?? []))
    return m
  }, [isBSB, data, inter])

  useEffect(() => panel.setTitle(`${bibleId} · ${fmtRef(ref, books, false)}`), [panel, bibleId, ref.book, ref.chapter, books])

  // Follow the link set: bring the current verse into view (only scrolls if it is off-screen).
  const body = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const box = body.current
    if (!box || loading || !data) return
    if (!ref.verse) return void (box.scrollTop = 0)
    const el = box.querySelector<HTMLElement>(`[data-v="${ref.verse}"]`)
    if (!el) return
    const b = box.getBoundingClientRect(), r = el.getBoundingClientRect()
    if (r.top < b.top + 8 || r.bottom > b.bottom - 8) el.scrollIntoView({ block: 'center', behavior: rm ? 'auto' : 'smooth' })
  }, [data, loading, ref.verse, rm])

  const [picker, setPicker] = useState(false)
  const pickerBtn = useRef<HTMLButtonElement>(null)
  const [interMenu, setInterMenu] = useState(false)
  const interBtn = useRef<HTMLButtonElement>(null)
  const [hover, setHover] = useState<{ el: HTMLElement; tok: Token } | null>(null)
  const hoverTimer = useRef(0)
  const enter = (el: HTMLElement, tok: Token) => {
    clearTimeout(hoverTimer.current)
    hoverTimer.current = window.setTimeout(() => setHover({ el, tok }), 120)
  }
  const leave = () => { clearTimeout(hoverTimer.current); setHover(null) }
  useEffect(() => () => clearTimeout(hoverTimer.current), [])
  // pointerleave never fires for a token that was scrolled away, re-rendered or hidden behind another tab
  useEffect(() => {
    if (!hover) return
    const check = () => { if (!hover.el.isConnected || !hover.el.matches(':hover')) setHover(null) }
    document.addEventListener('pointermove', check)
    document.addEventListener('scroll', check, true)
    const d = panel.onDidVisibilityChange(() => setHover(null))
    return () => {
      document.removeEventListener('pointermove', check)
      document.removeEventListener('scroll', check, true)
      d.dispose()
    }
  }, [hover, panel])

  // Information panel: follow the hovered word (hold Ctrl to freeze it)
  const infoTimer = useRef(0)
  // token Bibles: token pos; BSB: its aligned word; other English Bibles: -1, and the word text goes along instead
  const wordPos = (v: number, w: number) => (bible?.hasTokens ? w + 1 : isBSB ? aligned.get(v)?.[w]?.pos : -1)
  const hoverInfo = (e: React.PointerEvent) => {
    if (e.ctrlKey || e.metaKey || !data) return
    const w = (e.target as Element).closest?.<HTMLElement>('[data-w]')
    const v = w?.closest<HTMLElement>('[data-v]')
    if (!w || !v) return
    const pos = wordPos(Number(v.dataset.v), Number(w.dataset.w))
    if (pos == null) return
    clearTimeout(infoTimer.current)
    infoTimer.current = window.setTimeout(() =>
      set({ infoWord: { bible: bibleId, ref: { book: data.book, chapter: data.chapter, verse: Number(v.dataset.v) }, pos,
        word: pos < 0 ? w.textContent ?? '' : undefined } }), 90)
  }

  const go = (r: { book: number; chapter: number; verse?: number }) => navigate(r, panel.id)
  // Clicking a word selects it: the panel publishes its lemma too (debounced, as a selection change).
  const [picked, setPicked] = useState<{ el: HTMLElement; tok: Token; at: string } | null>(null)
  const pick = (el: HTMLElement, tok: Token, at: string) => {
    leave()
    setPicked({ el, tok, at })
    const self = getDock()?.getPanel(panel.id)
    if (self && tok.strongs) setLocation(self, { word: { strongs: tok.strongs, lemma: tok.lemma, surface: tok.surface } }, 'select')
  }
  useEffect(() => setPicked(null), [bibleId, ref.book, ref.chapter])

  // ---- selection → highlight / note ----
  const [sel, setSel] = useState<(Sel & { rect: DOMRect }) | null>(null)
  const read = () => setTimeout(() => body.current && setSel(readSelection(body.current)))
  useEffect(() => {
    // collapsed, or moved into another panel
    const change = () => { if (!body.current || !readSelection(body.current)) setSel(null) }
    document.addEventListener('selectionchange', change)
    return () => document.removeEventListener('selectionchange', change)
  }, [])
  const done = () => { getSelection()?.removeAllRanges(); setSel(null) }
  const style = (st: HighlightStyle | undefined, s: Sel | null = sel) => {
    if (!st || !s || !data) return
    applyStyle(st, bibleId, data.book, data.chapter, s).catch(() => {})
    done()
    setMenu(null)
  }
  const erase = (s: Sel | null = sel) => {
    if (!s || !data) return
    removeHighlights(overlapping(hls, data.chapter, s)).catch(() => {})
    done()
    setMenu(null)
  }
  // Copy Verses / Visual Copy for a selection (a partial one keeps its exact words for the slide)
  const copyTool = (s: Sel | null, image = false) => {
    if (!s || !data) return
    openCopy({ ref: refKey(verseRef(data.book, data.chapter, s)), bible: bible?.hasTokens ? undefined : bibleId, image, text: s.whole ? undefined : s.text.trim() || undefined })
    done()
    setMenu(null)
  }
  const [noteAt, setNoteAt] = useState<NoteAt | null>(null)
  const newNote = (s: Sel | null = sel, anchor?: HTMLElement) => {
    if (!s || !data) return
    const r = verseRef(data.book, data.chapter, s)
    setNoteAt({ anchor: anchor ?? virtualAnchor((s as Sel & { rect?: DOMRect }).rect ?? new DOMRect()), draft: [{ bible: null, ref: r, display: fmtRef(r, books) }] })
    done()
    setMenu(null)
  }
  useEffect(() => {
    if (!sel) return
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'c' && data) {
        e.preventDefault()
        e.stopPropagation() // the app-wide Ctrl+Shift+C would copy the current verse instead
        copyTool(sel)
        return
      }
      if (e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).closest?.('input, textarea, select')) return
      const k = e.key.toLowerCase()
      const st = k === 'h' ? recentStyles(1)[0] : get().styles.find((s) => s.shortcut && s.shortcut === e.key)
      if (st) style(st)
      else if (k === 'n') newNote()
      else if (k === 'r') erase()
      else return
      e.preventDefault()
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [sel, hls, data])

  // ---- right-click: two columns (what you clicked | actions) ----
  const [menu, setMenu] = useState<Menu | null>(null)
  const verseMenu = (e: React.MouseEvent<HTMLElement>, v: number) => {
    if (!data || v < 1) return
    e.preventDefault()
    const wEl = (e.target as Element).closest?.<HTMLElement>('[data-w]')
    const n = e.currentTarget.querySelectorAll('[data-w]').length
    const cur = body.current && readSelection(body.current)
    const inVerse = cur && cur.start.v <= v && cur.end.v >= v
    setMenu({
      anchor: virtualAnchor(new DOMRect(e.clientX, e.clientY, 0, 0)),
      ref: { book: data.book, chapter: data.chapter, verse: v }, v, w: wEl ? Number(wEl.dataset.w) : null,
      sel: inVerse ? cur : { start: { v, w: 0 }, end: { v, w: Math.max(0, n - 1) }, whole: true, text: '' },
    })
  }

  const setBible = (id: string) => { panel.updateParameters({ ...p, bible: id }); setPicker(false) }
  const current = data && data.book === ref.book && data.chapter === ref.chapter ? ref.verse : undefined
  // offered when this Bible lacks the passage: the matching original text, else the default translation
  const swap = [bible?.hasTokens ? originalFor(ref.book) : undefined, defaultBible()].find((id) => id && id !== bibleId)

  const noteIcon = (v: number) => {
    const list = noteMap.get(v)
    return list ? (
      <button className="note-mark" contentEditable={false} aria-label={`${list.length} note${list.length > 1 ? 's' : ''}`} title={list.map((n) => n.title || 'Untitled note').join('\n')}
        onClick={(e) => { e.stopPropagation(); setNoteAt({ anchor: e.currentTarget, notes: list }) }}>
        <StickyNote size={13} strokeWidth={1.75} />{list.length > 1 && <span>{list.length}</span>}
      </button>
    ) : null
  }

  const words = (v: number, text: string) => {
    const ws = wordsOf(text)
    const paint = paintVerse(hls, data!.chapter, v, ws.length)
    const span = (i: number) => (
      <span key={i} data-w={i} className="w" data-hl={paint[i]?.kind} style={paintStyle(paint[i])}>{ws[i]}</span>
    )
    if (!showInter) return ws.map((_, i) => span(i))
    // reverse interlinear: consecutive words aligned to the same original word share one column
    const al = aligned.get(v) ?? []
    const cols: { iw?: InterWord; idx: number[] }[] = []
    ws.forEach((_, i) => {
      const last = cols[cols.length - 1]
      if (last && al[i] && last.iw === al[i]) last.idx.push(i)
      else cols.push({ iw: al[i], idx: [i] })
    })
    return cols.map((c) => (
      <span key={c.idx[0]} className="iw-col">
        <span className="iw-en">{c.idx.map(span)}</span>
        {rows.includes('lemma') && <span className={/^H/.test(c.iw?.strongs ?? '') ? 'iw-row lemma script hebrew' : 'iw-row lemma script'}>{c.iw?.lemma ?? ' '}</span>}
        {rows.includes('strongs') && <span className="iw-row mono">{c.iw?.strongs ?? ' '}</span>}
        {rows.includes('morph') && <span className="iw-row mono">{c.iw?.token?.morph ?? ' '}</span>}
      </span>
    ))
  }

  return (
    <div className="panel bible-panel">
      <header className="panel-header">
        <button ref={pickerBtn} className="btn ghost strong" aria-haspopup="menu" aria-expanded={picker} onClick={() => setPicker(!picker)}>
          {bibleId}<ChevronDown size={14} strokeWidth={1.75} />
        </button>
        <button className="btn ghost ref-btn" title="Go to a passage in this panel" onClick={() => openGo(panel.id)}>
          {fmtRef(ref, books)}
        </button>
        <span className="spacer" />
        {isBSB && (
          <button ref={interBtn} className="icon-btn" aria-pressed={showInter} aria-label="Reverse interlinear" title="Reverse interlinear (Ctrl+Shift+R)"
            onClick={() => setInterMenu(!interMenu)}>
            <Rows3 size={16} strokeWidth={1.75} />
          </button>
        )}
        <button className="icon-btn" aria-label="Previous chapter" title="Previous chapter" disabled={!data?.prev} onClick={() => data?.prev && go(data.prev)}>
          <ChevronLeft size={16} strokeWidth={1.75} />
        </button>
        <button className="icon-btn" aria-label="Next chapter" title="Next chapter" disabled={!data?.next} onClick={() => data?.next && go(data.next)}>
          <ChevronRight size={16} strokeWidth={1.75} />
        </button>
      </header>
      <Popover open={picker} anchor={pickerBtn.current} onClose={() => setPicker(false)}>
        <div className="menu" role="menu">
          {bibles.map((b) => (
            <button key={b.id} role="menuitemradio" aria-checked={b.id === bibleId} className="menu-item" onClick={() => setBible(b.id)}>
              <span className="menu-key">{b.id}</span><span className="muted">{b.name}</span>
            </button>
          ))}
        </div>
      </Popover>
      <Popover open={interMenu} anchor={interBtn.current} align="end" onClose={() => setInterMenu(false)}>
        <div className="flyout inter-menu">
          <div className="setting">
            <span>Reverse interlinear<small>Ctrl+Shift+R</small></span>
            <Toggle label="Reverse interlinear" checked={showInter} onChange={(on) => panel.updateParameters({ ...p, interlinear: on })} />
          </div>
          {ROWS.map((r) => (
            <label key={r.id} className="check-row">
              <input type="checkbox" checked={rows.includes(r.id)} disabled={!showInter}
                onChange={(e) => setSettings({ interRows: e.target.checked ? [...rows, r.id] : rows.filter((x) => x !== r.id) })} />
              {r.label}
            </label>
          ))}
        </div>
      </Popover>

      <div className="panel-body" ref={body} onPointerUp={read} onKeyUp={read} onPointerOver={hoverInfo}>
        <div className={`scripture ${p.focus ? 'focus' : ''}`}>
          <Handoff loading={loading} skeleton={<SkeletonLines widths={SKELETON} />}>
            {failed || (data && !data.verses.length) ? (
              // the backend answers 404 when a Bible lacks the book (e.g. Genesis in the Greek NT)
              <div className="empty">
                <p>{bible?.name ?? bibleId} has no text for {fmtRef(ref, books, false)}.</p>
                {swap && <button className="btn" onClick={() => setBible(swap)}>Switch to {swap}</button>}
              </div>
            ) : data && (
              <>
                <h2 className="chapter-title">{data.title}</h2>
                {bible?.hasTokens ? (
                  <div className={hebrew ? 'tokens hebrew' : 'tokens'} dir={hebrew ? 'rtl' : 'ltr'} lang={hebrew ? 'he' : 'grc'}>
                    {data.verses.map((v) => {
                      const paint = paintVerse(hls, data.chapter, v.v, v.tokens?.length ?? 0)
                      return (
                        <p key={v.v} className="verse" data-v={v.v} data-current={v.v === current} onContextMenu={(e) => verseMenu(e, v.v)}>
                          {noteIcon(v.v)}
                          {v.v > 0 && <sup className="vnum" onClick={() => go({ book: data.book, chapter: data.chapter, verse: v.v })}>{v.v}</sup>}
                          {v.tokens?.map((tok, i) => (
                            <span key={i} data-w={i} className="tok" data-picked={picked?.at === `${v.v}:${i}`} data-hl={paint[i]?.kind} style={paintStyle(paint[i])}
                              onPointerEnter={(e) => !picked && enter(e.currentTarget, tok)} onPointerLeave={leave}
                              onClick={(e) => !getSelection()?.toString() && pick(e.currentTarget, tok, `${v.v}:${i}`)}>{tok.surface}</span>
                          )) ?? v.text}
                        </p>
                      )
                    })}
                  </div>
                ) : (
                  <p className={showInter ? 'prose interlinear' : 'prose'}>
                    {data.verses.map((v) => (
                      <span key={v.v} className="verse" data-v={v.v} data-current={v.v === current} onContextMenu={(e) => verseMenu(e, v.v)}
                        onClick={() => !getSelection()?.toString() && go({ book: data.book, chapter: data.chapter, verse: v.v })}>
                        {noteIcon(v.v)}
                        {/* verse 0 = a Psalm title */}
                        {v.v > 0 ? <sup className="vnum">{v.v}</sup> : null}{v.v > 0 ? words(v.v, v.text) : <em className="psalm-title">{v.text}</em>}{' '}
                      </span>
                    ))}
                  </p>
                )}
              </>
            )}
          </Handoff>
        </div>
      </div>
      <Popover open={!!hover && !picked} anchor={hover?.el ?? null} side="top" align="center" hover>
        {hover && <TokenCard tok={hover.tok} hebrew={hebrew} />}
      </Popover>
      <Popover open={!!picked} anchor={picked?.el ?? null} side="top" align="center" onClose={() => setPicked(null)}>
        {picked && (
          <TokenCard tok={picked.tok} hebrew={hebrew}>
            <button className="btn primary small-btn" disabled={!picked.tok.strongs}
              onClick={() => { openGuide('word', { word: { strongs: picked.tok.strongs, lemma: picked.tok.lemma, surface: picked.tok.surface } }); setPicked(null) }}>
              <Languages size={14} strokeWidth={1.75} />Word Study
            </button>
            <button className="btn small-btn" disabled={!picked.tok.strongs} onClick={() => { openFactbook(`lemma:${picked.tok.strongs}`); setPicked(null) }}>
              <BookMarked size={14} strokeWidth={1.75} />Factbook
            </button>
          </TokenCard>
        )}
      </Popover>
      <Popover open={!!sel && !menu && !noteAt} anchor={sel ? virtualAnchor(sel.rect) : null} side="top" align="center" onClose={() => setSel(null)}>
        {sel && (
          <SelectionToolbar canRemove={!!data && overlapping(hls, data.chapter, sel).length > 0}
            onStyle={(s) => style(s)} onNote={() => newNote()} onRemove={() => erase()} />
        )}
      </Popover>
      <Popover open={!!noteAt} anchor={noteAt?.anchor ?? null} onClose={() => setNoteAt(null)} className="note-pop">
        {noteAt && <NotePopover at={noteAt} onClose={() => setNoteAt(null)} />}
      </Popover>
      <Popover open={!!menu} anchor={menu?.anchor ?? null} onClose={() => setMenu(null)}>
        {menu && data && (
          <VerseMenu menu={menu} data={data} bibleId={bibleId} hebrew={hebrew} styles={styles}
            word={wordInfo(data, menu, bible?.hasTokens ?? false, aligned)}
            canErase={overlapping(hls, data.chapter, menu.sel).length > 0}
            onStyle={(s) => style(s, menu.sel)} onErase={() => erase(menu.sel)} onNote={() => newNote(menu.sel, menu.anchor)}
            onCopy={(image) => copyTool(menu.sel, image)} close={() => setMenu(null)} />
        )}
      </Popover>
    </div>
  )
}

type WordBits = { surface: string; strongs?: string; lemma?: string; gloss?: string; morph?: string }
function wordInfo(data: Chapter, m: Menu, tokens: boolean, aligned: Map<number, (InterWord | undefined)[]>): WordBits | null {
  if (m.w == null) return null
  const verse = data.verses.find((v) => v.v === m.v)
  if (!verse) return null
  if (tokens) {
    const t = verse.tokens?.[m.w]
    return t ? { surface: t.surface, strongs: t.strongs, lemma: t.lemma, gloss: t.gloss, morph: t.morph } : null
  }
  const surface = wordsOf(verse.text)[m.w]?.replace(/[^\p{L}\p{N}’'-]/gu, '') ?? ''
  const iw = aligned.get(m.v)?.[m.w]
  return { surface, strongs: iw?.strongs, lemma: iw?.lemma, gloss: iw?.gloss, morph: iw?.token?.morph }
}

function VerseMenu({ menu, data, bibleId, hebrew, styles, word, canErase, onStyle, onErase, onNote, onCopy, close }: {
  menu: Menu; data: Chapter; bibleId: string; hebrew: boolean; styles: HighlightStyle[]; word: WordBits | null; canErase: boolean
  onStyle: (s: HighlightStyle) => void; onErase: () => void; onNote: () => void; onCopy: (image: boolean) => void; close: () => void
}) {
  const books = useStore((s) => s.books)
  const display = fmtRef(menu.ref, books)
  const text = data.verses.find((v) => v.v === menu.v)?.text ?? ''
  const act = (fn: () => void) => () => { fn(); close() }
  const greekOrHebrew = word?.strongs && /^H/.test(word.strongs) ? 'script hebrew' : 'script'
  return (
    <div className="ctx">
      <div className="ctx-left">
        <div className="menu-title">Verse</div>
        <div className="ctx-what">
          <strong>{display}</strong>
          <p className="ctx-snippet">{text.length > 160 ? text.slice(0, 160) + '…' : text}</p>
        </div>
        {word && (
          <>
            <div className="menu-title">Word</div>
            <div className="ctx-what">
              <span className={hebrew ? 'script hebrew ctx-surface' : 'script ctx-surface'}>{word.surface}</span>
              {word.lemma && <span><span className={greekOrHebrew}>{word.lemma}</span> <span className="muted">{word.gloss}</span></span>}
              <span className="row-gap">{word.strongs && <span className="chip">{word.strongs}</span>}{word.morph && <span className="chip plain">{word.morph}</span>}</span>
            </div>
          </>
        )}
      </div>
      <div className="ctx-right menu" role="menu">
        <div className="menu-title">Highlight {menu.sel.whole ? (menu.sel.start.v === menu.sel.end.v ? 'verse' : 'verses') : 'selection'}</div>
        <div className="ctx-swatches">
          {styles.map((s) => (
            <button key={s.id} className="sel-style" title={s.name} aria-label={`Highlight ${s.name}`} onClick={() => onStyle(s)}><Swatch s={s} /></button>
          ))}
        </div>
        {canErase && (
          <div className="ctx-hold"><HoldButton label="Remove highlight" ms={900} onConfirm={act(onErase)}><Trash2 size={14} strokeWidth={1.75} /></HoldButton><span className="muted small">Hold to remove highlight</span></div>
        )}
        <button role="menuitem" className="menu-item" onClick={onNote}><StickyNote size={15} strokeWidth={1.75} /><span>Add note</span><kbd className="push">N</kbd></button>
        <OpenRow run={act(() => openGuide('passage', { ref: menu.ref }))}>
          <Compass size={15} strokeWidth={1.75} /><span>Passage Guide</span>
        </OpenRow>
        {word?.strongs && (
          <OpenRow run={act(() => openGuide('word', { word: { strongs: word.strongs!, lemma: word.lemma } }))}>
            <Languages size={15} strokeWidth={1.75} /><span>Word Study · <span className={greekOrHebrew}>{word.lemma}</span></span>
          </OpenRow>
        )}
        <OpenRow run={act(() => openFactbook(word?.strongs ? `lemma:${word.strongs}` : `book:${data.book}`))}>
          <BookMarked size={15} strokeWidth={1.75} /><span>Factbook · {word?.strongs ? word.lemma : books[data.book - 1]?.name}</span>
        </OpenRow>
        {word && (
          <OpenRow run={act(() => openSearch(word.strongs ? { kind: 'morph', q: word.strongs } : { kind: 'bible', q: word.surface, bibles: [bibleId] }))}>
            <Search size={15} strokeWidth={1.75} /><span>Search · {word.strongs ?? word.surface}</span>
          </OpenRow>
        )}
        <button role="menuitem" className="menu-item" onClick={act(() => navigator.clipboard?.writeText(`${text} (${display} ${bibleId})`).catch(() => {}))}>
          <Copy size={15} strokeWidth={1.75} /><span>Copy verse</span>
        </button>
        <button role="menuitem" className="menu-item" onClick={() => onCopy(false)}>
          <ClipboardList size={15} strokeWidth={1.75} /><span>Copy verses…</span><kbd className="push">Ctrl Shift C</kbd>
        </button>
        <button role="menuitem" className="menu-item" onClick={() => onCopy(true)}>
          <ImageIcon size={15} strokeWidth={1.75} /><span>Visual Copy</span>
        </button>
        <OpenRow run={act(() => openCompare(menu.ref))}>
          <GitCompareArrows size={15} strokeWidth={1.75} /><span>Compare translations</span>
        </OpenRow>
      </div>
    </div>
  )
}

/** Margin note icon → the note(s) on that verse, or a new note from a selection. */
function NotePopover({ at, onClose }: { at: NoteAt; onClose: () => void }) {
  const [i, setI] = useState(0)
  const list = at.notes ?? []
  const note = list[i]
  return (
    <div className="note-pop-body">
      {list.length > 1 && (
        <div className="note-pick">
          {list.map((n, j) => (
            <button key={n.id} className="chip action" aria-pressed={j === i} onClick={() => setI(j)}>{n.title || 'Untitled note'}</button>
          ))}
        </div>
      )}
      <NoteEditor key={note?.id ?? 'new'} note={note} anchors={at.draft} onDone={onClose} />
    </div>
  )
}

function TokenCard({ tok, hebrew, children }: { tok: Token; hebrew: boolean; children?: React.ReactNode }) {
  const [lex, setLex] = useState<Lexicon | null>(null)
  useEffect(() => {
    let live = true
    setLex(null)
    if (tok.strongs) api.lexicon(tok.strongs).then((l) => live && setLex(l)).catch(() => {})
    return () => { live = false }
  }, [tok.strongs])
  const script = hebrew ? 'script hebrew' : 'script'
  return (
    <div className="token-card">
      <div className={`token-surface ${script}`} dir={hebrew ? 'rtl' : 'ltr'}>{tok.surface}</div>
      <div className="token-lemma">
        <span className={script}>{lex?.lemma || tok.lemma}</span>
        {lex?.translit && <em>{lex.translit}</em>}
      </div>
      <div className="token-gloss">{tok.gloss || lex?.gloss}</div>
      <div className="token-meta">
        {tok.strongs && <span className="chip">{tok.strongs}</span>}
        {tok.morph && <span className="chip plain">{tok.morph}</span>}
      </div>
      {/* STEPBible brief definitions carry light markup; show them as plain text */}
      {lex?.definition && <p className="token-def">{lex.definition.replace(/<[^>]+>|__/g, ' ')}</p>}
      {children && <div className="token-actions">{children}</div>}
    </div>
  )
}

/** A menu entry that opens a panel, with trailing buttons for a new tab (Ctrl+click) or a new column (Shift+click). */
function OpenRow({ run, children }: { run: () => void; children: ReactNode }) {
  return (
    <div className="menu-row">
      <button role="menuitem" className="menu-item" onClick={run}>{children}</button>
      <button className="place-btn" title="Open in a new tab (Ctrl+click)" aria-label="Open in a new tab" onClick={() => openWith('tab', run)}>
        <SquarePlus size={14} strokeWidth={1.75} />
      </button>
      <button className="place-btn" title="Open in a new column (Shift+click)" aria-label="Open in a new column" onClick={() => openWith('split', run)}>
        <Columns2 size={14} strokeWidth={1.75} />
      </button>
    </div>
  )
}
