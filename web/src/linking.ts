// Link sets, modelled on the observed Logos mediator (docs/logos-architecture-notes.md §1, implications 1–4).
// A panel only says "my location changed" (publish). Each follower then *pulls* the source's location
// after a 30 ms per-(source, target) coalesce. Guards: a suppressed follower, the re-entrancy rule
// (refuse while a request from another source is pending — kills echoes) and kind compatibility.
// There is no per-set state: a set is just the panels whose params.linkSet names it.
import type { DockviewApi, IDockviewPanel } from 'dockview-react'
import type { LinkMode, PanelParams, Ref, WordKey } from './types'

const COALESCE_MS = 30
const SELECT_MS = 250 // selection-driven changes are debounced; navigation fires at once
const SUPPRESS_MS = 100

/** Default membership per kind. Layouts persist linkSet only when it differs from this. */
export const DEFAULT_LINK: Record<string, LinkMode> = {
  bible: 'A', passageGuide: 'A', wordStudy: 'A', factbook: 'A', compare: 'A', assistant: 'A',
}
/** What each kind can follow (Logos CanNavigateToPanel). */
const CONSUMES: Record<string, string[]> = {
  bible: ['bible', 'passageGuide'],
  passageGuide: ['bible'],
  wordStudy: ['bible', 'passageGuide'],
  factbook: ['bible', 'passageGuide', 'wordStudy'], // word selections only: the Factbook shows the lemma
  compare: ['bible', 'passageGuide'],
  assistant: ['bible', 'passageGuide', 'wordStudy'], // context only: the current passage and selected word
}
export const linkable = (kind: string) => kind in CONSUMES

export type Location = { ref?: Ref; word?: WordKey }

let dock: DockviewApi | undefined
let mru: string[] = [] // panel ids, most recently active first
const follow = new Map<string, string>() // follower -> its current Follow source
const pending = new Map<string, { source: string; timer: number }>() // `${source}>${target}`
const selecting = new Map<string, number>()
const suppressed = new Map<string, number>()

const params = (p: IDockviewPanel) => (p.params ?? { linkSet: null }) as PanelParams
const panel = (id: string) => dock?.getPanel(id)
const canFollow = (t: IDockviewPanel, s: IDockviewPanel) => t.id !== s.id && !!CONSUMES[t.api.component]?.includes(s.api.component)

/** What a source offers to followers (Logos GetCurrentReferences, best first). */
function pull(s: IDockviewPanel): Location {
  const p = params(s)
  return s.api.component === 'wordStudy' ? { word: p.word } : { ref: p.ref, word: p.word }
}

const same = (a?: Ref, b?: Ref) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)

/** The follower takes what it can use: a Bible or passage guide the ref, a word study the word. */
function apply(t: IDockviewPanel, loc: Location) {
  const p = params(t)
  if (t.api.component === 'wordStudy') {
    if (loc.word && loc.word.strongs !== p.word?.strongs) t.api.updateParameters({ ...p, word: loc.word })
  } else if (t.api.component === 'factbook') {
    const fb = loc.word && `lemma:${loc.word.strongs}`
    if (fb && fb !== p.fb) t.api.updateParameters({ ...p, fb })
  } else if (t.api.component === 'assistant') {
    if ((loc.ref && !same(loc.ref, p.ref)) || (loc.word && loc.word.strongs !== p.word?.strongs))
      t.api.updateParameters({ ...p, ref: loc.ref ?? p.ref, word: loc.word ?? (loc.ref ? undefined : p.word) })
  } else if (loc.ref && !same(loc.ref, p.ref)) {
    t.api.updateParameters({ ...p, ref: loc.ref, word: undefined })
  }
}

function request(source: string, target: string) {
  if ((suppressed.get(target) ?? 0) > Date.now()) return
  for (const r of pending.values()) if (r.source !== source) return // re-entrancy rule
  const s = panel(source), t = panel(target)
  if (!s || !t || !canFollow(t, s)) return
  const key = `${source}>${target}`
  clearTimeout(pending.get(key)?.timer)
  pending.set(key, {
    source,
    timer: window.setTimeout(() => {
      const s2 = panel(source), t2 = panel(target)
      if (s2 && t2) apply(t2, pull(s2))
      pending.delete(key) // removed only after navigating, so echoes raised meanwhile were refused
    }, COALESCE_MS),
  })
}

function followers(s: IDockviewPanel): string[] {
  const ls = params(s).linkSet
  const out = ls && ls !== 'follow' && dock ? dock.panels.filter((p) => p.id !== s.id && params(p).linkSet === ls).map((p) => p.id) : []
  for (const [f, src] of follow) if (src === s.id) out.push(f)
  return out
}

/** "My location changed." `select` = selection-driven (debounced 250 ms); `nav` = navigation (immediate). */
export function publish(id: string, reason: 'nav' | 'select' = 'nav') {
  clearTimeout(selecting.get(id))
  selecting.delete(id)
  if (reason === 'select') return void selecting.set(id, window.setTimeout(() => publish(id), SELECT_MS))
  const s = panel(id)
  if (s) for (const t of followers(s)) request(id, t)
}

/** Keep `id` from following for a moment (e.g. a guide that just sent its linked Bible somewhere). */
export function suppress(id: string) {
  suppressed.set(id, Date.now() + SUPPRESS_MS)
}

/** Join: pull from the most recently active member (the re-entrancy rule drops the rest, as in Logos). */
export function join(id: string) {
  follow.delete(id)
  const t = panel(id)
  const ls = t && params(t).linkSet
  if (ls === 'follow') return refollow()
  if (!ls) return
  for (const sid of mru) {
    const s = panel(sid)
    if (s && params(s).linkSet === ls) request(sid, id)
  }
}

/** Follow mode: source = first panel in MRU order that the follower can consume; re-pull when it changes. */
function refollow() {
  if (!dock) return
  for (const f of dock.panels) {
    if (params(f).linkSet !== 'follow') { follow.delete(f.id); continue }
    const src = mru.map(panel).find((s) => s && canFollow(f, s))
    if (src?.id === follow.get(f.id)) continue
    if (src) { follow.set(f.id, src.id); request(src.id, f.id) } else follow.delete(f.id)
  }
}

export const followSource = (id: string) => { const s = follow.get(id); return s ? panel(s) : undefined }
/** Panels in MRU order (most recently active first). */
export const byRecency = () => mru.map(panel).filter((p): p is IDockviewPanel => !!p)

export function track(d: DockviewApi) {
  dock = d
  mru = d.panels.map((p) => p.id)
  d.onDidActivePanelChange(({ panel: p }) => {
    if (p) mru = [p.id, ...mru.filter((x) => x !== p.id)]
    refollow()
  })
  d.onDidAddPanel((p) => { if (!mru.includes(p.id)) mru.push(p.id); refollow() })
  d.onDidRemovePanel((p) => {
    mru = mru.filter((x) => x !== p.id)
    follow.delete(p.id)
    for (const [k, r] of pending) if (k.startsWith(p.id + '>') || k.endsWith('>' + p.id)) { clearTimeout(r.timer); pending.delete(k) }
    refollow()
  })
}
