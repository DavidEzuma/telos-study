import type { IDockviewPanelProps } from 'dockview-react'
import { ChevronDown, ChevronLeft, ChevronRight, Compass, Languages } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { fmtRef, isHebrew, openGo, useReducedMotion, useStore } from '../store'
import type { Chapter, Lexicon, PanelParams, Ref, Token } from '../types'
import { Handoff, SkeletonLines } from '../ui/effects'
import { Popover } from '../ui/Popover'
import { defaultBible, effectiveRef, getDock, navigate, openGuide, originalFor, setLocation } from '../workspace'
import { usePanelParams } from './hooks'

const SKELETON = [34, 96, 100, 92, 97, 78, 100, 94, 88, 99, 61]

export function BiblePanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const ref = effectiveRef(p)
  const bibles = useStore((s) => s.bibles)
  const books = useStore((s) => s.books)
  const rm = useReducedMotion()
  const bibleId = p.bible ?? bibles[0]?.id ?? 'BSB'
  const bible = bibles.find((b) => b.id === bibleId)
  const hebrew = isHebrew(bible)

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
  const [menu, setMenu] = useState<{ el: HTMLElement; ref: Ref } | null>(null)
  const verseMenu = (e: React.MouseEvent<HTMLElement>, v: number) => {
    if (!data || v < 1) return
    e.preventDefault()
    setMenu({ el: e.currentTarget, ref: { book: data.book, chapter: data.chapter, verse: v } })
  }
  const setBible = (id: string) => { panel.updateParameters({ ...p, bible: id }); setPicker(false) }
  const current = data && data.book === ref.book && data.chapter === ref.chapter ? ref.verse : undefined
  // offered when this Bible lacks the passage: the matching original text, else the default translation
  const swap = [bible?.hasTokens ? originalFor(ref.book) : undefined, defaultBible()].find((id) => id && id !== bibleId)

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

      <div className="panel-body" ref={body}>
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
                    {data.verses.map((v) => (
                      <p key={v.v} className="verse" data-v={v.v} data-current={v.v === current} onContextMenu={(e) => verseMenu(e, v.v)}>
                        {v.v > 0 && <sup className="vnum" onClick={() => go({ book: data.book, chapter: data.chapter, verse: v.v })}>{v.v}</sup>}
                        {v.tokens?.map((tok, i) => (
                          <span key={i} className="tok" data-picked={picked?.at === `${v.v}:${i}`}
                            onPointerEnter={(e) => !picked && enter(e.currentTarget, tok)} onPointerLeave={leave}
                            onClick={(e) => pick(e.currentTarget, tok, `${v.v}:${i}`)}>{tok.surface}</span>
                        )) ?? v.text}
                      </p>
                    ))}
                  </div>
                ) : (
                  <p className="prose">
                    {data.verses.map((v) => (
                      <span key={v.v} className="verse" data-v={v.v} data-current={v.v === current} onContextMenu={(e) => verseMenu(e, v.v)}
                        onClick={() => !getSelection()?.toString() && go({ book: data.book, chapter: data.chapter, verse: v.v })}>
                        {/* verse 0 = a Psalm title */}
                        {v.v > 0 ? <sup className="vnum">{v.v}</sup> : null}{v.v > 0 ? v.text : <em className="psalm-title">{v.text}</em>}{' '}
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
          </TokenCard>
        )}
      </Popover>
      <Popover open={!!menu} anchor={menu?.el ?? null} onClose={() => setMenu(null)}>
        {menu && (
          <div className="menu" role="menu">
            <button role="menuitem" className="menu-item" onClick={() => { openGuide('passage', { ref: menu.ref }); setMenu(null) }}>
              <Compass size={15} strokeWidth={1.75} /><span>Passage Guide for {fmtRef(menu.ref, books)}</span>
            </button>
          </div>
        )}
      </Popover>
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
