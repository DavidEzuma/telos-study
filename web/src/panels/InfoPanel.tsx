// Information panel (research report Finding 9): follows the word hovered in any Bible panel (original-language
// bibles, and the BSB through its interlinear alignment). Hold Ctrl to freeze it; Follow off pins the current word.
import type { IDockviewPanelProps } from 'dockview-react'
import { BookMarked, Crosshair, Languages, Lock, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { refKey, useStore } from '../store'
import type { PanelParams, WordInfo } from '../types'
import { Toggle } from '../ui/controls'
import { Handoff, SkeletonLines } from '../ui/effects'
import { openFactbook, openGuide, openSearch } from '../workspace'

const plain = (html: string) => html.replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]+>/g, '').replace(/__/g, '').replace(/[ \t]*\n[ \t]*/g, '\n').replace(/\n{2,}/g, '\n').trim()

export function InfoPanel(_: IDockviewPanelProps<PanelParams>) {
  const live = useStore((s) => s.infoWord)
  const [follow, setFollow] = useState(true)
  const [pinned, setPinned] = useState(live)
  const target = follow ? live : pinned
  const [ctrl, setCtrl] = useState(false)
  useEffect(() => {
    const k = (e: KeyboardEvent) => setCtrl(e.type === 'keydown' && e.key === 'Control')
    const off = () => setCtrl(false)
    window.addEventListener('keydown', k)
    window.addEventListener('keyup', k)
    window.addEventListener('blur', off)
    return () => { window.removeEventListener('keydown', k); window.removeEventListener('keyup', k); window.removeEventListener('blur', off) }
  }, [])

  const [info, setInfo] = useState<WordInfo | null>(null)
  const [loading, setLoading] = useState(false)
  const sig = target && `${target.bible}/${refKey(target.ref)}/${target.pos}/${target.word ?? ''}`
  useEffect(() => {
    if (!target) return
    const ac = new AbortController()
    setLoading(true)
    api.info(target.bible, refKey(target.ref), target.pos, ac.signal, target.word)
      .then(setInfo).catch(() => { if (!ac.signal.aborted) setInfo(null) })
      .finally(() => { if (!ac.signal.aborted) setLoading(false) })
    return () => ac.abort()
  }, [sig])

  const t = info?.token
  const lex = info?.lexicon
  const strongs = t?.strongs || lex?.strongs
  const hebrew = /^H/.test(strongs ?? '')
  const script = hebrew ? 'script hebrew' : 'script'
  return (
    <div className="panel">
      <header className="panel-header">
        <span className="panel-heading">Information</span>
        <span className="spacer" />
        {ctrl && follow && <span className="chip plain"><Lock size={11} strokeWidth={2} />Frozen</span>}
        <span className="follow-toggle" title="Follow the word under the pointer in Bible panels (hold Ctrl to freeze)">
          <Crosshair size={14} strokeWidth={1.75} /><span className="small">Follow</span>
          <Toggle label="Follow hovered word" checked={follow} onChange={(on) => { setPinned(live); setFollow(on) }} />
        </span>
      </header>
      <div className="panel-body">
        <div className="info">
          {!target ? (
            <div className="empty"><p>Point at a word in a Bible panel to see what it is. Hold Ctrl to keep it while you move away.</p></div>
          ) : (
            <Handoff loading={loading && !info} skeleton={<SkeletonLines widths={[40, 70, 100, 90, 60]} />}>
              {!info ? <div className="empty"><p>No word data here.</p></div> : (
                <div className="info-body">
                  <span className="eyebrow">{info.display} · {info.bible}</span>
                  {info.approx && <p className="muted small">Matched to “{info.english}” in the BSB’s word alignment.</p>}
                  {t && <div className={`info-surface ${script}`} dir={hebrew ? 'rtl' : undefined}>{t.surface}</div>}
                  <div className="info-lemma">
                    <span className={script}>{lex?.lemma || t?.lemma}</span>
                    {lex?.translit && <em className="muted">{lex.translit}</em>}
                    {strongs && <span className="chip">{strongs}</span>}
                  </div>
                  <dl className="fb-facts">
                    {(lex?.gloss || t?.gloss) && <div className="fb-fact"><dt>Gloss</dt><dd>{lex?.gloss || t?.gloss}</dd></div>}
                    {info.english && <div className="fb-fact"><dt>BSB</dt><dd>“{info.english}”</dd></div>}
                    {t?.morph && <div className="fb-fact"><dt>Morphology</dt><dd><span className="mono">{t.morph}</span><br />{t.label}</dd></div>}
                  </dl>
                  {lex?.definition && <p className="info-def">{plain(lex.definition)}</p>}
                  {strongs && (
                    <div className="row-gap fb-actions">
                      <button className="btn primary small-btn" onClick={() => openGuide('word', { word: { strongs, lemma: lex?.lemma ?? t?.lemma } })}><Languages size={14} strokeWidth={1.75} />Word Study</button>
                      <button className="btn small-btn" onClick={() => openFactbook(`lemma:${strongs}`)}><BookMarked size={14} strokeWidth={1.75} />Factbook</button>
                      <button className="btn small-btn" onClick={() => openSearch({ kind: 'morph', q: strongs })}><Search size={14} strokeWidth={1.75} />Search</button>
                    </div>
                  )}
                </div>
              )}
            </Handoff>
          )}
        </div>
      </div>
    </div>
  )
}
